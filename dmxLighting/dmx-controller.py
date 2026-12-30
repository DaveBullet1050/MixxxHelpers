import argparse
import signal
import socket
import os
import subprocess
import sys
import time
from enum import Enum
from debug import *
from datetime import datetime

parser = argparse.ArgumentParser(description="dmx-controller.  Initiates 2 dmx-playlist.py scripts, each with a separate playlist for PLF20 and Magic1 fixtures")
parser.add_argument("--randomize", action="store_true", default=False, help="Randomise the items in each playlist (otherwise played in listed order)")
args = parser.parse_args()

UDP_HOST = "127.0.0.1"
UDP_PORT = 6789

active_proc = None
first_proc = None
second_proc = None
running = True

class RUN_STATE(Enum):
    IDLE = 0
    SUSPENDED = 1
    EXCLUSIVE = 2
    RUNNING = 3
    SLEEPING = 4

first_proc_state = RUN_STATE.IDLE
second_proc_state = RUN_STATE.IDLE

def stop_proc(proc_to_kill):
    """Sends SIGTERM to the active lighting script so it blacks out and exits."""
    if proc_to_kill is not None and proc_to_kill.poll() is None:
        proc_to_kill.terminate()  # Sends SIGTERM (triggers your script's cleanup)
        try:
            proc_to_kill.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc_to_kill.kill()
    proc_to_kill = None

def shutdown(sig=None, frame=None):
    global first_proc, second_proc
    debug(f"Shutting down launcher...")
    stop_proc(first_proc)
    stop_proc(second_proc)
    os._exit(0)

signal.signal(signal.SIGINT, shutdown)
signal.signal(signal.SIGTERM, shutdown)

def launch_and_wait_ready(script_args):
    r_fd, w_fd = os.pipe()
    try:
        #debug(f"Launching dmx-playlist.py: {script_args}")
        cmd = [sys.executable, *script_args, "--ready-fd", str(w_fd)]
        proc = subprocess.Popen(cmd, pass_fds=(w_fd,))
    finally:
        os.close(w_fd)

    os.read(r_fd, 1)  # Blocks until child writes "1"
    os.close(r_fd)
    return proc

playlist_and_args = ["dmx-playlist.py", "--playlist", "plf20"]
if args.randomize:
    playlist_and_args.append("--randomize")
first_proc = launch_and_wait_ready(playlist_and_args)
debug(f"Started first process with PID: {first_proc.pid}")

playlist_and_args = ["dmx-playlist.py", "--playlist", "magic1"]
if args.randomize:
    playlist_and_args.append("--randomize")
second_proc = launch_and_wait_ready(playlist_and_args)
debug(f"Started second process with PID: {second_proc.pid}")

# Store process info and state together (initialize once after launching both)
workers = [
    {"name": "first",  "proc": first_proc,  "state": RUN_STATE.RUNNING},
    {"name": "second", "proc": second_proc, "state": RUN_STATE.RUNNING},
]

try:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.bind((UDP_HOST, UDP_PORT))
        sock.settimeout(1.0)  # Wakes every 1s so Ctrl+C / SIGTERM is caught promptly
        debug(f"Listening for commands on {UDP_HOST}:{UDP_PORT}...")
        while running:
            try:
                data, _ = sock.recvfrom(1024)
                udp_data = data.decode().strip().lower()
                debug(f"Received command: '{udp_data}'")
                proc_to_signal = None

                if ":" in udp_data:
                    pid, cmd = udp_data.split(":", 1)  # Splits on the first ':' only

                    sender = next((w for w in workers if str(w["proc"].pid) == pid), None)
                    if sender is None:
                        debug(f"{RED}Cannot identifer sender, unknown PID {pid}. Cannot issue command: {cmd}")
                        continue

                    debug(f"Signal from {sender['name']} process with command: {cmd}")

                    target = next(w for w in workers if w is not sender)
                    send_command_to = None

                    # If the worker sending the command has indicated sleeping, and the target is already sleeping, tell the sender to resume (so at least one fixture is showing lights)
                    if target["state"] == RUN_STATE.SLEEPING and cmd == "sleeping":
                        cmd = "resume"
                        debug(f"{BLUE}Sender can't sleep as target is already sleeping, telling sender to resume")
                        send_command_to = sender
                    # The sender could be just resuming from sleep, so back to running (no command to issue)
                    elif cmd == "running":
                        sender["state"] = RUN_STATE.RUNNING
                    # If the sender is sleeping, then update state (no command to issue)
                    elif cmd == "sleeping":
                        sender["state"] = RUN_STATE.SLEEPING
                    # If the worker to send the command to is already suspended and sender is requesting it to suspend, ignore
                    elif target["state"] == RUN_STATE.SUSPENDED and cmd == "pause":
                        pass
                    # If the worker to send the command to needs to pause and is running, change state to pause and that the sender is in exclusive mode (to avoid parallel play)
                    elif target["state"] in (RUN_STATE.RUNNING, RUN_STATE.SLEEPING) and cmd == "pause":
                        sender["state"] = RUN_STATE.EXCLUSIVE
                        target["state"] = RUN_STATE.SUSPENDED
                        send_command_to = target
                    # If the worker to send the command to is suspended and needs to resume, set to normal running state and also sender (since the resume occurs when the sender worker has finished exclusive play)
                    elif target["state"] in (RUN_STATE.SUSPENDED, RUN_STATE.SLEEPING) and cmd == "resume":
                        sender["state"] = RUN_STATE.RUNNING
                        target["state"] = RUN_STATE.RUNNING
                        send_command_to = target
                    else:
                        debug(f"{RED}Error: Unknown state combination for command: {cmd}.  States, Sender: {sender} Target: {target}")
                        continue
                    
                    if send_command_to is None:
                        # Nothing to send, so loop
                        debug(f"{BLUE}No command to send, looping for next instruction")
                        continue
                    
                    match cmd:
                        case "pause":
                            send_signal = signal.SIGUSR1
                        case "resume":
                            send_signal = signal.SIGUSR2
                        case _:
                            # Incase an undefined command slips through!
                            debug(f"{RED}Unkown command: {cmd}.  Cannot send to {send_command_to['name']}")
                            continue

                    try:
                        debug(f"Sending command: {cmd} to {send_command_to["name"]} process at pid: {send_command_to["proc"].pid}")
                        os.kill(send_command_to["proc"].pid, send_signal)
                    except ProcessLookupError:
                        debug(f"No running process found with PID {proc_to_signal.pid}")
                    except PermissionError:
                        debug(f"Permission denied sending signal to PID {proc_to_signal.pid}")

                else:
                    debug(f"Command unrecognised.  Not processed")

            except TimeoutError:
                continue
finally:
    shutdown()