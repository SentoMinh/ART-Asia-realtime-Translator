"""Window settings, kept in %APPDATA%\\VRChat-Translator\\ui.json."""
from __future__ import annotations

import json
import math
import os
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path

from engine import services   # who can hear and translate ("local" = Whisper on this PC)

from .backend import AUTO, LANGS
from .i18n import UI_LANGS

FONT_RANGE = (12, 32)
BACKDROP_RANGE = (0, 100)
MIN_SIZE = (440, 220)
VAD_RANGE = (0.3, 0.9)    # how sure the voice detector must be that someone talks
VAD_SILENCE_RANGE = (0.1, 2.0)
VAD_MAX_RANGE = (2.0, 30.0)
VAD_TIMING_FIELDS = ("mic_min_silence_s", "mic_max_segment_s",
                     "speaker_min_silence_s", "speaker_max_segment_s")
MONITOR_MODES = ("vrchat", "device", "apps")
MAX_MONITOR_APPS = 8


def language_choices(values, fallback, with_auto=False) -> list[str]:
    values = values if isinstance(values, (list, tuple)) else []
    codes = list(dict.fromkeys(code for code in values
                              if isinstance(code, str) and (code in LANGS or with_auto and code == AUTO)))
    if with_auto and AUTO in codes:
        return [AUTO]
    return codes[:3] or list(fallback)


def default_path() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "VRChat-Translator" / "ui.json"


