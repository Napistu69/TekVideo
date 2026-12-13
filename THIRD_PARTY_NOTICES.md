# Third-party notices

TekVideo's own code is MIT (see LICENSE). The parts below keep their own licences. All of them are separate
shared libraries in the program folder, loaded at run time, so you may replace them with your own builds of the
same libraries (LGPL section 4 / LGPL-3.0 section 4). No GPL, AGPL, SSPL or nonfree component is shipped.

| Component | Licence | What it does | Source |
|---|---|---|---|
| libmpv 0.42.0 (built with `-Dgpl=false`) | LGPL-2.1-or-later | Playback: decoding, subtitles (libass), chapters, HDR | https://github.com/mpv-player/mpv |
| FFmpeg n8.1.4 (LGPL build, `--disable-network`, no `--enable-gpl`/`--enable-nonfree`) | LGPL-2.1-or-later | Reading and decoding files | https://github.com/FFmpeg/FFmpeg |
| libplacebo v7.387.0 | LGPL-2.1-or-later | Scaling, colour and HDR tone mapping inside libmpv | https://code.videolan.org/videolan/libplacebo |
| libass | ISC | Styled subtitles | https://github.com/libass/libass |
| dav1d | BSD-2-Clause | AV1 decoding | https://code.videolan.org/videolan/dav1d |
| FriBidi | LGPL-2.1-or-later | Right-to-left subtitle text (libass dependency) | https://github.com/fribidi/fribidi |
| HarfBuzz | MIT | Text shaping (libass dependency) | https://github.com/harfbuzz/harfbuzz |
| FreeType | FreeType License (FTL) | Fonts (libass dependency; used under the FTL, not the GPL option) | https://freetype.org |
| zlib | zlib | Compression | https://zlib.net |
| Qt 6.12 / PySide6 6.12.1 / shiboken6 | LGPL-3.0-only | Window, controls, Qt Multimedia fallback player | https://code.qt.io , https://pypi.org/project/PySide6/ |
| Python 3.12 | PSF-2.0 | Language runtime | https://www.python.org |
| PyInstaller bootloader | GPL-2.0 with the PyInstaller bootloader exception (allows any licence for the bundled app) | Starts TekVideo.exe | https://github.com/pyinstaller/pyinstaller |

Exact build options for libmpv, FFmpeg and libplacebo are in `scripts/build_libmpv.sh`. Every release runs
`scripts/check_libmpv.py`, which refuses a libmpv whose feature list contains `gpl`, GPL-only or network
features, or an FFmpeg that is not LGPL or has network protocols.

Never used: python-mpv (GPL/LGPL Python binding, replaced by our own MIT `tekvideo/engine/mpv_ctypes.py`),
official mpv/VLC binaries, rubberband (GPL), libcurl, Lua/JavaScript scripting, GPL-only Qt modules.

## Replacing a library
Close TekVideo, put your own build of `libmpv-2.dll` (and the FFmpeg DLLs it needs) in the program folder,
start TekVideo. `tekvideo --diagnose` shows which file is in use and whether it is an LGPL or GPL build.
Set `TEKVIDEO_LIBMPV` to a full path to load a libmpv from elsewhere.

## Licence texts
LGPL-2.1: https://www.gnu.org/licenses/old-licenses/lgpl-2.1.txt · LGPL-3.0: https://www.gnu.org/licenses/lgpl-3.0.txt
(the release folder carries the full texts in `licenses/`).
