# Changelog

## 0.1.2 - 2026-12-24
- Settings → Appearance: clicking a built-in theme preset now clears saved custom colour overrides so the chosen theme takes effect immediately.
- CI: upgraded GitHub Actions workflow steps off deprecated Node.js 20 majors.

## 0.1.1 - 2026-12-15
- Jungle theme accent changed to #55FF00 (was #005500); other Jungle colours unchanged.
- README shows screenshots of the app.

## 0.1.0 - 2026-12-13
First version.
- Plays almost any video or audio file with libmpv (LGPL build) and hardware decoding (D3D11 on Windows,
  automatic software fallback). Qt Multimedia fallback when libmpv is missing.
- Subtitles: embedded and external ASS/SSA/SRT/VTT/PGS, matching files found automatically, track menu,
  on/off, delay, size. Audio track menu.
- Chapters with ticks on the seek bar and a chapter list; A-B loop; frame stepping; speed 0.25x-4x with natural pitch.
- Resume where you left off (local SQLite history, 5-95 % window, Clear History), folder playlists with
  natural sorting, shuffle, repeat one / all, auto-advance.
- Lossless PNG screenshots to Pictures/TekVideo.
- TekTribe glass UI: Ember and Jungle themes plus custom colours, 34 px title bar, 4K/DPI scaling, full screen
  with auto-hiding controls, Settings and About.
- `tekvideo --diagnose` and `--version`; portable mode (`portable.flag` or `--portable`).
- 100 % offline: no network code, no telemetry, no update checks.
- Settings and messages open cleanly over a playing video (the video window steps aside), toasts stay visible over
  the picture, and Esc closes Settings or a message before it leaves full screen.

- One window: when TekVideo is already open, a file or folder opened from Explorer, "Open with" or a second launch
  plays in the running window, which comes to the front, and the second launch exits. Folders and several files are
  handed over too. Settings, Playback, "Open files in the running window" turns this off (on by default).
  --diagnose, --version and portable mode are never held up, and portable and installed copies keep separate windows.
