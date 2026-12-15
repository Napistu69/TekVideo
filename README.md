# TekVideo

A fast video player for the Tribe. It plays almost anything, with styled subtitles, audio tracks, chapters,
A-B loop, frame stepping, speed with natural pitch, resume and folder playlists. **100 % offline**: no account,
no tracking, no update pings. MIT licence.


![TekVideo playing a video in the Ember theme](docs/screenshots/tekvideo-ember-player.png)

![TekVideo in the Jungle theme](docs/screenshots/tekvideo-jungle-player.png)

## Install (Windows)
- **Installer:** run `TekVideo-0.1.0-win64-setup.exe`. No admin rights needed. Tick "Open with" if you want
  TekVideo in the right-click *Open with* menu. Newer installers update in place and keep your shortcuts.
- **Portable:** unzip `TekVideo-0.1.0-win64-portable.zip` anywhere (a USB stick works). It contains a
  `portable.flag` file, so settings and history stay in its `data` folder.

## Use
Drop a video, a folder or a subtitle file on the window, or press **Ctrl+O** (file) / **Ctrl+Shift+O** (folder).
The other videos in that folder line up in the playlist and play one after another.

| Key | Does |
|---|---|
| Space | Play / pause |
| Left / Right | Back / forward 5 s (Shift: 30 s) |
| PgUp / PgDn | Previous / next chapter |
| , / . | One frame back / forward |
| [ / ] / Backspace | Slower / faster / normal speed (pitch kept) |
| Up / Down, wheel | Volume |
| M | Mute |
| L | A-B loop: set A, set B, clear |
| A / S / V | Next audio track / next subtitle / subtitles on-off |
| Z / X | Subtitle delay -0.1 s / +0.1 s |
| P | Playlist / chapters panel |
| N / B | Next / previous file |
| Ctrl+S | Save a PNG screenshot (Pictures/TekVideo) |
| F, F11, double-click | Full screen (Esc leaves) |
| Ctrl+, | Settings |

Settings: theme (Ember, Jungle, your own colours), text font and size, hardware decoding, screenshot folder,
resume on/off and Clear History, subtitle size and delay, playback engine (Auto / libmpv / Qt Multimedia).

## Self-check
`tekvideo-cli --diagnose` prints a report (version, engine, libmpv build and licence, folders) without opening a window.

## Build from source
```
python -m venv .venv && .venv/bin/pip install -r requirements-build.txt -e .
scripts/build_libmpv.sh vendor/libmpv      # LGPL libmpv + FFmpeg + libplacebo from pinned tags
python scripts/check_libmpv.py vendor/libmpv/lib/libmpv.so.2    # must say CLEAN
python -m pytest
```
## About the LGPL parts
libmpv, FFmpeg, libplacebo and Qt are LGPL libraries kept as separate files next to TekVideo.exe, so you can swap
them for your own builds. See THIRD_PARTY_NOTICES.md.

## Known limits (0.1.0)

- Drag-and-drop of files onto the window is supported but has only been tested on Linux/offscreen.

## One window

If TekVideo is already open and you open a file or folder from Explorer, "Open with", or the command line, it plays in
the window that is already open and that window comes to the front. Turn this off in Settings, Playback,
"Open files in the running window", to get a separate window for every launch. The installed copy and a portable copy
each keep their own window.
