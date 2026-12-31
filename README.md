# ART – Asia realtime Translator

**[Download the latest release](https://github.com/SentoMinh/ART-Asia-realtime-Translator/releases/latest)** · Windows 10 1809+ / Windows 11 · x64

ART is a desktop overlay for VRChat that turns speech into text, translates it, and sends your voice or typed messages to the VRChat chatbox. It can also show subtitles on a SteamVR wrist panel.

> **Release status:** the latest published GitHub release is **v1.4.0**. The local `dist/1.3.1/` build is older and preserved.

**1.4.0** adds Rumble-2-Flash GPU (FP32) with on-demand CUDA runtime downloads, CUDA llama.cpp translation, per-role Auto/CPU/GPU/Both device selectors and tiered low/mid/high local presets.

**1.3.9** adds four optional local hearing models to the Local Model dialog: Qwen3-ASR 0.6B/1.7B, Fun-ASR-MLT-Nano 2512 and Rumble-2-Flash, all covering the app's target languages through sherpa-onnx.

**1.3.8** fixes speaker announcement rows for supported but unselected languages (for example Korean, Japanese or Chinese): they now show `【Speaking …】` instead of an empty `Speaker` row.

**1.3.7** fixes selected-language handling in local Whisper: it checks the detected language before forcing the chosen source language, so speaking Chinese while only English is selected is rejected/announced instead of being rewritten into English (`He's gone.`).

**1.3.6** enables Inverse Text Normalization (ITN) for Qwen (Alibaba Cloud) hearing, turning spoken numbers in Chinese and English audio into digits (for example `一百二十三` or `one hundred twenty-three` → `123`).

**1.3.5** adds the **Capture expressions** switch under Settings → Translation: when on, standalone interjections and laughter such as `haizz`, `ummm`, `oh` and `hahaha` are kept in subtitles and chatbox messages without calling a translation model; when off, they are ignored.

**1.3.4** adds wrist quick controls (`Aa` text size, `◐` panel darkness), normalizes local translation-memory whitespace and skips pure filler lines, and trims VR display tick work.

**1.3.3** adds Windows capture-endpoint mute detection for microphones: while Windows reports the selected endpoint muted, captured frames are discarded before voice detection and the level meter stays empty; unmuting resumes cleanly.

## What it does

- **Hears other players** from VRChat, a selected audio output, or several applications (Windows 11) and shows their speech plus translations in a scrolling chat log.
- **Hears your microphone**, translates what you say, and sends it to the VRChat chatbox.
- **Translates typed text** and sends it with the current language choices.
- **Mixes a running app's music** into your microphone on Windows 11 with the optional mixer.
- **Shows the chat log on your wrist** when SteamVR is running.

## Multiple application audio (source, Windows 11)

Settings → Sound → **Monitor source** can capture VRChat, one playback device, or up to
8 running applications. Each selected application is transcribed separately —
one app's detector state, pause, unknown-language announcements and repeated-line history
never mixes with another. Subtitle rows show the application name; microphone priority,
ordered chatbox output, the 144-character limit and the existing shared translation
budget are unchanged. Application capture and playback-device capture are exclusive.

Use the speaker button beside a selected application to mute its translation input.
The application stays selected and its Windows sound keeps playing. Click again to
resume; the mute choice is saved. The application picker and action buttons use
separate rows, with scrolling available when the Settings window is very narrow.

Choose an application by its executable path, so restarting the app keeps the choice
without trusting a reused PID (verified with Windows process creation timestamps).
Overlapping parent/child process trees are deduplicated so a child app is not captured
twice. Applications must be running and capture process-specifically; otherwise the
status names the missing app instead of recording all system sound. Process-specific
capture requires Windows 11, like the music mixer. Calibration works with exactly one
active application and shows a clear message when several are active.

This is source behavior. Live application-audio capture quality, Windows 10 and packaged
builds were not exercised for this change.

## What's new in 1.4.0

- **Rumble-2-Flash GPU (FP32):** a new optional local hearing model runs through the CUDA-enabled sherpa-onnx provider on NVIDIA GPUs and falls back to CPU when CUDA is unavailable. It is ~2.45 GB plus the one-time CUDA runtime; the existing INT8 hearing models stay CPU options.
- **Compact EXE, CUDA on first use:** the EXE keeps only CPU runtimes. Downloading the first GPU model also downloads the pinned, hash-checked NVIDIA CUDA runtime files and the CUDA llama.cpp/sherpa backends needed on this PC; source installs reuse their installed CUDA packages.
- **CUDA translation:** `llama-cpp-python` CUDA builds are used for local translation when an NVIDIA GPU is available and the device/VRAM budget allows it, with CPU fallback.
- **Per-role device selectors:** Hearing and Translating have separate device pickers (Auto, CPU, GPU, plus Both/hybrid layers for llama.cpp translators). Auto keeps the 3 GiB VRChat reserve; old shared device preferences migrate automatically.
- **Update notice:** What's new copy updated for 1.4.0 with Chinese and Vietnamese translations.

## What's new in 1.3.9

- **New local hearing models**: the Local Model dialog now offers **Qwen3-ASR 0.6B**, **Qwen3-ASR 1.7B**, **Fun-ASR-MLT-Nano 2512** and **Rumble-2-Flash** as pinned, hash-checked Hugging Face downloads. All four cover English, Chinese, Cantonese, Vietnamese, Japanese, Korean, Arabic, Hungarian and Thai; they run through the bundled `sherpa-onnx` runtime (1.13.4+).
- **Runtime handling**: Qwen3-ASR/Rumble share the `from_qwen3_asr` adapter, Fun-ASR uses `from_funasr_nano` with ITN; leading model language tags such as `language Vietnamese<asr_text>` are stripped and used as the language label, and Rumble's tag-only automatic result retries once with that language prompt. Hungarian script cues were added to automatic language guessing.
- **CPU benchmarks** (7 clips: vi/ja/ar/mixed/cantonese/en-noise/zh, 1 thread, this PC): Rumble-2-Flash load 1.3 s, median 0.13–0.30 RTF; Qwen3-ASR 0.6B load 2.45 s, 0.27–0.38 RTF; Fun-ASR-MLT-Nano load 4.09 s, 0.15–0.35 RTF; Qwen3-ASR 1.7B load 5.78 s, 0.52–0.91 RTF. Qwen3-ASR 0.6B gave the strongest overall transcripts; Rumble was fastest but weaker on Vietnamese/Cantonese/Arabic.
- **Update notice**: What's new copy updated for 1.3.9 with Chinese and Vietnamese translations.

## What's new in 1.3.8

- **Speaker language notices**: supported but unselected languages (Korean, Japanese, Chinese, Vietnamese, Thai, Arabic, Hungarian, etc.) now render their `【Speaking …】` announcement row instead of an empty Speaker row. Announcement rows are recognized by having a language code but no recognized text; normal supported-language lines keep showing their original and translation, and announcements are localized/copyable.
- **Update notice**: the What's new dialog copy is updated for 1.3.8 with Chinese and Vietnamese translations.

## What's new in 1.3.7

- **Local Whisper language guard**: before forcing a single selected source language, `LocalWhisper` now runs Whisper's language detection. If another language is detected with at least 80% confidence, it transcribes in that detected language instead of forcing the selected language token, preventing Whisper from translating `他走了` into `He's gone.` when only English is selected. Unselected microphone speech is rejected (typing cancelled); confident unselected speaker speech is announced as `【Speaking …】`. The existing low-confidence retry in the selected language remains for accented or short speech.
- **Chinese forced-decode guard**: when Chinese is selected, a confident non-Chinese detection is kept instead of being rewritten into Chinese; mixed lines containing Han characters are unchanged.
- **Update notice**: the What's new dialog copy is updated for 1.3.7 with Chinese and Vietnamese translations.

## What's new in 1.3.6

- **Qwen hearing numbers**: Qwen (Alibaba Cloud) `qwen3-asr-flash` now sends `enable_itn: True`, so spoken numbers in Chinese and English audio become digits (for example `一百二十三` or `one hundred twenty-three` → `123`). ITN applies only to Chinese and English audio per the provider's API; other languages and all other hearing providers are unchanged.
- **Update notice**: the What's new dialog now lists the 1.3.6 Qwen change with Chinese and Vietnamese translations.

## What's new in 1.3.5

- **Capture expressions**: Settings → Translation has a new **Capture expressions** switch, off by default. When on, standalone interjections and laughter such as `haizz`, `ummm`, `oh` and `hahaha` are kept as original subtitles and chatbox lines without calling a translation model. When off, those lines are ignored. Recognized ordinary words, greetings and sentences that merely contain an expression are unaffected.
- **Broad expression recognition**: covers common English/Vietnamese interjections and laughter, repeated laughter and sighs, Chinese/Japanese/Korean interjections, long vowel marks and small kana; ambiguous lexical words such as `嘻哈` (hip-hop), `야자` (palm/evening study) and `もう` (already) are rejected, and lines containing digits are not treated as expressions.
- **Expression display and chatbox**: expression rows show the original text once with no fake translation arrow or language announcement, even if recognition attaches an unlisted language; the chatbox sends the expression once. Repeated short expressions keep the existing 15 s music-loop suppression.
- **Update notice**: the What's new dialog now lists current release highlights with Chinese and Vietnamese translations.

## What's new in 1.3.4

- **Wrist quick controls**: `Aa` cycles text size and `◐` cycles panel darkness directly on the SteamVR wrist panel.
- **Translation memory**: whitespace/Unicode normalization and pure filler-line bypass reduce unnecessary local model calls without merging different punctuation or casing.
- **VR display**: fewer per-tick settings scans and pixel-rounded cursor coordinates.

## What's new in 1.3.3

- **Microphone mute detection**: Windows capture-endpoint software mute (including virtual audio devices and the default endpoint) stops microphone frames before voice detection and clears the level bar; unmuting resumes cleanly.

## What's new in 1.3.2

- **Mixed Mandarin–English speech keeps both languages**: English names, game terms and mixed lines are no longer cut away by a single-language label.
- **Real replies that mention “thanks for watching”** are no longer mistaken for a video sign-off and deleted.
- **A repeated long sentence** is no longer suppressed as a music loop.
- **Hearing diagnostics** now record why a sentence ended and why a line was rejected in `engine.log`.
- **Language checks follow the selected source languages**: recognized text containing an unselected script is rejected, with one retry in the selected languages for suspect multi-language Auto results. Confident speech in an unselected language is shown as a `【Speaking ...】` notice instead of being translated; unselected microphone speech is rejected.
- **Translation output checks guard the target script**: unselected-script output is rejected, with quoted foreign words allowed.
- **Mixed English words stay visible**: in a Chinese, Vietnamese or other non-English sentence, original English words are kept beside their translation in parentheses, e.g. `我爱money` -> `tôi yêu tiền(money)`; English-target translations are not parenthesized.
- **Local model choices updated**: Index-Translate 2B and Hy-MT3 1.8B/7B are available alongside NLLB and Hy-MT2; removed Qwen3 1.7B and Qwen3.8 27B keep cleanup cards. The Local Model dialog offers **Manual** and **Presets** tabs and a **Local device** Auto/GPU/CPU selector.
- **App updates contact GitHub only**: the update mirror override was removed. Model downloads still use Hugging Face with HF-Mirror fallback.
- **Engine and UI fixes** improve GPU selection, local-hearing fallback, model-queue handling, VAD calibration, monitor/Settings responsiveness and API-key redaction.

## What's new in 1.2.0

- **Setup can no longer be skipped**: the first-run card has only **Get Started**, and Escape or Close cannot dismiss it. The guided manual can still be skipped.
- The chat panel starts with the **version banner** as its first line; new lines push it up.
- The guided manual's **circular highlight now surrounds the whole hovered button**, with smooth edges and no added outline.
- The **microphone picker no longer starts highlighted**; Tab still reaches it.

## What's new in 1.1.0

- First launch asks for **English, 中文 or Tiếng Việt** and uses that language for setup and the guided manual.
- **Local AI is the default**: Whisper large-v3-turbo and NLLB-200 are recommended and selected immediately.
- **Self-hosted setup** accepts a URL, optional API key, fetches the model list, and saves the server by name under **Services/API**.
- The **guided manual** highlights each control, supports Skip/Next, and lets you click the highlighted button.
- **Settings** stays beside the pin; toolbar utilities moved into the **More actions** arrow.
- The music dialog warns when very loud music can affect translation.

Earlier changes are in [CHANGELOG.md](CHANGELOG.md).

## Requirements

- 64-bit Windows 10 version 1809 or newer, or Windows 11.
- VRChat in desktop mode, windowed or borderless if you want the overlay above the game.
- A microphone for voice input; VRChat OSC enabled for chatbox messages.
- The release EXE/ZIP includes Python, Qt and the Microsoft Visual C++ runtime libraries. **No separate setup script is needed.**
- Local models download on first use. An NVIDIA GPU is optional; the app also runs local models on CPU, and AMD Vulkan Whisper is available on compatible drivers.

## Quick start

1. Download the EXE or ZIP from the [latest release](https://github.com/SentoMinh/ART-Asia-realtime-Translator/releases/latest). If you use the ZIP, extract it first.
2. Open `VRChat-Translator-<version>.exe`. Windows SmartScreen may warn because the build is not code-signed: **More info → Run anyway**.
3. In VRChat, enable **Action Menu → Options → OSC → Enabled**.
4. Complete the first-run language screen and required setup, then follow the short manual. The manual can be skipped.
5. Open **Settings (gear)** to choose models, microphone, subtitles and chatbox options.

The VRChat status light and tooltip show whether the game and OSC were found.

## First-run setup

### Local AI

Local models are selected by default:

- **Hearing:** Whisper large-v3-turbo (NVIDIA) or Whisper turbo · Vulkan (AMD), with SenseVoice and PhoWhisper alternatives.
- **Translating:** NLLB-200, with Index-Translate 2B, Hy-MT3 1.8B and Hy-MT2 1.8B as alternatives. More models are in **Settings → Models**.

Whisper large-v3-turbo and NLLB-200 are marked **Recommended**. The GPU build that does not match the PC is disabled. Chosen models are equipped immediately; downloads continue in the background.

### Self-hosted / Online models

Select **Self-hosted** to use an OpenAI-compatible server:

1. Enter the server address, for example `https://your-server.example/v1`.
2. Add an API key if the server requires one.
3. Click **Fetch models**.
4. Pick **Hearing model** and **Translating models**.
5. Give the service a name in the small save window.

The named service is stored in **Settings → Services/API** with its URL, key and model choices. Changing the model dropdowns updates the saved service.

## Main window

| Control | What it does |
|---|---|
| VRChat status | Connection, OSC and capture status; hover for details. |
| Microphone arrow + mic button | Choose the input device and turn **my mic → chatbox** on or off. |
| Speaker arrow + speaker button | Choose the subtitle source and turn **other players → subtitles** on or off. |
| **More actions** arrow | Move to VRChat, music, voice detector, window language, VR and clear chat. |
| **Pin** | Keep the window above the game. |
| **Gear** (beside the pin) | Open Settings. |
| I speak / They speak / Translated to | Pick up to three languages for each role. |
| Text box + Send | Type a message, press Enter, and send the translation. The arrow beside Send chooses the typed-text target. |
| Minimise / Maximise / Close | Standard window controls. |

The manual does not cover the three window-control buttons, and highlighted controls can be clicked while it is open.

## Models and services

### Local models

The app's speech and target languages are English, Chinese (Mandarin), Cantonese, Vietnamese, Japanese, Korean, Arabic, Hungarian and Thai.

| Model | Job | Notes |
|---|---|---|
| Whisper large-v3-turbo | Hearing | Fast NVIDIA option; app languages including Thai. |
| Whisper turbo · Vulkan (AMD) | Hearing | whisper.cpp/Q5; Vulkan-compatible AMD GPUs. |
| SenseVoice Small | Hearing | Lightweight CPU option; no Vietnamese. |
| PhoWhisper Small | Hearing | Vietnamese specialist; CPU. |
| NLLB-200 CTranslate2 | Translation | Low-latency default; CPU or CUDA when the game reserve allows. |
| Hy-MT2 1.8B | Translation | Optional translator; CPU or GPU when llama.cpp GPU offload is available and the device budget allows. Better wording on a small test, slower than NLLB. |
| Index-Translate 2B (Q4_K_M) | Translation | Optional low-latency translator from the December 2026 local replay; CPU/CUDA when the game reserve allows. |
| Hy-MT3 1.8B (Q4_K_M) | Translation | Optional compact translator from the December 2026 local replay; CPU/CUDA when the game reserve allows. |
| Hy-MT3 7B (Q4_K_M) | Translation | Optional higher-quality translator from the December 2026 local replay; needs more RAM and CPU time. |
| Rumble-2-Flash GPU (FP32) | Hearing | Faster CUDA hearing on NVIDIA GPUs; includes a one-time CUDA runtime download and falls back to CPU. |

Model downloads resume after interruptions, are checked before use, and can be deleted from **Settings → Models**. Hugging Face downloads fall back to HF-Mirror when the original connection fails. Local Qwen models are no longer offered; existing files remain available for cleanup in Settings → Models.

**Local Model dialog:** Open **Settings → Models → Local Model → Set up…**. The dialog has two tabs:

- **Manual:** every local hearing and translation model with its own download, use, and delete controls.
- **Presets:** ready-made setups for **Low-end PC** (Qwen3-ASR 0.6B + NLLB-200), **Mid-range PC** (Qwen3-ASR 0.6B + Hy-MT3 1.8B; Whisper turbo is the GPU alternate), and **High-end PC** (Rumble-2-Flash GPU FP32 on NVIDIA or Qwen3-ASR 0.6B otherwise + Hy-MT3 7B). Applying a preset selects its models, activates ready ones, and downloads missing ones (including the one-time CUDA runtime on NVIDIA) in the background.

**Local device** choices sit beside each model picker under **Settings → Models** (Hearing and Translating separately). Each model offers only the modes its runtime can execute:

- **Auto** (recommended when GPU use is measured beneficial for a CPU/GPU model) uses the GPU only when the model and the 3 GiB VRChat reserve fit in free VRAM; otherwise it stays on CPU.
- **GPU** prefers the GPU even when the 3 GiB reserve is not free; it still falls back to CPU if CUDA cannot run the model.
- **CPU** always uses the processor.
- **Both** (llama.cpp translation models only) splits layers between GPU and CPU according to free VRAM.

Models whose evidence recommends CPU default to CPU; GPU-only models show only GPU and CPU-only models show only CPU. Existing saved `local.device` preferences migrate to both roles. Changing a role's device releases that role's resident weights so the next load uses the new mode.

### Services/API

Configure one or more OpenAI-compatible domains under **Settings → Services/API** or the first-run online section. Each domain has its own name, URL, key and model choices. **Fetch models** queries `/models`; **Connect** checks the endpoint. API keys are stored in plain text under your Windows profile, not uploaded anywhere except the service you configure.

Hearing and Translating are independent choices. Local mode keeps both steps on this PC. Translation stays within the selected service; there is no silent fallback to another provider.

## Files and privacy

- `%APPDATA%\VRChat-Translator\ui.json` — window, language, audio and model settings.
- `%APPDATA%\VRChat-Translator\models.json` — service URLs, keys, model choices and fetched model lists in plain text.
- `%LOCALAPPDATA%\VRChat-Translator\engine.log` — speech, language, translation and timing diagnostics.
- `%LOCALAPPDATA%\VRChat-Translator\local-model\` — downloaded local model files.

Speech and typed text are sent only to the service selected under **Settings → Models**. No provider key is sent to GitHub during update checks.

## Troubleshooting

- **No VRChat status:** start VRChat first and enable OSC in its Action Menu.
- **No subtitles:** check the speaker button and subtitle source, then the voice detector setting.
- **No translation:** open `engine.log`; check the selected service, URL/key and model names. Use **Connect** or **Fetch models** in Settings.
- **Music is silent:** see [Music setup](MUSIC_SETUP.md). Selected-app music requires Windows 11.
- **Update check cannot reach GitHub:** app updates contact GitHub only; transfer a release manually if GitHub is unreachable.

Optional environment overrides:

| Variable | Effect |
|---|---|
| `VRCT_NO_UPDATE=1` | Skip the source updater used by `run_ui.bat`. |
| `VRCT_CPU_THREADS=2` | Use two local-inference threads instead of one. |
| `VRCT_LOCAL_DEVICE=cpu` | Override the Local device setting (`cpu`, `gpu`, or `auto`). |
| `VRCT_PROCESS_PRIORITY=normal` | Do not lower the process priority while gaming. |
| `VRCT_VR_DIAGNOSTICS=1` | Add VR timing/input-loss summaries to `engine.log`. |

## Build from source

### Prerequisites

- Windows 10 1809+ / Windows 11 x64.
- [Python 3.12](https://www.python.org/) and [uv](https://docs.astral.sh/uv/).
- PowerShell 5.1 or newer (PowerShell 7 also works).
- Optional native mixer: Visual Studio 2022 C++/ATL and Windows SDK 10.0.26100. See [apo/README.md](apo/README.md).
- Optional AMD Whisper runtime: Vulkan SDK with `glslc`, CMake and Visual Studio 2022. See [tools/build-whisper-vulkan.ps1](tools/build-whisper-vulkan.ps1).

The release EXE bundles the Microsoft Visual C++ runtime DLLs; a separate system install script is not required.

### Set up the environment

```powershell
git clone https://github.com/SentoMinh/ART-Asia-realtime-Translator.git
cd ART-Asia-realtime-Translator

uv venv .venv-app --python 3.12
# CPU-only local translation:
uv pip install --python .venv-app\Scripts\python.exe -r requirements.txt `
  --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cpu
# NVIDIA CUDA local translation (source):
# uv pip install --python .venv-app\Scripts\python.exe -r requirements.txt `
#   --extra-index-url https://abetlen.github.io/llama-cpp-python/whl/cu124
```

`requirements.txt` contains the runtime, local-model, test and packaging dependencies. The Windows wheel for `llama-cpp-python` needs the extra index shown above. For GPU hearing with sherpa-onnx on source installs, replace the PyPI `sherpa-onnx` package with the CUDA 12/cuDNN 9 wheel and install the NVIDIA CUDA runtime wheels (`nvidia-cufft-cu12`, `nvidia-cuda-nvrtc-cu12`, `nvidia-nvjitlink-cu12`). The packaged EXE keeps CPU runtimes and downloads CUDA files on first use with a GPU model.

### Run

```powershell
.venv-app\Scripts\python.exe -m ui.main          # real capture
.venv-app\Scripts\python.exe -m ui.main --demo   # example lines, no capture
```

`run_ui.bat` does the same and checks the source updater first; set `VRCT_NO_UPDATE=1` while developing.

### Tests

The automated test suite is kept in the **private development checkout** and is intentionally not published in the public repository. With that checkout:

```powershell
.venv-app\Scripts\python.exe -m pytest tests
.venv-app\Scripts\python.exe -m pytest tests/test_ui.py -q
```

Qt tests set `QT_QPA_PLATFORM=offscreen` themselves. Tests isolate `APPDATA`/`LOCALAPPDATA`, HTTP, audio and model runtimes; do not point them at real credentials or model caches.

### Build the release

The one-file build needs the native Whisper Vulkan DLL at `assets/whisper-vulkan/art_whisper_vulkan.dll` (or pass `-WhisperBuild <dir>`). The validated mixer DLL directory can be passed with `-MixerBuild`.

```powershell
powershell -File tools\build.ps1 -DistPath dist\1.4.0 `
  -MixerBuild <validated-mixer-dir>

powershell -File tools\build.ps1 -Folder -DistPath dist\1.4.0 `
  -MixerBuild <validated-mixer-dir>
```

The first command creates the one-file EXE; `-Folder` creates the extractable folder and a ZIP. Build outputs are copied to `dist\`.

Check the packaged program with isolated settings:

```powershell
$env:APPDATA = "$PWD\selfcheck\appdata"
$env:LOCALAPPDATA = "$PWD\selfcheck\localappdata"
.\dist\1.4.0\VRChat-Translator.exe --selfcheck
Get-Content "$env:LOCALAPPDATA\VRChat-Translator\selfcheck.txt"
```

### Release checklist

1. Bump `ui/__init__.py` and add a `CHANGELOG.md` entry.
2. Run the full test suite in the private checkout.
3. Build the EXE and folder ZIP; pass the validated native mixer directory.
4. Run the packaged `--selfcheck` with isolated AppData.
5. Generate `SHA256SUMS.txt` and update README/release notes.
6. Export committed source with `tools/export_public.py` into a **clean** public checkout. The export excludes tests and other private development files.
7. Commit/tag `v<version>` in the public repository and upload the assets with GitHub Releases.

Never run `tools/export_public.py` against a populated checkout with local files you want to keep: it removes files that are not part of the committed export.

## Project layout

```text
ui/       PySide6 window, settings, first-run flow and the guided manual
engine/   voice detection, speech-to-text, translation and model downloads
vrc/      VRChat window discovery, OSC chatbox, audio capture
vr/       SteamVR wrist display and controller input
apo/      optional Windows microphone mixer
driver/   earlier virtual-microphone prototype (reference only)
tools/    build, preview, snapshot and release helpers
assets/   icons, VR hand data and native Whisper Vulkan runtime
tests/    automated tests (private development checkout only)
```

## Documentation

- [CHANGELOG.md](CHANGELOG.md) — behavior changes and validation notes.
- [CODEBASE.md](CODEBASE.md) — developer architecture map.
- [MUSIC_SETUP.md](MUSIC_SETUP.md) — music routing and compatibility.
- [LOCAL_TRANSLATION_PLAN.md](LOCAL_TRANSLATION_PLAN.md) — local model choices and checks.
- [LATENCY_REPORT.md](LATENCY_REPORT.md) — timing measurements and limits.
- [VR_OVERLAY_INVESTIGATION.md](VR_OVERLAY_INVESTIGATION.md) — SteamVR cursor/input findings.
- [ART Project Guide](ART%20Project%20Guide.md) — full project walkthrough.
