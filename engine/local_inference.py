"""Local hearing and translation with a conservative CPU/GPU budget for gaming."""
from __future__ import annotations

from collections import Counter
import contextlib
import logging
import os
from pathlib import Path
import re
import struct
import threading
import time

from . import gpu_budget, local_model, runtime, stt
from .stt import (Heard, LocalWhisper, SttError, disallowed_script_problem, guess_language,
                  mostly_chinese, target_script_problem, tidy)
from .whisper_vulkan import VulkanWhisper
from vrc.translate import (TranslateError, can_reuse_original, is_chat_response,
                           vietnamese_answer_problem)


class LocalHearing:
    name = "local"

    def __init__(self):
        self._selected = ""
        self._engine = None

    def _current(self):
        selected = local_model.selected()
        if selected != self._selected:
            self.close()          # Release the previous model before allocating the next one.
            if selected == "whisper-turbo-vulkan":
                self._engine = VulkanWhisper()
            elif selected == "sensevoice":
                self._engine = LocalSenseVoice()
            elif selected in ("qwen3-asr-0.6b", "qwen3-asr-1.7b", "rumble-2-flash",
                              "rumble-2-flash-fp32"):
                self._engine = LocalQwen3ASR(selected)
            elif selected == "fun-asr-mlt-nano":
                self._engine = LocalFunASRNano()
            else:
                self._engine = LocalWhisper(selected)
            self._selected = selected
        return self._engine

    def close(self):
        """Drop the current recognizer and its weights. The next use loads it again.
        True when something resident was freed."""
        engine, self._engine = self._engine, None
        self._selected = ""
        if engine is not None and hasattr(engine, "close"):
            engine.close()
        return engine is not None

    def load(self):
        self._current().load()

    def transcribe(self, samples, lang, prefer=()) -> Heard:
        return self._current().transcribe(samples, lang, prefer=prefer)


class LocalSenseVoice:
    def __init__(self):
        self._recognizer = None
        self._force_cpu = False
        self._provider_used = ""

    def close(self):
        """Free the ONNX session (and its CPU threads) without touching the downloaded files."""
        self._recognizer = None
        self._provider_used = ""

    def _provider(self) -> str:
        """CUDA when this ONNX runtime was built with it and the selected mode allows it;
        otherwise the CPU, which is what SenseVoice has always used."""
        if self._force_cpu:
            return "cpu"
        mode = gpu_budget.device_mode("hearing", "sensevoice")
        if mode not in ("gpu", "auto"):
            return "cpu"
        if not _sherpa_cuda_ready():
            return "cpu"
        free = gpu_budget.free_vram_mib()
        needed = gpu_budget.MODEL_MIB.get("sensevoice", 0) + gpu_budget.reserve_mib("hearing", "sensevoice")
        return "cuda" if free is not None and free >= needed else "cpu"

    def load(self):
        if self._recognizer is not None:
            return
        problem = local_model.missing("sensevoice")
        if problem:
            raise SttError(problem)
        provider = self._provider()
        try:
            import sherpa_onnx
            root = local_model.model_folder("sensevoice")

            def build(chosen):
                return sherpa_onnx.OfflineRecognizer.from_sense_voice(
                    model=str(root / "model.int8.onnx"), tokens=str(root / "tokens.txt"),
                    language="auto", use_itn=True, num_threads=runtime.cpu_threads(),
                    provider=chosen)

            try:
                self._recognizer = build(provider)
            except Exception as error:
                if provider != "cuda":
                    raise
                logging.getLogger(__name__).warning(
                    "SenseVoice could not use the GPU (%s); using the CPU", error)
                provider = "cpu"
                self._recognizer = build(provider)
            self._provider_used = provider
        except Exception as error:
            raise SttError(f"SenseVoice could not be loaded: {error}") from error

    def transcribe(self, samples, lang, prefer=()) -> Heard:
        if lang and lang not in ("en", "zh", "yue", "ja", "ko"):
            raise SttError("SenseVoice supports Chinese, Cantonese, English, Japanese and Korean; choose Whisper for this language")
        self.load()
        try:
            try:
                return self._decode_once(samples, lang)
            except SttError:
                raise
            except Exception as error:
                if self._provider_used != "cuda" or not LocalWhisper._cuda_error(error):
                    raise
                logging.getLogger(__name__).warning(
                    "SenseVoice GPU inference failed (%s); reloading on CPU", error)
                self._force_cpu = True
                self.close()
                self.load()
                return self._decode_once(samples, lang)
        except SttError:
            raise
        except Exception as error:
            raise SttError(f"SenseVoice could not transcribe: {error}") from error

    def _decode_once(self, samples, lang) -> Heard:
        stream = self._recognizer.create_stream()
        stream.accept_waveform(16000, samples)
        self._recognizer.decode_stream(stream)
        result = stream.result
        text = str(result.text or "")
        code = str(result.lang or "").strip("<|>") or lang or guess_language(text)
        return tidy(text.strip(), code)


