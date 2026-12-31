"""Speech to text: one sentence of 16 kHz sound in, text and its language out.

Two kinds of engine with the same interface, picked in Settings → Models:
  LocalWhisper   Whisper large-v3-turbo on this PC's GPU (2.4 GB of GPU memory, no limits)
  CloudHearing   an online service (engine/services.py): Custom domain, OpenAI,
                 Gemini, Qwen, OpenRouter, or any OpenAI-compatible address
In the benchmark Whisper heard 94-96% right on a clean mic and 87-96% with music behind the voice.

Language focus. With a language given, the model is held to it unless Whisper confidently
detects another language first: a forced language token would translate that speech into the
selected language and hide it from the source-language filters. Without one ("They speak:
Auto-detect") the engines focus on the program's own languages: a language outside them is
believed only when the model is at least 80% sure. Otherwise the sentence is taken as the main
language that fits best. That stops noise and half-heard words from turning into Spanish or
French lines in a Chinese room. A line that already contains Chinese characters keeps the
English words it was heard with: asking again as Chinese would rewrite them.
"""
from __future__ import annotations

import base64
import io
import json
import logging
import math
import os
import re
import sys
import threading
import time
import types
import unicodedata
import wave
from dataclasses import dataclass, field

import numpy as np

from . import gpu_budget, local_model, services

log = logging.getLogger(__name__)

RATE = 16000
MAIN_LANGS = ("en", "zh", "yue", "vi", "ja", "ko", "ar", "hu", "th")
CHINESE = ("zh", "yue")
SURE = 0.8                # a language outside MAIN_LANGS is only believed at this certainty
ASK_AGAIN = ("en", "zh", "vi", "ja", "ko")  # Default retries; additional selected languages go first.
LANGUAGE_NAMES = {"english": "en", "chinese": "zh", "mandarin": "zh", "cantonese": "yue",
              "yue chinese": "yue", "vietnamese": "vi", "japanese": "ja", "korean": "ko",
              "spanish": "es", "french": "fr", "german": "de", "russian": "ru", "thai": "th",
              "indonesian": "id", "portuguese": "pt", "italian": "it", "arabic": "ar",
              "hindi": "hi", "malay": "ms", "tagalog": "tl", "turkish": "tr", "dutch": "nl",
              "polish": "pl", "ukrainian": "uk", "hungarian": "hu"}
BELIEVED_S = 60.0         # a language believed this recently is accepted again without asking
SPECULATIVE_BUDGET_S = 10.0  # no extra language retries once recognition has taken this long
PHANTOMS = ("hãy subscribe cho kênh", "ghiền mì gõ", "đừng quên đăng ký kênh",
            "cảm ơn các bạn đã theo dõi", "thanks for watching", "thank you for watching",
            "please subscribe", "subtitles by", "amara.org",
            "请不吝点赞", "明镜与点点", "字幕由", "字幕by", "谢谢观看", "感谢观看", "謝謝觀看",
            "ご視聴ありがとうございました", "시청해 주셔서 감사합니다")
# Lines that are a video sign-off but can also be said for real. These only count as made up
# when the whole line is the phrase ("谢谢观看" or "Thanks for watching!"), not when a
# legitimate reply contains it ("谢谢观看我的直播，大家晚安" / "Thanks for watching my stream").
PHANTOM_WHOLE = frozenset(("thanks for watching", "thank you for watching", "please subscribe",
                           "subtitles by", "请不吝点赞", "明镜与点点", "谢谢观看", "感谢观看",
                           "謝謝觀看"))
# Phrases so specific that finding them anywhere is enough (channel sign-offs, subtitle tags).
PHANTOM_ANYWHERE = tuple(phrase for phrase in PHANTOMS if phrase not in PHANTOM_WHOLE)

# Languages with a script of their own: text claimed to be in one must be written in it.
SCRIPTS = {"ja": ((0x3040, 0x30FF), (0xFF66, 0xFF9F), (0x4E00, 0x9FFF),
                  (0x3400, 0x4DBF), (0xF900, 0xFAFF)),
           "ko": ((0xAC00, 0xD7AF), (0x1100, 0x11FF), (0x3130, 0x318F)),
           "ru": ((0x0400, 0x04FF),), "uk": ((0x0400, 0x04FF),), "th": ((0x0E00, 0x0E7F),),
           "ar": ((0x0600, 0x06FF),), "hi": ((0x0900, 0x097F),)}
