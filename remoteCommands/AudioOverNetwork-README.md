# Sending Audio over network

Your DAC / audio hardware (attached to your amp/pre-amp etc...) may not be local to the machine Mixxx is running on.  This page provides a way of streaming the audio played by Mixxx over the network to a remote machine with your DAC.  

In my case I have a PC running Mixxx.  The on-board DAC/headphone jack puts out lower quality audio than a HAT attached DAC I have on my Raspberry Pi 3b+.  The 3B+ doesn't have enough grunt to run Mixxx.  

I wanted the lowest latency link.  AI suggested i use jack2 and can either natively play Mixxx into that and send over network, or wrap with a alsa dmix control for alsa clients to play via jack (requires a loopback device and alsa_in or zita-a2j to connect alsa's dmix to jack, but more on that below).  The only problem with jackd is it is per user by design.  Either all client processes must be running under the same user, or the "jack chain" below needs to be created separately for each user.  I elected to have everything after Alsa client running as root.  Hence Alsa as a "front end" allows any logged in user to use the same network streaming chain.  

The audio chain:  
Sender PC:  
  Alsa client (e.g. Mixxx, mpg123, flac, mpd) -> ALSA -> dmix device -> Kernel loopback (snd_aloop) -> alsa_in -> jack -> zita-j2n -> Ethernet  

zita-2jn then sends audio over Ethernet to the Pi 3b+ (I use a crossover cable between PC and Pi Ethernet ports)  

Receiver Pi 3b+:  
  Ethernet -> zita-n2j -> jack -> CamillaDSP -> HAT DAC (audio output)  

You could in theory run this over your wifi, but the frame sizes / buffers below may be too aggressive and reliability / latency may suffer.  

Both the PC and Pi are running Arch Linux (kernels 7.3 and 6.18 respectively) with packages matching those versions.  

I have not measured actual latency.  

# Installation / Setup

## Ethernet connectivity
First we need to create a network bridge between sender and receiver.  The easiest option is to use systemd-networkd.  It doesn't matter what you use for wifi, as we can restrict systemd-networkd to only manage the ethernet interface we're connecting the PCs over.  

On both sender / receiver, run:  
`ip -br link`  

The first column contains the ethernet device, eg:  
Sender:  
`enp2s0           UP             14:b3:1f:26:ab:bf <BROADCAST,MULTICAST,UP,LOWER_UP> `  
Receiver:  
`enu1u1u1         UP             b8:27:eb:b7:cb:d1 <BROADCAST,MULTICAST,UP,LOWER_UP> `  

On both sender and receiver, create the following file.  Ensure you choose IPs on a different subnet.  For example, my wifi network is on 192.168.1.0/24 (i.e. 192.168.2.x is a different subnet):  
`/etc/systemd/network/20-wired.network`  

Sender:  
```
[Match]
Name=enp*

[Link]
RequiredForOnline=no

[Network]
Address=192.168.2.1/24
```  

Receiver:  
```
[Match]
Name=enu*

[Link]
RequiredForOnline=no

[Network]
Address=192.168.2.2/24
```  

If the device suffix changes, then the wildcard will still match the device.  To start/enable run:
`systemctl --now enable systemd-networkd`  

You should be able to ping either device's IP.  

##