_SHERPA_DLL_HANDLES: dict[str, object] = {}
_SHERPA_DLL_LOCK = threading.Lock()
_SHERPA_CUDA_LIBS = ("cublas64_12.dll", "cublasLt64_12.dll", "cudart64_12.dll",
                     "cudnn64_9.dll", "cufft64_11.dll")


def _sherpa_cuda_ready() -> bool:
    """Whether this copy has sherpa-onnx's CUDA provider and the NVIDIA DLLs it needs.
    A CPU-only sherpa-onnx wheel silently falls back to CPU when asked for CUDA, so check
    the provider DLL and required libraries before choosing it."""
    try:
        import sherpa_onnx
        lib = Path(sherpa_onnx.__file__).resolve().parent / "lib"
    except (ImportError, AttributeError, TypeError, OSError):
        return False
    provider = lib / "onnxruntime_providers_cuda.dll"
    if not provider.is_file():
        # Packaged builds stay small and download the CUDA provider on first GPU use.
        for folder in [local_model.folder() / "gpu"] + [Path(f) for f in local_model.gpu_folders()]:
            source = folder / provider.name
            if source.is_file():
                try:
                    os.link(source, provider)
                except OSError:
                    try:
                        import shutil
                        shutil.copy2(source, provider)
                    except OSError:
                        return False
                break
    if not provider.is_file():
        return False
    try:
        stt._add_gpu_libraries()
    except Exception:
        return False
    gpu_folders = [lib] + [Path(folder) for folder in local_model.gpu_folders()]
    runtime = local_model.folder() / "gpu"
    if runtime.is_dir() and runtime not in gpu_folders:
        gpu_folders.append(runtime)
    folders = gpu_folders + [Path(folder) for folder in os.environ.get("PATH", "").split(os.pathsep) if folder]
    if not all(any((folder / name).is_file() for folder in folders) for name in _SHERPA_CUDA_LIBS):
        return False
    if hasattr(os, "add_dll_directory"):
        with _SHERPA_DLL_LOCK:
            for folder in gpu_folders:
                key = str(folder)
                if key not in _SHERPA_DLL_HANDLES:
                    try:
                        _SHERPA_DLL_HANDLES[key] = os.add_dll_directory(key)
                    except OSError:
                        pass
    return True


_LLAMA_CUDA_LIBS = ("ggml-base.dll", "ggml-cpu.dll", "ggml-cuda.dll",
                    "ggml.dll", "llama.dll", "mtmd.dll")


def _llama_runtime_dir() -> Path | None:
    runtime = local_model.folder() / "gpu" / "llama_cuda"
    if all((runtime / name).is_file() for name in _LLAMA_CUDA_LIBS):
        return runtime
    return None


def _prepare_llama_runtime() -> None:
    """Point llama.cpp at downloaded CUDA DLLs when the packaged build has them."""
    runtime = _llama_runtime_dir()
    if runtime is not None:
        os.environ["LLAMA_CPP_LIB_PATH"] = str(runtime)


def _llama_cuda_ready() -> bool:
    """Whether llama.cpp can load its CUDA backend (installed or downloaded on demand)."""
    try:
        stt._add_gpu_libraries()
    except Exception:
        pass
    _prepare_llama_runtime()
    runtime = _llama_runtime_dir()
    try:
        import llama_cpp
        from llama_cpp import llama_cpp as backend
    except Exception:
        return False
    supports = getattr(backend, "llama_supports_gpu_offload", None)
    if not callable(supports) or not supports():
        return False
    if runtime is not None:
        return True
    location = getattr(llama_cpp, "__file__", None)
    if not location:
        return True
    lib = Path(location).resolve().parent / "lib"
    return (lib / "ggml-cuda.dll").is_file()


_GGUF_SCALARS = {0: ("B", 1), 1: ("b", 1), 2: ("H", 2), 3: ("h", 2), 4: ("I", 4),
                 5: ("i", 4), 6: ("f", 4), 7: ("?", 1), 10: ("Q", 8), 11: ("q", 8),
                 12: ("d", 8)}


