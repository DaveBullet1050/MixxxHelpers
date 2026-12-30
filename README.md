# MixxxHelpers
Add on controllers or tips for running [Mixxx](https://mixxx.org/) - a virtual DJ console.

[beatiItAutoDJ](./beatItAutoDJ/README.md) - Auto tempo and beat matching during AutoDJ transitioning, from current deck tempo to next deck so that the incoming deck plays at the original track tempo.  Also supports sending beat signals to lighting software and a DB to configure whether the track should use full/half beat for the beat marker for light pulses.  
[Sending a command to Mixxx](./remoteCommands/README.md) - How to remotely send a key press to Mixxx, allowing remote control of functions (simpler than via MIDI controllers, OSC or other RPC mechanisms).  
[Streaming audio over network](./remoteAudio/README.md) - How to stream audio from your Mixxx (or sender PC) to another device which has your DAC/audio attached.  
[DMX lighting using Open Lighting Architecture](./dmxLighting/README.md) - How to install OLA Daemon, connect to Mixxx via MIDI signals and send commands to your lighting fixtures via Python and playlists.  

## Minimum hardware
I use an Intel i7-6700T with 16Gb RAM and Sata SSD. I've had no issues playing Mixxx with this including OLAD and Python scripting (for lighting control) on the same machine. I'm running Arch Linux 7.0 without realtime priority enabled.  The CPU is more important here than RAM (e.g. RAM consumed on the Mixxx PC is only about 1.8Gb)
