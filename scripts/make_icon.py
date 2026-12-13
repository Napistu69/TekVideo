"""Render assets/tekvideo.svg to assets/tekvideo.png (256 px) and a multi-size Windows icon assets/tekvideo.ico
(16, 20, 24, 32, 40, 48, 64, 128, 256 px, PNG-compressed entries). Uses only PySide6 (QtSvg).

    python scripts/make_icon.py
"""
from __future__ import annotations

import os
import struct
import sys

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)


def render(svg: str, size: int) -> QImage:
    img = QImage(size, size, QImage.Format_ARGB32_Premultiplied)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setRenderHint(QPainter.SmoothPixmapTransform)
    QSvgRenderer(svg).render(p)
    p.end()
    return img


def png_bytes(img: QImage) -> bytes:
    ba = QByteArray()
    buf = QBuffer(ba)
    buf.open(QIODevice.WriteOnly)
    img.save(buf, "PNG")
    return bytes(ba.data())


def write_ico(path: str, images: list[tuple[int, bytes]]) -> None:
    header = struct.pack("<HHH", 0, 1, len(images))
    offset = 6 + 16 * len(images)
    entries, blobs = b"", b""
    for size, data in images:
        s = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", s, s, 0, 0, 1, 32, len(data), offset)
        offset += len(data)
        blobs += data
    with open(path, "wb") as fh:
        fh.write(header + entries + blobs)


def main() -> int:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    _app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    svg = os.path.join(ROOT, "assets", "tekvideo.svg")
    render(svg, 256).save(os.path.join(ROOT, "assets", "tekvideo.png"))
    write_ico(os.path.join(ROOT, "assets", "tekvideo.ico"), [(s, png_bytes(render(svg, s))) for s in SIZES])
    print("wrote assets/tekvideo.png and assets/tekvideo.ico", SIZES)
    return 0


if __name__ == "__main__":
    sys.exit(main())