def _gguf_block_count(path: Path) -> int:
    """Read a GGUF header's <arch>.block_count for partial-layer offload, or 0 if unknown."""
    def read_exact(stream, size):
        data = stream.read(size)
        if len(data) != size:
            raise ValueError("truncated GGUF header")
        return data

    def skip_value(stream, kind):
        if kind in _GGUF_SCALARS:
            fmt, size = _GGUF_SCALARS[kind]
            return struct.unpack("<" + fmt, read_exact(stream, size))[0]
        if kind == 8:                      # string
            length, = struct.unpack("<Q", read_exact(stream, 8))
            if length > 1 << 20:
                raise ValueError("oversized GGUF string")
            read_exact(stream, length)
            return None
        if kind == 9:                      # array
            element, = struct.unpack("<I", read_exact(stream, 4))
            count, = struct.unpack("<Q", read_exact(stream, 8))
            if element in _GGUF_SCALARS:
                if count > 1 << 31:
                    raise ValueError("oversized GGUF array")
                stream.seek(_GGUF_SCALARS[element][1] * count, os.SEEK_CUR)
            elif element == 8 and count <= 1 << 20:
                for _ in range(count):
                    length, = struct.unpack("<Q", read_exact(stream, 8))
                    if length > 1 << 20:
                        raise ValueError("oversized GGUF string")
                    read_exact(stream, length)
            else:
                raise ValueError("unsupported GGUF array")
            return None
        raise ValueError("unsupported GGUF value type")

    try:
        with open(path, "rb") as stream:
            if read_exact(stream, 4) != b"GGUF":
                return 0
            version, = struct.unpack("<I", read_exact(stream, 4))
            if version not in (2, 3):
                return 0
            read_exact(stream, 8)          # tensor count
            kv_count, = struct.unpack("<Q", read_exact(stream, 8))
            for _ in range(kv_count):
                length, = struct.unpack("<Q", read_exact(stream, 8))
                if length > 1 << 20:
                    return 0
                key = read_exact(stream, length).decode("utf-8", "replace")
                kind, = struct.unpack("<I", read_exact(stream, 4))
                value = skip_value(stream, kind)
                if key.endswith(".block_count") and isinstance(value, int) and value > 0:
                    return value
    except (OSError, ValueError, struct.error):
        return 0
    return 0


_LANGUAGE_PREFIX = re.compile(
    r"^\s*language\s+([A-Za-z]+)(?:\s*<asr_text>|\s*[,，.。:：]|\s*$)", re.IGNORECASE)


def _sherpa_language(reported, text: str, selected: str | None) -> str:
    """Language label for sherpa models that return text but no language code."""
    raw = str(reported or "").strip().strip("<|>").lower()
    if raw:
        if raw in stt.MAIN_LANGS:
            return raw
        if raw in stt.LANGUAGE_NAMES:
            return stt.LANGUAGE_NAMES[raw]
    guessed = guess_language(text)
    if selected:
        if stt.source_script_ok(text, [selected]):
            return selected
        return guessed or selected
    return guessed or ""


class _LocalSherpaModel:
    model_id = ""
    title = ""

    def __init__(self):
        self._recognizer = None
        self._force_cpu = False
        self._provider_used = ""

    def close(self):
        self._recognizer = None
        self._provider_used = ""

    def _provider(self) -> str:
        if self._force_cpu:
            return "cpu"
        mode = gpu_budget.device_mode("hearing", self.model_id)
        if mode not in ("gpu", "auto"):
            return "cpu"
        if not _sherpa_cuda_ready():
            return "cpu"
        free = gpu_budget.free_vram_mib()
        needed = gpu_budget.MODEL_MIB.get(self.model_id, 0) + gpu_budget.reserve_mib("hearing", self.model_id)
        return "cuda" if free is not None and free >= needed else "cpu"

    def _build(self, provider: str):
        raise NotImplementedError

    def load(self):
        if self._recognizer is not None:
            return
        problem = local_model.missing(self.model_id)
        if problem:
            raise SttError(problem)
        provider = self._provider()
        try:
            try:
                self._recognizer = self._build(provider)
            except Exception as error:
                if provider != "cuda":
                    raise
                logging.getLogger(__name__).warning(
                    "%s could not use the GPU (%s); using the CPU", self.title, error)
                provider = "cpu"
                self._recognizer = self._build(provider)
            self._provider_used = provider
        except Exception as error:
            raise SttError(f"{self.title} could not be loaded: {error}") from error

    def transcribe(self, samples, lang, prefer=()):
        self.load()
        try:
            try:
                return self._decode_once(samples, lang)
            except SttError:
                raise
            except Exception as error:
                if self._provider_used != "cuda" or not LocalWhisper._cuda_error(error):
                    raise
                logging.getLogger(__name__).warning(
                    "%s GPU inference failed (%s); reloading on CPU", self.title, error)
                self._force_cpu = True
                self.close()
                self.load()
                return self._decode_once(samples, lang)
        except SttError:
            raise
        except Exception as error:
            raise SttError(f"{self.title} could not transcribe: {error}") from error

    def _decode_once(self, samples, lang):
        stream = self._recognizer.create_stream()
        stream.accept_waveform(16000, samples)
        self._recognizer.decode_stream(stream)
        result = stream.result
        text = str(result.text or "").strip()
        reported = str(getattr(result, "lang", "") or "")
        match = _LANGUAGE_PREFIX.match(text)
        if match:
            if not reported:
                reported = match.group(1)
            text = text[match.end():].strip()
            if not text:
                # Rumble's int8 model can emit only its language tag in Auto mode
                # (seen on Vietnamese); retry once with that tag as the prompt.
                retry = self._recognizer.create_stream()
                try:
                    retry.set_option("language", match.group(1))
                except Exception:
                    pass
                else:
                    retry.accept_waveform(16000, samples)
                    self._recognizer.decode_stream(retry)
                    reversed_result = retry.result
                    text = str(reversed_result.text or "").strip()
                    again = _LANGUAGE_PREFIX.match(text)
                    if again:
                        if not reported:
                            reported = again.group(1)
                        text = text[again.end():].strip()
        code = _sherpa_language(reported, text, lang)
        return tidy(text, code)


