"""Conservative NVIDIA memory checks for local translation alongside a game."""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess

from . import local_model

RESERVE_MIB = 3072
PROBE_INTERVAL_S = 10.0
# Include CUDA context and decoding workspace above the quantized weights.
MODEL_MIB = {"nllb-200-ct2": 1536, "hy-mt2-1.8b": 1536,
             "index-translate-2b": 2048,
             "hy-mt3-1.8b": 2048, "hy-mt3-7b": 8192,
             "large-v3-turbo": 1792, "phowhisper-small": 768, "sensevoice": 768,
             "qwen3-asr-0.6b": 1536, "qwen3-asr-1.7b": 4096,
             "fun-asr-mlt-nano": 1536, "rumble-2-flash": 1024}


def free_vram_mib() -> int | None:
    """Only one physical, unremapped GPU can be matched safely to CUDA device zero."""
    if os.environ.get("CUDA_VISIBLE_DEVICES", "0").strip() != "0":
        return None
    executable = shutil.which("nvidia-smi")
    if not executable:
        return None
    try:
        result = subprocess.run(
            [executable, "--query-gpu=memory.free", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, check=True, timeout=1.0,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        rows = result.stdout.strip().splitlines()
        if len(rows) != 1:
            return None
        free = int(rows[0].strip())
        return free if free >= 0 else None
    except (OSError, ValueError, subprocess.SubprocessError):
        return None


def cublas_available() -> bool:
    folders = [Path(folder) for folder in local_model.gpu_folders()]
    folders.extend(Path(folder) for folder in os.environ.get("PATH", "").split(os.pathsep) if folder)
    return all(any((folder / name).is_file() for folder in folders)
               for name in ("cublas64_12.dll", "cublasLt64_12.dll"))


def device_mode() -> str:
    """The saved local device choice: "auto", "gpu" or "cpu".

    VRCT_LOCAL_DEVICE still overrides the saved choice for source runs and tests; an invalid
    value stays CPU-only, matching the earlier override behavior."""
    raw = os.environ.get("VRCT_LOCAL_DEVICE", "").strip().lower()
    if not raw:
        from . import services
        raw = services.setting("local", "device").strip().lower()
    if raw in ("", "auto"):
        return "auto"
    if raw == "gpu":
        return "gpu"
    return "cpu"


def reserve_mib() -> int:
    """VRAM kept free for the game: only Auto mode requires the 3 GiB reserve."""
    return RESERVE_MIB if device_mode() == "auto" else 0


def select_device(runtime, model_id: str) -> tuple[str, str]:
    mode = device_mode()
    if mode == "cpu":
        reason = "CPU requested" if os.environ.get("VRCT_LOCAL_DEVICE", "").strip().lower() == "cpu" else (
            "CPU selected in Settings" if not os.environ.get("VRCT_LOCAL_DEVICE", "").strip() else
            "unknown VRCT_LOCAL_DEVICE value")
        return "cpu", reason
    if os.environ.get("CUDA_VISIBLE_DEVICES", "0").strip() != "0":
        return "cpu", "CUDA device mapping cannot be verified"
    if not cublas_available():
        return "cpu", "cuBLAS libraries are unavailable"
    try:
        if runtime.get_cuda_device_count() != 1:
            return "cpu", "requires one CUDA device"
        if "int8_float16" not in runtime.get_supported_compute_types("cuda"):
            return "cpu", "CUDA int8_float16 is unavailable"
    except Exception:
        return "cpu", "CUDA capability could not be checked"
    free = free_vram_mib()
    required = MODEL_MIB.get(model_id)
    if free is None or required is None:
        return "cpu", "free GPU memory could not be verified"
    reserve = reserve_mib()
    if free < required + reserve:
        return "cpu", (f"{free} MiB free; need {required + reserve} MiB including game reserve"
                       if reserve else f"{free} MiB free; need {required} MiB for this model")
    return "cuda", (f"{free} MiB free; reserving {reserve} MiB for the game" if reserve
                    else f"{free} MiB free; GPU selected in Settings")
