"""The chat log: one row per spoken or typed line, newest at the bottom."""
from __future__ import annotations

import time
from html import escape

from PySide6.QtCore import QEvent, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QGuiApplication
from PySide6.QtWidgets import (QApplication, QFrame, QGraphicsDropShadowEffect, QLabel, QScrollArea, QVBoxLayout,
                               QWidget)

from . import __version__, theme
from .backend import LANGS, OTHER_LANGS, Utterance
from .i18n import tr, tr_note
from .expressive import expressive_text

MAX_ROWS = 200
LIVE_RESIZE_ROWS = 12       # freeze word-wrap layout during drags once the log is heavy
LIVE_RESIZE_GAP_S = 0.12    # consecutive resize events within this window use the frozen preview
FLOATING_DIM = "#d9d9e3"   # the small grey text, lighter when there is no background behind it
SHORT = {"en": "EN", "zh": "ZH", "vi": "VI", "yue": "ZH(HK)", "ja": "JA", "ko": "KO", "ar": "AR",
         "hu": "HU", "th": "TH"}


class SelectableText(QLabel):
    """Keep click-to-copy while letting Qt handle partial text selection."""

    def __init__(self, row):
        super().__init__(row)
        self.row = row
        self._press_position = None
        self.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.TextSelectableByKeyboard)
        self.setCursor(Qt.IBeamCursor)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_position = event.position().toPoint()
        super().mousePressEvent(event)
        event.accept()

    def mouseDoubleClickEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._press_position = event.position().toPoint()
        super().mouseDoubleClickEvent(event)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if event.button() == Qt.LeftButton and self._press_position is not None:
            distance = (event.position().toPoint() - self._press_position).manhattanLength()
            self._press_position = None
            if self.hasSelectedText():
                self.row.copy_text(self.selectedText())
            elif distance < QApplication.startDragDistance():
                self.row.copy_text(self.row.main_text())
        event.accept()