# Words only Cantonese writes. Whisper can't tell Cantonese from Mandarin by sound (it calls
# both "zh", and usually writes Cantonese speech as standard Chinese), but when it does keep
# these, the speaker is Cantonese.
CANTONESE_MARKS = set("嘅咗唔冇喺佢哋嚟啲嗰噉乜嘢睇攞揾搵諗瞓㗎喎啩")


class SttError(Exception):
    """No text right now; the message says why in plain words."""


@dataclass
class Heard:
    text: str = ""
    lang: str = ""            # ISO language code (including yue for Cantonese)
    certainty: float = field(default=1.0, compare=False, repr=False)  # 0..1 when engine knows


def looks_cantonese(text: str) -> bool:
    return sum(ch in CANTONESE_MARKS for ch in text) >= 2


def in_own_script(text: str, lang: str) -> bool:
    """False when `lang` has a script of its own and under half of the letters are in it.
    Languages written in Latin letters can't be checked this way and pass."""
    ranges = SCRIPTS.get(lang)
    if not ranges:
        return True
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return True
    own = sum(any(low <= ord(ch) <= high for low, high in ranges) for ch in letters)
    return own * 2 >= len(letters)


HAN = ((0x4E00, 0x9FFF), (0x3400, 0x4DBF), (0xF900, 0xFAFF))
KANA = ((0x3040, 0x30FF),)
VIETNAMESE = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")
HUNGARIAN = set("áéíóöúüőű")


def guess_language(text: str) -> str:
    """The language from the writing alone, for services that don't say which one they heard.
    Latin letters can only be told apart for Vietnamese (its own marks); the rest is English."""
    letters = [ch for ch in text.lower() if ch.isalpha()]
    if not letters:
        return ""

    def share(ranges) -> float:
        return sum(any(low <= ord(ch) <= high for low, high in ranges) for ch in letters) / len(letters)
    if share(KANA) > 0.1:
        return "ja"
    if share(HAN) >= 0.5:
        return "yue" if looks_cantonese(text) else "zh"
    for lang in ("ko", "ru", "th", "ar", "hi"):
        if share(SCRIPTS[lang]) >= 0.5:
            return lang
    if sum(ch in VIETNAMESE for ch in letters) * 20 >= len(letters):
        return "vi"
    if any(ch in HUNGARIAN for ch in letters):
        return "hu"
    return "en"


def mostly_chinese(text: str) -> bool:
    """At least half of the letters are Chinese characters."""
    letters = [ch for ch in text if ch.isalpha()]
    return bool(letters) and sum(any(low <= ord(ch) <= high for low, high in HAN) for ch in letters) * 2 >= len(letters)


def has_han(text: str) -> bool:
    """At least one Chinese character: the line is mixed, not purely another language."""
    return any(any(low <= ord(ch) <= high for low, high in HAN) for ch in text)


def has_kana(text: str) -> bool:
    """At least one Japanese kana character: the line is not the selected language."""
    return any(any(low <= ord(ch) <= high for low, high in KANA) for ch in text)


def is_mixed_script(text: str) -> bool:
    """True when the line is written in more than one script (Chinese + Latin letters, for
    example). That is what makes a single engine language label unsafe to filter on."""
    groups = set()
    for ch in text:
        script = letter_script(ch)
        if script:
            groups.add("cjk" if script in ("han", "kana") else script)
    return len(groups) > 1


SCRIPT_RANGES = {
    "han": HAN,
    "kana": KANA + ((0xFF66, 0xFF9F),),
    "hangul": SCRIPTS["ko"],
    "cyrillic": SCRIPTS["ru"],
    "thai": SCRIPTS["th"],
    "arabic": SCRIPTS["ar"],
    "devanagari": SCRIPTS["hi"],
}
SCRIPT_NAMES = {
    "han": "Chinese characters", "kana": "Japanese kana", "hangul": "Korean Hangul",
    "cyrillic": "Cyrillic", "thai": "Thai", "arabic": "Arabic",
    "devanagari": "Devanagari", "latin": "Latin", "other": "another script",
}
# Which writing each language uses. Latin is shared by English, Vietnamese and Hungarian;
# a short Latin name is tolerated inside a sentence written in another selected language.
LANGUAGE_SCRIPTS = {
    "en": frozenset({"latin"}), "vi": frozenset({"latin"}), "hu": frozenset({"latin"}),
    "zh": frozenset({"han"}), "yue": frozenset({"han"}),
    "ja": frozenset({"han", "kana"}),
    "ko": frozenset({"hangul", "han"}),
    "ar": frozenset({"arabic"}), "th": frozenset({"thai"}),
    "ru": frozenset({"cyrillic"}), "uk": frozenset({"cyrillic"}),
    "hi": frozenset({"devanagari"}),
}
_HANGUL_RUN = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]+")
_QUOTED_SPAN = re.compile(
    r'"[^"\n]{0,40}"|“[^”\n]{0,40}”|«[^»\n]{0,40}»|‘[^’\n]{0,40}’|'
    r"'[^'\n]{0,40}'")