class LocalQwen3ASR(_LocalSherpaModel):
    """Qwen3-ASR 0.6B/1.7B and Rumble-2-Flash share the Qwen3-ASR ONNX architecture."""
    _SPECS = {
        "qwen3-asr-0.6b": (512, 256),
        "qwen3-asr-1.7b": (1024, 256),
        "rumble-2-flash": (512, 512),
        "rumble-2-flash-fp32": (512, 512),
    }
    _FP32_MODELS = {"rumble-2-flash-fp32"}

    def __init__(self, model_id: str = "qwen3-asr-0.6b"):
        super().__init__()
        self.model_id = model_id
        self.title = local_model.MODELS[model_id][0]

    def _build(self, provider: str):
        import sherpa_onnx
        root = local_model.model_folder(self.model_id)
        max_total_len, max_new_tokens = self._SPECS[self.model_id]
        suffix = ".onnx" if self.model_id in self._FP32_MODELS else ".int8.onnx"
        return sherpa_onnx.OfflineRecognizer.from_qwen3_asr(
            conv_frontend=str(root / "conv_frontend.onnx"),
            encoder=str(root / f"encoder{suffix}"),
            decoder=str(root / f"decoder{suffix}"),
            tokenizer=str(root / "tokenizer"),
            num_threads=runtime.cpu_threads(),
            provider=provider,
            max_total_len=max_total_len,
            max_new_tokens=max_new_tokens,
            hotwords="",
        )


class LocalFunASRNano(_LocalSherpaModel):
    model_id = "fun-asr-mlt-nano"
    title = "Fun-ASR-MLT-Nano 2512"

    def _build(self, provider: str):
        import sherpa_onnx
        root = local_model.model_folder(self.model_id)
        return sherpa_onnx.OfflineRecognizer.from_funasr_nano(
            encoder_adaptor=str(root / "encoder_adaptor.int8.onnx"),
            llm=str(root / "llm.int8.onnx"),
            embedding=str(root / "embedding.int8.onnx"),
            tokenizer=str(root / "tokenizer"),
            num_threads=runtime.cpu_threads(),
            provider=provider,
            itn=True,
            hotwords="",
        )


LANGUAGES = {"en": "eng_Latn", "vi": "vie_Latn", "zh": "zho_Hans", "yue": "yue_Hant",
             "ja": "jpn_Jpan", "ko": "kor_Hang", "ar": "arb_Arab", "hu": "hun_Latn",
             "th": "tha_Thai"}
BATCH_ROWS = 8             # sentences x targets per call: a long line stays inside the VRAM reserve
TRANSLATION_BOOST_S = 10.0  # keep two CPU threads briefly after a translation backlog
_translation_lock = threading.Lock()
_contention_lock = threading.Lock()
_translation_contention_until = 0.0


def _note_translation_contention() -> None:
    """Remember that at least two lines are waiting for the local translation model."""
    global _translation_contention_until
    deadline = time.monotonic() + TRANSLATION_BOOST_S
    with _contention_lock:
        if deadline > _translation_contention_until:
            _translation_contention_until = deadline


def _translation_threads() -> int:
    """One thread while keeping up; use the second allowed thread during a backlog.

    An explicit VRCT_CPU_THREADS value wins, so users can force one or two threads."""
    base = runtime.cpu_threads()
    if base >= 2 or os.environ.get("VRCT_CPU_THREADS", "").strip():
        return base
    with _contention_lock:
        boosting = time.monotonic() < _translation_contention_until
    return 2 if boosting else base


@contextlib.contextmanager
def _translation_slot():
    """Serialize local translation and note when another line has to wait for it."""
    if _translation_lock.locked():
        _note_translation_contention()
    with _translation_lock:
        yield


def _drop_weights(engine) -> bool:
    """Free one local translator's weights (and llama.cpp's context) under the shared lock."""
    model, tokenizer = engine._model, engine._tokenizer
    if model is None and tokenizer is None:
        return False
    engine._model = engine._tokenizer = None
    engine._device = "cpu"
    close = getattr(model, "close", None)
    if not callable(close):
        close = getattr(model, "unload_model", None)
    if callable(close):
        try:
            close()
        except Exception as error:      # weights are dropped even if the native close fails
            logging.getLogger(__name__).warning("local translation close failed: %s", error)
    del model, tokenizer
    return True


def _release_other_translator(current):
    # All runtimes share the lock: switching releases weights without interrupting a call.
    for engine in ALL_TRANSLATORS:
        if engine is not current:
            _drop_weights(engine)
            engine._gpu_disabled_reason = ""  # a different model is now selected


