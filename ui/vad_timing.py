"""Independent speech timing controls and opt-in calibration using the live detector."""
from __future__ import annotations

import math
import time

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QDoubleSpinBox, QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QVBoxLayout, QWidget

from . import theme
from .config import VAD_MAX_RANGE, VAD_SILENCE_RANGE
from .i18n import tr


class VadTimingPanel(QWidget):
    changed = Signal()

    def __init__(self, settings, engine=None, parent=None, clock=time.monotonic):
        super().__init__(parent)
        self.settings, self.engine, self._clock = settings, engine, clock
        self.controls, self.buttons, self.results, self.apply_buttons = {}, {}, {}, {}
        self._deadlines, self._suggestions = {}, {}
        self._pending: dict[str, float] = {}
        self._timer = QTimer(self)
        self._timer.setInterval(250)
        self._timer.timeout.connect(self._tick)
        self._edit_timer = QTimer(self)
        self._edit_timer.setSingleShot(True)
        self._edit_timer.setInterval(120)
        self._edit_timer.timeout.connect(self._flush_pending)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        note = QLabel(tr("Changes apply to the next sentence. Calibration listens for 20 seconds; speak several sentences with natural pauses. Translation stays on; no recording is saved."))
        note.setObjectName("dim")
        note.setWordWrap(True)
        layout.addWidget(note)
        cards = QHBoxLayout()
        cards.setSpacing(12)
        layout.addLayout(cards)
        for source, title in (("mic", "Microphone VAD"), ("speaker", "Monitor audio VAD")):
            card = QFrame()
            card.setObjectName("card")
            column = QVBoxLayout(card)
            column.setContentsMargins(14, 14, 14, 14)
            heading = QLabel(tr(title))
            heading.setObjectName("title")
            heading.setWordWrap(True)
            column.addWidget(heading)
            button = QPushButton(tr("Calibrate"))
            button.setAccessibleName(f"{tr(title)}: {tr('Calibrate')}")
            button.setEnabled(engine is not None)
            if engine is None:
                button.setToolTip(tr("Calibration needs the live audio engine."))
            button.clicked.connect(lambda checked=False, source=source: self._toggle(source))
            self.buttons[source] = button
            column.addWidget(button)
            for suffix, label, limits, scale in (
                ("min_silence_s", "Minimum silence (seconds)", VAD_SILENCE_RANGE, 100),
                ("max_segment_s", "Maximum segment length (seconds)", VAD_MAX_RANGE, 10),
            ):
                name = f"{source}_{suffix}"
                caption = QLabel(tr(label))
                caption.setWordWrap(True)
                spin = QDoubleSpinBox()
                spin.setRange(*limits)
                spin.setDecimals(2 if scale == 100 else 1)
                spin.setSingleStep(0.05 if scale == 100 else 1.0)
                spin.setKeyboardTracking(False)
                spin.setAccessibleName(f"{tr(title)}: {tr(label)}")
                spin.setStyleSheet(f"QDoubleSpinBox {{ background: {theme.PANEL}; color: {theme.TEXT}; "
                                  f"border: 1px solid {theme.LINE}; border-radius: 4px; padding: 6px; }}"
                                  f"QDoubleSpinBox:focus {{ border-color: {theme.ACCENT}; }}")
                caption.setBuddy(spin)
                slider = QSlider(Qt.Horizontal)
                slider.setRange(round(limits[0] * scale), round(limits[1] * scale))
                slider.setAccessibleName(spin.accessibleName())
                spin.valueChanged.connect(lambda value, name=name: self._edited(name, value))
                slider.valueChanged.connect(
                    lambda value, name=name, spin=spin, scale=scale, slider=slider:
                        self._slider_moved(name, value, spin, scale, slider))
                slider.sliderReleased.connect(self._flush_pending)
                self.controls[name] = (spin, slider, scale)
                column.addWidget(caption)
                column.addWidget(spin)
                column.addWidget(slider)
            result = QLabel()
            result.setObjectName("dim")
            result.setWordWrap(True)
            self.results[source] = result
            column.addWidget(result)
            apply = QPushButton(tr("Apply suggested timing"))
            apply.clicked.connect(lambda checked=False, source=source: self._apply(source))
            apply.hide()
            self.apply_buttons[source] = apply
            column.addWidget(apply)
            column.addStretch(1)
            cards.addWidget(card, 1)
        self.sync()

    def _slider_moved(self, name, value, spin, scale, slider):
        spin.blockSignals(True)
        spin.setValue(value / scale)
        spin.blockSignals(False)
        edited = float(spin.value())
        if slider.isSliderDown():
            self._pending[name] = edited
            self._edit_timer.start()
        else:
            self._edited(name, edited)

    def _sync_controls(self):
        for name, (spin, slider, scale) in self.controls.items():
            value = getattr(self.settings, name)
            spin.blockSignals(True)
            slider.blockSignals(True)
            spin.setValue(value)
            slider.setValue(round(value * scale))
            spin.blockSignals(False)
            slider.blockSignals(False)

    def sync(self):
        if self._pending:
            self._apply_pending()
        self._sync_controls()

    def _apply_pending(self) -> bool:
        if not self._pending:
            return False
        pending, self._pending = self._pending, {}
        self._edit_timer.stop()
        changed = False
        sources = set()
        for name, value in pending.items():
            source = name.split("_", 1)[0]
            if source not in sources:
                self._cancel(source)
                sources.add(source)
            if getattr(self.settings, name) != value:
                setattr(self.settings, name, value)
                changed = True
        return changed

    def _flush_pending(self):
        if not self._pending:
            return
        changed = self._apply_pending()
        self._sync_controls()
        if changed:
            self.changed.emit()

    def _discard_pending(self):
        self._edit_timer.stop()
        self._pending.clear()

    def _edited(self, name, value):
        changed = False
        if self._pending:
            changed = self._apply_pending()
        source = name.split("_", 1)[0]
        self._cancel(source)
        value = float(value)
        if getattr(self.settings, name) != value:
            setattr(self.settings, name, value)
            changed = True
        self._sync_controls()
        if changed:
            self.changed.emit()

    def _toggle(self, source):
        self._flush_pending()
        if source in self._deadlines:
            self._cancel(source)
            self.results[source].setText(tr("Calibration cancelled."))
            return
        self._suggestions.pop(source, None)
        self.apply_buttons[source].hide()
        if self.engine is None or not self.engine.start_calibration(source):
            problem = (getattr(self.engine, "calibration_problem", lambda _: "")(source)
                       if self.engine is not None else "")
            self.results[source].setText(tr(problem or
                "Enable voice detection and this audio source before calibrating."))
            return
        from engine.vad import CALIBRATION_S  # The settings UI also works without the audio dependencies.
        self._deadlines[source] = self._clock() + CALIBRATION_S
        self.buttons[source].setText(tr("Cancel"))
        self._timer.start()
        self._tick()

    def _tick(self):
        for source, deadline in list(self._deadlines.items()):
            remaining = math.ceil(deadline - self._clock())
            if remaining > 0:
                self.results[source].setText(tr("Listening… {seconds} s remaining").format(seconds=remaining))
                continue
            del self._deadlines[source]
            self.buttons[source].setText(tr("Calibrate"))
            result = self.engine.finish_calibration(source)
            if result is None:
                self.results[source].setText(tr("Not enough completed speech, or audio settings changed. Try again with at least three sentences."))
            else:
                self._suggestions[source] = result
                silence, maximum = result
                self.results[source].setText(tr("Suggested: silence {silence} s; maximum {maximum} s.").format(
                    silence=f"{silence:.2f}", maximum=f"{maximum:.1f}"))
                self.apply_buttons[source].show()
        if not self._deadlines:
            self._timer.stop()

    def _apply(self, source):
        suggestion = self._suggestions.pop(source, None)
        if suggestion is None:
            return
        self._discard_pending()
        silence, maximum = suggestion
        setattr(self.settings, f"{source}_min_silence_s", silence)
        setattr(self.settings, f"{source}_max_segment_s", maximum)
        self.apply_buttons[source].hide()
        self.results[source].setText(tr("Suggested timing applied."))
        self.sync()
        self.changed.emit()

    def _cancel(self, source):
        if self._deadlines.pop(source, None) is not None and self.engine is not None:
            self.engine.cancel_calibration(source)
        self._suggestions.pop(source, None)
        self.apply_buttons[source].hide()
        self.buttons[source].setText(tr("Calibrate"))
        self.results[source].clear()
        if not self._deadlines:
            self._timer.stop()

    def cancel_all(self):
        self._discard_pending()
        for source in self.buttons:
            self._cancel(source)

    def hideEvent(self, event):
        self._flush_pending()
        self.cancel_all()
        super().hideEvent(event)
