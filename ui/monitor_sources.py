"""The Sound page's monitor source: VRChat, one playback device, or several applications."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtWidgets import (QComboBox, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QPushButton, QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from vrc import monitor

try:
    from vrc.audio import output_devices
except ImportError:
    def output_devices() -> list[str]:
        return []

from . import theme
from .i18n import tr


class ElidedLabel(QLabel):
    """A one-line name that shortens itself but keeps the full text in its tooltip."""

    def __init__(self, text: str = "", parent=None):
        super().__init__(parent)
        self._full = ""
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.set_full_text(text)

    def full_text(self) -> str:
        return self._full

    def sizeHint(self) -> QSize:
        return QSize(120, super().sizeHint().height())

    def minimumSizeHint(self) -> QSize:
        return QSize(0, super().minimumSizeHint().height())

    def set_full_text(self, text: str) -> None:
        self._full = text
        self.setToolTip(text)
        self.setAccessibleName(text)
        self._shorten()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._shorten()

    def _shorten(self) -> None:
        width = max(self.contentsRect().width(), 0)
        QLabel.setText(self, self.fontMetrics().elidedText(self._full, Qt.ElideRight, width))


class MonitorSourcesPanel(QWidget):
    changed = Signal()

    def __init__(self, settings, parent=None, apps=None, devices=None, supported=None):
        super().__init__(parent)
        self.settings = settings
        self._apps = apps or monitor.running_monitor_apps
        self._devices = devices or output_devices
        self._supported = supported or monitor.supported
        self._available: dict[str, dict] = {}
        self.mute_buttons: dict[str, QToolButton] = {}
        self.app_labels: dict[str, ElidedLabel] = {}
        self._mode: str | None = None
        self._devices_loaded = False
        self._device_names: list[str] = []
        self._device_combo_signature: tuple | None = None
        self._apps_loaded = False
        self._support_cache: bool | None = None
        self._rendered_apps_signature: tuple = ()

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        def picker() -> QComboBox:
            """A box that shrinks with the page instead of demanding its longest entry's width."""
            combo = QComboBox()
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
            combo.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
            return combo

        source_row = QHBoxLayout()
        source_row.addWidget(QLabel(tr("Audio source")))
        self.source = picker()
        self.source.addItem(tr("VRChat"), "vrchat")
        self.source.addItem(tr("Playback device"), "device")
        self.source.addItem(tr("Selected applications"), "apps")
        self.source.currentIndexChanged.connect(self._source_changed)
        source_row.addWidget(self.source, 1)
        layout.addLayout(source_row)

        self.device_row = QWidget()
        device_row = QHBoxLayout(self.device_row)
        device_row.setContentsMargins(0, 0, 0, 0)
        device_row.addWidget(QLabel(tr("Playback device")))
        self.device = picker()
        self.device.currentIndexChanged.connect(self._device_changed)
        device_row.addWidget(self.device, 1)
        layout.addWidget(self.device_row)

        self.apps_box = QWidget()
        apps_layout = QVBoxLayout(self.apps_box)
        apps_layout.setContentsMargins(0, 0, 0, 0)
        apps_layout.setSpacing(4)
        self.apps_list = QListWidget()
        self.apps_list.setMinimumHeight(92)
        self.apps_list.currentItemChanged.connect(lambda *_: self._update_buttons())
        apps_layout.addWidget(self.apps_list)
        # The picker gets its own row; the buttons below wrap into two compact rows so the
        # card still fits the Settings scroll viewport when the window is narrow.
        self.app_choices = picker()
        apps_layout.addWidget(self.app_choices)
        self.add_button = QPushButton(tr("Add application"))
        self.add_button.clicked.connect(self.add_selected_app)
        apps_layout.addWidget(self.add_button)
        actions = QHBoxLayout()
        self.remove_button = QPushButton(tr("Remove"))
        self.remove_button.clicked.connect(self.remove_selected_app)
        actions.addWidget(self.remove_button, 1)
        self.refresh_button = QPushButton(tr("Refresh"))
        self.refresh_button.clicked.connect(self.refresh_apps)
        actions.addWidget(self.refresh_button, 1)
        apps_layout.addLayout(actions)
        layout.addWidget(self.apps_box)

        self.note = QLabel()
        self.note.setObjectName("dim")
        self.note.setWordWrap(True)
        layout.addWidget(self.note)
        self.sync()

    @staticmethod
    def _selected_entries(settings) -> list:
        return settings.monitor_apps if isinstance(settings.monitor_apps, list) else []

    def _selected_signature(self) -> tuple:
        return tuple(
            (entry.get("id", ""), entry.get("name") or "", entry.get("muted") is True)
            for entry in self._selected_entries(self.settings) if isinstance(entry, dict))

    def _support(self, *, refresh: bool = False) -> bool:
        if refresh or self._support_cache is None:
            try:
                self._support_cache = bool(self._supported())
            except Exception:
                self._support_cache = False
        return self._support_cache

    def sync(self) -> None:
        """Update visibility/state cheaply; only load devices/apps when entering a mode."""
        mode = getattr(self.settings, "monitor_mode", "vrchat")
        if mode not in ("vrchat", "device", "apps"):
            mode = "vrchat"
        self.source.blockSignals(True)
        self.source.setCurrentIndex(max(self.source.findData(mode), 0))
        self.source.blockSignals(False)
        self.device_row.setVisible(mode == "device")
        self.apps_box.setVisible(mode == "apps")
        if mode == "vrchat":
            self.note.clear()
            self.note.setVisible(False)
            self._mode = mode
            self._update_buttons()
            return
        if mode == "device":
            last_selected = (self._device_combo_signature[1]
                             if self._device_combo_signature is not None else None)
            selected = self.settings.speaker_device
            if not self._devices_loaded or self._mode != "device":
                self._load_devices(force=self._devices_loaded)
            elif selected and selected != last_selected and selected not in self._device_names:
                self._load_devices(force=True)
            else:
                self._show_devices()
            self._mode = mode
            self._update_buttons()
            return
        if not self._apps_loaded or self._mode != "apps":
            self._mode = mode
            self.refresh_apps()
            return
        if self._selected_signature() != self._rendered_apps_signature:
            self._rebuild_app_rows()
        self._mode = mode
        self._update_buttons()

    def _load_devices(self, force: bool = False) -> None:
        if self._devices_loaded and not force:
            self._show_devices()
            return
        try:
            names = list(self._devices())
        except Exception:
            names = []
        self._device_names = names
        self._devices_loaded = True
        self._device_combo_signature = None
        self._show_devices()

    def _fill_devices(self) -> None:
        self._load_devices(force=True)

    def _show_devices(self) -> None:
        names = self._device_names
        selected = self.settings.speaker_device
        signature = (tuple(names), selected)
        if signature != self._device_combo_signature:
            self.device.blockSignals(True)
            self.device.clear()
            for name in names:
                self.device.addItem(name.removesuffix(" [Loopback]"), name)
            if selected and selected not in names:
                self.device.addItem(f"{selected} ({tr('Unavailable')})", selected)
            self.device.setCurrentIndex(max(self.device.findData(selected), 0))
            self.device.blockSignals(False)
            self._device_combo_signature = signature
        self.device.setEnabled(bool(names or selected))
        if not names and not selected:
            self.note.setText(tr("No playback device was found. Choose another monitor source."))
            self.note.setVisible(True)
        elif selected and selected not in names:
            self.note.setText(tr("The selected playback device is unavailable."))
            self.note.setVisible(True)
        else:
            self.note.clear()
            self.note.setVisible(False)

    def refresh_apps(self) -> None:
        supported = self._support(refresh=True)
        try:
            running = self._apps() if supported else []
        except Exception:
            running = []
        self._available = {app["id"]: app for app in running}
        self._apps_loaded = True
        self._rebuild_app_rows()
        self._update_buttons()

    def _rebuild_app_rows(self) -> None:
        current = self.apps_list.currentItem()
        selected_identity = current.data(Qt.UserRole) if current is not None else None
        previous_choice = self.app_choices.currentData()
        selected = self._selected_entries(self.settings)
        supported = self._support()
        self.apps_list.blockSignals(True)
        self.apps_list.clear()
        self.mute_buttons.clear()
        self.app_labels.clear()
        for entry in selected:
            if not isinstance(entry, dict):
                continue
            identity = entry.get("id", "")
            name = entry.get("name") or identity
            display = name + ("" if identity in self._available else f" ({tr('Not running')})")
            muted = entry.get("muted") is True
            # The delegate would paint this text under the row widget and double the name.
            # Keep it as the accessible name only; the ElidedLabel is the one visible copy.
            item = QListWidgetItem()
            item.setData(Qt.UserRole, identity)
            item.setData(Qt.AccessibleTextRole, display)
            item.setToolTip(display)
            item.setSizeHint(QSize(0, 30))
            self.apps_list.addItem(item)
            row = QWidget()
            row_layout = QHBoxLayout(row)
            row_layout.setContentsMargins(6, 0, 4, 0)
            row_layout.setSpacing(6)
            label = ElidedLabel(display)
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)  # clicks select the row
            row_layout.addWidget(label, 1)
            button = QToolButton()
            button.setCheckable(True)
            button.setChecked(muted)
            button.setAutoRaise(True)
            button.setCursor(Qt.PointingHandCursor)
            button.setFixedSize(26, 26)
            button.setIconSize(QSize(16, 16))
            button.setFocusPolicy(Qt.TabFocus)
            button.clicked.connect(
                lambda checked, identity=identity: self.set_app_muted(identity, checked))
            self._paint_mute(button, display, muted)
            row_layout.addWidget(button, 0, Qt.AlignVCenter)
            self.apps_list.setItemWidget(item, row)
            self.mute_buttons[identity] = button
            self.app_labels[identity] = label
        if selected_identity is not None:
            for index in range(self.apps_list.count()):
                if self.apps_list.item(index).data(Qt.UserRole) == selected_identity:
                    self.apps_list.setCurrentRow(index)
                    break
        self.apps_list.blockSignals(False)
        self._rendered_apps_signature = self._selected_signature()
        self.app_choices.clear()
        chosen = {entry.get("id") for entry in selected if isinstance(entry, dict)}
        for identity, app in sorted(self._available.items(), key=lambda pair: pair[1]["name"].casefold()):
            if identity not in chosen:
                self.app_choices.addItem(app["name"], identity)
        if previous_choice is not None:
            index = self.app_choices.findData(previous_choice)
            if index >= 0:
                self.app_choices.setCurrentIndex(index)
        if not supported:
            self.note.setText(tr("App audio capture currently requires Windows 11."))
        elif len(selected) >= monitor.MAX_APPS:
            self.note.setText(tr("Up to {n} applications can be monitored at once.").format(n=monitor.MAX_APPS))
        elif not selected:
            self.note.setText(tr("Choose the applications whose audio should be recognized. Each one is transcribed separately."))
        else:
            self.note.setText(tr("Each application is recognized separately. Playback device capture is off while applications are monitored."))
        self.note.setVisible(True)

    @staticmethod
    def _paint_mute(button: QToolButton, display: str, muted: bool) -> None:
        action = tr("Unmute for translation") if muted else tr("Mute for translation")
        text = f"{action}: {display}"
        button.setIcon(theme.icon("speaker_off" if muted else "speaker",
                                  theme.ERROR if muted else theme.TEXT))
        button.setToolTip(text)
        button.setAccessibleName(text)

    def set_app_muted(self, identity: str, muted: bool) -> None:
        """Mute or unmute one selected application, keeping it selected and saved."""
        entries = self._selected_entries(self.settings)
        for entry in entries:
            if isinstance(entry, dict) and entry.get("id") == identity:
                if muted:
                    entry["muted"] = True
                else:
                    entry.pop("muted", None)
                break
        else:
            return
        self._rendered_apps_signature = self._selected_signature()
        button = self.mute_buttons.get(identity)
        label = self.app_labels.get(identity)
        if button is not None:
            if button.isChecked() != muted:      # a programmatic call, not a user click
                button.blockSignals(True)
                button.setChecked(muted)
                button.blockSignals(False)
            self._paint_mute(button, label.toolTip() if label is not None else identity, muted)
        # Let the button finish its click before the settings window applies this change.
        QTimer.singleShot(0, self.changed.emit)

    def _update_buttons(self) -> None:
        supported = self._support() if getattr(self.settings, "monitor_mode", "") == "apps" else True
        selected = self._selected_entries(self.settings)
        at_limit = len(selected) >= monitor.MAX_APPS
        self.add_button.setEnabled(supported and not at_limit and self.app_choices.count() > 0)
        # Always allow removing saved/unavailable entries, including on unsupported Windows 10.
        self.remove_button.setEnabled(self.apps_list.currentItem() is not None)
        self.refresh_button.setEnabled(supported)

    def add_selected_app(self) -> None:
        identity = self.app_choices.currentData()
        app = self._available.get(identity)
        if app is None:
            return
        entries = self._selected_entries(self.settings)
        if any(isinstance(entry, dict) and entry.get("id") == identity for entry in entries):
            return
        if len(entries) >= monitor.MAX_APPS:
            return
        self.settings.monitor_apps = [*entries, {"id": identity, "name": app["name"]}]
        self._rebuild_app_rows()
        self._update_buttons()
        self.changed.emit()

    def remove_selected_app(self) -> None:
        item = self.apps_list.currentItem()
        if item is None:
            return
        identity = item.data(Qt.UserRole)
        self.settings.monitor_apps = [
            entry for entry in self._selected_entries(self.settings)
            if not (isinstance(entry, dict) and entry.get("id") == identity)]
        self._rebuild_app_rows()
        self._update_buttons()
        self.changed.emit()

    def _source_changed(self) -> None:
        mode = self.source.currentData()
        previous = self._mode
        self.settings.monitor_mode = mode
        if mode == "vrchat":
            self.settings.speaker_device = ""
        elif mode == "device":
            if previous != "device" or not self._devices_loaded:
                self._load_devices(force=True)
            if self._device_names and not self.settings.speaker_device:
                self.settings.speaker_device = self._device_names[0]
            self._mode = "device"
        self.sync()
        self.changed.emit()

    def _device_changed(self) -> None:
        if self.device.currentData() is None:
            return
        self.settings.monitor_mode = "device"
        self.settings.speaker_device = self.device.currentData()
        self._show_devices()
        self.changed.emit()
