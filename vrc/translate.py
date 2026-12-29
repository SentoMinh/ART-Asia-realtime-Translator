"""What every translator shares: the language names, the prompt, and the error they raise.

The translators themselves are in engine/translators.py (the service picked in Settings).
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
import logging
import re
import time
import unicodedata

log = logging.getLogger("engine.translation")

TARGET_NAMES = {"en": "English", "zh": "Simplified Chinese", "vi": "Vietnamese",
                "ja": "Japanese", "ko": "Korean",
                "yue": "Hong Kong Cantonese (written the way Hong Kong people chat, in Traditional "
                       "Chinese characters)",
                "ar": "Arabic", "hu": "Hungarian", "th": "Thai"}


class TranslateError(Exception):
    """No translation right now; the message says why in plain words."""


def can_reuse_original(text, source, target):
    if source != target:
        return False
    # shortcut: detect CJK words in Latin output; other mixed-language pairs need evidence before expanding this check.
    foreign = target in ("en", "vi") and re.search(
        r"[\u3040-\u30ff\u3400-\u9fff\uf900-\ufaff\uff66-\uff9d\u1100-\u11ff\u3130-\u318f\uac00-\ud7af"
        r"\u0e00-\u0e7f]", text)
    return not foreign


_WORD = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)
_TRAILING_PUNCT = re.compile(r"([.!?。！？…]+[\"'”’）)]*)\s*$")
_NON_LATIN_TEXT = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff"
    r"\uac00-\ud7af\u1100-\u11ff\u3130-\u318f"
    r"\u0e00-\u0e7f\u0600-\u06ff\u0400-\u04ff\u0900-\u097f]")
_NON_LATIN_SOURCES = frozenset(("zh", "yue", "ja", "ko", "ar", "th", "ru", "uk", "hi"))
_VI_MARKS = set("ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ")
# Approximate unaccented Vietnamese syllable shape, only used to avoid treating absent
# Vietnamese words as English in mixed Vietnamese input. Common English words override it.
_VI_SYLLABLE = re.compile(
    r"^(?:ngh|ng|nh|ch|gh|gi|kh|ph|th|tr|qu|y|[bcdghklmnpqrstvx])?"
    r"[aeiouy]+(?:ch|ng|nh|c|m|n|p|t)?$")
_ENGLISH_COMMON = frozenset((
    "money", "game", "hello", "hi", "hey", "ok", "okay", "yes", "no", "good", "nice",
    "cool", "wow", "love", "like", "play", "chat", "team", "boss", "name", "call",
    "free", "super", "very", "sorry", "thanks", "thank", "please", "help", "happy",
    "sad", "cute", "meme", "stream", "server", "ping", "lag", "fps", "op", "gg",
    "avatar", "world", "vrchat", "vrc", "discord", "youtube", "google", "music",
    "video", "phone", "computer", "internet", "online", "app", "go", "bye", "friend",
))


def _latin_runs(text: str) -> list[str]:
    """Contiguous Latin-script word runs; Han/kana/Hangul characters break a run."""
    runs, current = [], []
    def flush():
        if current:
            runs.append("".join(current))
            current.clear()
    for ch in text:
        if ch in "'’" and current:
            current.append(ch)
        elif ch.isalpha():
            latin = ch.isascii() or unicodedata.name(ch, "").startswith("LATIN")
            if latin:
                current.append(ch)
            else:
                flush()
        elif unicodedata.combining(ch) and current:
            current.append(ch)
        else:
            flush()
    flush()
    return runs


def _fold_word(word: str) -> str:
    """Case- and Vietnamese-diacritic-insensitive form for word matching."""
    text = unicodedata.normalize("NFD", word.casefold())
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.replace("đ", "d")


def keep_english_parentheses(source_text: str, translation: str, source: str, target: str) -> str:
    """Keep English words mixed into a Chinese/Vietnamese/etc. source in parentheses in the
    translation, e.g. 我爱money -> Tôi yêu tiền(money). The model prompt asks for this too;
    this deterministic pass covers translators without a prompt (NLLB) and minor omissions."""
    if not translation or not source_text or not target or target == "en" or target == source:
        return translation
    ascii_words = [word for word in _latin_runs(source_text)
                   if word.isascii() and word.isalpha() and len(word) >= 2]
    if not ascii_words:
        return translation
    has_non_latin = bool(_NON_LATIN_TEXT.search(source_text))
    if source == "vi":
        # Latin-script Vietnamese words with diacritics are not ASCII. For unaccented
        # Vietnamese, require both a non-Vietnamese shape and absence from the translation.
        output_folded = {_fold_word(word) for word in _latin_runs(translation)}
        candidates = []
        for word in ascii_words:
            key = _fold_word(word)
            if key in output_folded:
                continue
            if (word.casefold() in _ENGLISH_COMMON
                    or not _VI_SYLLABLE.match(word.casefold())):
                candidates.append(word)
    elif has_non_latin or source in _NON_LATIN_SOURCES:
        candidates = ascii_words
    else:
        return translation
    result = translation
    seen = set()
    missing = []
    for word in candidates:
        key = word.casefold()
        if key in seen:
            continue
        seen.add(key)
        if re.search(r"(?<![A-Za-z])" + re.escape(word) + r"(?![A-Za-z])", result, re.IGNORECASE):
            continue
        if key not in {_fold_word(w) for w in _latin_runs(result)}:
            missing.append(word)
    if not missing:
        return result
    trailing = _TRAILING_PUNCT.search(result)
    if trailing:
        body, tail = result[:trailing.start()].rstrip(), trailing.group(1)
    else:
        body, tail = result.rstrip(), ""
    return body + "".join(f"({word})" for word in missing) + tail


def translate_targets(translator, text, targets, source="", heard=False, on_result=None):
    """Translate each distinct destination once; one failed language does not hide the others."""
    translations, errors = {}, {}
    targets = list(dict.fromkeys(code for code in targets if code))
    def ready(target, value, error=None):
        if error is None and value and target != source:
            value = keep_english_parentheses(text, value, source, target)
        translations[target] = value
        if error is not None:
            errors[target] = error
        if on_result is not None and value and len(translations) < len(targets):
            on_result(translations.copy())

    # Original text is already available, even if it is listed after a slow target.
    if source in targets and can_reuse_original(text, source, source):
        ready(source, text)
    pending = [target for target in targets if target not in translations]

    def run(target):
        started = time.perf_counter()
        try:
            return ((translator.translate(text, target, source, heard=True) if heard
                     else translator.translate(text, target, source)), None)
        except Exception as error:
            return "", error
        finally:
            log.info("translation target=%s duration_ms=%d", target,
                     (time.perf_counter() - started) * 1000)

    # One model call for every language, when the selected model can batch them: a line then
    # costs one pass instead of one per target, which is what keeps it from going stale.
    batch = getattr(translator, "translate_many", None)
    if len(pending) > 1 and batch is not None:
        started = time.perf_counter()
        try:
            batched = batch(text, pending, source, heard)
        except Exception:
            batched = None                      # fall back to one target at a time
        if batched is not None:
            values, problems = batched
            for target in pending:
                log.info(
                    "translation target=%s duration_ms=%d batched=1", target,
                    (time.perf_counter() - started) * 1000)
                ready(target, values.get(target, ""), problems.get(target))
            return ({target: translations[target] for target in targets},
                    {target: errors[target] for target in targets if target in errors})
    if len(pending) > 1 and getattr(translator, "parallel_targets", False):
        with ThreadPoolExecutor(max_workers=2, thread_name_prefix="translate-target") as pool:
            jobs = {pool.submit(run, target): target for target in pending}
            for job in as_completed(jobs):
                ready(jobs[job], *job.result())
    else:
        for target in pending:
            ready(target, *run(target))
    return ({target: translations[target] for target in targets},
            {target: errors[target] for target in targets if target in errors})


_CHAT_META = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    # Explicit metatranslation or source-phrase wording.
    r"if\s+you\s+(?:want|would\s+like|need)\s+to\s+(?:translate|convert)\s+"
    r"(?:this|that)\s+(?:japanese|chinese|korean|vietnamese|english)?\s*"
    r"(?:sentence|phrase|text|message|word)",
    r"(?:this|that)\s+(?:japanese|chinese|korean|vietnamese|english)?\s*"
    r"(?:sentence|phrase|text|message|word)\s+(?:means|translates\s+to|is\s+saying|"
    r"roughly\s+means|appears\s+to\s+mean)",
    r"(?:nếu\s+)?bạn\s+(?:muốn|cần)\s+(?:tôi\s+)?(?:chuyển\s+đổi|dịch)\s+"
    r"(?:câu|đoạn(?:\s+văn)?|văn\s+bản|cụm\s+từ)\s+(?:này|gốc)?\s*"
    r"(?:sang|thành|ra)\s+tiếng",
    r"(?:cụm\s+từ|câu)\s+(?:tiếng\s+(?:nhật|trung|hàn|anh|việt)\s+)?này\s+"
    r"(?:có\s+nghĩa\s+là|dịch\s+là)(?!\s*gì\b)",
))
_CHAT_CLARIFY_OR_OFFER = tuple(re.compile(pattern, re.IGNORECASE) for pattern in (
    # Specific request for more input/context or an offered alternative reading.
    r"(?:please\s+)?(?:provide|share|give)\s+(?:me\s+)?(?:more|some|additional)\s+"
    r"(?:context|information|details|text|input)",
    r"if\s+you\s+(?:meant|mean)\s+something\s+more\s+specific",
    r"if\s+you\s+have\s+a\s+more\s+specific\s+meaning",
    r"(?:vui\s+lòng\s+)?(?:cung\s+cấp|cho\s+(?:tôi\s+)?biết)\s+thêm\s+"
    r"(?:thông\s+tin|ngữ\s+cảnh|chi\s+tiết)",
    r"(?:nếu\s+)?bạn\s+có\s+(?:ý\s+nghĩa|ngữ\s+cảnh|thông\s+tin|chi\s+tiết)\s+"
    r"(?:cụ\s+thể|rõ\s+ràng)?\s*hơn",
    r"(?:it\s+)?(?:could|might)\s+(?:also\s+)?mean\b",
    r"it\s+could\s+be\s*[:：]",
    r"(?:có\s+thể|hoặc\s+có\s+thể)\s+(?:là|hiểu\s+là)\s*[:：]",
))


def is_chat_response(text: str) -> bool:
    """True only when explicit metatranslation/source-phrase wording pairs with a
    specific request for more context/details or an offered alternative reading."""
    if not isinstance(text, str):
        return False
    normalized = " ".join(unicodedata.normalize("NFC", text).casefold().split())
    if not normalized:
        return False
    meta = any(pattern.search(normalized) for pattern in _CHAT_META)
    clarify = any(pattern.search(normalized) for pattern in _CHAT_CLARIFY_OR_OFFER)
    return meta and clarify


_QUOTED_SPAN = re.compile(
    r'"[^"\n]{0,40}"|“[^”\n]{0,40}”|«[^»\n]{0,40}»|‘[^’\n]{0,40}’|'
    r"'[^'\n]{0,40}'")
_HANGUL_LEAK = re.compile(r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]{2,}")
_MIXED_HANGUL_LEAK = re.compile(
    r"[a-z][\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]{2,}|"
    r"[\uac00-\ud7af\u1100-\u11ff\u3130-\u318f]{2,}[a-z]")
_ROMAN_WORD = re.compile(r"[a-zāēīōū]+")
_JP_PARTICLES = frozenset(("wa", "ga", "o", "ni", "de", "no", "to", "mo", "ya", "ka",
                           "ne", "yo", "na", "e", "kara", "made"))


def vietnamese_answer_problem(text: str, target: str, source: str) -> str:
    """Return a short reason when a Vietnamese chat answer clearly leaked untranslated
    source script/romanization, or "". Ordinary Vietnamese, names and gaming terms pass."""
    if target != "vi" or not isinstance(text, str):
        return ""
    normalized = unicodedata.normalize("NFC", text)
    unquoted = _QUOTED_SPAN.sub(" ", normalized)
    if source != "ko" and (_HANGUL_LEAK.search(unquoted)
                           or _MIXED_HANGUL_LEAK.search(normalized.casefold())):
        return "untranslated Hangul"
    if source == "ja":
        words = re.findall(r"[^\W\d_]+", unquoted.casefold())
        marked = {i for i, word in enumerate(words)
                  if _ROMAN_WORD.fullmatch(word) and any(ch in word for ch in "āēīōū")}
        if len({words[i] for i in marked}) >= 2:
            particles = [word for i, word in enumerate(words)
                         if _ROMAN_WORD.fullmatch(word) and word in _JP_PARTICLES
                         and (i - 1 in marked or i + 1 in marked)]
            if len(particles) >= 3 and len(set(particles)) >= 3:
                return "romanized Japanese"
    return ""


def chat_messages(text: str, target: str, likely_source: str = "", heard: bool = False) -> list[dict]:
    """`heard`: the text came from speech recognition, not from typing."""
    name = TARGET_NAMES[target]
    system = (
        f"You translate chat messages for a player talking with other people in VRChat "
        f"(casual spoken conversation). Treat the entire input as dialogue to translate into {name}, "
        "including questions and commands; even short, unfinished, unclear or misheard text gets a "
        "best-effort short translation of the words that preserves the uncertainty. Do not answer "
        "the message or add commentary, alternatives, explanations, notes, quotes, romanization, or "
        "clarification requests. Reply with the translation only, natural and conversational, about "
        "as short as the original. Keep names, numbers and emoji as they are. If the message is "
        f"already in {name}, reply with it unchanged."
    )
    if likely_source in TARGET_NAMES and likely_source != target:
        system += f" The message is most likely in {TARGET_NAMES[likely_source]}."
    if heard:
        # in the benchmark this wording helped recover misheard names
        system += (" The text was written down by speech recognition, so a word may be misheard: "
                   "translate what the speaker most likely meant.")
    if target != "en":
        system += (" If the message mixes English words into another language (for example 我爱money), "
                   "translate the whole sentence naturally and keep each original English word in "
                   "parentheses right after its translation, like tôi yêu tiền(money). Do not drop it.")
    return [{"role": "system", "content": system}, {"role": "user", "content": text}]


class NoTranslator:
    """Stands in when the speech engine (and its translators) is not installed: typed text
    then goes to the chatbox as it was typed, with the reason shown on its line."""

    def prepare(self) -> None:
        pass

    def translate(self, text: str, target: str, likely_source: str = "", heard: bool = False) -> str:
        raise TranslateError("no translator is installed")
