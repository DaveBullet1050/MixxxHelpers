import argparse
import array
import colorsys
import math
import time
import threading
import signal
import mido
import sys
import os
from debug import debug
from ola.ClientWrapper import ClientWrapper

parser = argparse.ArgumentParser(description="Fuzzix PLF20 Smooth RGB Rainbow + Mixxx Beat Pulse (30 FPS)")
parser.add_argument("--speed", type=float, default=1.5, help="Rainbow cycle speed per frame (default: 1.5 = ~20 seconds per cycle), scales linearly")
parser.add_argument("--flash", action="store_true", default=False, help="Flash on beat")
parser.add_argument("--idle", type=float, default=0.0, help="Idle dimmer level between beats 0.0-1.0 (default: 0.0)")
parser.add_argument("--offset", type=float, default=0.0, help="Hue offset for 2nd fixture 0.0-1.0 (default: 0.0)")
parser.add_argument("--noboost", action="store_true", default=False, help="Do not blend Amber on yellows and UV on purples")
parser.add_argument("--dimmer", type=float, default=1.0, help="Dimmer brightness (default: 1.0)")
parser.add_argument("--alternate", action="store_true", default=False, help="Flash one PLF at a time on each beat")
parser.add_argument("--uv", action="store_true", default=False, help="Set UV lamp only (instead of rainbow)")
parser.add_argument("--snappy", action="store_true", default=False, help="Start the fade for flash at the beginning of the note, rather than waiting for beat off (punchier beats)")
args = parser.parse_args()

UNIVERSE = 1
FIXTURES = [1, 11]  # Fixture 1 = d001, Fixture 2 = d011 (10-ch mode)
GAMMA = 2.2

wrapper = ClientWrapper()
client = wrapper.Client()
dmx_frame = array.array('B', [0] * 512)
lock = threading.Lock()
args.speed /= 1000

# Shared stop signal for both threads
stop_event = threading.Event()

hue = 0.0
beat_count = 0
beat_off = False
dimmer = args.dimmer
flash_fixture = 0

def rgb_to_plf20(h, dim=1.0, boost_amber_uv=False):
    """
    Converts a standard HSV hue (0.0 - 1.0) into smooth, gamma-corrected
    10-channel Fuzzix PLF20 DMX values, gently easing around Red (0.0/1.0)
    so Red gets equal visual dwell time.
    """
    warped_h = (h - 0.06 * math.sin(2.0 * math.pi * h)) % 1.0
    r_f, g_f, b_f = colorsys.hsv_to_rgb(warped_h, 1.0, 1.0)

    r = int((r_f ** GAMMA) * 255)
    g = int((g_f ** GAMMA) * 255)
    b = int((b_f ** GAMMA) * 255)

    amber = int(((min(r_f, g_f)) ** GAMMA) * 180) if boost_amber_uv else 0
    uv = int(((min(r_f, b_f)) ** GAMMA) * 255) if boost_amber_uv else 0

    return [
        int(dim * 255),  # Ch 1: Master Dimmer
        0,               # Ch 2: Strobe (Off)
        r,               # Ch 3: Red
        g,               # Ch 4: Green
        b,               # Ch 5: Blue
        0,               # Ch 6: White (Keep 0 for saturated rainbow)
        amber,           # Ch 7: Amber
        uv,              # Ch 8: UV
        0,               # Ch 9: Macro (0 = Manual DMX)
        0,               # Ch 10: Macro Speed
    ]

def uv_to_plf20(dim):
    return [
        int(dim * 255),  # Ch 1: Master Dimmer
        0,               # Ch 2: Strobe (Off)
        0,               # Ch 3: Red
        0,               # Ch 4: Green
        0,               # Ch 5: Blue
        0,               # Ch 6: White (Keep 0 for saturated rainbow)
        0,           # Ch 7: Amber
        int(dim * 255),              # Ch 8: UV
        0,               # Ch 9: Macro (0 = Manual DMX)
        0,               # Ch 10: Macro Speed
    ]

def push_dmx():
    with lock:
        for idx, start_addr in enumerate(FIXTURES):
            base = start_addr - 1
            if args.alternate:
                dim = dimmer if idx == flash_fixture else 0.0
            else:
                dim = dimmer
            if not args.uv:
                fixture_hue = (hue + (args.offset if idx == 1 else 0.0)) % 1.0
                channels = rgb_to_plf20(fixture_hue, dim, boost_amber_uv=(args.noboost == False))
            else:
                channels = uv_to_plf20(dim)
            for ch_offset, val in enumerate(channels):
                dmx_frame[base + ch_offset] = val

        client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)

def rainbow_loop():
    """Continuously shifts the rainbow hue at ~30 FPS."""
    global hue
    while not stop_event.is_set():
        hue = (hue + args.speed) % 1.0
        if dimmer > 0.0:
            push_dmx()
        stop_event.wait(0.033)

def decay_loop():
    """Smoothly fades brightness between beats at ~30 FPS."""
    global beat_off
    global dimmer
    while not stop_event.is_set():
        if beat_off and dimmer >= args.idle:
            dimmer *= (0.86 if args.snappy else 0.7)
            push_dmx()
        stop_event.wait(0.033)

def reset_plf20():
    """Zeroes out all 10 DMX channels on both PLF20 fixtures."""
    with lock:
        for start_addr in FIXTURES:
            base = start_addr - 1
            for ch in range(10):
                dmx_frame[base + ch] = 0
        client.SendDmx(UNIVERSE, dmx_frame, lambda status: None)
        time.sleep(0.05)  # Give OLA a moment to flush the blackout frame

def handle_exit_signal(signum, frame):
    """Signal-safe handler: ONLY sets stop_event (never call print() or sys.exit() here)."""
    stop_event.set()

def shutdown(sig=None, frame=None):
    debug(f"Stopping threads and resetting PLF20 fixtures...")
    stop_event.set()
    for t in threads:
        if t.is_alive():
            t.join(timeout=1.0)
    reset_plf20()
    os._exit(0)

signal.signal(signal.SIGINT, handle_exit_signal)
signal.signal(signal.SIGTERM, handle_exit_signal)

# Start both threads and keep references in a list
threads = [
    threading.Thread(target=rainbow_loop, name="rainbow_loop"),
    threading.Thread(target=decay_loop, name="decay_loop"),
]
for t in threads:
    if t.name == "rainbow_loop": t.start()
    if args.flash and t.name == "decay_loop": t.start()

port_name = next(p for p in mido.get_input_names() if "Midi Through" in p)

with mido.open_input(port_name) as inport:
    # Keep polling for midi signals until we're told to shutdown
    while not stop_event.is_set():
        for msg in inport.iter_pending():
            # Beat note played
            if hasattr(msg, "note") and msg.note == 50:
                # Beat on
                if msg.type == 'note_on' and msg.velocity > 0:
                    beat_off = args.snappy == True
                    dimmer = args.dimmer
                    if args.alternate:
                        flash_fixture = beat_count % 2
                    beat_count += 1
                elif msg.type == 'note_off' or (msg.type == 'note_on' and msg.velocity == 0):
                    beat_off = True
        stop_event.wait(0.01)
    shutdown()