def letter_script(ch: str) -> str:
    """The writing system of one letter: Latin, Han, kana, Hangul, ...; "" otherwise."""
    if not ch.isalpha():
        return ""
    code = ord(ch)
    for name, ranges in SCRIPT_RANGES.items():
        if any(low <= code <= high for low, high in ranges):
            return name
    if unicodedata.name(ch, "").startswith("LATIN"):
        return "latin"
    return "other"


def scripts_in(text: str) -> set[str]:
    return {script for ch in text if (script := letter_script(ch))}


def source_script_problem(text: str, languages) -> str:
    """The unselected script(s) present in `text`, or "" when the writing fits the selection.
    Auto-detect is never restricted. Latin names stay allowed inside a selected non-Latin
    sentence; every other unselected script is rejected, regardless of engine label."""
    if "auto" in languages or not text:
        return ""
    allowed: set[str] = set()
    for code in languages:
        allowed |= LANGUAGE_SCRIPTS.get(code, frozenset())
    if not allowed:
        return ""
    used = scripts_in(text)
    bad = used - allowed
    if not bad:
        return ""
    if bad == {"latin"} and (used & allowed):
        return ""
    return ", ".join(SCRIPT_NAMES.get(name, name) for name in sorted(bad))


def source_script_ok(text: str, languages) -> bool:
    return not source_script_problem(text, languages)


def text_in_language(text: str, code: str) -> bool:
    """True when the letters are written in `code`'s own writing (no other script mixed in)."""
    used = scripts_in(text)
    allowed = LANGUAGE_SCRIPTS.get(code, frozenset())
    return bool(used) and used <= allowed


