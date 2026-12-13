"""The video area. Two ways to show the picture:
  * libmpv embedded: a native child window (self.native) that mpv draws into directly (GPU, zero copies);
  * painted: the engine hands us QImages (Qt Multimedia, or libmpv headless) and we draw them here.
It also draws the empty-state hint, Qt-engine subtitles, and turns double-click / wheel into window actions.
The surface outlives theme rebuilds so mpv keeps its window (see PlayerWindow._teardown)."""
from __future__ import annotations

from PySide6.QtCore import QRect, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen, QRegion
from PySide6.QtWidgets import QSizePolicy, QWidget

from .theme.icons import draw_icon
from .theme.manager import manager


class NativeHost(QWidget):
    """Native window handed to libmpv as --wid."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WA_NativeWindow, True)
        self.setAttribute(Qt.WA_DontCreateNativeAncestors, True)
        self.setAttribute(Qt.WA_OpaquePaintEvent, True)
        self.setAttribute(Qt.WA_NoSystemBackground, True)
        self.setMouseTracking(True)
        p = self.palette()
        p.setColor(self.backgroundRole(), QColor(0, 0, 0))
        self.setPalette(p)
        self.setAutoFillBackground(True)


class VideoSurface(QWidget):
    double_clicked = Signal()
    wheel_steps = Signal(int)
    mouse_moved = Signal()
    files_hint_clicked = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self.setMouseTracking(True)
        self.setMinimumSize(320, 180)
        self.native = NativeHost(self)
        self.native.hide()
        self._want_native = False       # the engine draws into the native window
        self._covered = False           # Settings or a message is open: the native window must not draw over it
        self._cutouts: list[QRect] = []     # window-coordinate rects (toasts) the native window must leave free
        self.image_source = None        # callable -> QImage | None
        self.sub_text = ""
        self.sub_scale = 1.0
        self.has_media = False
        self.hint = "Drop a video or a folder here, or press Ctrl+O"
        self.setAccessibleName("Video")

    def win_id(self) -> int:
        return int(self.native.winId())

    def use_native(self, on: bool) -> None:
        self._want_native = on
        self._apply_native()

    def set_covered(self, covered: bool) -> None:
        """A native window always paints above Qt widgets, so while Settings or a message is open the video window
        steps aside (the engine keeps playing; the picture returns when the overlay closes)."""
        if covered != self._covered:
            self._covered = covered
            self._apply_native()

    def set_cutouts(self, rects) -> None:
        """Small overlays (toasts) stay visible over the picture: their area is cut out of the native window."""
        rects = [QRect(r) for r in rects]
        if rects != self._cutouts:
            self._cutouts = rects
            self._apply_mask()

    def _apply_native(self) -> None:
        self.native.setVisible(self._want_native and not self._covered)
        self.native.setGeometry(self.rect())
        self._apply_mask()

    def _apply_mask(self) -> None:
        if not self._cutouts:
            if not self.native.mask().isEmpty():
                self.native.clearMask()
            return
        region = QRegion(self.native.rect())
        for r in self._cutouts:
            top_left = self.mapFrom(self.window(), r.topLeft())
            region = region.subtracted(QRegion(QRect(top_left, r.size())))
        self.native.setMask(region)

    def resizeEvent(self, e):
        self.native.setGeometry(self.rect())
        self._apply_mask()
        super().resizeEvent(e)

    def moveEvent(self, e):
        self._apply_mask()
        super().moveEvent(e)

    def set_sub_text(self, text: str, scale: float = 1.0):
        self.sub_text, self.sub_scale = text, scale
        self.update()

    def paintEvent(self, ev):
        p = QPainter(self)
        p.setRenderHint(QPainter.SmoothPixmapTransform)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0))
        img = self.image_source() if (self.image_source and self.has_media) else None
        if img is not None and not img.isNull():
            s = min(self.width() / img.width(), self.height() / img.height())
            w, h = img.width() * s, img.height() * s
            p.drawImage(QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h), img)
        elif not self.has_media:
            self._paint_empty(p)
        if self.sub_text and self.has_media:
            self._paint_sub(p)
        p.end()

    def _paint_empty(self, p: QPainter):
        th = manager().theme
        k = manager().base_px
        isz = round(k * 4.2)
        cx, cy = self.width() / 2, self.height() / 2
        draw_icon(p, "film", QRectF(cx - isz / 2, cy - isz - k, isz, isz), QColor(th.action), 1.4)
        f = manager().ui_font(1.15, 600)
        p.setFont(f)
        p.setPen(QColor(th.text))
        p.drawText(QRectF(0, cy + k * 0.2, self.width(), k * 2.2), Qt.AlignHCenter | Qt.AlignTop, self.hint)
        p.setFont(manager().ui_font(0.9, 400))
        p.setPen(QColor(th.text_dim))
        p.drawText(QRectF(0, cy + k * 2.4, self.width(), k * 2), Qt.AlignHCenter | Qt.AlignTop,
                   "100% offline · no tracking · subtitles, chapters, A-B loop, screenshots")

    def _paint_sub(self, p: QPainter):
        f = QFont(manager().ui_font(1.0, 600))
        f.setPixelSize(max(12, round(self.height() * 0.05 * self.sub_scale)))
        p.setFont(f)
        rect = QRectF(self.width() * 0.05, 0, self.width() * 0.9, self.height() * 0.94)
        flags = Qt.AlignHCenter | Qt.AlignBottom | Qt.TextWordWrap
        br = p.boundingRect(rect, flags, self.sub_text)
        path = QPainterPath()
        fm = p.fontMetrics()
        y = br.top() + fm.ascent()
        for line in self.sub_text.split("\n"):
            x = br.left() + (br.width() - fm.horizontalAdvance(line)) / 2
            path.addText(x, y, f, line)
            y += fm.height()
        p.setPen(QPen(QColor(0, 0, 0, 220), max(2.0, f.pixelSize() / 9), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        p.drawPath(path)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(255, 255, 255))
        p.drawPath(path)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.double_clicked.emit()

    def mousePressEvent(self, e):
        if not self.has_media and e.button() == Qt.LeftButton:
            self.files_hint_clicked.emit()

    def wheelEvent(self, e):
        d = e.angleDelta().y()
        if d:
            self.wheel_steps.emit(1 if d > 0 else -1)

    def mouseMoveEvent(self, e):
        self.mouse_moved.emit()
