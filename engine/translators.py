"""Text translators with fallback.

Live voice chat needs many translations a day, and a model can reach its limit, so several
can be chained: when one says "limit reached" or can't be reached, it is skipped for a while
and the next one answers. Settings → Models picks the service; several models of one service
can be listed with commas (engine/services.py).

Every translator has prepare() and translate(text, target, likely_source, heard=False) -> str,
and raises vrc.translate.TranslateError with a plain-words reason.

Only explicitly configured models of the selected service are tried.
"""
from __future__ import annotations

import re
import time
import threading
import unicodedata
from collections import OrderedDict

from vrc.translate import (TARGET_NAMES, TranslateError, chat_messages, is_chat_response,
                           vietnamese_answer_problem)

from . import services
from .stt import guess_language, mostly_chinese, target_script_problem

COOL_OFF_S = 60           # a translator that failed is skipped this long...
LIMIT_COOL_OFF_S = 600    # ...and this long when it said its limit is reached


class ServiceTranslator:
    """One chat model of an online service (engine/services.py). The address and key are read
    again for every line, so a change in Settings works at once."""

    def __init__(self, service: str, model: str, http=None):
        self.service = service
        self.model = model
        self._http = http
        self._http_lock = threading.Lock()
        self._plain: set[str] = set()

    def prepare(self) -> None:
        pass

    def translate(self, text: str, target: str, likely_source: str = "", heard: bool = False) -> str:
        problem = services.missing(self.service)
        if problem:
            error = TranslateError(problem)
            error.wait = 0            # ask again at once: the key may be there next time
            raise error
        name = services.title(self.service)
        with self._http_lock:
            if self._http is None:
                import httpx
                timeout = 60 if services.is_custom(self.service) else 15
                self._http = httpx.Client(timeout=timeout)
        body = {"model": self.model, "temperature": 0, "max_tokens": 1024,
                "messages": chat_messages(text, target, likely_source, heard=heard)}
        direct = services.is_custom(self.service) and self.model == "nllb-200-ct2"
        try:
            if direct:
                # This translation-only server accepts language codes, not chat prompts.
                answer = self._http.post(services.setting(self.service, "url").rstrip("/") + "/translate",
                                         json={"text": text, "source_language": likely_source or guess_language(text),
                                               "target_language": target}, headers=services.auth(self.service))
            else:
                answer = services.post_chat(self._http, self.service, body, self._plain)
        except Exception as error:
            raise TranslateError(f"{name} can't be reached: {error}") from error
        if answer.status_code >= 400:
            error = TranslateError(services.failure(self.service, answer))
            if answer.status_code == 429:
                error.wait = services.retry_after(answer)     # how long to leave it alone
            raise error
        try:
            response = answer.json()
            text_out = (response["translated_text"] if direct else response["choices"][0]["message"].get("content")) or ""
            if not isinstance(text_out, str):
                raise ValueError("translation is not text")
        except (ValueError, KeyError, IndexError, AttributeError) as error:
            raise TranslateError(f"{name}'s answer could not be read") from error
        if not text_out.strip():
            raise TranslateError("the translation came back empty")
        if target in ("en", "vi") and mostly_chinese(text_out):
            # Asked about misheard speech, a model sometimes corrects the Chinese instead of
            # translating it: let the next model answer this line, without resting this one
            error = TranslateError(f"{self.model} answered in Chinese instead of translating")
            error.wait = 0
            raise error
        if not direct:
            if is_chat_response(text_out):
                error = TranslateError(f"{self.model} answered with commentary instead of translating")
                error.wait = 0
                raise error
            if target == "vi":
                problem = vietnamese_answer_problem(text_out, target,
                                                    likely_source or guess_language(text))
                if problem:
                    error = TranslateError(
                        f"{self.model} returned {problem} instead of translating into Vietnamese")
                    error.wait = 0
                    raise error
        problem = target_script_problem(text_out, target, likely_source or guess_language(text))
        if problem:
            if target == "vi":
                error = TranslateError(
                    f"{self.model} returned {problem} instead of translating into Vietnamese")
            elif problem == "the model did not use the requested language":
                error = TranslateError(f"{self.model} {problem}")
            else:
                where = TARGET_NAMES.get(target, target)
                error = TranslateError(
                    f"{self.model} returned {problem} instead of translating into {where}")
            error.wait = 0
            raise error
        return " ".join(text_out.split())