def disallowed_script_problem(text: str, target: str, source: str = "") -> str:
    """A script that cannot belong to `target`, or "" when the output fits the target language.
    Latin names stay allowed inside a non-Latin target; quoted foreign words stay allowed;
    Korean proper names in Vietnamese are allowed only when Korean is the source."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return ""
    checked = _QUOTED_SPAN.sub(" ", text)
    used = scripts_in(checked)
    if not used:
        return ""
    if target in ("en", "vi", "hu"):
        bad = used - {"latin"}
        if not bad:
            return ""
        if target == "vi" and source == "ko" and used == {"latin", "hangul"}:
            runs = _HANGUL_RUN.findall(checked)
            latin = sum(letter_script(ch) == "latin" for ch in checked if ch.isalpha())
            if len(runs) == 1 and len(runs[0]) <= 4 and latin >= 3:
                return ""
        return ", ".join(SCRIPT_NAMES.get(name, name) for name in sorted(bad))
    allowed = set(LANGUAGE_SCRIPTS.get(target, frozenset())) | {"latin"}
    bad = used - allowed
    if bad:
        return ", ".join(SCRIPT_NAMES.get(name, name) for name in sorted(bad))
    return ""


_PAREN_LATIN = re.compile(r"\(\s*[A-Za-z][A-Za-z0-9'’_-]*\s*\)")


def target_script_problem(text: str, target: str, source: str = "") -> str:
    """Output script check for every target language; quoted foreign words and parenthetical
    English words are ignored."""
    bad = disallowed_script_problem(text, target, source)
    if bad:
        return bad
    if target in ("en", "vi", "hu"):
        return ""
    checked = _PAREN_LATIN.sub(" ", _QUOTED_SPAN.sub(" ", text))
    letters = [ch for ch in checked if ch.isalpha()]
    if not letters:
        return ""
    allowed = LANGUAGE_SCRIPTS.get(target, frozenset())
    own = sum(letter_script(ch) in allowed for ch in letters)
    if own * 2 < len(letters):
        return "the model did not use the requested language"
    return ""


def written_language(text: str, languages) -> str:
    """Which configured language the writing itself shows, for a line the engine gave one
    label to. A mixed line can contain Chinese and English at once; its single label (often
    "en" when the English words are loud) must not throw the Chinese half away. Returns ""
    when nothing configured is written here (an unrelated language or plain noise)."""
    letters = [ch for ch in text if ch.isalpha()]
    if not letters:
        return ""
    count = len(letters)

    def share(predicate) -> float:
        return sum(predicate(ch) for ch in letters) / count

    evidence = {}
    han = sum(any(low <= ord(ch) <= high for low, high in HAN) for ch in letters)
    if han >= 2 and han / count >= 0.05:
        evidence["zh"] = han / count
        if looks_cantonese(text):
            evidence["yue"] = han / count
    kana = share(lambda ch: any(low <= ord(ch) <= high for low, high in KANA))
    if kana >= 0.05:
        evidence["ja"] = kana
    hangul = share(lambda ch: 0xAC00 <= ord(ch) <= 0xD7AF or 0x1100 <= ord(ch) <= 0x11FF)
    if hangul >= 0.05:
        evidence["ko"] = hangul
    marks = sum(ch in VIETNAMESE for ch in letters)
    if marks >= 2 and marks / count >= 0.03:
        evidence["vi"] = marks / count
    thai = share(lambda ch: 0x0E00 <= ord(ch) <= 0x0E7F)
    if thai >= 0.05:
        evidence["th"] = thai
    arabic = share(lambda ch: any(low <= ord(ch) <= high for low, high in SCRIPTS["ar"]))
    if arabic >= 0.05:
        evidence["ar"] = arabic
    latin = share(lambda ch: "a" <= ch.lower() <= "z")
    if latin >= 0.5:
        evidence["en"] = latin
        if "hu" in languages and sum(ch in "őű" for ch in text.lower()) >= 2:
            evidence["hu"] = latin
    allowed = {"zh": evidence.get("zh", 0), "yue": evidence.get("yue", 0),
               "en": evidence.get("en", 0), "hu": evidence.get("hu", 0),
               "vi": evidence.get("vi", 0), "ja": evidence.get("ja", 0),
               "ko": evidence.get("ko", 0), "ar": evidence.get("ar", 0),
               "th": evidence.get("th", 0)}
    present = [code for code in languages if code in allowed and allowed[code] > 0]
    return max(present, key=lambda code: allowed[code]) if present else ""


def language_code(found: str, text: str) -> str:
    """A service's language answer ("chinese", "zh", "Cantonese", "") as a code."""
    found = found.strip().lower()
    if found in LANGUAGE_NAMES:
        return LANGUAGE_NAMES[found]
    if 2 <= len(found) <= 3 and found.isalpha():
        return found
    return guess_language(text)


def _plain(text: str) -> str:
    """Letters and digits only, so punctuation and spacing don't matter."""
    return "".join(ch for ch in text.lower() if ch.isalnum())


def phantom_phrase(text: str) -> str:
    """The made-up video sign-off in `text`, or "". A whole-line match for phrases people
    also say for real, so a legitimate sentence that contains one is not thrown away."""
    plain = _plain(text)
    if not plain:
        return ""
    for phrase in sorted(PHANTOM_ANYWHERE, key=len, reverse=True):
        if _plain(phrase) in plain:
            return phrase
    rest, matched = plain, []
    for phrase in sorted(PHANTOM_WHOLE, key=len, reverse=True):
        part = _plain(phrase)
        if part and part in rest:
            rest = rest.replace(part, "", 1)
            matched.append(phrase)
    if matched and len(rest) <= 2:     # the line was the sign-off, plus punctuation
        return matched[0]
    return ""


def is_phantom(text: str) -> bool:
    """Lines Whisper is known to make up over music or unclear sound: video sign-offs it
    saw too often in training. Only a sign-off line counts, not a real reply that mentions one."""
    return bool(phantom_phrase(text))


