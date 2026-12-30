import array
import time
import signal
import sys
import mido
import os
import threading
from debug import debug
from ola.ClientWrapper import ClientWrapper

UNIVERSE = 1
FIXTURES = [1, 11]     # Fixture 1 = d001, Fixture 2 = d011 (10-ch mode)
STROBE_SPEED = 230     # Ch 2: 0-7 = Off, 8 = Slowest strobe, 255 = Fastest strobe

wrapper = ClientWrapper()
client = wrapper.Client()
dmx_frame = array.array('B', [0] * 512)
running = True
stop_event = threading.Event()

def set_plf20_strobe(active=True):
    for start_addr in FIXTURES:
        base = start_addr - 1
        dmx_frame[base + 0] = 255 if active else 0           # Ch 1: Master Dimmer
        dmx_frame[base + 1] = STROBE_SPEED if active else 0  # Ch 2: Strobe
        dmx_frame[base + 2] = 255 if active else 0           # Ch 3: Red
        dmx_frame[base + 3] = 255 if active else 0           # Ch 4: Green
        dmx_frame[base + 4] = 255 if active else 0           # Ch 5: Blue
        dmx_frame[base + 5] = 255 if active else 0           # Ch 6: White
        dmx_frame[base + 6] = 0                              # Ch 7: Amber
        dmx_frame[base + 7] = 255 if active else 0           # Ch 8: UV
        dmx_frame[base + 8] = 0                              # Ch 9: Manual DMX
        dmx_frame[base + 9] = 0     

    client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)

def cleanup(sig, frame):
    global running
    running = False
    set_plf20_strobe(active=False)
    time.sleep(0.05)
    os._exit(0)

signal.signal(signal.SIGINT, cleanup)
signal.signal(signal.SIGTERM, cleanup)

#debug(f"Strobing PLF20 fixtures at speed {STROBE_SPEED} (Ctrl+C to stop)...")

# Refresh every 1sec so OLA never times out the client source
while not stop_event.is_set():
    set_plf20_strobe(active=True)
    stop_event.wait(1)

# Clean blackout on the main thread after loop exits
set_plf20_strobe(active=False)
time.sleep(0.05)  # Give OLA a moment to flush the blackout frame
os._exit(0)       # Bypass OLA ClientWrapper shutdown hang