@dataclass
class Settings:
    my_lang: str = "vi"            # primary language; retained for saved settings compatibility
    their_lang: str = AUTO          # primary chatbox destination; Auto follows the last heard language
    their_lang2: str = ""           # migrated from the old + picker
    my_languages: list[str] = field(default_factory=list)
    their_languages: list[str] = field(default_factory=list)
    translated_to: list[str] = field(default_factory=list)
    send_lang: str = AUTO           # typed override; AUTO follows the chatbox language choices
    chatbox_follow: bool = True
    chatbox_custom_languages: list[str] = field(default_factory=lambda: ["en"])
    ui_lang: str = "en"             # language of the window itself: en | zh | vi
    mic_on: bool = True             # my mic → chatbox
    mic_device: str = ""            # microphone name; "" = the Windows default
    speaker_device: str = ""        # output device name used in "device" mode
    monitor_mode: str = ""          # other players' audio: VRChat | one output device | apps; "" derives
    monitor_apps: list[dict] = field(default_factory=list)  # stable executable identities
    subtitles_on: bool = True       # other players → chat log
    vad_on: bool = True             # voice detector
    vad_sensitivity: float = 0.7    # how sure the detector must be that it hears a voice (other players)
    mic_vad_sensitivity: float = 0.5   # the same for my own microphone
    mic_min_silence_s: float = 0.8
    mic_max_segment_s: float = 12.0
    speaker_min_silence_s: float = 0.8
    speaker_max_segment_s: float = 12.0
    # speech → text: an online service, or "local" (Whisper on this PC); text → text: an online
    # service. New profiles start with Custom domain; only selected models are tried.
    hearing: str = field(default_factory=services.default_service)
    translating: str = field(default_factory=services.default_service)
    show_original: bool = True      # show the heard text above its translation
    expressive_subtitles: bool = False  # optional text-cue emojis and source ?/! punctuation
    capture_expressions: bool = False  # keep standalone expressions such as haizz, oh, hahaha
    font_px: int = 17
    backdrop: int = 85              # percent; 0 = only the text floats over the game
    always_on_top: bool = True
    auto_hide_bars: bool = False    # only the chat log stays while the mouse is away
    last_update_notice: str = ""    # app version whose What's new panel has been shown
    chatbox_typing: bool = True     # show the "typing" dots in VRChat while I talk
    chatbox_original: bool = False  # chatbox gets "translation (original)"
    chatbox_speaker: bool = False   # also send other players' translation and original to my chatbox
    first_run_done: bool = False    # true once the initial setup dialog was shown or skipped
    ui_lang_chosen: bool = False    # true once the first-run language screen was answered
    tour_done: bool = False         # true once the guided tour was finished or skipped
    x: int = -1
    y: int = -1
    w: int = 560
    h: int = 460

    def __post_init__(self) -> None:
        # Older settings only had speaker_device; it meant a playback device when set.
        if self.monitor_mode not in MONITOR_MODES:
            self.monitor_mode = "device" if self.speaker_device else "vrchat"

    def spoken_languages(self, microphone: bool) -> list[str]:
        if microphone:
            return language_choices(self.my_languages, [self.my_lang])
        fallback = [self.their_lang] + ([self.their_lang2] if self.their_lang2 else [])
        return language_choices(self.their_languages or fallback, [AUTO], with_auto=True)

    def panel_languages(self) -> list[str]:
        return language_choices(self.translated_to, [self.spoken_languages(True)[0]])

    def chatbox_languages(self, last_heard: str = "", *, typed: bool = False) -> list[str]:
        if typed and self.send_lang in LANGS:
            return [self.send_lang]
        if not self.chatbox_follow:
            return language_choices(self.chatbox_custom_languages, ["en"])
        choices = self.spoken_languages(False)
        return [last_heard if last_heard in LANGS else "en"] if AUTO in choices else choices

    def clean(self) -> "Settings":
        self.hearing = services.migrate_provider(self.hearing)
        self.translating = services.migrate_provider(self.translating)
        if self.hearing == "dev" or self.translating == "dev":
            services.migrate_legacy_settings()
            if self.hearing == "dev":
                self.hearing = "custom"
            if self.translating == "dev":
                self.translating = "custom"
        if self.my_lang not in LANGS:
            self.my_lang = "vi"
        if self.their_lang != AUTO and self.their_lang not in LANGS:
            self.their_lang = AUTO
        if self.their_lang2 not in LANGS or self.their_lang2 == self.their_lang:
            self.their_lang2 = ""
        self.my_languages = self.spoken_languages(True)
        self.their_languages = self.spoken_languages(False)
        self.translated_to = self.panel_languages()
        self.chatbox_custom_languages = language_choices(self.chatbox_custom_languages, ["en"])
        self.my_lang, self.their_lang = self.my_languages[0], self.their_languages[0]
        self.their_lang2 = ""  # The old + box is migrated into their_languages.
        if self.send_lang != AUTO and self.send_lang not in LANGS:
            self.send_lang = AUTO
        if self.ui_lang not in UI_LANGS:
            self.ui_lang = "en"
        if self.monitor_mode not in MONITOR_MODES:
            self.monitor_mode = "device" if self.speaker_device else "vrchat"
        if self.monitor_mode == "vrchat":
            self.speaker_device = ""
        elif self.monitor_mode == "device" and not self.speaker_device:
            self.monitor_mode = "vrchat"   # a device mode without a device must not fall back silently
        apps, seen = [], set()
        for entry in self.monitor_apps if isinstance(self.monitor_apps, list) else []:
            if isinstance(entry, str):
                entry = {"id": entry, "name": ""}
            if not isinstance(entry, dict) or not isinstance(entry.get("id"), str):
                continue
            identity = entry["id"].replace("/", "\\").strip().casefold()
            if not identity or identity in seen:
                continue
            name = entry.get("name") if isinstance(entry.get("name"), str) else ""
            app = {"id": identity, "name": name.strip() or Path(identity).stem}
            if entry.get("muted") is True:      # missing or malformed means not muted
                app["muted"] = True
            apps.append(app)
            seen.add(identity)
            if len(apps) == MAX_MONITOR_APPS:
                break
        self.monitor_apps = apps
        if self.hearing not in services.offered(services.HEARING):
            self.hearing = services.default_service()
        if self.translating not in services.offered(services.TRANSLATING):
            self.translating = services.default_service()
        self.vad_sensitivity = min(max(float(self.vad_sensitivity), VAD_RANGE[0]), VAD_RANGE[1])
        self.mic_vad_sensitivity = min(max(float(self.mic_vad_sensitivity), VAD_RANGE[0]), VAD_RANGE[1])
        for name in VAD_TIMING_FIELDS:
            silence = name.endswith("min_silence_s")
            low, high = VAD_SILENCE_RANGE if silence else VAD_MAX_RANGE
            value = float(getattr(self, name))
            setattr(self, name, min(max(value, low), high) if math.isfinite(value) else (0.8 if silence else 12.0))
        self.font_px = min(max(int(self.font_px), FONT_RANGE[0]), FONT_RANGE[1])
        self.backdrop = min(max(int(self.backdrop), BACKDROP_RANGE[0]), BACKDROP_RANGE[1])
        self.w = max(int(self.w), MIN_SIZE[0])
        self.h = max(int(self.h), MIN_SIZE[1])
        return self


def load(path: Path | None = None) -> Settings:
    path = path or default_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return Settings()
    if not isinstance(data, dict):
        return Settings()
    names = {f.name for f in fields(Settings)}
    defaults = Settings()
    picked = {}
    if data.get("stt_engine") == "local" and "hearing" not in data:
        picked["hearing"] = "local"     # saved by version 0.9.7 or older
    if "first_run_done" not in data:
        picked["first_run_done"] = True  # existing config files were already set up
    for name, value in data.items():
        # a wrong type in the file (edited by hand) falls back to the default
        if name in VAD_TIMING_FIELDS and type(value) in (int, float):
            picked[name] = float(value)
        elif name in names and type(value) is type(getattr(defaults, name)):
            picked[name] = value
    return Settings(**picked).clean()


def save(settings: Settings, path: Path | None = None) -> None:
    path = path or default_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
    tmp.replace(path)
