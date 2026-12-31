import array
import mido
import sys
import time
import os
import signal
import threading
import argparse
from debug import debug
from ola.ClientWrapper import ClientWrapper

parser = argparse.ArgumentParser(description="beamZ Magic1 Derby")
parser.add_argument("--colour", type=int, default=0, help="Choose static colour combo to display (1 to 7, refer DERBY_COLOURS array), otherwise all colour combos are sequenced")
parser.add_argument("--speed", choices=["off", "slow", "medium", "fast"], default="off", help="How fast to move the lights (Default: off)")
parser.add_argument("--beatmove", action="store_true", default=False, help="Move the lights on the beat")
parser.add_argument("--beatflash", action="store_true", default=False, help="Flash the colours on the beat")
parser.add_argument("--uv", action="store_true", default=False, help="Flash the UV light as well (every 4 beats)")
args = parser.parse_args()

UNIVERSE = 1
MAGIC1_ADDR = 21        # Rear display set to A021 (uses Ch 21-27)
KEEP_LEDS_ON = True     # True = continuous sweeping beams; False = blackout between beats

wrapper = ClientWrapper()
client = wrapper.Client()
dmx_frame = array.array('B', [0] * 512)
stop_event = threading.Event()

# Derby color presets for Ch 3 (midpoints of manual ranges)
DERBY_COLORS = [
    27,   # Red + Blue + Amber
    62,   # Red + White + Amber
    97,   # Blue + Green + Pink
    132,  # Red + Blue + White + Amber
    167,  # Green + Blue + White + Amber + Pink
    202,  # Red + Green + Blue + Amber + Pink
    240,  # All colors on
]

beat_count = 0
current_color = DERBY_COLORS[0]

def send_magic1(uv=0, white=0, derby_color=0, strobe=0, motor=0):
    base = MAGIC1_ADDR - 1
    dmx_frame[base + 0] = uv           # Ch 21: UV LED
    dmx_frame[base + 1] = 0        # Ch 22: White LED
    dmx_frame[base + 2] = derby_color  # Ch 23: Derby color preset
    dmx_frame[base + 3] = 0            # Ch 24: Keep 0 so Ch 1-4 are active
    dmx_frame[base + 4] = 0       # Ch 25: Strobe (0 = off)
    dmx_frame[base + 5] = motor        # Ch 26: Motor speed (0 = stop, 220 = slow)
    dmx_frame[base + 6] = 0            # Ch 27: Keep 0 for manual DMX mode
    client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)

def clear_magic1():
    base = MAGIC1_ADDR - 1
    for ch in range(7):
        dmx_frame[base + ch] = 0
    client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)

def handle_exit_signal(signum, frame):
    """Signal-safe handler: ONLY sets stop_event (never call print() or sys.exit() here)."""
    stop_event.set()

def shutdown(sig=None, frame=None):
    debug(f"Stopping threads and resetting magic1 fixture...")
    clear_magic1()
    time.sleep(0.05)
    os._exit(0)

signal.signal(signal.SIGINT, handle_exit_signal)
signal.signal(signal.SIGTERM, handle_exit_signal)

port_name = next(p for p in mido.get_input_names() if "Midi Through" in p)
#debug(f"Syncing BeamZ Magic1 (Freeze-on-Beat) on: {port_name}")

match args.speed:
    case "fast":
        speed = 10
    case "medium":
        speed = 115
    case "slow":
        speed = 255
    case _:
        speed = 0
        
with mido.open_input(port_name) as inport:
    while not stop_event.is_set():
        uv_val = 0
        for msg in inport.iter_pending():
            if hasattr(msg, "note") and msg.note == 50:
                if msg.type == 'note_on' and msg.velocity > 0:
                    if beat_count % 8 == 0:
                        uv_val=255 if args.uv == True else 0
                        if args.colour == 0:
                            # Cycle to the next Derby color preset on every beat (or use beat_count // 4 for every bar)
                            current_color = DERBY_COLORS[(beat_count // 4) % len(DERBY_COLORS)]
                    else:
                        uv_val = 0

                    if args.colour > 0:
                        current_color = DERBY_COLORS[args.colour - 1]

                    # Resume slow rotation between beats
                    send_magic1(
                        uv=uv_val,
                        white=0,
                        derby_color=current_color,
                        strobe=0,
                        motor=speed,
                    )
                    beat_count += 1

                elif beat_count > 0 and msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                    # Freeze motor (motor=0) on the beat punch
                    send_magic1(
                        uv=uv_val,
                        white=0,
                        derby_color=0 if args.beatflash == True else current_color,
                        strobe=0,
                        motor=speed if not args.beatmove else 0,
                    )
        stop_event.wait(0.01)
    shutdown()