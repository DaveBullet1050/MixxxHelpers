# Controlling DMX lighting fixtures via Open Lighting Architecture Daemon (OLAD)

I wanted a fully automated light show, something that allowed easy changing of light sequences on the same fixtures.  Run for a period then switch to a new mode / mood.  I wants separate sets of fixtures to run with their own independent "playlists".  This means there is no repeating pattern.  

I also wanted though the ability to have different fixtures take priority (exclusive mode), such as when strobing or UV and have all other fixtures turn off whilst that effect is playing.  

I tried QLC+ but had the following problems:  
- It's buggy.  Maybe the latest v.5.3.1 is better, but it was constantly crashing  
- Very hard to control remotely. I had thought about using QLC+ as a bridge between Mixxx and the fixtures, but sending MIDI commands, to try and turn on / off linked controls in the virtual console was really convoluted  
- Wasn't keen on programming a light show.  It seemed too involved and wanted something random.  

Instead, I installed I looked at [Open Lighting Architecture](https://www.openlighting.org/ola) and associated [OLA Daemon](https://github.com/OpenLightingProject/ola) which allows you to script (e.g. [Python](https://www.openlighting.org/ola/developer-documentation/python-api/)) sending DMX "frames" which comprise the 512 channels of signals.  

I am using one of these [FTDI FT232RL USB TO DMX512 DMX 512 Controller](https://www.aliexpress.com/item/1005003738423230.html?spm=a2g0o.order_list.order_list_main.41.3aa81802In5nn9) from AliExpress.  It's a USB dongle that terminates into a female XLR connector that goes into the first of your lighting fixtures (from which you daisy chain to the rest).  I went with the 5.0m cable length to give me maximum flexibility and it has been rock solid with signaling (no drops etc...)  
