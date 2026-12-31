# Controlling DMX lighting fixtures via Open Lighting Architecture Daemon (OLAD)

I wanted a fully automated light show, something that allowed easy changing of light sequences on the same fixtures.  Run for a period then switch to a new mode / mood.  I wanted separate sets of fixtures to run with their own independent "playlists".  This means there is no repeating pattern.  When the playlist finishes, it just loops again.  

I also wanted fixtures to take priority (exclusive mode), such as when strobing or UV and have all other fixtures turn off whilst that effect is playing.  

I tried QLC+ but had the following problems:  
- Wasn't keen on programming a light show.  It seemed too involved and wanted something random that took ~7 different combinations of patterns for a light set and played them for a minute or so in turn.
- It's buggy.  Maybe the latest v.5.3.1 is better, but it was constantly crashing  
- Very hard to control remotely. I had thought about using QLC+ as a bridge between Mixxx and the fixtures, but sending MIDI commands, to try and turn on / off linked controls in the virtual console was really convoluted  

Instead, I looked at [Open Lighting Architecture](https://www.openlighting.org/ola) and associated [OLA Daemon](https://github.com/OpenLightingProject/ola) which allows you to script (e.g. [Python](https://www.openlighting.org/ola/developer-documentation/python-api/)) sending DMX "frames" which comprise the 512 channels of signals.  

I am using one of these [FTDI FT232RL USB TO DMX512 DMX 512 Controller](https://www.aliexpress.com/item/1005003738423230.html?spm=a2g0o.order_list.order_list_main.41.3aa81802In5nn9) from AliExpress.  It's a USB dongle that terminates into a female XLR connector that goes into the first of your lighting fixtures (from which you daisy chain to the rest).  I went with the 5.0m cable length to give me maximum flexibility and it has been rock solid with signaling (no drops etc...).

## Lighting setup
I have 2 Fuzzix PLF20 LED PAR lights.  These are multi-coloured 4 way LEDs that include dedicated amber, white and also UV modes.  They are configured for 10 channel operation on DMX channels 1 and 11 (so I can send independent slider values for different effects)
I also have a beamZ Magic 1 Derby light.  This is on channel 21 and is a 6 channel fixture.

## Controller and playlist
The main [dmx-controller.py](./dmx-controller.py) script launches 2 [dmx-playlist.py](./dmx-playlist.py) scripts.  One dmx-playlist instances controls both PLF20 PARs and the other the Magic1 derby.  Each dmx-playlist sources a ".playlist" which contains the python script to run, arguments, duration (in seconds) and optionally whether exclusive (X) mode is required in a CSV format, eg:  
`<python script.py>,<arguments>,<duration>,[X}`  

Also available is a "null" option, to stop the fixture(s) playing for a period of time (e.g. play nothing for 30 seconds):  
`null,,30`  

My examples are [plf20.playlist](./plf20.playlist) and [magic1.playlist](./magic1.playlist)  

The scripts plf*.py and magic1*.py run under the playlists are specific to my fixture models, channels and features.  You could adapt them if you wanted, replacing appropriate methods with the channels to be altered. I thought about making these generic, but since every fixture model is unique, and may or may not support some features, it makes a generic set of parameters and mappings more difficult.  In anycase the dmx-controller and dmx-playlist are probably the most reusable and agnostic to the underlying fixtures, playing scripts and parameters.  

The exclusive mode when set on a script in a playlist allows one dmx-playlist to suspend another (via a UDP message sent to the controller).  When the exclusive script has completed, the dmx-playlist tells the controller to resume the other playlist.  Likewise, when a playlist goes to sleep (by playing a "null" script for a period), it tells the controller, who will allow or disallow suspension, since the controller ensures at least one playlist is active, playing a script (so you always get some light!).  

Currently, dmx-controller.py is hard coded to run a "plf20.playlist" and "magic1.playlist".  Update the code if you want different playlist files.  There also isn't a systemd service, but one would be easy to create (model off [olad.service](./olad.service) as an example).  To launch, simply run `python dmx-controller.py`.  There is only one optional parameter `--randomize` which will randomise the contents of the playlists (without, the playlist plays in order).  The controller listens on UDP port 6789, so change that in code if you get any socket clashes with other processes.  

## Installation

### FTDI Dongle setup
The FTDI controller I am using (above) needed no additional drivers. It was auto-detected when plugging in.  Check via `lsusb`:   
`Bus 001 Device 004: ID 0403:6001 Future Technology Devices International, Ltd FT232 Serial (UART) IC`  

However, to allow OLA to write to the USB FTDI dongle directly, we need to disable the kernel from grabbing the device and creating a USB serial interface.  Create a: `/etc/udev/rules.d/99-ftdi-dmx.rules` file with the following:  
```
SUBSYSTEM=="usb", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001", MODE="0666", GROUP="uucp"
SUBSYSTEM=="usb", DRIVER=="ftdi_sio", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001", RUN+="/bin/sh -c 'echo $kernel > /sys/bus/usb/drivers/ftdi_sio/unbind'"
```
Reload udev rules via:  
`sudo udevadm control --reload-rules && sudo udevadm trigger`  
then unplug and replug the FTDI dongle.  

Confirm there is no USB device:  
`ls /dev/ttyUSB*`  
should return nothing (unless you have other USB serial devices on your system)  

### OLAD installation
Ensure libftdi is installed:  
`sudo pacman -S libftdi`  

Install the Open Lighting Architecture (ola) package for dmx communication to the FTDI USB DMX dongle, and enable/start the daemon.  On ArchLinux, OLAD is in the AUR repo.  The `--nocheck` flag is required as the package will build but complain about a missing "./test-suite.log" file.  
`yay -S ola --mflags "--nocheck"`  

If the above fails to build and install, cd into `/home/<user>/.cache/yay/ola` and run:  
`makepkg -si --nocheck`  

OLAD comes shipped with config files for various controllers.  Disable the ones that conflict with FTDI and enable the FTDI one.  
Edit `~/.ola/ola-ftdidmx.conf` and set `enabled = true`  
Edit both `~/.ola/ola-usbserial.conf` and `~/.ola/ola-opendmx.conf` and set their `enabled = false`   

Setup a user service, so the daemon automatically starts when you login.  Copy down [olad.service](./olad.service) to your user's `~/.config/systemd/user/olad.service` directory.  

Enable and start the daemon via:  
```
systemctl --user daemon-reload
systemctl --user enable --now olad
```
After the daemon starts, you can browse to the configuration webpage via `http://localhost:9090`.  

After browsing to the config webpage, go to "home" and add universe 1, giving it a name and checking the "FT232R USB..." output port device.  

To test your attached fixtures, you should now be able to select the new universe in the left hand navigator, go to "DMX Console" and use the sliders to enable the lights.  