def tidy(text: str, lang: str) -> Heard:
    """Drops known made-up lines. Whisper writes Chinese in traditional or simplified
    characters at random: Mandarin is shown simplified, Cantonese the Hong Kong way
    (traditional)."""
    phrase = phantom_phrase(text)
    if phrase:
        log.info("dropped a known made-up line (%s): %s", phrase, " ".join(text.split())[:200])
        return Heard("", lang)
    if lang == "zh" and looks_cantonese(text):
        lang = "yue"
    if lang not in CHINESE:
        return Heard(text, lang)
    try:
        import zhconv
    except ImportError:
        return Heard(text, lang)
    return Heard(zhconv.convert(text, "zh-cn" if lang == "zh" else "zh-hk"), lang)


_gpu_dll_handles: dict[str, object] = {}
_gpu_dll_lock = threading.Lock()


def _add_gpu_libraries() -> None:
    """faster-whisper needs NVIDIA's cuBLAS, from wherever this copy has it
    (engine/local_model.py)."""
    with _gpu_dll_lock:
        folders = local_model.gpu_folders()
        for folder in folders:
            if folder not in _gpu_dll_handles and hasattr(os, "add_dll_directory"):
                # Keep the handle alive: disposing it removes the DLL search directory.
                _gpu_dll_handles[folder] = os.add_dll_directory(folder)
        if folders:       # some native runtimes also load libraries by name through PATH
            paths = os.environ.get("PATH", "").split(os.pathsep)
            known = {os.path.normcase(path) for path in paths}
            added = [folder for folder in folders if os.path.normcase(folder) not in known]
            os.environ["PATH"] = os.pathsep.join(added + paths)


def whisper_class():
    """faster-whisper's model class. The program file leaves PyAV out (65 MB that only reads
    sound files; sentences arrive here as samples), but faster-whisper imports it by name."""
    try:
        import av  # noqa: F401
    except ImportError:
        sys.modules["av"] = types.ModuleType("av")
    from faster_whisper import WhisperModel
    return WhisperModel


