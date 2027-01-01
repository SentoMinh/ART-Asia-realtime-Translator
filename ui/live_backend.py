"""The real VRChat connection: shows whether VRChat is found, captures VRChat's sound and the
microphone (level bars), translates typed text and sends it to the chatbox.

The speech engine receives captured chunks through on_game_audio / on_mic_audio and returns
utterances through Qt signals.
"""
from __future__ import annotations

import dataclasses
import logging
import queue
import threading
import time
from collections import deque

from PySide6.QtCore import QTimer, Signal

from vrc.chatbox import MAX_CHARS, MIN_GAP_S, Chatbox, TypingDots, VRChatState, find_vrchat, fit, fit_bilingual, fit_lines
from vrc import monitor
from vrc.translate import NoTranslator, TranslateError, translate_targets

from .backend import Backend, Status, Utterance
from .config import Settings
from .expressive import expressive_text

try:
    from vrc import audio
except ImportError:      # numpy missing: the window still works, without sound
    audio = None

POLL_MS = 2000
LEVEL_MS = 50           # how often the level bars move
CAPTURE_RETRY_S = 10.0  # retry a failed capture after this long, not on every poll
log = logging.getLogger("engine.audio")


class LiveBackend(Backend):
    _translated = Signal(object, str, str, int)   # utterance, translation, error, ms (from the worker)
    _chatbox_request = Signal(object)             # utterance (from the speech engine's thread)

    def __init__(self, chatbox=None, find=find_vrchat, clock=time.monotonic, translator=None,
                 threaded: bool = True, game_audio=None, mic_audio=None, parent=None, output_audio=None,
                 monitor_resolver=None):
        super().__init__(parent)
        self.settings = Settings()
        self.state = VRChatState()
        self.last_heard = ""          # language of the last other player heard
        # sound: VRChat's own output and the microphone (factories, so tests can pass fakes)
        self._game_factory = game_audio or (audio.GameAudio if audio else None)
        self._output_factory = output_audio or (audio.OutputAudio if audio else None)
        self._speaker_device = ""
        self._monitor_resolver = monitor_resolver or monitor.resolve
        self._mic_factory = mic_audio or (audio.MicAudio if audio else None)
        self._game = None
        self._game_pid = 0
        self._game_mode = "vrchat"
        self._game_generation = 0
        self._game_capture_lock = threading.Lock()
        self._app_capture_lock = threading.Lock()
        # one capture per selected application identity; generations invalidate old callbacks
        self._app_sources: dict[str, object] = {}
        self._app_pids: dict[str, int] = {}
        self._app_instances: dict[str, tuple[int, int]] = {}
        self._app_names: dict[str, str] = {}
        self._app_generations: dict[str, int] = {}
        self._app_problems: dict[str, str] = {}
        self._app_failures: dict[str, tuple] = {}
        self._game_failure: tuple | None = None
        self._mic_failure: tuple | None = None
        self._mic = None
        self._mic_device = ""
        self.mic_generation = 0  # invalidates callbacks and queued speech from a previous capture
        self._mic_capture_lock = threading.Lock()
        self.game_problem = ""        # why VRChat's sound is not captured; "" when it is
        self.mic_problem = ""
        # the speech engine plugs in here: called with (mono float32 array, sample rate) on an
        # audio thread, so it must only queue the chunk and return
        self.on_game_audio = None
        self.on_app_audio = None      # (capture, name, generation, mono, rate) for selected apps
        self.on_mic_audio = None
        self.speech_ready = False     # set once engine.attach wires the speech engine
        self.speech_problem = ""      # why it is not, shown in the status tooltip
        self.speech_status = ""       # set by the engine from its threads: "Loading…", "Listening"
        self.update_note = ""         # set by ui/updater.py when a new version waits for the next start
        self._level_timer = QTimer(self)
        self._level_timer.timeout.connect(self._emit_levels)
        self._chatbox = chatbox or Chatbox()
        self._find = find
        self._clock = clock
        self._dots = TypingDots(self._chatbox, clock=clock)   # "typing…" before a first message
        self._translator = translator or NoTranslator()
        self._threaded = threaded
        self._jobs: queue.Queue = queue.Queue()
        self._worker: threading.Thread | None = None
        # The provider names last applied, so a switch away from Local Model can free its weights.
        self._active_translating = self.settings.translating
        self._active_hearing = self.settings.hearing
        self._outbox: deque[tuple[Utterance, str]] = deque()   # (line, text for the chatbox)
        self._last_sent = -MIN_GAP_S
        self._next_id = 1
        self._translated.connect(self._on_translated)
        self._chatbox_request.connect(self._queue_for_chatbox)
        self._poll_timer = QTimer(self)
        self._poll_timer.timeout.connect(self.poll)
        self._send_timer = QTimer(self)
        self._send_timer.setSingleShot(True)
        self._send_timer.timeout.connect(self.pump)

    def start(self) -> None:
        self.poll()
        self._poll_timer.start(POLL_MS)
        self._level_timer.start(LEVEL_MS)
        if self._threaded:
            self._worker = threading.Thread(target=self._work, name="translate", daemon=True)
            self._worker.start()
            self._jobs.put(("prepare",))

    def stop(self) -> None:
        self._poll_timer.stop()
        self._send_timer.stop()
        self._level_timer.stop()
        self._jobs.put(None)
        self._dots.cancelled()
        self._stop_source("_game")
        self._stop_apps()
        self._stop_source("_mic")

    def apply_settings(self, settings) -> None:
        self.settings = settings
        if settings.translating != self._active_translating and settings.translating != "local":
            # Left Local Model: its weights, cache and CPU threads must not stay resident.
            self._release_local_translation()
        if settings.hearing != self._active_hearing and settings.hearing != "local":
            engine = getattr(self, "speech_engine", None)
            if engine is not None:
                engine.release_local_hearing()
        self._active_translating = settings.translating
        self._active_hearing = settings.hearing
        if not settings.chatbox_speaker or not settings.subtitles_on:
            self._outbox = deque((line, text) for line, text in self._outbox if line.source != "speaker")
        if not settings.chatbox_typing or not settings.mic_on:
            self._dots.cancelled()
        if self._poll_timer.isActive():   # running: switches and the microphone choice act at once
            self._sync_audio()
            self._emit_status()

    def poll(self) -> None:
        self.state = self._find()
        self._sync_audio()
        self._emit_status()

    def _emit_status(self) -> None:
        if not self.state.running:
            status = Status("error", "VRChat not found", "Start VRChat. The window finds it by itself.")
        elif not self.state.listening:
            status = Status("warn", "OSC is off", "VRChat is running but does not listen for chatbox "
                            "messages. In VRChat: Action Menu → Options → OSC → Enabled.")
        else:
            status = Status("ok", "Connected", "VRChat is running and takes chatbox messages. Typed "
                            "text is translated and sent.")
        lines = [status.detail]
        mode = getattr(self.settings, "monitor_mode", "vrchat")
        if mode == "device" and not self.settings.speaker_device:
            mode = "vrchat"
        if self.settings.subtitles_on and mode == "apps":
            if self._app_sources:
                names = ", ".join(sorted(self._app_names.values(), key=str.casefold))
                lines.append(f"Capturing application audio: {names}.")
                if self.game_problem:
                    lines.append(f"Selected applications are not captured: {self.game_problem}")
                if self.speech_ready:
                    if self.speech_status:
                        lines.append(f"Speech engine: {self.speech_status}")
                elif self.speech_problem:
                    lines.append(f"Speech engine: {self.speech_problem}")
            elif self._all_apps_muted():
                lines.append("All selected applications are muted.")
            else:
                problem = self.game_problem or "choose at least one running application"
                lines.append(f"Selected applications are not captured: {problem}")
                if status.level == "ok":
                    status.level, status.text = "warn", "No monitor sound"
        elif self.settings.subtitles_on and (self.state.running or mode == "device"):
            captured = (self.settings.speaker_device if mode == "device"
                        else "VRChat's sound") or "the playback device"
            if self._game and self.speech_ready:
                lines.append(f"{captured} is being captured and turned into text.")
                if self.speech_status:
                    lines.append(f"Speech engine: {self.speech_status}")
            elif self._game:
                lines.append(f"{captured} is being captured. Turning speech into text is not connected yet.")
                if self.speech_problem:
                    lines.append(f"Speech engine: {self.speech_problem}")
            else:
                lines.append(f"{captured} is not captured: {self.game_problem}")
                if status.level == "ok":
                    status.level, status.text = "warn", "No game sound"
        if self.settings.mic_on and not self._mic:
            lines.append(f"Your microphone is not captured: {self.mic_problem}")
        if self.update_note:
            lines.append(self.update_note)
        status.detail = "\n".join(lines)
        self.status_changed.emit(status)

    # ---- sound ----------------------------------------------------------------------

    def _stop_source(self, name: str) -> None:
        if name == "_mic":
            with self._mic_capture_lock:
                self.mic_generation += 1
            self._mic_failure = None
            self._dots.cancelled()
            self._outbox = deque((line, text) for line, text in self._outbox if line.source != "mic")
            self._reset_speech_capture("mic")
        elif name == "_game":
            with self._game_capture_lock:
                self._game_generation += 1
            self._game_failure = None
            self._outbox = deque((line, text) for line, text in self._outbox
                                 if not (line.source == "speaker" and not line.capture))
            self._reset_speech_capture("")
        source = getattr(self, name)
        setattr(self, name, None)
        if source is not None:
            try:
                source.stop()
            except Exception:
                pass   # it is being thrown away anyway

    def _reset_speech_capture(self, capture: str) -> None:
        engine = getattr(self, "speech_engine", None)
        reset = getattr(engine, "reset_capture", None) if engine is not None else None
        if callable(reset):
            reset(capture)

    def _drop_app_capture(self, capture: str) -> None:
        with self._app_capture_lock:
            source = self._app_sources.pop(capture, None)
            self._app_generations[capture] = self._app_generations.get(capture, 0) + 1
            self._app_pids.pop(capture, None)
            self._app_instances.pop(capture, None)
            self._app_names.pop(capture, None)
        self._app_failures.pop(capture, None)
        self._outbox = deque((line, text) for line, text in self._outbox
                             if not (line.source == "speaker" and line.capture == capture))
        self._reset_speech_capture(capture)
        if source is not None:
            try:
                source.stop()
            except Exception:
                pass

    def _stop_apps(self) -> None:
        captures = list(set(self._app_sources) | set(self._app_names)
                        | set(self._app_pids) | set(self._app_instances))
        for capture in captures:
            self._drop_app_capture(capture)
        self._app_problems = {}
        self._app_failures = {}

    # ---- monitor sources -----------------------------------------------------------

    def speaker_generation(self) -> int:
        """The default monitor stream's generation; changes when it stops or restarts."""
        return self._game_generation

    def monitor_captures(self) -> dict[str, str]:
        """Active application captures as {stable identity: readable name}."""
        if getattr(self.settings, "monitor_mode", "") != "apps":
            return {}
        with self._app_capture_lock:
            return {capture: self._app_names.get(capture, capture) for capture in self._app_sources}

    def monitor_generation(self, capture: str) -> int | None:
        """The active generation of one application stream, or None after removal."""
        with self._app_capture_lock:
            return self._app_generations.get(capture) if capture in self._app_sources else None

    def monitor_problem(self, capture: str) -> str:
        return self._app_problems.get(capture, "")

    def monitor_name(self, capture: str) -> str:
        return self._app_names.get(capture, "")

    def _sync_audio(self) -> None:
        """Start or stop every capture so they match the chosen monitor source and switches."""
        mode = getattr(self.settings, "monitor_mode", "vrchat")
        device = self.settings.speaker_device
        if mode == "device" and not device:
            mode = "vrchat"   # old settings and a cleared picker both mean VRChat's own sound
        target = device if mode == "device" else self.state.pid
        want_game = (self.settings.subtitles_on
                     and ((mode == "device" and bool(device))
                          or (mode == "vrchat" and self.state.running)))
        if self._game and (not want_game or self._speaker_device != device
                           or self._game_mode != mode
                           or (mode == "vrchat" and self._game_pid != self.state.pid)):
            self._stop_source("_game")
        if want_game and not self._game:
            factory = self._output_factory if mode == "device" else self._game_factory
            game_key = (id(factory), mode, device, target)
            failure = self._game_failure
            if failure is not None and failure[0] == game_key and self._clock() < failure[2]:
                self.game_problem = failure[1]
            else:
                with self._game_capture_lock:
                    generation = self._game_generation
                attempt = [True]
                source, problem = self._open(
                    factory, target,
                    lambda mono, rate, generation=generation, attempt=attempt:
                        self._forward("game", mono, rate, generation) if attempt[0] else None)
                self._speaker_device = device
                self._game_pid = self.state.pid
                self._game_mode = mode
                self._game = source
                if source is None:
                    attempt[0] = False
                    self.game_problem = problem
                    self._game_failure = (game_key, problem, self._clock() + CAPTURE_RETRY_S)
                else:
                    self.game_problem = ""
                    self._game_failure = None
        elif not want_game:
            self._game_failure = None
            if mode == "device" and self.settings.subtitles_on and not device:
                self.game_problem = "choose a playback device"
            elif mode == "vrchat" and self.settings.subtitles_on and not self.state.running:
                self.game_problem = "VRChat is not running"
        self._sync_apps(mode)
        want_mic = self.settings.mic_on
        if self._mic and (not want_mic or self._mic_device != self.settings.mic_device):
            self._stop_source("_mic")
        if want_mic and not self._mic:
            mic_key = (id(self._mic_factory), self.settings.mic_device)
            failure = self._mic_failure
            if failure is not None and failure[0] == mic_key and self._clock() < failure[2]:
                self.mic_problem = failure[1]
            else:
                old_problem = failure[1] if failure is not None and failure[0] == mic_key else None
                generation = self.mic_generation
                attempt = [True]
                source, problem = self._open(
                    self._mic_factory, self.settings.mic_device,
                    lambda mono, rate, generation=generation, attempt=attempt:
                        self._forward("mic", mono, rate, generation) if attempt[0] else None)
                self._mic_device = self.settings.mic_device
                self._mic = source
                if source is None:
                    attempt[0] = False
                    self.mic_problem = problem
                    self._mic_failure = (mic_key, problem, self._clock() + CAPTURE_RETRY_S)
                    if problem != old_problem:
                        log.info("microphone selected=%r capture=%s generation=%d",
                                 self._mic_device or "Windows default", problem, self.mic_generation)
                else:
                    self.mic_problem = ""
                    self._mic_failure = None
                    log.info("microphone selected=%r capture=started generation=%d",
                             self._mic_device or "Windows default", self.mic_generation)
        elif not want_mic:
            self._mic_failure = None

    def _all_apps_muted(self) -> bool:
        selected = self.settings.monitor_apps if isinstance(self.settings.monitor_apps, list) else []
        return bool(selected) and all(
            isinstance(entry, dict) and entry.get("muted") is True for entry in selected)

    def _sync_apps(self, mode: str) -> None:
        if mode != "apps" or not self.settings.subtitles_on:
            self._stop_apps()
            return
        selected = self.settings.monitor_apps if isinstance(self.settings.monitor_apps, list) else []
        if not selected:
            self._stop_apps()
            self.game_problem = "choose at least one application"
            return
        unmuted = [entry for entry in selected
                   if not (isinstance(entry, dict) and entry.get("muted") is True)]
        if not unmuted:
            # Every selected application is muted on purpose: no capture, and no "choose one" error.
            self._stop_apps()
            self.game_problem = ""
            return
        if not monitor.supported():
            self._stop_apps()
            names = ", ".join((entry.get("name") or entry.get("id", "")) if isinstance(entry, dict) else str(entry)
                              for entry in unmuted)
            self._app_problems = {entry["id"]: "application audio capture requires Windows 11"
                                  for entry in unmuted if isinstance(entry, dict) and entry.get("id")}
            self.game_problem = "application audio capture requires Windows 11"
            log.info("application monitoring unavailable (%s)", names)
            return
        try:
            active, problems = self._monitor_resolver(unmuted)
        except Exception as error:
            self._stop_apps()
            self.game_problem = str(error) or type(error).__name__
            return
        for capture in list(set(self._app_sources) | set(self._app_names) | set(self._app_pids) | set(self._app_instances)):
            app = active.get(capture)
            if app is None:
                self._drop_app_capture(capture)
                continue
            pid = app.get("pid") or 0
            created = app.get("created") or 0
            if not pid or not created or self._app_instances.get(capture) != (pid, created):
                self._drop_app_capture(capture)
        wanted = {entry.get("id") for entry in unmuted if isinstance(entry, dict) and entry.get("id")}
        for capture in list(self._app_failures):
            if capture not in wanted:
                self._app_failures.pop(capture, None)
        started = {}
        for capture, app in active.items():
            name = app.get("name") or capture
            pid = app.get("pid") or 0
            created = app.get("created") or 0
            if not pid or not created:
                problems[capture] = "process identity unavailable"
                continue
            if capture in self._app_sources:
                with self._app_capture_lock:
                    self._app_names[capture] = name
                continue
            app_key = (id(self._game_factory), pid, created)
            failure = self._app_failures.get(capture)
            if failure is not None and failure[0] == app_key and self._clock() < failure[2]:
                problems[capture] = failure[1]
                continue
            with self._app_capture_lock:
                generation = self._app_generations.get(capture, 0) or 1
            attempt = [True]
            source, problem = self._open(
                self._game_factory, pid,
                lambda mono, rate, capture=capture, name=name, generation=generation, attempt=attempt:
                    self._forward_app(capture, name, generation, mono, rate) if attempt[0] else None)
            if source is not None:
                check = getattr(source, "is_process_specific", None)
                try:
                    specific = check() if callable(check) else None
                except Exception:
                    specific = None
                if specific is False:
                    try:
                        source.stop()
                    except Exception:
                        pass
                    source = None
                    problem = "process-specific audio capture is unavailable"
            if source is None:
                attempt[0] = False
                problems[capture] = problem
                self._app_failures[capture] = (app_key, problem, self._clock() + CAPTURE_RETRY_S)
            else:
                self._app_failures.pop(capture, None)
                with self._app_capture_lock:
                    self._app_generations[capture] = generation
                    self._app_sources[capture] = source
                    self._app_pids[capture] = pid
                    self._app_instances[capture] = (pid, created)
                    self._app_names[capture] = name
                started[capture] = name
        self._app_problems = problems
        missing = []
        for entry in unmuted:
            if not isinstance(entry, dict):
                continue
            identity = entry.get("id", "")
            if identity in problems:
                missing.append(f"{entry.get('name') or identity} ({problems[identity]})")
        self.game_problem = ", ".join(missing)
        if started:
            log.info("application monitor capture started: %s", ", ".join(started.values()))

    @staticmethod
    def _open(factory, target, on_audio):
        """(running source, "") or (None, why it failed)."""
        if factory is None:
            return None, "the audio packages are not installed"
        source = None
        try:
            source = factory(target, on_audio)
            source.start()
            return source, ""
        except Exception as error:
            if source is not None:
                try:
                    source.stop()
                except Exception:
                    pass
            return None, str(error) or type(error).__name__

    def _forward(self, which: str, mono, rate: int, generation=None) -> None:
        if which == "mic":
            # Keep the generation stable until the engine has tagged the queued chunk.
            with self._mic_capture_lock:
                if self.settings.mic_on and generation == self.mic_generation and self.on_mic_audio:
                    self.on_mic_audio(mono, rate)
            return
        # Hold the generation still through the callback so a queued chunk is tagged with the
        # capture it really came from, not with a source that replaced it in the meantime.
        with self._game_capture_lock:
            if generation is not None and generation != self._game_generation:
                return
            if self.on_game_audio is not None:
                self.on_game_audio(mono, rate)

    def _forward_app(self, capture: str, name: str, generation: int, mono, rate: int) -> None:
        with self._app_capture_lock:
            active = (getattr(self.settings, "monitor_mode", "") == "apps"
                      and self.settings.subtitles_on
                      and generation == self._app_generations.get(capture)
                      and capture in self._app_sources)
            callback = self.on_app_audio if active else None
        if callback is not None:
            callback(capture, name, generation, mono, rate)

    def _emit_levels(self) -> None:
        levels = [source.level() for source in self._app_sources.values()]
        if self._game:
            levels.append(self._game.level())
        self.speaker_level.emit(max(levels) if levels else 0.0)
        self.mic_level.emit(self._mic.level() if self._mic else 0.0)

    def target_lang(self) -> str:
        return self.target_langs()[0]

    def target_langs(self) -> list[str]:
        return self.settings.chatbox_languages(self.last_heard, typed=True)

    def speech_target_lang(self) -> str:
        return self.settings.chatbox_languages(self.last_heard)[0]

    # ---- "typing…" in VRChat: only before the first message after a quiet time ----------

    def typing_started(self) -> None:
        """The speech engine heard me start talking. Safe from any thread."""
        if self.settings.chatbox_typing and self.settings.mic_on:
            self._dots.starting()

    def typing_cancelled(self) -> None:
        """What I started saying won't be sent (a cough, nothing heard). Safe from any thread."""
        self._dots.cancelled()

    # ---- typed text: translate, then send -------------------------------------------

    def send_text(self, text: str) -> None:
        text = " ".join(text.split())
        if not text:
            return
        utterance = Utterance(id=self._next_id, source="typed", original=text,
                              src_lang=self.settings.spoken_languages(True)[0], dst_lang=self.target_lang(),
                              panel_targets=tuple(self.settings.panel_languages()),
                              chatbox_targets=tuple(self.target_langs()))
        self._next_id += 1
        self.utterance.emit(utterance)   # shown at once as "translating…"
        if self.settings.chatbox_typing:
            self._dots.starting()
        job = ("translate", utterance, utterance.dst_lang, utterance.src_lang)
        if self._threaded:
            self._jobs.put(job)
        else:
            self._run(job)

    def _work(self) -> None:
        while True:
            try:
                job = self._jobs.get(timeout=10.0)
            except queue.Empty:
                if self.settings.translating == "local":
                    from engine.local_inference import check_local_gpu_budget
                    check_local_gpu_budget()
                continue
            if job is None:
                return
            self._run(job)

    def _release_local_translation(self) -> None:
        """Free the local translator's weights on the worker: closing a model can take a moment,
        and loading the next one must not wait behind it on the window's thread."""
        job = ("release_local",)
        if self._threaded and self._worker is not None and self._worker.is_alive():
            self._jobs.put(job)
        else:
            self._run(job)

    def reload_local_device(self) -> None:
        """Apply a changed local device without blocking the window while a translation runs."""
        job = ("reload_local",)
        if self._threaded and self._worker is not None and self._worker.is_alive():
            self._jobs.put(job)
        else:
            self._run(job)

    def _run(self, job: tuple) -> None:
        if job[0] == "prepare":
            self._translator.prepare()
            return
        if job[0] == "release_local":
            from engine.local_inference import release_local_translation
            release_local_translation(should_release=lambda: self.settings.translating != "local")
            return
        if job[0] == "reload_local":
            from engine.local_inference import reload_local_device
            reload_local_device()
            return
        _, utterance, target, source = job
        started = time.perf_counter()
        def show_progress(translations):
            ready = tuple((code, translations[code]) for code in utterance.panel_targets if translations.get(code))
            if ready:
                self.utterance.emit(dataclasses.replace(
                    utterance, panel_translations=ready,
                    latency_ms=int((time.perf_counter() - started) * 1000)))

        translations, errors = translate_targets(
            self._translator, utterance.original, (*utterance.panel_targets, target, *utterance.chatbox_targets), source,
            on_result=show_progress)
        utterance = dataclasses.replace(utterance, panel_translations=tuple(
            (code, translations.get(code, "")) for code in utterance.panel_targets),
            chatbox_translations=tuple((code, translations.get(code, "")) for code in utterance.chatbox_targets))
        translation = translations.get(target, "")
        error = str(errors[target]) if target in errors else ""
        utterance.note = ", ".join(f"not translated ({code}): {problem}"
                                   for code, problem in errors.items() if code != target)
        for problem in errors.values():
            if isinstance(problem, TranslateError):
                self.switch_prompt_requested.emit("translating", self.settings.translating, str(problem))
        self._translated.emit(utterance, translation, error, int((time.perf_counter() - started) * 1000))

    def _on_translated(self, utterance: Utterance, translation: str, error: str, ms: int) -> None:
        utterance.final = True
        utterance.translation = translation
        notes = [utterance.note] if utterance.note else []
        if error:
            notes.append(f"not translated: {error}")
            utterance.dst_lang = utterance.src_lang     # the row shows only the typed text
        else:
            utterance.latency_ms = ms
        utterance.note = ", ".join(notes)
        self._queue_for_chatbox(utterance)

    def send_to_chatbox(self, utterance: Utterance, text: str | None = None) -> None:
        """Send a finished line to VRChat. Other players need Add Speaker words enabled;
        their translation includes the original. `text`, if given, is used as the translation.
        Safe to call from any thread; the line is emitted again through `utterance` with
        `sent` filled in."""
        if text is not None and text != utterance.original:
            utterance.translation = text
        self._chatbox_request.emit(utterance)

    def _utterance_active(self, utterance: Utterance) -> bool:
        if utterance.source == "mic":
            return self.settings.mic_on and utterance.mic_generation == self.mic_generation
        if utterance.source == "speaker":
            if not self.settings.subtitles_on:
                return False
            mode = getattr(self.settings, "monitor_mode", "vrchat")
            if utterance.capture:
                return mode == "apps" and self.monitor_generation(utterance.capture) == utterance.capture_generation
            if mode == "apps":
                return False
            return self.speaker_generation() == utterance.capture_generation
        return True

    def _queue_for_chatbox(self, utterance: Utterance) -> None:
        speaker = utterance.source == "speaker"
        if speaker and not self.settings.chatbox_speaker:
            if self._utterance_active(utterance):
                self.utterance.emit(utterance)   # switched off while a worker's result was on its way
            return
        notes = [utterance.note] if utterance.note else []
        translation = utterance.translation
        chatbox_texts = [text for _, text in utterance.chatbox_translations if text]
        if utterance.source == "mic":
            texts = chatbox_texts if utterance.chatbox_targets else [translation, utterance.translation2]
            outgoing, cut = fit_lines(utterance.original, *texts)
        elif speaker:
            if len(chatbox_texts) > 1:
                outgoing, cut = fit_lines(utterance.original, *chatbox_texts)
            else:
                text = chatbox_texts[0] if chatbox_texts else (
                    "" if utterance.chatbox_targets else translation)
                outgoing, cut = fit_bilingual(text, utterance.original)
        elif len(utterance.chatbox_targets) > 1:
            original = utterance.original if self.settings.chatbox_original or not chatbox_texts else ""
            outgoing, cut = fit_lines(original, *chatbox_texts)
        else:
            outgoing = translation or utterance.original
            if translation and self.settings.chatbox_original and translation != utterance.original:
                outgoing = f"{translation} ({utterance.original})"
            outgoing, cut = fit(outgoing)
        if cut:
            notes.append("cut to 144 characters")
        if self.settings.expressive_subtitles:
            outgoing = expressive_text(outgoing, utterance.original, limit=MAX_CHARS)
        # Refresh only the cheap VRChat state. A full poll here would rerun monitor
        # resolution/audio sync on every line and could invalidate the line being queued.
        self.state = self._find()
        self._emit_status()
        if not self._utterance_active(utterance):
            return
        if not self.state.ready:
            utterance.sent = False
            self._dots.cancelled()
        else:
            self._outbox.append((utterance, outgoing))
        utterance.note = ", ".join(notes)
        self.utterance.emit(utterance)
        self.pump()

    def _wait_s(self) -> float:
        return max(self._last_sent + MIN_GAP_S - self._clock(), 0.0)

    def pump(self) -> None:
        """Send the next waiting message, keeping VRChat's gap between messages."""
        while self._outbox:
            utterance, outgoing = self._outbox[0]
            if self._utterance_active(utterance) and (utterance.source != "speaker" or self.settings.chatbox_speaker):
                break
            self._outbox.popleft()
        if not self._outbox:
            return
        wait = self._wait_s()
        if wait > 0:
            self._send_timer.start(int(wait * 1000) + 10)
            return
        utterance, outgoing = self._outbox.popleft()
        try:
            self._chatbox.send(outgoing)
            utterance.sent = True
            self._dots.sent()
        except OSError as error:
            utterance.sent = False
            self._dots.cancelled()
            utterance.note = ", ".join(filter(None, [utterance.note, f"could not send: {error}"]))
        self._last_sent = self._clock()
        self.utterance.emit(utterance)
        if self._outbox:
            self._send_timer.start(int(MIN_GAP_S * 1000) + 10)