class Chain:
    """Tries the translators in order; one that fails is skipped for a while."""

    def __init__(self, translators: list[tuple[str, object]], clock=time.monotonic, on_switch=None):
        self._translators = translators          # (name, translator), best first
        self._clock = clock
        self._skip_until: dict[str, float] = {}
        self._errors: dict[str, str] = {}
        self._state_lock = threading.Lock()
        self.last_used = ""                      # name of the one that answered last
        self.on_switch = on_switch

    def prepare(self) -> None:
        if self._translators:
            self._translators[0][1].prepare()

    def translate(self, text: str, target: str, likely_source: str = "", heard: bool = False) -> str:
        """`heard`: the text comes from speech recognition, so a word may be misheard."""
        problem: TranslateError | None = None
        for name, translator in self._translators:
            with self._state_lock:
                if self._clock() < self._skip_until.get(name, 0.0):
                    if name in self._errors:
                        problem = TranslateError(self._errors[name])
                    continue
            try:
                answer = translator.translate(text, target, likely_source, heard=heard)
            except TranslateError as error:
                problem = error
                wait = getattr(error, "wait", None)      # the translator said how long
                if wait is None:
                    limit = "limit" in str(error) or "used up" in str(error)
                    wait = LIMIT_COOL_OFF_S if limit else COOL_OFF_S
                with self._state_lock:
                    until = self._clock() + wait
                    if until >= self._skip_until.get(name, 0.0):
                        self._errors[name] = str(error)
                        self._skip_until[name] = until
                continue
            self._record_success(name)
            return answer
        raise problem or TranslateError("every translator is resting after an error; try again soon")

    def translate_many(self, text, targets, likely_source="", heard=False):
        """Every target in one call when this translator can batch. None means the caller should
        fall back to translate() one target at a time (other models, or an error here)."""
        if len(self._translators) != 1:
            return None
        name, translator = self._translators[0]
        batch = getattr(translator, "translate_many", None)
        if batch is None:
            return None
        with self._state_lock:
            if self._clock() < self._skip_until.get(name, 0.0):
                return None
        try:
            result = batch(text, targets, likely_source, heard)
        except Exception:
            return None
        if result is None:
            return None
        values, errors = result
        self._record_success(name)
        return values, errors

    def _record_success(self, name: str) -> None:
        with self._state_lock:
            # Another in-flight language may have hit a limit. Keep its cooldown/error.
            if self._clock() >= self._skip_until.get(name, 0.0):
                self._errors.pop(name, None)
            prev_used = self.last_used
            self.last_used = name
        if self.on_switch and (prev_used != name or not prev_used):
            self.on_switch(name)


_FILLER_WORDS = frozenset((
    "uh", "uhh", "uhm", "um", "umm", "ah", "ahh", "eh", "er", "erm", "hm", "hmm",
    "mm", "mmm",
))