class LogRow(QFrame):
    copied_changed = Signal()

    def __init__(self, utterance: Utterance, parent=None):
        super().__init__(parent)
        self.utterance = utterance
        self._font_px = 17
        self._show_original = True
        self._shadow = False
        self._expressive = False
        self._copied = False
        self.setCursor(Qt.PointingHandCursor)
        self.setStyleSheet("LogRow { background: transparent; }")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 5, 8, 6)
        layout.setSpacing(1)
        self.header = QLabel()
        self.original = SelectableText(self)
        self.translation = SelectableText(self)
        self.translation2 = SelectableText(self)
        self.translation3 = SelectableText(self)
        self.header.setAttribute(Qt.WA_TransparentForMouseEvents)
        for label in (self.header, self.original, self.translation, self.translation2, self.translation3):
            label.setWordWrap(True)
            label.setTextFormat(Qt.RichText)
            layout.addWidget(label)
        self.refresh()

    def set_utterance(self, utterance: Utterance) -> None:
        self.utterance = utterance
        self.refresh()

    def set_expressive(self, on: bool) -> None:
        if on != self._expressive:
            self._expressive = on
            self.refresh()

    def set_look(self, font_px: int, show_original: bool, shadow: bool) -> None:
        if (font_px, show_original, shadow) == (self._font_px, self._show_original, self._shadow):
            return
        self._font_px, self._show_original, self._shadow = font_px, show_original, shadow
        self.refresh()

    def other_language(self) -> str:
        """`【Speaking Spanish】` for another player's finished line in a language the app
        does not translate, or for an announcement row in a supported but unselected
        language; "" for every other line. (The engine only reports such a language when
        it is at least 80% sure; below that it treats the line as one of ours.)"""
        u = self.utterance
        if not (u.final and u.source == "speaker" and u.src_lang):
            return ""
        supported = u.src_lang in LANGS
        if supported and (u.original or u.translation or u.panel_targets):
            return ""
        if supported:
            name = tr(LANGS[u.src_lang])
        elif u.src_lang in OTHER_LANGS:
            name = tr(OTHER_LANGS[u.src_lang])
        else:
            name = u.src_lang.upper()
        return tr("【Speaking {lang}】").format(lang=name)

    def main_text(self) -> str:
        """What a click copies: what was said (the original text), or the translation when a
        line has no original."""
        return self.other_language() or self.utterance.original or self.utterance.translation

    def label_text(self, label: QLabel) -> str:
        """Plain text shown by one clickable line of this row (source or a translation)."""
        u = self.utterance
        if label is self.original:
            return self.other_language() or u.original or u.translation
        if not u.final and not u.panel_translations:
            return ""      # the waiting line says "listening." / "translating.", not a translation
        labels = (self.translation, self.translation2, self.translation3)
        if label in labels:
            index = labels.index(label)
            if u.panel_targets:
                if index >= len(u.panel_targets):
                    return ""
                return dict(u.panel_translations).get(u.panel_targets[index], "")
            if label is self.translation:
                return u.translation
            if label is self.translation2:
                return u.translation2
        return ""

    def refresh(self) -> None:
        u = self.utterance
        mine = u.source in ("mic", "typed")
        dim = FLOATING_DIM if self._shadow else theme.DIM
        self.setToolTip(tr("Click to copy the original text. Drag to select and copy only that text."))
        name = tr("You") if mine else (tr("Speaker {n}").format(n=u.speaker) if u.speaker
                                       else tr("Speaker"))
        color = theme.ACCENT if mine else theme.speaker_color(u.speaker)
        meta = []
        if u.capture_name:
            meta.append(escape(u.capture_name))
        other = self.other_language()
        if u.panel_targets and not other:
            targets = " / ".join(SHORT.get(code, code) for code in u.panel_targets)
            meta.append(f"{SHORT.get(u.src_lang, u.src_lang)} → {targets}")
        elif u.src_lang and u.dst_lang and u.src_lang != u.dst_lang and not other:
            meta.append(f"{SHORT.get(u.src_lang, u.src_lang)} → {SHORT.get(u.dst_lang, u.dst_lang)}")
        if u.translation2 and not u.panel_targets:
            meta.append(SHORT.get(u.dst_lang2, u.dst_lang2))
        if u.source == "typed":
            meta.append(tr("typed"))
        if u.panel_translations and not u.final:
            meta.append(tr("translating…"))
        # the delay and "sent to chatbox" were shown while testing; engine.log still has the delay.
        # A failed send is still worth seeing.
        if mine and u.final and u.sent is False:
            meta.append(f'<span style="color:{theme.ERROR}">{tr("not sent")}</span>')
        if u.note:
            meta.append(escape(tr_note(u.note)))
        if self._copied:
            meta.append(f'<span style="color:{theme.OK}">{tr("copied")}</span>')
        small = max(self._font_px - 6, 10)
        self.header.setText(
            f'<span style="color:{color}; font-weight:600; font-size:{small + 1}px">{name}</span>'
            f'<span style="color:{dim}; font-size:{small}px">&nbsp;&nbsp;{" · ".join(meta)}</span>')

        translated = bool(u.translation) and (u.src_lang != u.dst_lang or u.translation != u.original)
        if other:
            # not one of our languages: say which one it was instead of guessing at the words
            self.original.setText(self._span(other, dim, self._font_px, italic=True))
            self.original.setVisible(True)
            self.translation.setVisible(False)
        elif not u.final and not u.panel_translations:
            # still talking: the heard text grows, the translation comes after
            self.original.setText(self._span(u.original or "…", theme.TEXT, self._font_px))
            self.original.setVisible(True)
            waiting = tr("translating…" if u.source == "typed" else "listening…")
            self.translation.setText(self._span(waiting, dim, small + 1, italic=True))
            self.translation.setVisible(True)
        elif u.panel_targets:
            self.original.setText(self._subtitle_span(u.original, dim, max(self._font_px - 3, 11)))
            show_original = self._show_original and bool(u.original)
            self.original.setVisible(show_original)
            values = dict(u.panel_translations)
            visible = False
            for index, label in enumerate((self.translation, self.translation2, self.translation3)):
                code = u.panel_targets[index] if index < len(u.panel_targets) else ""
                text = values.get(code, "")
                shown = bool(text) and not (code == u.src_lang and text == u.original and show_original)
                label.setVisible(shown)
                if shown:
                    label.setText(self._span(SHORT.get(code, code) + " · ", dim, small + 1)
                                  + self._subtitle_span(text, theme.TEXT, self._font_px))
                    visible = True
            if not visible and not show_original:
                self.original.setVisible(bool(u.original))
        elif translated:
            self.original.setText(self._subtitle_span(u.original, dim, max(self._font_px - 3, 11)))
            self.original.setVisible(self._show_original and bool(u.original))
            self.translation.setText(self._subtitle_span(u.translation, theme.TEXT, self._font_px))
            self.translation.setVisible(True)
        else:
            self.original.setText(self._subtitle_span(u.original, theme.TEXT, self._font_px))
            self.original.setVisible(True)
            self.translation.setVisible(False)
        if not ((u.final or u.panel_translations) and u.panel_targets and not other):
            self.translation2.setText(self._subtitle_span(u.translation2, theme.TEXT, self._font_px))
            self.translation2.setVisible(bool(u.final and u.translation2 and not other))
            self.translation3.hide()
        self._shade_letters(self._shadow)

    def _subtitle_span(self, text: str, color: str, px: int) -> str:
        if self._expressive and (self.utterance.final or self.utterance.panel_translations):
            text = expressive_text(text, self.utterance.original)
        return self._span(text, color, px)

    def _shade_letters(self, on: bool) -> None:
        """With a see-through window only the letters are drawn, no box behind the row. A dark
        shadow under each letter keeps them readable over a bright game, like film subtitles."""
        if on == (self.graphicsEffect() is not None):
            return
        if not on:
            self.setGraphicsEffect(None)
            return
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(5)
        shadow.setOffset(1, 1)
        shadow.setColor(QColor(0, 0, 0, 255))
        self.setGraphicsEffect(shadow)

    @staticmethod
    def _span(text: str, color: str, px: int, italic: bool = False) -> str:
        style = f"color:{color}; font-size:{px}px" + ("; font-style:italic" if italic else "")
        return f'<span style="{style}">{escape(text)}</span>'

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton and self.main_text():
            self.copy_text(self.main_text())
        super().mousePressEvent(event)

    def copy_text(self, text):
        if not text:
            return
        QGuiApplication.clipboard().setText(text)
        self._copied = True
        self.refresh()
        self.copied_changed.emit()
        QTimer.singleShot(1200, self._uncopy)

    def _uncopy(self):
        self._copied = False
        self.refresh()
        self.copied_changed.emit()


