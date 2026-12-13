# Changelog

## 0.1.0 - unreleased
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