class LocalWhisper:
    name = "local"

    def __init__(self, model: str = "large-v3-turbo"):
        self._model_id = model
        self._model = None
        self._force_cpu = False
        self._device_used = ""

    def _device(self) -> str:
        """GPU when this PC has one with memory left over for the game; the CPU otherwise.
        Every faster-whisper model shares this rule, so a busy GPU slows one down instead of
        breaking the other."""
        if self._force_cpu:
            return "cpu"
        try:
            import ctranslate2
            device, reason = gpu_budget.select_device(ctranslate2, self._model_id, role="hearing")
        except Exception as error:
            device, reason = "cpu", f"CUDA could not be checked: {error}"
        if device != "cuda":
            logging.getLogger(__name__).info("local hearing model=%s device=cpu reason=%s",
                                             self._model_id, reason)
        return device

    def _options(self, device: str) -> dict:
        from .runtime import cpu_threads
        options = (dict(device="cuda", compute_type="float16") if device == "cuda"
                   else dict(device="cpu", compute_type="int8"))
        # CUDA still performs feature preparation on the host. Cap both backends.
        options.update(cpu_threads=cpu_threads(), num_workers=1)
        return options

    def load(self) -> None:
        if self._model is not None:
            return
        problem = local_model.missing(self._model_id)
        if problem:
            raise SttError(problem)
        vietnamese = self._model_id == "phowhisper-small"
        try:
            device = self._device()
            if local_model.ready(model=self._model_id):
                source = str(local_model.model_folder(self._model_id))     # the program's own download
            else:
                import huggingface_hub.file_download as download
                # Without Windows developer mode the model cache can't use file links, and the
                # library's own check for that is not thread-safe: always copy instead.
                download.are_symlinks_supported = lambda cache_dir=None: False
                source = self._model_id                            # faster-whisper fetches it
            self._model = self._build(source, device, vietnamese)
        except Exception as error:
            raise SttError(f"the speech model could not be loaded: {error}") from error

    def _build(self, source: str, device: str, vietnamese: bool):
        """Load on the chosen device; a GPU that cannot take it falls back to the CPU once."""
        if device == "cuda":
            _add_gpu_libraries()
        language = "vi" if vietnamese else "en"
        try:
            model = whisper_class()(source, **self._options(device))
            # the first run on a GPU is slow (2 s instead of 0.6 s): spend it on silence now
            list(model.transcribe(np.zeros(RATE, dtype="float32"), language=language, beam_size=1)[0])
            self._device_used = device
            return model
        except Exception as error:
            if device != "cuda":
                raise
            logging.getLogger(__name__).warning(
                "local hearing model=%s could not use the GPU (%s); using the CPU", self._model_id, error)
            self._force_cpu = True
            model = whisper_class()(source, **self._options("cpu"))
            list(model.transcribe(np.zeros(RATE, dtype="float32"), language=language, beam_size=1)[0])
            self._device_used = "cpu"
            return model

    def close(self) -> None:
        """Free the loaded weights and any CUDA/CPU worker threads. The next use reloads."""
        self._model = None
        self._device_used = ""

    @staticmethod
    def _cuda_error(error: Exception) -> bool:
        text = str(error).lower()
        return any(part in text for part in ("cuda", "cublas", "cudnn", "out of memory", "out_of_memory"))

    def transcribe(self, samples: np.ndarray, lang: str | None, prefer: tuple = ()) -> Heard:
        vietnamese = self._model_id == "phowhisper-small"
        if vietnamese and lang not in (None, "vi"):
            raise SttError("PhoWhisper supports Vietnamese; choose Whisper turbo for other languages")
        self.load()
        try:
            try:
                return self._transcribe_once(samples, lang, prefer, vietnamese)
            except SttError:
                raise
            except Exception as error:
                if self._device_used != "cuda" or not self._cuda_error(error):
                    raise
                # A transient CUDA/OOM failure must not leave hearing broken until restart.
                logging.getLogger(__name__).warning(
                    "local hearing model=%s GPU inference failed (%s); reloading on CPU",
                    self._model_id, error)
                self._force_cpu = True
                self.close()
                self.load()
                return self._transcribe_once(samples, lang, prefer, vietnamese)
        except SttError:
            raise
        except Exception as error:
            raise SttError(f"the speech model failed: {error}") from error

    def _detect_language(self, samples: np.ndarray) -> tuple[str, float] | None:
        """Ask the loaded Whisper model what language it hears before a forced decode.
        A forced language token makes Whisper translate/rewrite speech from another
        language into the selected one, hiding unselected speech from script filters."""
        detect = getattr(self._model, "detect_language", None)
        if not callable(detect):
            return None
        try:
            code, probability, _ = detect(samples)
            return str(code or ""), float(probability or 0.0)
        except Exception as error:
            log.info("local Whisper language check failed: %s", error)
            return None

    def _transcribe_once(self, samples: np.ndarray, lang: str | None, prefer: tuple, vietnamese: bool) -> Heard:
        if lang == "zh":
            # "Chinese" means Mandarin or Cantonese: let the model tell which one it hears.
            # A mixed line (English words and Chinese characters) keeps the first answer:
            # asking again as Chinese would turn the English part into Chinese characters.
            text, info = self._run(samples, None)
            if (info.language not in CHINESE and not has_han(text)
                    and float(getattr(info, "language_probability", 1.0) or 0.0) < SURE):
                # Only retry as Chinese when the first answer is unsure; confident English
                # (or another language) stays unselected instead of being translated to Chinese.
                text, info = self._run(samples, "zh")
        else:
            target = lang
            if lang is not None:
                detected = self._detect_language(samples)
                if detected and detected[0] and detected[0] != lang and detected[1] >= SURE:
                    log.info("local Whisper selected=%s detected=%s (%.2f); transcribing as %s",
                             lang, detected[0], detected[1], detected[0])
                    target = detected[0]
            text, info = self._run(samples, target)
        if vietnamese and info.language != "vi":
            return Heard("", info.language)
        if not vietnamese and lang is None and info.language not in MAIN_LANGS and info.language_probability < SURE:
            # under 80% sure of a language that isn't ours: it is one of ours, heard badly
            candidates = tuple(dict.fromkeys(code for code in (*prefer, *MAIN_LANGS) if code in MAIN_LANGS))
            probs = dict(info.all_language_probs or ())
            best = max(candidates, key=lambda code: probs.get(code, 0))
            text, info = self._run(samples, best)
        heard = tidy(text, info.language)
        heard.certainty = float(getattr(info, "language_probability", 1.0) or 0.0)
        return heard

    def _run(self, samples: np.ndarray, lang: str | None):
        segments, info = self._model.transcribe(
            samples, language=lang, beam_size=5, condition_on_previous_text=False,
            without_timestamps=True)
        # Whisper's own signs of made-up text: "probably no speech" or repeating itself
        kept = [s.text for s in segments
                if not (s.no_speech_prob > 0.6 and s.avg_logprob < -1.0) and s.compression_ratio <= 2.6]
        return "".join(kept).strip(), info


