"""Connects sound capture, speech-to-text and translation to the window.

    VRChat's sound ─┐                 ┌─ other players: translated into my language, shown
                    ├─ sentences ─ text ─ translation ─┤
    my microphone ──┘                 └─ me: translated into their language, sent to the chatbox

Three kinds of threads, so that no step waits for another:
  cut     turns the incoming sound into sentences (voice detector)
  hear    turns one sentence at a time into text (the GPU or online); my own voice goes first
  finish  translates (network), two at a time
"""
from __future__ import annotations

import dataclasses
import heapq
import itertools
import logging
import queue
import re
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor

from ui.backend import AUTO, LANGS, Utterance
from vrc.translate import TranslateError, translate_targets

from . import services
from .expressions import is_expression
from .stt import (CloudHearing, SURE, SttError, is_mixed_script, source_script_ok,
                  source_script_problem, text_in_language, written_language)
from .local_inference import LocalHearing
from .translators import ServiceChain
from .vad import MAX_S, SILENCE_S, Segment, Segmenter, TimingCalibration

log = logging.getLogger(__name__)

FIRST_ID = 1_000_000      # typed lines count from 1: these never collide with them
# Detector strictness when the window's settings don't say (Settings → Sound has both sliders):
MIC_THRESHOLD = 0.5       # a microphone is clean: the detector's default is right for it
SPEAKER_THRESHOLD = 0.7   # game sound has music: stricter
STALE_S = 10.0            # speech that waited this long is dropped: stay live
AUDIO_BACKLOG_S = 2.0     # skip capture backlog before spending CPU on voice detection
MAX_AUDIO_CHUNKS = 128    # bounded even when capture callbacks arrive faster than expected
MAX_PENDING_SENTENCES = 8
MAX_PENDING_TRANSLATIONS = 4   # per source, including the translation already running
REPEAT_S = 15.0           # the same line again within this time is music fooling the model
REPEAT_MAX_CHARS = 24     # only short loops; a real long sentence may be repeated on purpose
REPORT_S = 30             # how often the log says how much sound arrived
ANNOUNCE_S = 20.0         # "【Speaking Spanish】" is shown again only after this long
SOURCE_RETRY_BUDGET_S = 2.0  # only suspect sentences are retried in the selected languages
MIC, SPEAKER = "mic", "speaker"
RESET_CAPTURE = "__reset_capture__"   # cut-queue marker: discard one stream's detector state
RELEASE = "__release_local_hearing__"   # queue marker: drop the local hearing weights


class _PendingSpeech:
    """A small priority queue: keep recent speech, reserving control messages and mic priority."""

    def __init__(self, limit=MAX_PENDING_SENTENCES):
        self.limit = limit
        self._items = []
        self._ready = threading.Condition()
        self._closed = False

    def put(self, item):
        """Never wait for recognition. Return the discarded sentence, if any."""
        with self._ready:
            source = item[2]
            if self._closed:
                return item
            if source is None:
                self._closed = True
                self._items.clear()
            elif source == RELEASE and any(old[2] == RELEASE and (old[3] or not item[3])
                                           for old in self._items):
                return None
            self._items.append(item)
            speech = [old for old in self._items if old[2] in (MIC, SPEAKER)]
            discarded = None
            if len(speech) > self.limit:
                # Speakers yield to the microphone; within a source, keep the newest sentence.
                discarded = max(speech, key=lambda old: (old[0], -old[1]))
                self._items.remove(discarded)
            heapq.heapify(self._items)
            self._ready.notify()
            return discarded

    def get(self, block=True, timeout=None):
        with self._ready:
            if not self._items and (not block or not self._ready.wait_for(lambda: self._items, timeout)):
                raise queue.Empty
            return heapq.heappop(self._items)

    def get_nowait(self):
        return self.get(block=False)

    def qsize(self):
        with self._ready:
            return len(self._items)


