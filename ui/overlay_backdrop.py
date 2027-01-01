"""A painted, input-transparent surface behind the interactive overlay."""
import ctypes
from ctypes import wintypes

from PySide6.QtCore import QEvent, QRectF, Qt
from PySide6.QtGui import QColor, QGuiApplication, QPainter
from PySide6.QtWidgets import QWidget

CLICK_THROUGH_BELOW = 30


class OverlayBackdrop(QWidget):
    def __init__(self, overlay):
        # An owned native window would be forced above the subtitle text on Windows.
        super().__init__(None, Qt.Tool | Qt.FramelessWindowHint |
                         Qt.WindowTransparentForInput | Qt.WindowDoesNotAcceptFocus)
        self.overlay = overlay
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WA_QuitOnClose, False)
        overlay.installEventFilter(self)
        overlay.destroyed.connect(self.deleteLater)
        self._painted_backdrop = None
        self._restack = False

    def eventFilter(self, watched, event):
        if event.type() in (QEvent.Hide, QEvent.Close):
            if self.isVisible():
                self.hide()
        elif event.type() in (QEvent.Show, QEvent.Move, QEvent.Resize,
                              QEvent.WindowStateChange, QEvent.WindowActivate,
                              QEvent.ZOrderChange):
            self._restack = event.type() in (QEvent.WindowActivate, QEvent.ZOrderChange)
            try:
                self.sync()
            finally:
                self._restack = False
        return False

    def sync(self):
        overlay = self.overlay
        if (not overlay.isVisible() or overlay.isMinimized()
                or not 0 < overlay.settings.backdrop < CLICK_THROUGH_BELOW):
            if self.isVisible():
                self.hide()
            return
        geometry = overlay.geometry()
        geometry_changed = self.geometry() != geometry
        was_visible = self.isVisible()
        if geometry_changed:
            self.setGeometry(geometry)
        if not was_visible:
            self.show()
        if QGuiApplication.platformName() == "windows" and (
                geometry_changed or not was_visible or self._restack):
            user = ctypes.windll.user32
            user.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
            user.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, ctypes.c_int,
                                         ctypes.c_int, ctypes.c_int, ctypes.c_int, wintypes.UINT]
            rect = wintypes.RECT()
            if user.GetWindowRect(int(overlay.winId()), ctypes.byref(rect)):
                # Place directly behind the text, without activation, in physical pixels.
                user.SetWindowPos(int(self.winId()), int(overlay.winId()), rect.left, rect.top,
                                  rect.right - rect.left, rect.bottom - rect.top, 0x0210)
        backdrop = overlay.settings.backdrop
        if geometry_changed or not was_visible or backdrop != self._painted_backdrop:
            self._painted_backdrop = backdrop
            self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(11, 11, 13, round(255 * self.overlay.settings.backdrop / 100)))
        painter.drawRoundedRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)