def _cache_text(text: str) -> str:
    """NFC and collapsed outer/internal whitespace only: casing and punctuation stay exact
    because they can change a translation (for example 'Really?' vs 'Really!')."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def _is_filler(text: str) -> bool:
    """True only when the whole line is non-lexical filler such as 'uh' or 'Um...'."""
    normalized = unicodedata.normalize("NFC", text)
    if any(ch.isdigit() for ch in normalized):
        return False
    tokens = re.findall(r"[^\W_]+", normalized.casefold())
    return bool(tokens) and len(tokens) <= 4 and all(token in _FILLER_WORDS for token in tokens)


class Remembered:
    """A local model decodes greedily, so the same line always gets the same translation: a line
    heard again (music, a greeting, a cough the hearing model writes as "T.") skips the model."""

    def __init__(self, translator, size: int = 256):
        self._translator = translator
        self._size = size
        self._answers: OrderedDict[tuple, str] = OrderedDict()
        self._lock = threading.Lock()

    @staticmethod
    def _key(text: str, target: str, likely_source: str, heard: bool) -> tuple:
        return (_cache_text(text), target, likely_source, heard)

    def prepare(self) -> None:
        self._translator.prepare()

    def translate(self, text: str, target: str, likely_source: str = "", heard: bool = False) -> str:
        if _is_filler(text):
            return text
        key = self._key(text, target, likely_source, heard)
        with self._lock:
            if key in self._answers:
                self._answers.move_to_end(key)
                return self._answers[key]
        answer = self._translator.translate(text, target, likely_source, heard=heard)
        with self._lock:
            self._answers[key] = answer
            if len(self._answers) > self._size:
                self._answers.popitem(last=False)
        return answer

    def translate_many(self, text, targets, likely_source="", heard=False):
        """Answers already remembered cost nothing; the misses go to the model in one call."""
        if _is_filler(text):
            return {target: text for target in targets}, {}
        batch = getattr(self._translator, "translate_many", None)
        if batch is None:
            return None
        values, errors, missing = {}, {}, []
        with self._lock:
            for target in targets:
                key = self._key(text, target, likely_source, heard)
                if key in self._answers:
                    self._answers.move_to_end(key)
                    values[target] = self._answers[key]
                elif target not in missing:
                    missing.append(target)
        if missing:
            result = batch(text, missing, likely_source, heard)
            if result is None:
                return None
            answers, problems = result
            values.update(answers)
            errors.update(problems)
            with self._lock:
                for target, answer in answers.items():
                    self._answers[self._key(text, target, likely_source, heard)] = answer
                    if len(self._answers) > self._size:
                        self._answers.popitem(last=False)
        return values, errors


class ServiceChain:
    """Only the models explicitly configured for the selected service.
    `pick()` says which service that is right now; it can change while the program runs."""

    def __init__(self, pick=lambda: "", clock=time.monotonic, on_switch=None):
        self._pick = pick
        self._clock = clock
        self._chains: dict[tuple, Chain] = {}     # one per provider configuration, keeping its rests
        self._chain_lock = threading.Lock()
        self.last_used = ""
        self.on_switch = on_switch

    def _chain(self) -> Chain:
        with self._chain_lock:
            return self._configured_chain()

    @property
    def parallel_targets(self) -> bool:
        return (self._pick() or services.default_service()) != "local"

    def _configured_chain(self) -> Chain:
        service = self._pick() or services.default_service()
        models = tuple(services.translate_models(service))
        key = (service, models, services.setting(service, "url"), services.setting(service, "key"))
        if key not in self._chains:
            if service == "local":
                from .local_inference import (hy_mt3_18b_translator, hy_mt3_7b_translator,
                                              hy_mt_translator, index_translator, translator)
                model = models[0]
                runtime = {"hy-mt2-1.8b": hy_mt_translator,
                           "index-translate-2b": index_translator,
                           "hy-mt3-1.8b": hy_mt3_18b_translator,
                           "hy-mt3-7b": hy_mt3_7b_translator}.get(model, translator)
                choices = [(f"local:{model}", Remembered(runtime))]
            else:
                choices = [(f"{service}:{model}", ServiceTranslator(service, model)) for model in models]
            self._chains[key] = Chain(
                choices,
                self._clock,
                on_switch=self._on_model_switch)
        return self._chains[key]

    def _on_model_switch(self, name: str) -> None:
        self.last_used = name
        if self.on_switch:
            self.on_switch(name)

    def translate_many(self, text: str, targets, likely_source: str = "", heard: bool = False):
        """Every target in one model call when the selected service can batch (local NLLB);
        None means: translate one target at a time, which also handles fallback between them."""
        chain = self._chain()
        if not chain._translators:
            return None
        values = chain.translate_many(text, targets, likely_source, heard)
        if values is None:
            return None
        service = self._pick() or services.default_service()
        models = tuple(services.translate_models(service))
        self.last_used = chain.last_used
        self.last_result = (time.monotonic(), service, models, self.last_used)
        return values

    def names(self) -> list[str]:
        return [name for name, _ in self._chain()._translators]

    def prepare(self) -> None:
        self._chain().prepare()

    def translate(self, text: str, target: str, likely_source: str = "", heard: bool = False) -> str:
        chain = self._chain()
        service = self._pick() or services.default_service()
        models = tuple(services.translate_models(service))
        if not chain._translators:
            service = self._pick() or services.default_service()
            raise TranslateError(f"{services.title(service)} has no translating model yet (Settings → Models)")
        answer = chain.translate(text, target, likely_source, heard=heard)
        self.last_used = chain.last_used
        self.last_result = (time.monotonic(), service, models, self.last_used)
        return answer