class SpeechEngine:
    def __init__(self, backend, engines: dict | None = None, translator=None,
                 clock=time.monotonic, vads: dict | None = None):
        self.backend = backend
        self._engines = engines or {"local": LocalHearing()}   # online ones are added when picked
        self._translator = translator or ServiceChain(
            lambda: getattr(backend.settings, "translating", ""))
        if hasattr(self._translator, "on_switch") and getattr(self._translator, "on_switch") is None:
            self._translator.on_switch = self._on_translator_switch
        self._clock = clock
        self._ids = itertools.count(FIRST_ID)
        self._order = itertools.count()
        self._chunks: queue.Queue = queue.Queue(maxsize=MAX_AUDIO_CHUNKS)
        self._pending_resets: deque[str] = deque()
        self._audio_lock = threading.Lock()
        self._stopped = threading.Event()
        self._capture_order = {source: itertools.count() for source in (MIC, SPEAKER)}
        self._cut_order = {source: -1 for source in (MIC, SPEAKER)}
        self._cut_generations = {}
        self._cut_mic_generation = getattr(backend, "mic_generation", 0)
        self._sentences = _PendingSpeech()
        self._vads = vads or {}
        self._calibration_lock = threading.Lock()
        self._calibrations = {}
        self._segmenters = {
            SPEAKER: self._make_segmenter(SPEAKER),
            MIC: self._make_segmenter(MIC)}
        self._last_line = {}
        self._announced: dict[str, tuple[str, float]] = {}   # per-stream last unknown-language announcement
        self._display_only_since: dict[int, float] = {}   # player lines queued as subtitles only
        self._missing = ""        # what the chosen hearing engine lacks, when another one stands in
        self._seen = {source: {"seconds": 0.0, "peak": 0.0, "sentences": 0} for source in (SPEAKER, MIC)}
        self._pool: ThreadPoolExecutor | None = None
        self._mic_pool: ThreadPoolExecutor | None = None
        self._finish_slots = {source: threading.BoundedSemaphore(MAX_PENDING_TRANSLATIONS)
                              for source in (MIC, SPEAKER)}
        self._threads: list[threading.Thread] = []
        backend.on_game_audio = lambda mono, rate: self._capture(SPEAKER, mono, rate)
        backend.on_app_audio = (lambda capture, name, generation, mono, rate:
                                self._capture(SPEAKER, mono, rate, generation, capture, name))
        backend.on_mic_audio = lambda mono, rate: self._capture(MIC, mono, rate)

    def _make_segmenter(self, key: str, capture: str = "", name: str = "") -> Segmenter:
        """One detector per capture. Application streams share settings, never detector state."""
        if key == MIC:
            return Segmenter(lambda segment: self._queue(MIC, segment),
                             vad=self._vads.get(MIC), threshold=MIC_THRESHOLD, clock=self._clock,
                             on_start=lambda: self._typing("typing_started"),
                             on_drop=lambda: self._typing("typing_cancelled"),
                             on_probabilities=lambda probabilities: self._observe_calibration(MIC, probabilities))
        if key == SPEAKER:
            return Segmenter(lambda segment: self._queue(SPEAKER, segment),
                             vad=self._vads.get(SPEAKER), threshold=SPEAKER_THRESHOLD, clock=self._clock,
                             on_probabilities=lambda probabilities: self._observe_calibration(SPEAKER, probabilities))
        return Segmenter(lambda segment: self._queue(SPEAKER, segment, capture, name),
                         vad=None, threshold=SPEAKER_THRESHOLD, clock=self._clock,
                         on_probabilities=lambda probabilities: self._observe_calibration(key, probabilities))

    # ---- life ---------------------------------------------------------------------------

    def start(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="finish")
        # my own lines one at a time: the chatbox must get them in the order they were said
        self._mic_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="finish-mic")
        for name, loop in (("cut", self._cut_loop), ("hear", self._hear_loop)):
            thread = threading.Thread(target=loop, name=name, daemon=True)
            thread.start()
            self._threads.append(thread)

    def stop(self) -> None:
        with self._audio_lock:
            self._stopped.set()
            while True:
                try:
                    self._chunks.get_nowait()
                except queue.Empty:
                    break
            self._chunks.put_nowait(None)
        with self._calibration_lock:
            self._calibrations.clear()
        self._sentences.put((-1, next(self._order), None, None))
        for pool in (self._pool, self._mic_pool):
            if pool is not None:
                pool.shutdown(wait=False, cancel_futures=True)

    def release_local_hearing(self, reload: bool = False) -> None:
        """Drop the local hearing model: after switching to an online engine, or after a local
        device change (reload=True). The marker runs on the hearing thread, so it never closes a
        recognizer that is still decoding a sentence."""
        if not self._stopped.is_set():
            self._sentences.put((-2, next(self._order), RELEASE, reload))

    def _typing(self, what: str) -> None:
        """Tell the window that I started talking ("typing_started") or that it came to nothing
        ("typing_cancelled"); it shows VRChat's typing dots before a first message."""
        tell = getattr(self.backend, what, None)
        if tell is not None:
            tell()

    def _status(self, text: str) -> None:
        if getattr(self.backend, "speech_status", None) != text:
            log.info("status: %s", text)
        self.backend.speech_status = text

    def _switch_hearing(self, fallback: str = "local") -> None:
        current = getattr(self.backend.settings, "hearing", "")
        if current != fallback:
            log.info("auto-switching hearing from %s to %s", current, fallback)
            if hasattr(self.backend, "settings"):
                self.backend.settings.hearing = fallback
            tell = getattr(self.backend, "setting_switched", None)
            if tell is not None and hasattr(tell, "emit"):
                tell.emit("hearing", fallback)

    def _request_switch(self, category: str, failed_service: str, reason: str = "") -> None:
        tell = getattr(self.backend, "switch_prompt_requested", None)
        if tell is not None and hasattr(tell, "emit"):
            tell.emit(category, failed_service, reason)
        else:
            self._switch_hearing("local")

    def _on_translator_switch(self, name: str) -> None:
        tell = getattr(self.backend, "setting_switched", None)
        if ":" in name:
            svc, model = name.split(":", 1)
            if hasattr(self.backend, "current_translating_service"):
                self.backend.current_translating_service = svc
            if getattr(self.backend, "current_translating_model", "") != model:
                self.backend.current_translating_model = model
                if tell is not None and hasattr(tell, "emit"):
                    tell.emit("translating_model", model)
            if hasattr(self.backend, "settings") and getattr(self.backend.settings, "translating", "") != svc:
                if tell is not None and hasattr(tell, "emit"):
                    tell.emit("translating", svc)
                else:
                    self.backend.settings.translating = svc
        else:
            if getattr(self.backend, "current_translating_model", "") != name:
                self.backend.current_translating_model = name
                if tell is not None and hasattr(tell, "emit"):
                    tell.emit("translating_model", name)

    # ---- cut: sound -> sentences ---------------------------------------------------------

    def _capture(self, source, mono, rate, generation=None, capture: str = "", name: str = ""):
        with self._audio_lock:
            if self._stopped.is_set():
                return
            if source == MIC:
                generation = getattr(self.backend, "mic_generation", 0)
            elif generation is None:
                generation = getattr(self.backend, "speaker_generation", lambda: 0)()
            if not self._current_capture(source, generation, capture):
                return
            key = capture or source
            order = next(self._capture_order.setdefault(key, itertools.count()))
            item = (source, mono, rate, order, self._clock(), generation, capture, name)
            self._put_chunk_locked(item)

    def _put_chunk_locked(self, item) -> None:
        try:
            self._chunks.put_nowait(item)
            return
        except queue.Full:
            pass
        # Never discard a stream-reset marker when dropping oldest audio under saturation.
        while True:
            try:
                dropped = self._chunks.get_nowait()
            except queue.Empty:
                break
            if dropped and dropped[0] == RESET_CAPTURE:
                if dropped[1] not in self._pending_resets:
                    self._pending_resets.append(dropped[1])
                continue
            break
        try:
            self._chunks.put_nowait(item)
        except queue.Full:
            if item and item[0] == RESET_CAPTURE and item[1] not in self._pending_resets:
                self._pending_resets.append(item[1])

    def _drain_pending_resets(self) -> None:
        while True:
            with self._audio_lock:
                if not self._pending_resets:
                    return
                key = self._pending_resets.popleft()
            self._reset_stream(key)

    def _cut_loop(self) -> None:
        report_at = self._clock() + REPORT_S
        while True:
            self._drain_pending_resets()
            try:
                item = self._chunks.get(timeout=REPORT_S)
            except queue.Empty:
                item = ()
            self._drain_pending_resets()
            if item is None:
                return
            if item and item[0] == RESET_CAPTURE:
                self._reset_stream(item[1])
                continue
            if item:
                source, mono, rate, order, captured_at, generation, capture, name = (
                    tuple(item) + ("", ""))[:8]
                if not self._current_capture(source, generation, capture):
                    continue
                if self._clock() - captured_at > AUDIO_BACKLOG_S:
                    continue
                key = capture or source
                seen = self._seen.setdefault(key, {"seconds": 0.0, "peak": 0.0, "sentences": 0})
                seen["seconds"] += len(mono) / rate
                seen["peak"] = max(seen["peak"], float(abs(mono).max()) if len(mono) else 0.0)
                try:
                    if generation != self._cut_generations.get(key, 0):
                        self.cancel_calibration(capture or source)
                        self._segmenter(key, capture, name).reset()
                        self._cut_generations[key] = generation
                        if source == MIC:
                            self._cut_mic_generation = generation
                    if order != self._cut_order.get(key, -1) + 1:
                        self.cancel_calibration(capture or source)
                        self._segmenter(key, capture, name).reset()
                    self._cut_order[key] = order
                    if capture:
                        self.cut(source, mono, rate, capture, name)
                    else:
                        self.cut(source, mono, rate)
                except Exception as error:      # the thread must survive, or the app goes deaf
                    log.exception("cutting %s sound failed", key)
                    self._status(f"the voice detector failed: {error}")
            if self._clock() >= report_at:
                report_at = self._clock() + REPORT_S
                self._report()

    def _report(self) -> None:
        """One log line per half minute: did sound arrive, how loud, how many sentences."""
        log.info("last %d s: %s", REPORT_S, "; ".join(
            f"{source} {seen['seconds']:.0f} s of sound, loudest {seen['peak']:.3f}, "
            f"{seen['sentences']} sentences" for source, seen in self._seen.items()))
        for seen in self._seen.values():
            seen.update(seconds=0.0, peak=0.0, sentences=0)

    def _segmenter(self, key: str, capture: str = "", name: str = "") -> Segmenter:
        segmenter = self._segmenters.get(key)
        if segmenter is None:
            segmenter = self._segmenters[key] = self._make_segmenter(key, capture, name)
        return segmenter

    def _active_apps(self) -> dict[str, str]:
        getter = getattr(self.backend, "monitor_captures", None)
        return dict(getter() or {}) if getter is not None else {}

    def _calibration_target(self, source: str) -> str | None:
        """The one stream a calibration belongs to; None when it would mix several apps."""
        if source == MIC:
            return MIC
        apps = self._active_apps()
        if getattr(self.backend.settings, "monitor_mode", "vrchat") == "apps":
            return next(iter(apps)) if len(apps) == 1 else None
        return SPEAKER if not apps else (next(iter(apps)) if len(apps) == 1 else None)

    def calibration_problem(self, source: str) -> str:
        if source != MIC and self._calibration_target(source) is None:
            return "Choose one application to calibrate, or turn off application monitoring."
        return ""

    def _calibration_context(self, key: str) -> tuple:
        settings = self.backend.settings
        if key == MIC:
            return (settings.vad_on and settings.mic_on, settings.mic_vad_sensitivity,
                    settings.mic_device, getattr(self.backend, "mic_generation", 0))
        if key == SPEAKER:
            return (settings.vad_on and settings.subtitles_on, settings.vad_sensitivity,
                    getattr(settings, "monitor_mode", "vrchat"), getattr(settings, "speaker_device", ""))
        return (settings.vad_on and settings.subtitles_on, settings.vad_sensitivity,
                key, getattr(self.backend, "monitor_generation", lambda _: None)(key))

    def start_calibration(self, source: str) -> bool:
        if source not in (MIC, SPEAKER):
            return False
        key = self._calibration_target(source)
        if key is None:
            return False
        with self._calibration_lock:
            context = self._calibration_context(key)
            if self._stopped.is_set() or not context[0]:
                return False
            if source == SPEAKER:
                for old_key in [k for k in self._calibrations if k != MIC]:
                    self._calibrations.pop(old_key, None)
            self._calibrations[key] = (context, TimingCalibration(context[1]))
        return True

    def _observe_calibration(self, key: str, probabilities) -> None:
        with self._calibration_lock:
            active = self._calibrations.get(key)
            if active is not None:
                if active[0] != self._calibration_context(key):
                    self._calibrations.pop(key, None)
                else:
                    active[1].add(probabilities)

    def finish_calibration(self, source: str) -> tuple[float, float] | None:
        key = self._calibration_target(source)
        if key is None:
            return None
        with self._calibration_lock:
            active = self._calibrations.pop(key, None)
        if active is not None and active[0] == self._calibration_context(key):
            return active[1].suggest()
        return None

    def cancel_calibration(self, source: str) -> None:
        with self._calibration_lock:
            if source == SPEAKER:
                for key in [k for k in self._calibrations if k != MIC]:
                    self._calibrations.pop(key, None)
            else:
                self._calibrations.pop(source, None)

    def reset_capture(self, capture: str) -> None:
        """Invalidate one stopped stream; its detector is reset on the cutter thread."""
        key = capture or SPEAKER
        with self._calibration_lock:
            self._calibrations.pop(key, None)
        with self._audio_lock:
            if self._stopped.is_set():
                return
            self._capture_order.pop(key, None)
            self._put_chunk_locked((RESET_CAPTURE, key))

    def _reset_stream(self, key: str) -> None:
        segmenter = self._segmenters.pop(key, None)
        if segmenter is not None:
            segmenter.reset()
        self._cut_order.pop(key, None)
        self._cut_generations.pop(key, None)
        self._seen.pop(key, None)
        self._last_line.pop(key, None)
        self._announced.pop(key, None)

    def cut(self, source: str, mono, rate: int, capture: str = "", name: str = "") -> None:
        settings = self.backend.settings
        if source == MIC:
            threshold = getattr(settings, "mic_vad_sensitivity", MIC_THRESHOLD)
        else:
            threshold = getattr(settings, "vad_sensitivity", SPEAKER_THRESHOLD)
        segmenter = self._segmenter(capture or source, capture, name)
        prefix = "mic" if source == MIC else "speaker"
        segmenter.configure(settings.vad_on, threshold,
                            silence_s=getattr(settings, f"{prefix}_min_silence_s", SILENCE_S),
                            max_s=getattr(settings, f"{prefix}_max_segment_s", MAX_S))
        segmenter.feed(mono, rate)

    def _queue(self, source: str, segment: Segment, capture: str = "", name: str = "") -> None:
        if self._stopped.is_set():
            return
        segment.capture = capture
        segment.capture_name = name
        segment.capture_generation = self._cut_generations.get(capture or source, 0)
        if source == MIC:
            segment.mic_generation = self._cut_mic_generation
        if not self._current_capture(source, segment.capture_generation, capture):
            return
        key = capture or source
        self._seen.setdefault(key, {"seconds": 0.0, "peak": 0.0, "sentences": 0})["sentences"] += 1
        self._sentences.put((0 if source == MIC else 1, next(self._order), source, segment))

    # ---- hear: sentence -> text ----------------------------------------------------------

    def _current_capture(self, source: str, generation: int, capture: str = "") -> bool:
        if source == MIC:
            return (self.backend.settings.mic_on
                    and generation == getattr(self.backend, "mic_generation", 0))
        if capture:
            getter = getattr(self.backend, "monitor_generation", None)
            return getter is None or getter(capture) == generation
        getter = getattr(self.backend, "speaker_generation", None)
        return getter is None or getter() == generation

    def _line_active(self, line: Utterance) -> bool:
        if line.source == MIC:
            return self._current_capture(MIC, line.mic_generation)
        return self._current_capture(line.source, line.capture_generation, line.capture)

    def _engine(self):
        name = getattr(self.backend.settings, "hearing", "") or services.default_service()
        if name not in self._engines and (name in services.SERVICES or services.is_custom(name)):
            self._engines[name] = CloudHearing(name)
        engine = self._engines.get(name) or self._engines["local"]
        self._missing = ""
        if not getattr(engine, "available", lambda: True)():
            # hear on this PC instead, and say what the chosen service lacks
            self._missing = getattr(engine, "missing", lambda: "the hearing service is not set up")()
            engine = self._engines["local"]
        return engine

    def _problem(self, error: Exception) -> str:
        """Why nothing is heard. If the online service was skipped for its missing key, say
        that too: on a PC without the local model it is the thing to fix."""
        return f"{self._missing}, and {error}" if self._missing else str(error)

    def _hear_loop(self) -> None:
        settings = self.backend.settings
        if settings.mic_on or settings.subtitles_on:
            try:
                self._status("Loading the speech model…")
                self._engine().load()
                self._status("Listening")
            except SttError as error:
                self._status(self._problem(error))
        while True:
            _, _, source, segment = self._sentences.get()
            if source is None:
                for engine in self._engines.values():
                    if hasattr(engine, "close"):
                        engine.close()
                return
            if source == RELEASE:
                local = self._engines.get("local")
                forced = bool(segment)
                if ((self.backend.settings.hearing != "local" or forced) and local is not None
                        and hasattr(local, "close") and local.close()):
                    log.info("released local hearing weights")
                continue
            try:
                self.hear(source, segment)
            except Exception as error:
                log.exception("hearing a %s sentence failed", source)
                self._status(f"the speech engine failed: {error}")

    def hear(self, source: str, segment: Segment) -> None:
        if not self._current_capture(source, segment.capture_generation, segment.capture):
            return
        settings = self.backend.settings
        waited = self._clock() - segment.speech_end
        if waited > STALE_S:
            log.info("dropped a %s sentence that waited %.1f s", source, waited)
            if source == MIC:
                self._typing("typing_cancelled")
            return
        languages = settings.spoken_languages(source == MIC)
        lang = languages[0] if len(languages) == 1 and languages[0] != AUTO else None
        prefer = tuple(code for code in languages if code != AUTO)
        if not prefer:
            prefer = tuple(dict.fromkeys(code for code in
                           (self.backend.last_heard, *settings.spoken_languages(True)) if code))
        engine = self._engine()
        recognition_started = self._clock()
        fallback_used = False
        try:
            heard = engine.transcribe(segment.samples, lang, prefer=prefer)
        except SttError as error:
            if engine is not self._engines.get("local") and "local" in self._engines:
                local_eng = self._engines["local"]
                if getattr(local_eng, "available", lambda: True)():
                    log.warning("hearing failed on cloud, falling back to local: %s", error)
                    try:
                        heard = local_eng.transcribe(segment.samples, lang, prefer=prefer)
                        fallback_used = True
                        self._request_switch("hearing", getattr(settings, "hearing", ""), str(error))
                    except SttError as local_error:
                        self._status(self._problem(local_error))
                        if source == MIC:
                            self._typing("typing_cancelled")
                        return
                else:
                    self._status(self._problem(error))
                    if source == MIC:
                        self._typing("typing_cancelled")
                    return
            else:
                self._status(self._problem(error))
                if source == MIC:
                    self._typing("typing_cancelled")
                return
        recognition_elapsed = self._clock() - recognition_started
        if not self._current_capture(source, segment.capture_generation, segment.capture):
            return
        if engine is self._engines.get("local") and getattr(settings, "hearing", "") != "local":
            self._request_switch("hearing", getattr(settings, "hearing", ""), self._missing)
        if (not fallback_used and engine is not self._engines.get("local")
                and self.backend.settings.hearing != "local"):
            # The online engine works again: do not keep the fallback model resident.
            local = self._engines.get("local")
            if local is not None and hasattr(local, "close") and local.close():
                log.info("released local hearing weights")
        log.info("hearing source=%s wait_ms=%d recognition_ms=%d", source, waited * 1000,
                 recognition_elapsed * 1000)
        self._status("Listening")
        text = heard.text.strip()
        log.info("%s (%.1f s of sound, %s): %s", source, len(segment.samples) / 16000,
                 heard.lang, text or "(nothing)")
        if not text or not re.search(r"\w", text):
            log.info("rejected %s sentence: the engine wrote no words", source)
            if source == MIC:
                self._typing("typing_cancelled")
            return
        expression = is_expression(text)
        if expression and not getattr(settings, "capture_expressions", False):
            log.info("ignored %s expression: %s", source, text[:120])
            if source == MIC:
                self._typing("typing_cancelled")
            return
        if not expression and source == SPEAKER and heard.lang not in LANGS:
            self._announce(heard.lang, segment)
            return
        explicit = AUTO not in languages and not expression
        if explicit:
            # Confident speech in an unselected supported language is announced, not translated.
            if (source == SPEAKER and heard.lang in LANGS and heard.lang not in languages
                    and heard.certainty >= SURE and text_in_language(text, heard.lang)):
                self._announce(heard.lang, segment)
                return
            problem = source_script_problem(text, languages)
            if problem and lang is None and self._clock() - recognition_started < SOURCE_RETRY_BUDGET_S:
                # Auto-detection returned an unselected script on a multi-language selection:
                # ask again while forcing each selected language, then keep the valid answer.
                order = list(dict.fromkeys(
                    ([heard.lang] if heard.lang in languages else []) + list(prefer)))
                for code in order:
                    if self._clock() - recognition_started >= SOURCE_RETRY_BUDGET_S:
                        break
                    try:
                        candidate = engine.transcribe(segment.samples, code, prefer=prefer)
                    except SttError as error:
                        log.info("retry %s sentence as %s failed: %s", source, code, error)
                        continue
                    candidate_text = candidate.text.strip()
                    if candidate_text and source_script_ok(candidate_text, languages):
                        log.info("recovered %s sentence as %s (engine first said %s): %s",
                                 source, code, heard.lang, candidate_text[:200])
                        heard, text, problem = candidate, candidate_text, ""
                        break
            if problem:
                log.info("rejected %s sentence in %s (configured: %s), it contains %s: %s",
                         source, heard.lang, ",".join(languages), problem, text[:200])
                if source == MIC:
                    self._typing("typing_cancelled")
                return
        if explicit and heard.lang not in languages:
            # The engine gives one label to the whole line. A mixed line can be written in
            # more than one configured language, and its label is often the loud English
            # part. Keep it when the writing itself shows a configured language; keep
            # dropping a genuinely unrelated language.
            shown = written_language(text, languages) if len(languages) > 1 else ""
            if not shown or not is_mixed_script(text):
                log.info("rejected %s sentence in %s (configured: %s): %s", source, heard.lang,
                         ",".join(languages), text[:200])
                if source == MIC:
                    self._typing("typing_cancelled")
                return
            log.info("kept mixed %s sentence as %s (engine said %s)", source, shown, heard.lang)
            heard = dataclasses.replace(heard, lang=shown)
        if source == SPEAKER:
            if self._is_repeat(text, segment.capture or SPEAKER):
                return
            if heard.lang in LANGS and not expression:
                self.backend.last_heard = heard.lang
            target = settings.panel_languages()[0]
        else:
            target = self.backend.speech_target_lang()
        line = Utterance(id=next(self._ids), source=source, original=text,
                         mic_generation=segment.mic_generation,
                         capture=segment.capture, capture_generation=segment.capture_generation,
                         capture_name=segment.capture_name,
                         src_lang="" if expression else heard.lang,
                         dst_lang="" if expression else target,
                         panel_targets=() if expression else tuple(settings.panel_languages()),
                         chatbox_targets=(() if expression else tuple(
                             settings.chatbox_languages(self.backend.last_heard)))
                         if source == MIC else ())
        if self._stopped.is_set():
            return
        # Chatbox eligibility is fixed when the line is queued: a player's line that is a
        # subtitle only now must never reach the chatbox because the toggle was turned on later.
        display_only = source == SPEAKER and not settings.chatbox_speaker
        pool = self._mic_pool if source == MIC else self._pool
        if pool is not None:
            slot = self._finish_slots[source]
            if not slot.acquire(blocking=False):
                self._skip_translation(line, segment, "Translation skipped to keep up with live speech")
                return
            try:
                if display_only:
                    self._display_only_since[line.id] = self._clock()
                self.backend.utterance.emit(line)          # shown at once, as "translating…"
                future = pool.submit(self._finish_safely, line, segment, recognition_elapsed)
            except Exception:
                self._display_only_since.pop(line.id, None)
                slot.release()
                raise
            def completed(done):
                slot.release()
                if done.cancelled():
                    self._display_only_since.pop(line.id, None)
                    self._skip_translation(line, segment, "Translation cancelled")
            future.add_done_callback(completed)
        else:
            if display_only:
                self._display_only_since[line.id] = self._clock()
            try:
                self.backend.utterance.emit(line)
                self.finish(line, segment)
            finally:
                self._display_only_since.pop(line.id, None)

    def _announce(self, lang: str, segment: Segment) -> None:
        """Someone speaks a language outside the selected source languages (the hearing
        engine was at least 80% sure): the window only says so, e.g. "【Speaking Spanish】".
        Said once per while, not for every sentence, and "the language heard last" stays
        as it was."""
        stream = segment.capture or SPEAKER
        last, when = self._announced.get(stream, ("", 0.0))
        if lang == last and self._clock() - when < ANNOUNCE_S:
            return
        self._announced[stream] = (lang, self._clock())
        self.backend.utterance.emit(Utterance(
            id=next(self._ids), source=SPEAKER, src_lang=lang, final=True,
            capture=segment.capture, capture_name=segment.capture_name,
            capture_generation=segment.capture_generation,
            latency_ms=int((self._clock() - segment.speech_end) * 1000)))

    def _is_repeat(self, text: str, stream: str = SPEAKER) -> bool:
        key = "".join(ch for ch in text.lower() if ch.isalnum())
        last, when = self._last_line.get(stream, ("", 0.0))
        self._last_line[stream] = (key, self._clock())
        repeat = bool(key) and key == last and self._clock() - when < REPEAT_S
        # Music loops short phrases; a real player may repeat a long sentence ("I said ...").
        # Suppressing that loses a whole legitimate line, so only short loops are dropped.
        if repeat and len(key) <= REPEAT_MAX_CHARS:
            log.info("dropped a repeated short line: %s", text[:120])
            return True
        return False

    # ---- finish: text -> translation -> window / chatbox ---------------------------------

    def _skip_translation(self, line: Utterance, segment: Segment, note: str) -> None:
        if line.source == MIC:
            self._typing("typing_cancelled")
        log.info("%s line %d skipped after %d ms since speech ended: %s", line.source, line.id,
                 (self._clock() - segment.speech_end) * 1000, note)
        self.backend.utterance.emit(dataclasses.replace(
            line, final=True, note=note, latency_ms=int((self._clock() - segment.speech_end) * 1000)))

    def _finish_safely(self, line: Utterance, segment: Segment, recognition_elapsed: float = 0.0) -> None:
        queued_at = self._display_only_since.get(line.id)
        try:
            if self._stopped.is_set():
                self._skip_translation(line, segment, "Translation cancelled")
                return
            # A player's display-only subtitle gets its own 10 s after recognition, so slow
            # cloud recognition does not throw away a line that is still worth reading.
            # Microphone lines count the 10 s queue wait before and after recognition,
            # excluding the time spent recognizing the line itself. Speaker lines eligible
            # for the chatbox when queued keep the end-to-end limit from when the person
            # stopped talking.
            if queued_at is not None:
                waited = self._clock() - queued_at
            elif line.source == MIC:
                waited = self._clock() - segment.speech_end - recognition_elapsed
            else:
                waited = self._clock() - segment.speech_end
            if waited > STALE_S:
                self._skip_translation(line, segment, "Translation skipped after waiting too long")
                return
            self.finish(line, segment)
        except Exception:
            log.exception("finishing a line failed")
            self._skip_translation(line, segment, "Translation failed")
        finally:
            self._display_only_since.pop(line.id, None)

    def finish(self, line: Utterance, segment: Segment) -> None:
        display_only = line.id in self._display_only_since
        if self._stopped.is_set() or not self._line_active(line):
            self._skip_translation(line, segment, "Translation cancelled")
            return
        started = self._clock()
        line = dataclasses.replace(line, final=True)    # a copy: the window holds the first one
        if is_expression(line.original):
            self._finish_expression(line, segment, display_only)
            return
        def show_progress(translations):
            ready = tuple((code, translations[code]) for code in line.panel_targets if translations.get(code))
            if (ready and not self._stopped.is_set()
                    and self._line_active(line)):
                self.backend.utterance.emit(dataclasses.replace(
                    line, final=False, panel_translations=ready,
                    latency_ms=int((self._clock() - segment.speech_end) * 1000)))

        translations, errors = translate_targets(
            self._translator, line.original, (*line.panel_targets, line.dst_lang, *line.chatbox_targets),
            line.src_lang if line.src_lang in LANGS else "", heard=True, on_result=show_progress)
        if self._stopped.is_set() or not self._line_active(line):
            self._skip_translation(line, segment, "Translation cancelled")
            return
        line.translation = translations.get(line.dst_lang, "")
        if line.dst_lang == line.src_lang and line.translation == line.original:
            line.translation = ""
        line.panel_translations = tuple((code, translations.get(code, "")) for code in line.panel_targets)
        line.chatbox_translations = tuple((code, translations.get(code, "")) for code in line.chatbox_targets)
        for code, error in errors.items():
            label = "not translated" if code == line.dst_lang else f"not translated ({code})"
            line.note = ", ".join(filter(None, [line.note, f"{label}: {error}"]))
            if isinstance(error, TranslateError):
                tell = getattr(self.backend, "switch_prompt_requested", None)
                if tell is not None and hasattr(tell, "emit"):
                    tell.emit("translating", getattr(self.backend.settings, "translating", ""), str(error))
        if not line.translation:
            line.dst_lang = line.src_lang
        line.latency_ms = int((self._clock() - segment.speech_end) * 1000)
        log.info("translation line=%d targets=%d duration_ms=%d", line.id, len(translations),
                 (self._clock() - started) * 1000)
        log.info("%s line %d done in %d ms: %s %s", line.source, line.id, line.latency_ms,
                 line.translation or "(no translation)", line.note)
        send = line.source == MIC or (
            line.source == SPEAKER and not display_only and self.backend.settings.chatbox_speaker)
        if send and hasattr(self.backend, "send_to_chatbox"):
            self.backend.send_to_chatbox(line)           # it shows the line again, with "sent"
        else:
            self.backend.utterance.emit(line)

    def _finish_expression(self, line: Utterance, segment: Segment, display_only: bool) -> None:
        """Keep a standalone expression without calling a model. The subtitle shows the
        original expression; the chatbox sends it once when this line is eligible for the
        chatbox. Translation targets and language labels are cleared because an expression
        is not translated."""
        line = dataclasses.replace(
            line, final=True, translation="", panel_translations=(),
            chatbox_translations=(), panel_targets=(), src_lang="", dst_lang="",
            latency_ms=int((self._clock() - segment.speech_end) * 1000))
        log.info("%s expression line=%d kept: %s", line.source, line.id, line.original[:120])
        send = line.source == MIC or (
            line.source == SPEAKER and not display_only and self.backend.settings.chatbox_speaker)
        if send and hasattr(self.backend, "send_to_chatbox"):
            self.backend.send_to_chatbox(line)
        else:
            self.backend.utterance.emit(line)
