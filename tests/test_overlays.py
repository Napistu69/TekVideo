"""Overlays over the video. Found on the real PC (4K, libmpv): mpv draws into a native child window that always sits
above Qt widgets, so Settings and toasts were drawn through by the video, and Esc did not close Settings because the
window-wide Esc shortcut (leave full screen) swallowed the key before the Settings panel saw it."""
from __future__ import annotations

import pytest

from conftest import pump
from test_gui import make_window

pytest.importorskip("PySide6.QtWidgets")


def test_escape_closes_settings_then_message_then_full_screen(qapp):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    win = make_window(qapp)
    try:
        win.activateWindow()
        win.setFocus()
        win.open_settings("playback")
        pump(qapp, 0.2)
        assert win.settings_panel.isVisible()
        QTest.keyClick(win, Qt.Key_Escape)
        pump(qapp, 0.2)
        assert not win.settings_panel.isVisible(), "Esc must close Settings"

        win.show_message("Hello", "A message")
        pump(qapp, 0.2)
        assert win.message is not None
        QTest.keyClick(win, Qt.Key_Escape)
        pump(qapp, 0.2)
        assert win.message is None, "Esc must dismiss a message"

        win.toggle_fullscreen()
        pump(qapp, 0.2)
        win.open_settings("playback")
        QTest.keyClick(win, Qt.Key_Escape)
        pump(qapp, 0.2)
        assert not win.settings_panel.isVisible() and win.is_fullscreen(), "first Esc closes Settings only"
        QTest.keyClick(win, Qt.Key_Escape)
        pump(qapp, 0.2)
        assert not win.is_fullscreen()
    finally:
        win.close()


def test_native_video_window_steps_aside_for_settings_and_messages(qapp):
    win = make_window(qapp)
    try:
        s = win.surface
        s.use_native(True)
        pump(qapp, 0.2)
        assert s.native.isVisibleTo(s)
        win.open_settings("playback")
        pump(qapp, 0.2)
        assert not s.native.isVisibleTo(s), "the video window must be hidden while Settings is open"
        win.settings_panel.close_panel()
        pump(qapp, 0.2)
        assert s.native.isVisibleTo(s), "and come back when Settings closes"
        win.show_message("Hello", "A message")
        pump(qapp, 0.2)
        assert not s.native.isVisibleTo(s)
        win.hide_message()
        pump(qapp, 0.2)
        assert s.native.isVisibleTo(s)
        s.use_native(False)
        win.open_settings("playback")
        win.settings_panel.close_panel()
        pump(qapp, 0.2)
        assert not s.native.isVisibleTo(s), "closing Settings must not switch on a video window the engine isn't using"
    finally:
        win.close()


def test_toast_is_cut_out_of_the_native_video_window(qapp):
    from PySide6.QtCore import QPoint
    win = make_window(qapp)
    try:
        s = win.surface
        s.use_native(True)
        win.toggle_drawer()                  # the toast sits bottom-right; with the drawer closed it overlaps the video
        pump(qapp, 0.3)
        assert s.native.mask().isEmpty(), "no cut-out without a toast"
        win.notify("Screenshot saved", "frame.png", 0)
        pump(qapp, 0.3)
        toast = win.toast
        assert toast is not None
        inside = s.mapFrom(win, toast.geometry().topLeft() + QPoint(8, 8))   # the toast's top part is over the picture
        assert s.rect().contains(inside), "test setup: the toast should overlap the video area"
        mask = s.native.mask()
        assert not mask.isEmpty()
        assert not mask.contains(inside), "the toast area must be cut out of the video window"
        far = QPoint(5, 5)
        assert mask.contains(far), "the rest of the video window stays"
        win.hide_toast()
        pump(qapp, 0.2)
        assert s.native.mask().isEmpty(), "the cut-out goes away with the toast"
    finally:
        win.close()