def release_local_translation(should_release=None) -> bool:
    """Free every resident local translation model. Called when an online provider is selected,
    so its weights, KV cache and worker threads stop using memory and CPU immediately."""
    with _translation_lock:
        if should_release is not None and not should_release():
            return False
        released = False
        for engine in ALL_TRANSLATORS:
            released = _drop_weights(engine) or released
    if released:
        logging.getLogger(__name__).info("released local translation weights")
    return released


def reload_local_device() -> None:
    """Apply a changed GPU/CPU setting to the next local translation: drop resident weights
    and clear a previous GPU-fallback reason so the selected device is tried again."""
    with _translation_lock:
        for engine in ALL_TRANSLATORS:
            _drop_weights(engine)
            engine._gpu_disabled_reason = ""


def check_local_gpu_budget() -> None:
    """Check idle GPU weights from the existing worker without delaying active translation."""
    if not _translation_lock.acquire(blocking=False):
        return
    try:
        for engine in ALL_TRANSLATORS:
            engine._check_gpu_budget()
    finally:
        _translation_lock.release()


def translation_device() -> str:
    """The device the loaded local translation model runs on ("cuda" or "cpu"), or "" when no
    local model is loaded. The window says so when a busy GPU pushed translation onto the CPU."""
    for engine in ALL_TRANSLATORS:
        if engine._model is not None:
            return engine._device
    return ""


def translation_sentences(text):
    """Keep punctuation while giving the sentence-trained model each sentence."""
    sentences, start = [], 0
    for boundary in re.finditer(r'''([.!?。！？]+)["'”’」』）)]*(\s*)''', text):
        punctuation = boundary[1]
        if not any(char in "。！？" for char in punctuation) and not boundary[2] and boundary.end() < len(text):
            continue  # Decimal points, URLs and abbreviations inside a word.
        if punctuation == "." and re.search(
                r"(?:\b(?i:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|e\.g|i\.e)|\b[A-Z]|\b(?:[A-Za-z]\.)+[A-Za-z])\.$",
                text[:boundary.start() + 1]):
            continue
        if punctuation == "...":
            continue
        sentences.append(text[start:boundary.end()].strip())
        start = boundary.end()
    if text[start:].strip():
        sentences.append(text[start:].strip())
    # shortcut: conservative punctuation rules, use a language-aware splitter if ambiguous boundaries recur.
    return sentences


def translation_loop(tokens, source_tokens):
    if len(tokens) < max(48, 2 * len(source_tokens)):
        return False
    ngrams = Counter(tuple(tokens[index:index + 4]) for index in range(len(tokens) - 3))
    return max(ngrams.values(), default=0) >= 6


