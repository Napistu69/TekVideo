"""TekVideo: a fast, 100% offline video player for the TekTribe.

Playback comes from libmpv (an LGPL build, loaded at run time as a separate, replaceable library through our own
MIT ctypes wrapper) with Qt Multimedia as a built-in fallback. No telemetry, no accounts, no update checks: this
program contains no network code at all.
"""

APP_NAME = "TekVideo"
APP_VERSION = "0.1.1"          # single source of truth: exe resource, installer, spec and CI read this
APP_USER_MODEL_ID = "TekTribe.TekVideo"
APP_COPYRIGHT = "Copyright (c) 2026 TekTribe / Napištu"
APP_LICENSE = "MIT"

GITHUB_REPO = "Napistu69/TekVideo"
URL_GITHUB = f"https://github.com/{GITHUB_REPO}"
URL_OVERSEER = "https://overseer.ae"
