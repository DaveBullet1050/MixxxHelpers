import socket
import argparse
import os
import signal
import threading
import time
import csv
import random
import shlex
import subprocess
import sys
from debug import *

rows = []
        
parser = argparse.ArgumentParser(description="dmx-playlist:  Play a .playlist file containing a program list with parameters and duration to play for")
parser.add_argument("--playlist", help="Filename of the .playlist file (without extension)")
parser.add_argument("--randomize", action="store_true", default=False, help="Randomise the items in the playlist (otherwise played in listed order)")
parser.add_argument("--ready-fd", type=int, default=None, help="Creates a file handle on which to signal READY to let the parent controller know initialisation is complete")
args = parser.parse_args()

pid = str(os.getpid())
play_proc = None
running = True
suspend_fixtures = False

resume_event = threading.Event()

# Lets the controller know what we are doing so state can be managed and co-ordinated with other players
def send_cmd(action, host="127.0.0.1", port=6789):
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.sendto(f"{pid}:{action}".encode(), (host, port))

def handle_exit_signal(sig, frame):
    """Signal-safe: only sets the flag so the main loop exits cleanly."""
    global running
    running = False

def stop_proc(proc_to_kill):
    """Sends SIGTERM to the active lighting script so it blacks out and exits."""
    if proc_to_kill is not None and proc_to_kill.poll() is None:
        proc_to_kill.terminate()  # Sends SIGTERM (triggers your script's cleanup)
        try:
            proc_to_kill.wait(timeout=1.5)
        except subprocess.TimeoutExpired:
            proc_to_kill.kill()
    return None

# These trap kills from the controller or keyboard to cleanly close out and shutdown
signal.signal(signal.SIGINT, handle_exit_signal)
signal.signal(signal.SIGTERM, handle_exit_signal)

# Handle being told to suspend display
def handle_suspend(signum, frame):
    global suspend_fixtures
    global exclusive_mode
    if not exclusive_mode:
        # Only suspend if we are not in exclusive mode (exclusive takes priority)
        suspend_fixtures = True
        resume_event.clear()

# Handle being told to resume display
def handle_resume(signum, frame):
    resume_event.set()

# These signals are sent by the controller to go into SUSPEND or EXCLUSIVE play modes
signal.signal(signal.SIGUSR1, handle_suspend)
signal.signal(signal.SIGUSR2, handle_resume)

# Load the playlist - contains the name of the python program to run and command line parameters to pass it to operate the fixture(s),
# as well as duration and an optional exclusive (X) parameter so only this worker/playlist is playing (others will be suspended)
with open(args.playlist + ".playlist", mode="r", newline="", encoding="utf-8") as f:
    reader = csv.reader(f)
    for row in reader:
        # 3 or 4 column format:
        # .py,args,duration(secs),[X]

        # Skip empty lines or comment lines starting with '#'
        if not row or row[0].strip().startswith("#"):
            continue

        # Strip whitespace around each field
        cleaned = [col.strip() for col in row]

        # Pad with None (or "") if optional "exclusive play" column missing
        if len(cleaned) < 4:
            cleaned.append(None)

        rows.append(cleaned)
    if args.randomize:
        debug(f"Randomizing list")
        random.shuffle(rows)
    #debug(f"rows: {rows}")

# Notify controller launcher that we are up and ready for signals
if args.ready_fd is not None:
    os.write(args.ready_fd, b"1")
    os.close(args.ready_fd)

idx = 0
exclusive_mode = None

try:
    while running:
        row = rows[idx]
        debug(f"{args.playlist}: idx: {idx}, {BLUE} command: {row}")
        script = row[0].strip()
        raw_args = row[1].strip() if len(row) > 1 else ""
        duration = float(row[2].strip()) if len(row) > 2 and row[2].strip() != "" else None
        exclusive_switch = (len(row) >= 3 and row[3] == "X")
        
        # This catches the last iteration.. if we were in exclusive mode, only
        # release the other worker if we haven't immediately loaded another 
        # exclusive instruction
        if not exclusive_switch and exclusive_mode:
            debug(f"{args.playlist}: {YELLOW}Exclusive mode.  Resuming...")
            send_cmd("resume")
            exclusive_mode = False

        # If a null row, we just sleep for the indicated period
        if script == "null":
            debug(f"{args.playlist}: Sleeping for {duration} seconds (unless controller forces resume)")
            send_cmd("sleeping")
            resume_event.clear()
            resume_event.wait(timeout=duration)
            if not suspend_fixtures:
                send_cmd("running")
        else:
            # Build the command to run (shlex.split safely handles flags like "--speed slow")
            cmd = [sys.executable, script, *shlex.split(raw_args)]
            debug(f"{args.playlist}: {CYAN}Playing: {' '.join(cmd)} for {duration}s")

            # Before we launch, if the instruction has the exclusive switch, send a signal to the controller to suspend the other dmx-playlist worker
            if exclusive_switch:
                exclusive_mode = True
                debug(f"{args.playlist}: {YELLOW}Exclusive mode.  Sending suspend signal...")
                send_cmd("pause")

            play_proc = subprocess.Popen(cmd, start_new_session=True)
            # We use this method to monitor how long the fixture .py has been running, as using a duration on the Popen() makes interrupting from the controller troublesome
            end_time = (time.monotonic() + duration) if duration is not None else None

            # Poll every 0.2s so Ctrl-C / SIGTERM from controller breaks out immediately
            while running and play_proc.poll() is None:
                # Break out on interrupt (see handler) or if we have exceeded the configured playtime from the playlist
                if suspend_fixtures or (end_time is not None and time.monotonic() >= end_time):
                    if suspend_fixtures:
                        debug(f"{args.playlist}: {MAGENTA}Suspending from received signal")
                    play_proc = stop_proc(play_proc)
                    break
                time.sleep(0.2)

            # If we have been told to suspend play....
            if suspend_fixtures:
                # We are no longer exclusive
                exclusive_mode = False
                # Block until the resume handler is fired to set the event (to continue)
                resume_event.wait()
                # No event handler has been fired, reset suspend and resume play
                suspend_fixtures = False
                debug(f"{args.playlist}: {MAGENTA}Resuming from received signal...")

        if not running:
            # Kill process, exit
            break

        # Loop around to the beginning
        idx += 1
        if idx == len(rows):
            idx = 0
finally:
    debug(f"{args.playlist}: Shutting down playscript...")
    play_proc = stop_proc(play_proc)