class LogView(QScrollArea):
    row_changed = Signal()

    def __init__(self, parent=None, *, greeting=False):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setFrameShape(QFrame.NoFrame)
        self.viewport().setAutoFillBackground(False)
        self._body = QWidget()
        self._layout = QVBoxLayout(self._body)
        self._layout.setContentsMargins(4, 4, 4, 4)
        self._layout.setSpacing(4)
        self._layout.addStretch(1)   # keeps the rows at the bottom, like subtitles
        self.setWidget(self._body)
        self._greeting = QLabel(self._body)
        self._greeting.setTextFormat(Qt.RichText)
        self._greeting.setAlignment(Qt.AlignCenter)
        self._greeting.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._greeting_px = 16
        self._greeting_base_width = None
        self._greeting_hint = None
        self._fitting_greeting = False
        self._greeting.setStyleSheet(self._greeting_style(16))
        if greeting:
            # It is the first chat line: new lines are added below it and push it up.
            self._layout.addWidget(self._greeting)
        self._greeting.setVisible(greeting)
        self._refresh_greeting()
        self._rows: dict[int, LogRow] = {}
        self._look = (17, True, False)
        self._expressive = False
        self._stick = True
        self._live_resize = False
        self._frozen_for_resize = False
        self._last_resize_at = 0.0
        self._resize_settle = QTimer(self)
        self._resize_settle.setSingleShot(True)
        self._resize_settle.timeout.connect(self._thaw_after_resize)
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(self._moved)
        bar.rangeChanged.connect(self._grew)

    def rows(self) -> list[LogRow]:
        return list(self._rows.values())

    def add_or_update(self, utterance: Utterance) -> LogRow:
        row = self._rows.get(utterance.id)
        if row:
            row.set_utterance(utterance)
            return row
        row = LogRow(utterance)
        row.set_look(*self._look)
        row.set_expressive(self._expressive)
        row.copied_changed.connect(self.row_changed.emit)
        self._rows[utterance.id] = row
        self._layout.addWidget(row)
        while len(self._rows) > MAX_ROWS:
            oldest_id = next(iter(self._rows))
            oldest = self._rows.pop(oldest_id)
            # Detach immediately so pending deferred deletes cannot keep old rows in the
            # layout or keep painting them when the event loop is busy (long VR sessions).
            self._layout.removeWidget(oldest)
            oldest.hide()
            oldest.deleteLater()
        if self._live_resize and len(self._rows) >= LIVE_RESIZE_ROWS:
            self._freeze_for_resize()
        return row

    def clear(self) -> None:
        self._greeting.hide()
        for row in self._rows.values():
            row.deleteLater()
        self._rows.clear()

    def set_expressive(self, on: bool) -> None:
        if on == self._expressive:
            return
        self._expressive = on
        for row in self._rows.values():
            row.set_expressive(on)

    def set_look(self, font_px: int, show_original: bool, shadow: bool) -> None:
        look = (font_px, show_original, shadow)
        if look == self._look:
            return
        self._look = look
        for row in self._rows.values():
            row.set_look(*self._look)

    def refresh(self) -> None:
        """Redraw every row (after the window's language changed)."""
        self._refresh_greeting()
        for row in self._rows.values():
            row.refresh()

    def _refresh_greeting(self) -> None:
        message = tr("This is {version}").format(version=__version__)
        self._greeting.setAccessibleName(message)
        self._greeting.setText(
            '<table cellspacing="0" cellpadding="0" align="center">'
            '<tr><td>◜</td><td align="center">---------------------------</td><td>◝</td></tr>'
            f'<tr><td>|</td><td align="center">✉︎&nbsp; {escape(message)} &nbsp;✉︎</td><td>|</td></tr>'
            '<tr><td>◟</td><td align="center">___________________________</td><td>◞</td></tr>'
            '<tr><td colspan="3" align="center">|/</td></tr>'
            '<tr><td colspan="3" align="center">ฅ^&gt;⩊&lt;^ ฅ</td></tr></table>')
        self._greeting_base_width = None
        self._greeting_hint = None
        self._fit_greeting()

    @staticmethod
    def _greeting_style(px: int) -> str:
        # The theme's "*" rule sets font-size, which outranks setFont(); the label
        # needs its own font-size so the first line can shrink in narrow windows.
        return f"color: {theme.TEXT}; font-family: Consolas; font-size: {px}px;"

    def _apply_greeting_style(self, px: int) -> None:
        self._greeting_px = px
        self._greeting.setStyleSheet(self._greeting_style(px))

    def _fit_greeting(self) -> None:
        if self._greeting.isHidden() or self._fitting_greeting:
            return
        self._fitting_greeting = True
        try:
            width = max(1, self.viewport().width() - 8)
            if self._greeting_base_width is None:
                self._apply_greeting_style(16)
                self._greeting_base_width = self._greeting.sizeHint().width()
                self._greeting_hint = self._greeting_base_width
            base = self._greeting_base_width
            px = 16 if base <= width else max(6, int(16 * width / max(1, base)))
            if (px == self._greeting_px and self._greeting_hint is not None
                    and self._greeting_hint <= width):
                return
            for _ in range(4):
                if px != self._greeting_px:
                    self._apply_greeting_style(px)
                    hint = self._greeting.sizeHint().width()
                    self._greeting_hint = hint
                else:
                    hint = self._greeting_hint
                    if hint is None:
                        hint = self._greeting.sizeHint().width()
                        self._greeting_hint = hint
                if hint <= width:
                    return
                smaller = max(6, int(px * width / max(1, hint)))
                if smaller >= px:
                    return
                px = smaller
            if px != self._greeting_px:
                self._apply_greeting_style(px)
                self._greeting_hint = self._greeting.sizeHint().width()
        finally:
            self._fitting_greeting = False

    def begin_live_resize(self) -> None:
        """Keep the log's wrapped layout fixed while an edge/window drag resizes it."""
        self._live_resize = True
        self._resize_settle.stop()
        if len(self._rows) >= LIVE_RESIZE_ROWS:
            self._freeze_for_resize()

    def end_live_resize(self) -> None:
        self._live_resize = False
        self._resize_settle.stop()
        self._thaw_after_resize()

    def _freeze_for_resize(self) -> None:
        if self._frozen_for_resize:
            return
        self._frozen_for_resize = True
        self.setWidgetResizable(False)

    def _thaw_after_resize(self) -> None:
        self._resize_settle.stop()
        if not self._frozen_for_resize:
            return
        self._frozen_for_resize = False
        self.setWidgetResizable(True)
        self._body.updateGeometry()
        self._fit_greeting()

    def resizeEvent(self, event) -> None:
        now = time.monotonic()
        rapid = self._last_resize_at and now - self._last_resize_at < LIVE_RESIZE_GAP_S
        self._last_resize_at = now
        if (self._live_resize or rapid) and len(self._rows) >= LIVE_RESIZE_ROWS:
            self._freeze_for_resize()
        if self._frozen_for_resize:
            # With widgetResizable off, QScrollArea moves the viewport without
            # re-wrapping every row; one reflow happens when resizing settles.
            super().resizeEvent(event)
            if not self._live_resize:
                self._resize_settle.start(int(LIVE_RESIZE_GAP_S * 1000))
            return
        super().resizeEvent(event)
        self._fit_greeting()

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() not in (QEvent.StyleChange, QEvent.FontChange,
                                QEvent.ApplicationFontChange):
            return
        if self._fitting_greeting or not hasattr(self, "_greeting"):
            return
        self._greeting_base_width = None
        self._greeting_hint = None
        self._fit_greeting()

    # stay at the newest line unless the user scrolled up to read older ones
    def _moved(self, value: int) -> None:
        self._stick = value >= self.verticalScrollBar().maximum() - 4

    def _grew(self, _low: int, high: int) -> None:
        if self._stick:
            self.verticalScrollBar().setValue(high)