def wav_bytes(samples: np.ndarray) -> bytes:
    out = io.BytesIO()
    with wave.open(out, "wb") as f:
        f.setnchannels(1)
        f.setsampwidth(2)
        f.setframerate(RATE)
        f.writeframes((np.clip(samples, -1.0, 1.0) * 32767).astype("<i2").tobytes())
    return out.getvalue()


HEAR_PROMPT = (
    "Write down exactly what is said in the recording, in the language it is spoken in; never "
    "translate. Write Cantonese as spoken Cantonese. If nobody speaks, or there is only music or "
    "noise, the text is empty. Answer with JSON only: "
    '{"language": "<ISO 639-1 code; yue for Cantonese>", "text": "<the words>"}')


class CloudHearing:
    """Hearing through an online service, chosen by its id in engine/services.py. The address,
    key and model are read again for every sentence, so a change in Settings works at once."""

    def __init__(self, service: str = "gemini", http=None, clock=time.monotonic):
        self.name = service
        self._http = http
        self._clock = clock
        self._wait_until = 0.0
        self._believed = ("", 0.0)     # the language outside ours believed last, and when
        self._plain: set[str] = set()  # models that refused the service's extra fields

    def available(self) -> bool:
        return services.ready(self.name)

    def missing(self) -> str:
        return services.missing(self.name)

    def close(self) -> bool:
        """Release the HTTP connection pool when switching away from this service."""
        http, self._http = self._http, None
        close = getattr(http, "close", None)
        if callable(close):
            close()
            return True
        return False

    def load(self) -> None:
        problem = services.missing(self.name)
        if problem:
            raise SttError(problem)
        if self._http is None:
            import httpx
            timeout = 60 if services.is_custom(self.name) else 20
            self._http = httpx.Client(timeout=timeout)

    def transcribe(self, samples: np.ndarray, lang: str | None, prefer: tuple = ()) -> Heard:
        """`prefer`: the main languages most likely here (heard last, the user's own), tried
        first when an unsure guess at another language has to be asked again."""
        started = self._clock()
        self.load()
        if lang == "zh":
            # "Chinese" means Mandarin or Cantonese: ask without a language, and only insist
            # on Mandarin if the service heard something else entirely. A mixed line that
            # already contains Chinese characters keeps its first answer; asking again as
            # Chinese would turn the English words into Chinese characters.
            heard, _ = self._ask(samples, None)
            if (heard.lang in CHINESE or has_han(heard.text)
                    or self._clock() - started >= SPECULATIVE_BUDGET_S):
                return heard
            return self._ask(samples, "zh")[0]
        if lang is not None:
            return self._ask(samples, lang)[0]
        heard, certainty = self._ask(samples, None)
        if not heard.text or (heard.lang in MAIN_LANGS and in_own_script(heard.text, heard.lang)):
            return heard
        if certainty is None:
            # this service gives no certainty: its language is taken when the words are
            # written in that language's own script
            if in_own_script(heard.text, heard.lang):
                return heard
            return tidy(heard.text, guess_language(heard.text))
        # Whisper gives no probability for its language guess. What it does give is how
        # certain the model was of the words it wrote. So a language that isn't ours is
        # believed when
        # - its words are in its own script (Korean in Hangul, Russian in Cyrillic...), and
        # - that certainty is at least 80%, or it was believed within the last minute, or
        #   it beats the same sentence asked again as each of our languages.
        if not in_own_script(heard.text, heard.lang):
            certainty = 0.0
        lately = heard.lang == self._believed[0] and self._clock() - self._believed[1] < BELIEVED_S
        if certainty >= SURE or (lately and certainty > 0):
            self._believed = (heard.lang, self._clock())
            return heard
        best = (heard, certainty)
        for code in dict.fromkeys(c if c != "yue" else "zh" for c in (*prefer, *ASK_AGAIN)):
            if code not in MAIN_LANGS:
                continue
            if self._clock() - started >= SPECULATIVE_BUDGET_S:
                break
            answer = self._ask(samples, code)
            if answer[0].text and (answer[1] or 0.0) > best[1]:
                best = (answer[0], answer[1] or 0.0)
                if best[1] >= SURE:
                    break
        if best[1] <= 0:
            return Heard("", heard.lang)      # nothing believable either way: show nothing
        if best[0].lang not in MAIN_LANGS:
            self._believed = (best[0].lang, self._clock())
        return best[0]

    def _ask(self, samples: np.ndarray, lang: str | None) -> tuple[Heard, float | None]:
        """The answer, and how certain the model was of its words (0.0 – 1.0), or None when
        the service doesn't say."""
        title = services.title(self.name)
        if self._clock() < self._wait_until:
            raise SttError(f"{title} is at its limit; waiting for it to refill")
        model = services.setting(self.name, "hear_model")
        if not model:
            raise SttError(f"{title} has no hearing model yet (Settings → Models)")
        style = services.info(self.name).hear_style
        url = services.setting(self.name, "url").rstrip("/")
        sound = wav_bytes(samples)
        try:
            if style == "whisper":
                data = {"model": model, "temperature": "0",
                        "response_format": "verbose_json" if self._detailed(model) else "json"}
                if lang:
                    data["language"] = lang
                answer = self._http.post(f"{url}/audio/transcriptions", data=data,
                                         headers=services.auth(self.name),
                                         files={"file": ("speech.wav", sound, "audio/wav")})
            else:
                answer = services.post_chat(self._http, self.name, self._chat(style, model, sound, lang),
                                            self._plain)
        except Exception as error:
            raise SttError(f"{title} can't be reached: {error}") from error
        if answer.status_code >= 400:
            if answer.status_code == 429:
                self._wait_until = self._clock() + services.retry_after(answer)
            raise SttError(services.failure(self.name, answer))
        try:
            body = answer.json()
            return self._read_whisper(body, lang) if style == "whisper" else self._read_chat(style, body, lang)
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as error:
            raise SttError(f"{title}'s answer could not be read") from error

    def _detailed(self, model: str) -> bool:
        """Only Whisper models give the language and certainty ("verbose_json")."""
        return "whisper" in model.lower()

    @staticmethod
    def _chat(style: str, model: str, sound: bytes, lang: str | None) -> dict:
        encoded = base64.b64encode(sound).decode()
        if style == "qwen":
            options = {"enable_itn": True}   # Chinese/English spoken numbers -> digits
            if lang:
                options["language"] = lang
            return {"model": model, "asr_options": options, "messages": [{"role": "user", "content": [
                {"type": "input_audio", "input_audio": {"data": f"data:audio/wav;base64,{encoded}"}}]}]}
        return {"model": model, "temperature": 0, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": HEAR_PROMPT}, {"role": "user", "content": [
                    {"type": "text", "text": f"Spoken language: {lang or 'not known, find it'}"},
                    {"type": "input_audio", "input_audio": {"data": encoded, "format": "wav"}}]}]}

    @staticmethod
    def _read_whisper(body: dict, lang: str | None) -> tuple[Heard, float | None]:
        text = (body.get("text") or "").strip()
        code = lang or language_code(str(body.get("language") or ""), text)
        # avg_logprob: the average log-probability of the word pieces in a segment
        logprobs = [float(s["avg_logprob"]) for s in body.get("segments") or []
                    if isinstance(s, dict) and s.get("avg_logprob") is not None]
        certainty = math.exp(sum(logprobs) / len(logprobs)) if logprobs else None
        heard = tidy(text, code)
        if certainty is not None:
            heard.certainty = certainty
        return heard, certainty

    @staticmethod
    def _read_chat(style: str, body: dict, lang: str | None) -> tuple[Heard, float | None]:
        message = body["choices"][0]["message"]
        content = message.get("content") or ""
        if isinstance(content, list):          # some services answer in parts
            content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
        if style == "qwen":
            text, found = content.strip(), ""
            for note in message.get("annotations") or []:
                if isinstance(note, dict) and note.get("language"):
                    found = str(note["language"])
        else:
            content = content.strip().removeprefix("```json").removeprefix("```").removesuffix("```")
            answer = json.loads(content or "{}")
            text, found = str(answer.get("text") or "").strip(), str(answer.get("language") or "")
        return tidy(text, lang or language_code(found, text)), None