class LocalTranslator:
    model_id = "nllb-200-ct2"

    def __init__(self):
        self._model = self._tokenizer = None
        self._lock = _translation_lock
        self._device = "cpu"
        self._threads = 0
        self._gpu_disabled_reason = ""
        self._gpu_checked_at = 0.0

    def prepare(self):
        # The backend invokes this on its worker before the first typed request.
        try:
            with _translation_slot():
                if self._model is not None or local_model.missing(self.model_id):
                    return
                started = time.perf_counter()
                self._load()
            logging.getLogger(__name__).info("local translation model=%s preparation_ms=%d", self.model_id,
                                             (time.perf_counter() - started) * 1000)
        except Exception as error:
            logging.getLogger(__name__).warning("local translation preparation deferred: %s", error)

    def _load(self):
        self._load_ct2("Translator")

    def _disable_gpu(self, reason):
        _drop_weights(self)
        self._gpu_disabled_reason = reason
        logging.getLogger(__name__).warning("local translation model=%s switching to CPU: %s", self.model_id, reason)

    def _check_gpu_budget(self, *, force=False):
        if self._device != "cuda":
            return
        now = time.monotonic()
        if not force and now - self._gpu_checked_at < gpu_budget.PROBE_INTERVAL_S:
            return
        self._gpu_checked_at = now
        free = gpu_budget.free_vram_mib()
        reserve = gpu_budget.reserve_mib("translating", self.model_id)
        if free is None or free < reserve:
            self._disable_gpu("free GPU memory is unavailable" if free is None else
                              f"only {free} MiB free; preserving game memory")

    def _gpu_failed(self, error):
        message = str(error).lower()
        native_crash = any(part in message for part in ("access violation", "0xc0000005"))
        gpu_problem = any(part in message for part in (
            "out of memory", "out_of_memory", "cuda", "cublas", "cudnn"))
        if self._device == "cuda" and (gpu_problem or native_crash):
            # Do not retry a failing GPU on every line. The next request loads CPU weights.
            self._disable_gpu(f"GPU inference failed: {error}")
        elif native_crash:
            # A native crash can leave llama.cpp's CPU context unusable; reload it next time.
            _drop_weights(self)
            logging.getLogger(__name__).warning(
                "local translation model=%s reset after native error: %s", self.model_id, error)

    def _load_ct2(self, kind):
        self._check_gpu_budget()
        if self._model is None:
            _release_other_translator(self)
            import ctranslate2
            from tokenizers import Tokenizer
            root = local_model.model_folder(self.model_id)
            tokenizer = Tokenizer.from_file(str(root / "tokenizer.json"))
            device, reason = (("cpu", self._gpu_disabled_reason) if self._gpu_disabled_reason else
                              gpu_budget.select_device(ctranslate2, self.model_id, role="translating"))
            create = getattr(ctranslate2, kind)
            options = dict(inter_threads=1, intra_threads=runtime.cpu_threads())
            if device == "cuda":
                try:
                    stt._add_gpu_libraries()
                    model = create(str(root), device="cuda", compute_type="int8_float16", **options)
                except Exception as error:
                    device = "cpu"
                    reason = self._gpu_disabled_reason = f"GPU loading failed: {error}"
                    logging.getLogger(__name__).warning("local translation model=%s %s", self.model_id, reason)
            if device == "cpu":
                model = create(str(root), device="cpu", compute_type="int8", **options)
            self._model, self._tokenizer = model, tokenizer
            self._device = device
            self._gpu_checked_at = time.monotonic()
            if device == "cuda":
                self._check_gpu_budget(force=True)
                if self._model is None:
                    self._load_ct2(kind)  # The failed reserve check pins this model to CPU.
                    return
            logging.getLogger(__name__).info("local translation model=%s device=%s threads=%s reason=%s",
                                             self.model_id, device, options["intra_threads"], reason)

    def translate_many(self, text, targets, likely_source="", heard=False):
        """Translate every target in one batched call.

        NLLB takes the sentences and the targets together, so a line costs one lock and one
        pass instead of one pass per language. That keeps live speech from queueing behind
        older lines long enough to be dropped as stale."""
        source = likely_source or guess_language(text)
        targets = [target for target in dict.fromkeys(targets) if target]
        answers, errors = {}, {}
        for target in targets:
            if source not in LANGUAGES or target not in LANGUAGES:
                errors[target] = TranslateError("Local NLLB does not support this language in the app")
            elif can_reuse_original(text, source, target) or not re.search(r"\w", text):
                answers[target] = text
        todo = [target for target in targets if target not in answers and target not in errors]
        if not todo:
            return answers, errors
        problem = local_model.missing("nllb-200-ct2")
        if problem:
            error = TranslateError(problem)
            error.wait = 0
            raise error
        sentences = translation_sentences(text)
        if not sentences:
            error = TranslateError("Local NLLB could not translate: the translation came back empty")
            error.wait = 0
            raise error
        jobs = [(target, sentence) for target in todo for sentence in sentences]
        with _translation_slot():
            try:
                self._load()
                parts = {target: [] for target in todo}
                for start in range(0, len(jobs), BATCH_ROWS):
                    for target, answer in self._translate_jobs(jobs[start:start + BATCH_ROWS], source):
                        parts[target].append(answer)
            except Exception as error:
                self._gpu_failed(error)
                err = TranslateError(f"Local NLLB could not translate: {error}")
                err.wait = 0
                raise err from error
        for target in todo:
            answers[target] = " ".join(parts[target])
        return answers, errors

    def _translate_jobs(self, jobs, source):
        """One model call for these (target, sentence) jobs, in order: [(target, answer)]."""
        # The same sentence can target several languages. Tokenize it once per bounded
        # batch, keeping an independent input row for each destination.
        encoded = {}
        tokens = []
        for _, sentence in jobs:
            if sentence not in encoded:
                encoded[sentence] = self._tokenizer.encode(sentence, add_special_tokens=False).tokens
            # NLLB's source format is language token + text + EOS.
            tokens.append([LANGUAGES[source], *encoded[sentence], "</s>"])
        results = self._model.translate_batch(
            tokens, target_prefix=[[LANGUAGES[target]] for target, _ in jobs], beam_size=1)
        if len(results) != len(jobs):
            raise ValueError("the translation omitted a sentence")
        answers = []
        for (target, _), original, result in zip(jobs, tokens, results):
            translated = result.hypotheses[0][1:]
            if translation_loop(translated, original):
                logging.getLogger(__name__).warning(
                    "Local NLLB repetition detected (%s -> %s); retrying sentence once", source, target)
                retry = self._model.translate_batch([original], target_prefix=[[LANGUAGES[target]]],
                                                    beam_size=1, no_repeat_ngram_size=4)
                translated = retry[0].hypotheses[0][1:]
                if translation_loop(translated, original):
                    raise ValueError("the translation kept repeating")
            ids = [self._tokenizer.token_to_id(token) for token in translated]
            answer = self._tokenizer.decode(ids, skip_special_tokens=True).strip()
            if not answer:
                raise ValueError("a sentence translation came back empty")
            wrong_script = disallowed_script_problem(answer, target, source)
            if wrong_script:
                raise ValueError(f"the model did not use the requested language ({wrong_script})")
            answers.append((target, answer))
        return answers

    def translate(self, text, target, likely_source="", heard=False):
        answers, errors = self.translate_many(text, (target,), likely_source, heard)
        if target in errors:
            raise errors[target]
        return answers[target]


