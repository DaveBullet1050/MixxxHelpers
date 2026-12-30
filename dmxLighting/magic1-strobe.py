import argparse
import array
import time
import signal
import sys
import os
import threading
from debug import debug
from ola.ClientWrapper import ClientWrapper

parser = argparse.ArgumentParser(description="beamZ Magic1 Derby strobe")
parser.add_argument("--colours", action="store_true", default=False, help="Strobe the multi-color Derby beams along with White+UV")
args = parser.parse_args()

UNIVERSE = 1
MAGIC1_ADDR = 21       # Rear display set to A021 (uses Ch 21-27)
STROBE_SPEED = 50      # Ch 4: 0-9 = Off, 10 = Fastest strobe, 255 = Slowest strobe
INCLUDE_DERBY = args.colours  # Set True to strobe the multi-color Derby beams along with White+UV

wrapper = ClientWrapper()
client = wrapper.Client()
dmx_frame = array.array('B', [0] * 512)
running = True
stop_event = threading.Event()

def set_magic1_strobe(active=True):
    base = MAGIC1_ADDR - 1
    dmx_frame[base + 0] = 255 if active else 0                         # Ch 21 (Ch 1): UV LED
    dmx_frame[base + 1] = 255 if active else 0                         # Ch 22 (Ch 2): White LED
    dmx_frame[base + 2] = 240 if (active and INCLUDE_DERBY) else 0     # Ch 23 (Ch 3): All Derby beams (optional)
    dmx_frame[base + 3] = 0                                            # Ch 24 (Ch 4): Mode (0 = manual active)
    dmx_frame[base + 4] = STROBE_SPEED if active else 0                # Ch 25 (Ch 5): Strobe
    dmx_frame[base + 5] = 30 if (active and INCLUDE_DERBY) else 0      # Ch 26 (Ch 6): Motor speed
    dmx_frame[base + 6] = 0                                            # Ch 27 (Ch 7): Auto/Sound mode (0 = manual)

    client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)

def cleanup(sig, frame):
    global running
    running = False
    set_magic1_strobe(active=False)
    time.sleep(0.05)
    os._exit(0)

signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

#debug(f"Strobing BeamZ Magic1 (A021) at speed {STROBE_SPEED} (Ctrl+C to stop)...")

# Refresh every 1sec so OLA never times out the client source
while not stop_event.is_set():
    set_magic1_strobe(active=True)
    stop_event.wait(1)

# Clean blackout on the main thread after loop exits
set_magic1_strobe(active=False)
time.sleep(0.05)  # Give OLA a moment to flush the blackout frame
os._exit(0)       # Bypass OLA ClientWrapper shutdown hang