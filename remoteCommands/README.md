# Remote commands and manipulation outside Mixxx

## API control
This is a plug for another the repo, the [Mixxx API Bridge repo](https://github.com/alexyyyander/mixxx-api-bridge/blob/main/README.md).  

## Sorting a crate into a BPM aligned playlist
The problem with playlists for AutoDJ is sorting tracks such that they are close in BPM making the transitions smoother.  The [sort-crate-to-playlist.py](./sort-crate-to-playlist.py) script achieves this.  There is no way to do this within Mixxx, so the script directly manipulates the Mixxx sqllite database (backing it up first).  

Here's a picture of a playlist that is created using the script. You can see the beat more or less smoothly moves up then down across the playlist, making transitions far more seamless:  
<img width="1805" height="762" alt="image" src="https://github.com/user-attachments/assets/55c3b88d-6d77-4f8e-a837-ffed386cd7fe" />

How to use it:  
1. In Mixxx, define a crate with all the tracks to be included in your new Playlist  
2. Close Mixxx  
3. Run the .py script as follows (assuming you've done a `chmod +x` after downloading to make it executable):  
`sort-crate-to-playlist-v3.py --crate "Reset beat" --playlist "Cycle 64" --cycle-length 64`

The above takes a crate called "Reset beat" and creates a playlist called "Cycle 64" with all the tracks from the crate.  Key parameters to use:  
`--crate` the name of the source crate to get tracks from, as displayed in Mixxx under "Crates"  
`--playlist` the name of the playlist to create (or append) the sorted tracks to  
`--cycle-length` this is the number of songs to pack into each triangle wavelength.  You can make this smaller or larger, depending on how much variation you want between tracks.  The smaller the cycle-length, the more peaks and troughs in your playlist therefore the bigger the BPM jumps between tracks.  It depends how many "high points" you want in your setlist and how much variety you want.  
`--dry-run` this won't make any changes, but simply display in standard out the sequence that would be saved, along with a "graph" showing you the BPM.  You can use this to sample before you commit.   
`--no-random` if you don't want random generation each time  

## Sending a command to Mixxx
On Linux, the easiest way is to send one of Mixxx's preconfigured shortcut keys via xdotool to the app, which you can call from SSH or a script to send the keystroke.  For example, say you're at a party and sick of the current song and want to cause AutoDJ to transition to the next track via your phone.  

I use "SSH button" on Android, but any SSH client will do.  

### Dependencies
You'll need the "xdotool" package (on ArchLinux - this is in extra, installed via:   
`pacman -S xdotool`  

You'll also need to enable keyboard shortcuts via the Mixxx UI:  
`Options -> Enable keyboard shortcuts`  

Finally you'll need to find the keyboard shortcut you want to send.  In Mixxx, hover over the control and at the bottom of the tooltop, the shortcut should show, e.g. for AutoDJ transition it's Shift-F11  
### Example
The [transition.sh](./transition.sh) script shows how you can send Shift-F11 using xdotool to find the mixxx app to send the key combo to.  A Shift-F11 is the "fade now / transition" function, meaning AutoDJ will begin the crossfade to the other deck.  In my case, my user's X11 session is on display :1.  You may need to change yours to :0.  
