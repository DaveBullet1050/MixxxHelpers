# Sending Audio over network

Your DAC / audio hardware (attached to your amp/pre-amp etc...) may not be local to the machine Mixxx is running on.  This page provides a way of streaming the audio played by Mixxx over the network to a remote machine with your DAC.  

In my case I have a PC running Mixxx.  The on-board DAC/headphone jack puts out lower quality audio than a HAT attached DAC I have on my Raspberry Pi 3b+.  The 3B+ doesn't have enough grunt to run Mixxx.  

I wanted the lowest latency link.  AI suggested i use jack2 and can either natively play Mixxx into that and send over network, or wrap with a alsa dmix control for alsa clients to play via jack (requires a loopback device and alsa_in or zita-a2j to connect alsa's dmix to jack, but more on that below).  The only problem with jackd is it is per user by design.  Either all client processes must be running under the same user, or the "jack chain" below needs to be created separately for each user.  I elected to have everything after Alsa client running as root.  Hence Alsa as a "front end" allows any logged in user to use the same network streaming chain.  

The audio chain:  
>Sender PC:  
>>Alsa client (e.g. Mixxx, mpg123, flac, mpd) -> ALSA -> dmix device -> Kernel loopback (snd_aloop) -> alsa_in -> jack -> zita-j2n -> Ethernet  

zita-2jn then sends audio over Ethernet to the Pi 3b+ (I use a crossover cable between PC and Pi Ethernet ports)  

>Receiver Pi 3b+:  
>>Ethernet -> zita-n2j -> jack -> CamillaDSP -> HAT DAC (audio output)  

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

## Sender audio setup
1. Install these packages (assuming Archlinux):  
`pacman -S jack2 alsa-lib alsa-plugins zita-njbridge jack-example-tools libffado`  


2. Install the alsa loopback device:  
Create a `/etc/modules-load.d/snd-aloop.conf`  to contain:  
`snd-aloop`  

To avoid rebooting to load it, load immediately via:  
`modprobe snd-aloop`  

3. Edit your `/etc/asound.conf` to include:  
```
# Used by alsa clients to play into a loopback so that alsa_in (alsa to jack) can route via the root jackd over the
# network to the music server HAT DAC
pcm.loopback_dmix {
    type dmix
    ipc_key 2048 # Must be different from other dmixers
    ipc_key_add_uid false # Must set to false so common access across all users for the dmixer
    ipc_perm 0666 # Allow all users who try to open and share the mixer permission
    slave {
        pcm "hw:Loopback,0,0"  # adding the subchannel is a must, otherwise a direct aplay will block mpc and vice versa (no errors on the 2nd one that plays, but it just goes into nothing)
        periods 4   # Either omit or ensure = buffer_size / period_size
        period_size 1024
        buffer_size 4096
        rate 44100 # Adjust to your card's native rate
        format S16_LE # This matches alsa-in
    }
    bindings {
        0 0
        1 1
    }
}


# This forces alsa_in to use S16_LE format on the loopback to be compatible / matching with dmix above when the loopback is played through from other clients
pcm.loopback_cap {
    type plug
    slave {
        pcm "hw:Loopback,1,0"
        channels 2
        format S16_LE
        rate 44100
    }
}


# Make loopback_dmix the default PCM device so multiple Alsa clients can use the same device concurrently
pcm.!default {
    type plug
    slave.pcm "loopback_dmix"
}
```  

4. If your sender also has MPD, add this audio_output section to your `/etc/mpd.conf`:  
```
audio_output {
        type            "alsa"
        name            "Jack output via ALSA"  # Have to use ALSA since jackd is running as root
        device          "loopback_dmix"       # References card by name
        format          "44100:16:2"
        buffer_time     "185760"                # this matches the 1/2 the alsa dmix buffer_size of 16384 to avoid crackling
        period_time     "23220"                 # this matches the alsa dmix period_size 1024 to avoid crackling
        auto_resample   "no"
        auto_format     "no"
        mixer_type      "software"      # Enables volume control via clients, eg mpc or MPDroid
        enabled         "yes"
}
```  

Restart mpd if a service, eg:  
`systemctl restart mpd`  

5. Setup services, copy down services under [sender-services](./sender-services) to `/etc/systemd/system` and enable as follows:
`systemctl enable --now jackd alsa-in zita-j2n jack-connect`  

## Receiver audio setup
1. Install these packages (assuming Archlinux):  
`pacman -S jack2 alsa-lib alsa-plugins zita-njbridge jack-example-tools libffado`  

2. Alsa setup. This is optional and only needed if you plan on playing clients on the receiver via alsa:  
```
pcm.jack_raw {
    type jack
    playback_ports {
        0 cpal_client_in:in_0
        1 cpal_client_in:in_1
    }
}

pcm.!default {
    type plug;
    slave {
        pcm "jack_raw"
        rate 44100
    }
}
```  

3. I use CamillaDSP as it keeps the HDMI port (which feeds my Suptronics 7.1 HAT DAC) active and there's no device warm up, meaning no missed beginnings of tracks when playback starts.  You can use [the sample CamillaDSP.yaml here](./2ch_from_jack.yaml) for passthrough of 2 channel stereo from Jack (capture) to the playback device of your choice.  Replace the device in the playback section (use `aplay -l` to find the available devices).  

5. Setup services, copy down services under [receiver-services](./receiver-services)  to `/etc/systemd/system` and enable as follows:
`systemctl enable --now jackd camilladsp, zita-n2j jack-connect`  

# Testing
You should be able to use Mixxx on the sender (select ALSA, set to 44,100Hz sample rate and choose ALSA default device).  

Also playing via mpg123, flac client or mpd should all play concurrently to the receiver.

# Troubleshooting
If you get audio pops/crackles, it's due to mismatches between jack period/frame sizes and alsa / client app period_size or period time.  Always ensure your alsa/client sizes are matched (in the example above, mpd is matched to alsa's 1024 period_size) and the jack parameter (-p) is an even smaller fraction of the alsa setting.  i.e. if you have a 1024 alsa size, set jack apps to -p 128 (as this evenly divides).  Either increase alsa/client, or reduce jack so that jack feeds frames more frequently.  If playing Mixxx - increase the Audio Buffer (Preferences -> Sound Hardware). I find >= 46.4msec works well.

In my case, I use 44100 all the way through to avoid resampling my source tracks, but change to 48000 if you prefer (don't forget to update services for jackd and alsa-in to match).  

If you still experience crackles every ~5 mins of play or so (that then fix themselves), there may still be drift between alsa and jack.  Some tuning of asound.conf parameters may be needed.