HY_MT_NAMES = {"en": ("English", "英语"), "zh": ("Chinese", "中文"), "yue": ("Cantonese", "粤语"),
               "vi": ("Vietnamese", "越南语"), "ja": ("Japanese", "日语"), "ko": ("Korean", "韩语"),
               "ar": ("Arabic", "阿拉伯语"), "hu": ("Hungarian", "匈牙利语"), "th": ("Thai", "泰语")}


KEEP_ENGLISH_ZH = ("如果原文混有英文单词，请自然翻译整句，并将原英文单词放在对应译词后的括号内，"
                   "例如 我爱money → 我愛錢(money)。")
KEEP_ENGLISH_EN = ("If the text mixes English words into another language, translate the sentence "
                   "naturally and keep each original English word in parentheses right after its "
                   "translation, for example 我爱money -> tôi yêu tiền(money).")


def hy_mt_prompt(text: str, target: str, source: str) -> str:
    """Tencent's default translation prompt; its Chinese wording when Chinese is involved."""
    english, chinese = HY_MT_NAMES[target]
    if {source, target} & {"zh", "yue"}:
        prompt = f"将以下文本翻译为{chinese}，注意只需要输出翻译后的结果，不要额外解释："
        if target != "en":
            prompt += KEEP_ENGLISH_ZH
        return f"{prompt}\n\n{text}"
    prompt = (f"Translate the following text into {english}. Note that you should only output the "
              f"translated result without any additional explanation.")
    if target != "en":
        prompt += " " + KEEP_ENGLISH_EN
    return f"{prompt}\n\n{text}"


INDEX_NAMES = {"en": "英语", "zh": "中文", "yue": "粤语", "vi": "越南语",
               "ja": "日语", "ko": "韩语", "ar": "阿拉伯语", "hu": "匈牙利语", "th": "泰语"}


def index_prompt(text: str, target: str, source: str) -> str:
    """Index-Translate's publisher prompt, naming both the source and target language."""
    extra = KEEP_ENGLISH_ZH if target != "en" else ""
    return (f"请将以下{INDEX_NAMES[source]}文本翻译为{INDEX_NAMES[target]}，"
            f"直接输出翻译结果，不要进行任何解释。{extra}\n\n{text}")


class LocalHyMTTranslator(LocalTranslator):
    model_id = "hy-mt2-1.8b"
    label = "Hy-MT2"
    translate_many = None       # a chat model answers one target at a time
    check_generated_output = False

    def _hybrid_layers(self, total_layers: int) -> int:
        """Partial GPU offload for Both: use all layers VRAM allows, keeping one on CPU."""
        if total_layers < 2:
            return 0
        free = gpu_budget.free_vram_mib()
        if free is None:
            return 0
        available = free - gpu_budget.reserve_mib("translating", self.model_id)
        needed = gpu_budget.MODEL_MIB.get(self.model_id, 0)
        if available <= 0 or needed <= 0:
            return 0
        affordable = int(available // (needed / total_layers))
        if affordable < 1:
            return 0
        return min(affordable, total_layers - 1)

    def _gpu_layers(self) -> int:
        """-1 for all GPU layers, 0 for CPU, or a positive partial layer count for Both."""
        mode = gpu_budget.device_mode("translating", self.model_id)
        if mode not in ("gpu", "both", "auto"):
            return 0
        if not _llama_cuda_ready():
            return 0
        if mode == "both":
            path = local_model.model_folder(self.model_id) / "model.gguf"
            layers = self._hybrid_layers(_gguf_block_count(path))
            if not layers:
                logging.getLogger(__name__).warning(
                    "local translation model=%s cannot split layers for Both; using CPU", self.model_id)
            return layers
        free = gpu_budget.free_vram_mib()
        needed = (gpu_budget.MODEL_MIB.get(self.model_id, 0)
                  + gpu_budget.reserve_mib("translating", self.model_id))
        return -1 if free is not None and free >= needed else 0

    def _load(self):
        if self._model is None:
            _release_other_translator(self)
            self._check_gpu_budget()
            # The CUDA wheel's llama.cpp DLLs still live beside NVIDIA DLLs; register their
            # folders even for a CPU-only load so the import succeeds.
            try:
                stt._add_gpu_libraries()
            except Exception:
                pass
            _prepare_llama_runtime()
            from llama_cpp import Llama
            path = local_model.model_folder(self.model_id) / "model.gguf"
            threads = _translation_threads()
            layers = self._gpu_layers() if not self._gpu_disabled_reason else 0
            try:
                self._model = Llama(str(path), n_ctx=2048, n_threads=threads, n_threads_batch=threads,
                                    n_gpu_layers=layers, verbose=False)
            except Exception as error:
                if not layers:
                    raise
                self._gpu_disabled_reason = f"GPU loading failed: {error}"
                logging.getLogger(__name__).warning(
                    "local translation model=%s %s", self.model_id, self._gpu_disabled_reason)
                layers = 0
                self._model = Llama(str(path), n_ctx=2048, n_threads=threads, n_threads_batch=threads,
                                    n_gpu_layers=0, verbose=False)
            self._device = "cpu" if layers == 0 else "cuda"
            self._threads = threads
            self._gpu_checked_at = time.monotonic()
            logging.getLogger(__name__).info(
                "local translation model=%s device=%s layers=%s threads=%s", self.model_id,
                self._device, layers, threads)

    def _configure_inference_threads(self) -> int:
        """Apply the current 1/2-thread budget to an already loaded llama.cpp context."""
        threads = _translation_threads()
        if threads == self._threads:
            return threads
        ctx = getattr(getattr(self._model, "_ctx", None), "ctx", None)
        if ctx is not None:
            try:
                from llama_cpp import llama_cpp as backend
                backend.llama_set_n_threads(ctx, threads, threads)
            except Exception as error:
                logging.getLogger(__name__).debug(
                    "local translation model=%s could not change threads: %s", self.model_id, error)
                return self._threads
            for holder in (self._model, getattr(self._model, "context_params", None)):
                if holder is not None:
                    if hasattr(holder, "n_threads"):
                        holder.n_threads = threads
                    if hasattr(holder, "n_threads_batch"):
                        holder.n_threads_batch = threads
        self._threads = threads
        return threads

    def _tokens(self, text):
        return self._model.tokenize(text.encode("utf-8"), add_bos=False)

    def _prompt(self, text, target, source):
        return hy_mt_prompt(text, target, source)

    def _generate(self, prompt):
        result = self._model.create_chat_completion(
            [{"role": "user", "content": prompt}], temperature=0.0, top_k=1, top_p=1.0,
            max_tokens=512, repeat_penalty=1.05)["choices"][0]
        return result["message"]["content"], result.get("finish_reason")

    def translate(self, text, target, likely_source="", heard=False):
        source = likely_source or guess_language(text)
        if source not in LANGUAGES or target not in LANGUAGES:
            raise TranslateError(f"Local {self.label} does not support this language in the app")
        if can_reuse_original(text, source, target) or not re.search(r"\w", text):
            return text
        problem = local_model.missing(self.model_id)
        if problem:
            error = TranslateError(problem)
            error.wait = 0
            raise error
        with _translation_slot():
            try:
                self._load()
                self._configure_inference_threads()
                prompt = self._prompt(text, target, source)
                if len(self._tokens(prompt)) > 1024:
                    raise ValueError(f"message too long for local {self.label}; split it into shorter messages")
                # Greedy, so a repeated line gets the same answer (engine.translators.Remembered).
                answer, finish = self._generate(prompt)
                answer = (answer or "").strip()
                if finish != "stop":
                    raise ValueError("translation did not finish; try a shorter message")
                if not answer:
                    raise ValueError("the model did not return a translation")
                if self.check_generated_output:
                    if is_chat_response(answer):
                        raise ValueError("the model answered with commentary instead of translating")
                    leaked = vietnamese_answer_problem(answer, target, source)
                    if leaked:
                        raise ValueError(f"the model returned {leaked} instead of translating into Vietnamese")
                if translation_loop(self._tokens(answer), self._tokens(text)):
                    raise ValueError("the translation kept repeating")
                if target in ("en", "vi") and mostly_chinese(answer):
                    raise ValueError("the model answered in Chinese instead of translating")
                wrong_script = target_script_problem(answer, target, source)
                if wrong_script:
                    if target == "vi" and wrong_script != "the model did not use the requested language":
                        raise ValueError(f"the model returned {wrong_script} instead of translating into Vietnamese")
                    raise ValueError("the model did not use the requested language")
                if target in ("zh", "yue"):
                    import zhconv
                    answer = zhconv.convert(answer, "zh-cn" if target == "zh" else "zh-hk")
                return " ".join(answer.split())
            except Exception as error:
                self._gpu_failed(error)
                err = TranslateError(f"Local {self.label} could not translate: {error}")
                err.wait = 0
                raise err from error


class LocalIndexTranslator(LocalHyMTTranslator):
    model_id = "index-translate-2b"
    label = "Index-Translate 2B"
    check_generated_output = True

    def _prompt(self, text, target, source):
        return index_prompt(text, target, source)


class LocalHyMT3Translator(LocalHyMTTranslator):
    check_generated_output = True

    def __init__(self, model_id="hy-mt3-1.8b", label="Hy-MT3 1.8B"):
        super().__init__()
        self.model_id = model_id
        self.label = label


translator = LocalTranslator()  # Share weights between typed text and both speech queues.
hy_mt_translator = LocalHyMTTranslator()
index_translator = LocalIndexTranslator()
hy_mt3_18b_translator = LocalHyMT3Translator("hy-mt3-1.8b", "Hy-MT3 1.8B")
hy_mt3_7b_translator = LocalHyMT3Translator("hy-mt3-7b", "Hy-MT3 7B")
ALL_TRANSLATORS = (translator, hy_mt_translator, index_translator,
                   hy_mt3_18b_translator, hy_mt3_7b_translator)
