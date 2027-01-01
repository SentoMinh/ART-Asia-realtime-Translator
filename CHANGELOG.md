# Change log

## 1.4.1 - 1 January 2027 - Reliable translation queue, faster local translation, smooth resize and Chatbox languages picker

Source and release version is **1.4.1** (published 1 January 2027). Full test suite: **1,317 tests passed in 90.47 s** on 1 January 2027. The packaged one-file EXE and folder build passed `--selfcheck` under isolated AppData; live VRChat/SteamVR headset validation remains tracked in issue #1.

- **No skipped speech translations:** removed the pending-sentence cap, 10 s stale guards and 4-slot per-source translation cap so every recognized line is queued and translated. Kept microphone priority and ordered chatbox output; removed the two "Translation skipped..." UI strings.
- **Local translation speed:** `Both` hybrid llama.cpp translation now uses all VRAM-affordable layers (up to all but one) instead of capping at half. Local chat translation temporarily uses the second allowed CPU thread for 10 s after a translation backlog (explicit `VRCT_CPU_THREADS` still wins). Native CPU access violations reset resident weights for a fresh next request. Rejected a combined Vietnamese+Chinese prompt because it was slower and risked format/quality. On this PC, warm 5-line Hy-MT2 EN->VI median was 578 ms on one CPU thread vs 382 ms on two; 200-row log drag resize was ~0.64 ms/step with ~93 ms one-time reflow after release.
- **Window resize and preset layout:** cached header metrics and skipped header refitting on height-only resizes; cached greeting font-size/style work; skipped unchanged backdrop geometry/native window moves and repaints; froze the wrapped log body during native edge drags/rapid resize bursts once the log is heavy, with one reflow when resizing settles. Local Model Presets now live in a scroll area with full wrapped description heights instead of clipped text.
- **VR long-session polish and wrist interactions:** `LogView` detaches expired rows from the layout and hides them immediately so deferred deletion cannot keep old rows painting; `WristPanel` reuses its frame buffer; `WristDisplay` caches cursor image bytes and ticks at 30 Hz while a look-only panel is hidden (returning to 125 Hz when looking/cursor active). In the wrist chat, a trigger tap on a source or translated label copies that specific line (including any of the up-to-3 panel translations), and a trigger drag anywhere in the chat scrolls the log; drag scrolling is capped at the render rate like the thumbstick and cancels safely on lost input/tracking. Shared `LogRow` copy feedback emits changes so the wrist picture redraws immediately.
- **Chatbox languages picker on the main language row:** added a fourth Auto/custom picker next to Translated to for the languages sent to VRChat. Auto follows They speak / last heard / English; explicit selection picks up to 3 chatbox languages. It stays separate from Translated to, syncs with Settings, updates the Send target, retranslates, and has a tutorial step. **Speaker chatbox output** (`Add Speaker words`) now also captures and translates `Chatbox languages` instead of using only the first panel translation; multiple selected languages send the original once with each translation on separate lines, and a single selected language keeps the `translation (original)` format.
- **Tests:** targeted suites passed during development (engine/local throughput 566, resize/preset/VR 304, chatbox/UI/first-run/onboarding 201, VR interactions 137); final full suite **1,317 passed in 90.47 s**. The one-file EXE and folder ZIP both passed packaged `--selfcheck` under isolated AppData. Live VRChat/SteamVR/GPU/headset validation remains pending (#1/#8).
- **Backlog:** public issues #5-#14 were added to the GitHub Project and linked in `ROADMAP.md`; issue #8 tracks the next release validation.

## 1.4.0 - 31 December 2026 - Rumble-2-Flash GPU (FP32), on-demand CUDA runtime and CUDA translation

Source version is **1.4.0**. Full test suite: **1,288 tests passed in 66.32 s** on 31 December 2026. The packaged one-file EXE and folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks remain unverified.

- **New optional GPU hearing model:** **Rumble-2-Flash GPU (FP32)** is listed in the Local
  Model dialog as a pinned, SHA-256-verified Hugging Face download (~2.45 GB) from
  `csukuangfj/sherpa-onnx-rumble-2-flash-2026-12-04`. It uses the CUDA-enabled sherpa-onnx
  provider when available and falls back to CPU otherwise; the existing INT8 Rumble and
  default saved selections are unchanged. On the RTX 5070 12 GB test PC (7 clips, 1 thread,
  explicit language/Auto prompt) GPU medians were vi/ja/ar 0.84/0.43/0.62 s vs INT8 CPU
  1.22/0.81/1.03 s, Cantonese 1.71 vs 3.34 s and noisy Chinese 1.09 vs 3.46 s; VRAM use is
  ~3.5 GB and the decoder loop still uses about one CPU core per utterance.
- **Compact EXE with on-demand CUDA runtime:** the packaged base program now bundles only CPU
  runtimes (including the 8 MB CPU `llama-cpp-python` DLLs) and excludes the CUDA-only
  `ggml-cuda.dll` and `onnxruntime_providers_cuda.dll`. On an NVIDIA PC, downloading the first
  GPU model also fetches the pinned, SHA-256-checked CUDA runtime files it needs (NVIDIA
  cuBLAS/cuDNN/cuFFT/cuda-runtime wheels, the sherpa-onnx CUDA provider wheel and/or the
  `llama-cpp-python` cu124 wheel); files already installed from source packages are reused.
  `tools/build.ps1` swaps in the verified CPU llama.cpp wheel while building and restores the
  CUDA wheel afterwards.
- **CUDA llama.cpp translation:** `llama-cpp-python 0.3.36-cu124` works with the app's DLL
  loading and VRAM/device budget; packaged builds load the downloaded CUDA DLLs through
  `LLAMA_CPP_LIB_PATH`. On this PC Hy-MT2 1.8B translated short test sentences in 0.08-0.09 s
  with 0.05-0.09 s CPU time on CUDA (after ~1.3-1.8 s load) vs ~1.55 s wall/CPU on CPU; the
  first-ever CUDA run took ~44 s while the driver JIT-compiled kernels for the RTX 5070.
  `requirements.txt` notes the cu124 wheel index and now includes `nvidia-cuda-runtime-cu12`.
- **Per-role device selectors (Auto/CPU/GPU/Both):** Settings → Models now has separate device pickers for Hearing and Translating; old shared `local.device` preferences migrate to both roles. CPU/GPU models offer Auto (recommended for GPU-preferred models, keeping the 3 GiB VRChat reserve and falling back to CPU when unsafe), CPU and GPU; llama.cpp translators also offer Both (split layers between GPU/CPU based on free VRAM); GPU-only and CPU-only models show only their executable mode. `VRCT_LOCAL_DEVICE` still overrides both roles (including `both`/`hybrid`). Local dialogs, queue/runtime budget checks and CUDA readiness use role- and model-aware choices.
- **Tiered presets:** Low-end PC now uses Qwen3-ASR 0.6B + NLLB-200 (all nine languages; Rumble INT8 noted as a faster alternative); Mid-range PC uses Qwen3-ASR 0.6B + Hy-MT3 1.8B (Whisper turbo noted as GPU alternate); High-end PC uses Rumble-2-Flash GPU FP32 on NVIDIA or Qwen3-ASR 0.6B otherwise + Hy-MT3 7B, with download/VRAM cautions. First-run model pickers also list Qwen3-ASR 0.6B, Rumble, Rumble GPU FP32 and Hy-MT3 7B. Preset descriptions translated in `_ZH`/`_VI`. Saved defaults are unchanged.
- **CUDA readiness/UI:** `_sherpa_cuda_ready()` verifies the provider and NVIDIA DLLs instead
  of relying on the CPU-only Python `onnxruntime` package; `_llama_cuda_ready()` verifies the
  llama.cpp backend; GPU runtime downloads are included in model payload/progress, model-queue
  readiness and the Settings model card; the Rumble GPU card is labelled GPU / CPU and new
  strings are translated in `_ZH`/`_VI`.
- **Experiments not shipped:** Qwen3-ASR 0.6B FP32 was exported from the official checkpoint
  and ran on CUDA (~4.3 GB VRAM, vi/ja/ar 0.87/0.81/1.27 s vs INT8 CPU 1.52/1.55/1.96 s,
  Cantonese 3.52 vs 6.27 s) but is not in the catalog yet pending a public Hugging Face model
  repo upload; Fun-ASR-MLT-Nano FP32 was exported and benchmarked (~3 GB VRAM, no speed gain
  over INT8 CPU, worse Cantonese/noise2) and rejected; Qwen3-ASR 1.7B FP16 and all INT8 CUDA
  attempts remained CPU/transfer-bound and stay CPU.

## 1.3.9 - 30 December 2026 - Qwen3-ASR, Fun-ASR-MLT-Nano and Rumble-2-Flash local hearing

Source and release version is **1.3.9** (published 30 December 2026). Full test suite:
**1,268 tests passed in 59.46 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks
remain unverified.

- **New optional local hearing models:** the Local Model dialog now lists and downloads
  pinned, SHA-256-verified sherpa-onnx models **Qwen3-ASR 0.6B** (~987 MB), **Qwen3-ASR
  1.7B** (~2.40 GB), **Fun-ASR-MLT-Nano 2512** (~1.01 GB) and **Rumble-2-Flash** (~658 MB).
  All four cover English, Chinese, Cantonese, Vietnamese, Japanese, Korean, Arabic,
  Hungarian and Thai. Existing presets/default selections are unchanged.
- **Runtime adapters:** `LocalQwen3ASR` routes Qwen3-ASR 0.6B/1.7B and Rumble-2-Flash
  through `sherpa_onnx.OfflineRecognizer.from_qwen3_asr`; `LocalFunASRNano` routes
  Fun-ASR-MLT-Nano through `from_funasr_nano` with ITN enabled. Both share CPU/optional
  ONNX-CUDA provider selection with automatic CPU fallback and VRAM budget entries.
  `requirements.txt` now requires `sherpa-onnx>=1.13.4`.
- **Output/language handling:** leading `language <Name>` tags from Qwen3-ASR 1.7B and
  Rumble-2-Flash (`language Vietnamese<asr_text>`, `language Japanese。…`, etc.) are
  stripped and used as the language label; when Rumble returns only a tag in Auto mode
  (observed on Vietnamese), it retries once with that language prompt. Selected languages
  are not forced into these models, avoiding the Whisper-style translation bug. Hungarian
  accented-letter cues were added to `guess_language`, and the 1.7B card shows the large
  model caution.
- **CPU benchmark on this PC** (7 clips vi/ja/ar/mixed/cantonese/en-noise/zh; 1 app thread;
  median RTF per clip): Rumble-2-Flash load 1.30 s, 0.132–0.303 RTF, peak working set
  ~1.1 GB, fastest but weaker on Vietnamese/Cantonese/Arabic; Qwen3-ASR 0.6B load 2.45 s,
  0.270–0.381 RTF, ~1.19 GB peak RSS, strongest overall transcripts; Fun-ASR-MLT-Nano load
  4.09 s, 0.153–0.350 RTF, ~1.65 GB peak RSS, good Vietnamese/Cantonese but spacing/noisier
  English; Qwen3-ASR 1.7B load 5.78 s, 0.518–0.908 RTF, ~2.40 GB peak RSS, slower but
  strong Japanese/Vietnamese/Chinese. With `VRCT_CPU_THREADS=2`, short-clip medians
  improved to Rumble 0.54–0.79 s, Qwen3-ASR 0.6B 1.00–1.34 s, Fun-ASR 0.74–1.04 s and
  Qwen3-ASR 1.7B 2.13–2.84 s. These are synthetic test clips on this PC, not a live
  VRChat benchmark.
- **Update notice/tests:** What's new copy updated/localized in `_ZH`/`_VI`; tests cover
  pinned metadata, factory routing/options, prefix cleanup and Rumble retry, Hungarian
  guessing, CPU availability and model cards.

## 1.3.8 - 30 December 2026 - Speaker language announcement rows

Source and release version is **1.3.8** (published 30 December 2026). Full test suite:
**1,252 tests passed in 60.09 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks
remain unverified.

- **Speaker announcement rendering fix:** when a speaker used a supported language outside
  the selected source languages (for example Korean, Japanese, Chinese, Vietnamese, Thai,
  Arabic or Hungarian), the engine emitted an announcement row with `src_lang` set and no
  recognized text, but `LogRow.other_language()` returned empty for any language in `LANGS`,
  producing an empty `Speaker` row in the log. Announcement rows are now recognized by a
  language code with no original/translation/panel targets, and render the localized
  `【Speaking …】` notice (copyable via the existing click-to-copy path). Normal lines in
  supported languages keep showing their original and translation; unsupported languages
  (Spanish, Russian, etc.) keep their existing notice behavior.
- **Update notice and tests:** What's new dialog copy updated for 1.3.8 in `_ZH`/`_VI`;
  existing announcement test now asserts the rendered Korean notice and its Vietnamese
  localization.

## 1.3.7 - 30 December 2026 - Local Whisper selected-language guard

Source and release version is **1.3.7** (published 30 December 2026). Full test suite:
**1,252 tests passed in 55.24 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks
remain unverified.

- **Selected-language Whisper fix:** with a single explicit source language, `LocalWhisper`
  forced that language token into faster-whisper, which made Whisper translate speech in
  another language into the selected language (for example Chinese `他走了` under
  English-only selection became `He's gone.` and bypassed the script filter). `LocalWhisper`
  now runs Whisper's language detection first; when another language is detected at >= 80%
  confidence it transcribes with that detected language instead of forcing the selected
  token. Unselected microphone speech is therefore rejected and typing is cancelled;
  confident unselected speaker speech is announced as `【Speaking …】`. Low-confidence
  detections still retry with the selected language, preserving guidance for accented or
  short speech.
- **Chinese selection guard:** when Chinese is selected, a confident non-Chinese detection
  is kept as that language (so unselected English is rejected/announced) instead of being
  rewritten by a forced `zh` retry; mixed lines with Han characters keep the existing path.
- **Update notice and docs:** What's new dialog copy is updated for 1.3.7 and translated in
  both `_ZH` and `_VI`; README, project guide, recognition report, architecture notes and
  version references updated. Regression tests cover confident language mismatch, uncertain
  detection fallback, Chinese forced-decode guard, microphone rejection and speaker
  announcement through a fake faster-whisper model.

## 1.3.6 - 30 December 2026 - Qwen hearing Inverse Text Normalization

Source and release version is **1.3.6** (published 30 December 2026). Full test suite:
**1,246 tests passed in 54.91 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks
remain unverified.

- **Qwen hearing ITN:** `CloudHearing` now sends `asr_options.enable_itn: True` for the
  Qwen (Alibaba Cloud) `qwen3-asr-flash` hearing path. Per the provider API, Inverse Text
  Normalization applies only to Chinese and English audio and converts spoken numbers such
  as `一百二十三` or `one hundred twenty-three` into digits (`123`). Other languages and all
  other hearing providers are unchanged; changing language selection still sends the
  requested `asr_options.language` as before.
- **Update notice:** the What's new dialog copy is updated for 1.3.6 and translated in both
  `_ZH` and `_VI`, noting the Qwen change and that 1.3.5 features remain available.
- **Regression tests:** Qwen request test now asserts `enable_itn` is `True` while keeping
  the language-option and response parsing checks; i18n key/parity and notice tests updated.

## 1.3.5 - 30 December 2026 - Capture expressions toggle

Source and release version is **1.3.5** (published 30 December 2026). Full test suite:
**1,246 tests passed in 92.86 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset checks
remain unverified.

- **Capture expressions switch:** Settings → Translation adds **Capture expressions**
  (default off). When on, standalone interjections and laughter such as `haizz`, `ummm`,
  `oh` and `hahaha` are kept in subtitles and chatbox messages as their original text
  without calling a translation model. When off, those lines are ignored (microphone typing
  is cancelled, nothing is shown or sent). Ordinary words, greetings and sentences that
  merely contain an expression are unchanged.
- **Classifier:** `engine/expressions.py` matches standalone expression lines across
  English/Vietnamese (interjections, sighs, laughter, fillers including `er`/`erm`/`ờ`),
  Chinese, Japanese (including long vowel marks and small kana normalization) and Korean;
  repeated Latin/Hangul/CJK laughter patterns are supported. Lines containing digits are
  rejected, and ambiguous lexical words (`嘻哈` hip-hop, `야자` palm/evening study, `자야`,
  and previously ambiguous `もう`/`はは`/`くす`) are rejected.
- **Pipeline and display:** the on/off decision is fixed when the line is recognized, so
  flipping the switch while a line is queued never sends it to the translator. Expression
  rows clear translation targets/language metadata and show the original once (no fake
  `SRC → TGT` arrow and no `【Speaking …】` announcement when STT assigns an unlisted
  language). The chatbox sends an expression once rather than duplicating it; repeated
  short expressions still obey the 15 s music-loop guard, and `last_heard` is unchanged.
- **UI and i18n:** Settings switch and description, plus the updated What's new dialog
  bullets, are translated in both `_ZH` and `_VI` (parity maintained). Settings persistence
  uses the existing `Settings` loader with boolean validation.
- **Regression tests:** parametrized classifier positive/negative cases across languages,
  toggle on/off for microphone and speakers, mid-flight toggle flip, repeated-expression
  suppression, unlisted-language speaker display, chatbox single-send, settings
  persistence/switch and i18n key coverage.

## 1.3.4 - 30 December 2026 - Translation-memory normalization and wrist quick controls

Source and release version is **1.3.4** (published 30 December 2026). Full test suite:
**1,174 tests passed in 58.87 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset,
long-session OpenVR profiling and physical-mute switch checks remain unverified.

- **Translation memory (Task 5):** local `Remembered` cache keys normalize Unicode NFC and
  outer/internal whitespace while keeping casing and punctuation exact (for example
  `Really?` and `Really!` stay separate). Pure non-lexical filler lines such as `uh`,
  `um`, `Uh...` bypass the local model unchanged; the old exact cache remains the model of
  record and no risky punctuation/casing merge was added.
- **VR wrist quick controls (Task 6):** the wrist panel adds `Aa` (cycle text size through
  18/24/30/36 px) and `◐` (cycle panel darkness through 40/60/80/100%) buttons on a compact
  row below the main controls, wired to `WristDisplay` and saved in `vr.json`.
- **VR performance polish:** `WristDisplay` no longer rescans window settings a second time
  on every 125 Hz cursor tick; it rescans after a wrist click or on the next tick for
  external changes. Cursor coordinates round to the nearest pixel instead of truncating,
  avoiding one-pixel jumps at button centres. I18n adds both quick-tool strings to `_ZH`
  and `_VI`.
- **Regression tests:** cache normalization/filler short-circuit, quick-button cycling and
  saving, layout/pointer rounding and VR settings/upload behavior.

## 1.3.3 - 30 December 2026 - Microphone endpoint mute detection

Source and release version is **1.3.3** (published 30 December 2026). Full test suite:
**1,172 tests passed in 59.86 s** on 30 December 2026. The packaged one-file EXE and
folder build passed `--selfcheck` under isolated AppData; live VRChat/GPU/headset and
physical-mute switch checks remain unverified.

- **Windows capture-endpoint mute detection:** microphone capture now monitors the
  selected Windows capture endpoint through Core Audio (`IAudioEndpointVolume::GetMute`)
  in a lightweight background thread, using only standard-library `ctypes` (no new
  dependency). An empty device follows Windows' default capture endpoint; named
  devices match the WASAPI input name. While Windows reports the endpoint muted,
  captured frames are discarded before voice detection (`MicAudio._callback`) and the
  input level meter stays empty. Unmuting resumes with fresh audio; query failures fail
  open and never drop audio. Physical headset mute switches are not exposed by Windows
  as endpoint mute and remain unverified.
- Regression tests cover mute polling/fail-open behavior and microphone frame dropping,
  level clearing, stream/monitor lifecycle and clean resume after unmute.

## 1.3.2 - 30 December 2026 - Selected-language script guards, mixed-English parentheses, GitHub-only updates and engine/UI fixes

Source and release version is **1.3.2** (published 30 December 2026). The local
`dist/1.3.1/` binary is an older unpublished build and is preserved unchanged.
Full test suite: **1,170 tests passed in 66.92 s** on 30 December 2026. The packaged
one-file EXE and folder build passed `--selfcheck` under isolated AppData; live
VRChat/GPU/headset checks remain unverified.

- **Mixed-English parentheses:** when a Chinese/Vietnamese/other non-English sentence
  mixes English words, recognition allows them and translation keeps the original
  English word in parentheses right after its translation (for example
  `我爱money` -> `tôi yêu tiền(money)`). Prompts for chat_service, Hy-MT and
  Index request this, and the deterministic post-pass
  `vrc.translate.keep_english_parentheses` applies to every translator including
  NLLB. Target-language script checks ignore parenthetical English words;
  English-target translations are not parenthesized.
- **Selected-language script guard:** when explicit source languages exclude a
  language/script, recognized text containing that unselected script is rejected
  (Hangul, kana, Han, Thai, Arabic, Cyrillic, etc.). Latin names/brands are allowed
  inside selected non-Latin sentences; pure Latin text is rejected when no Latin
  source language is selected. Suspected Auto results on multi-language selections
  are retried once in the selected languages within a 2 s budget before rejection.
  Confident speech in an unselected language (including supported Korean, Chinese or
  English) is announced as `【Speaking ...】` only, not translated. Unselected
  microphone speech is rejected and cancels typing indicators.
- **Translation target-script guard:** translation output is checked against the
  target language script; output containing an unselected script is rejected, while
  quoted foreign words are allowed. A short Korean proper name is allowed only for
  Korean-source Vietnamese. The guard applies to local NLLB, service translators
  and Hy-MT paths.
- **Update mirrors removed:** per user request, the update mirror override was
  removed entirely. App updates contact only GitHub; no third-party update mirror is
  contacted. Model downloads still use Hugging Face with the HF-Mirror fallback.
  `tools/update.py` now includes the `llama-cpp-python` CPU wheel extra index URL.
- **Engine fixes:** explicit GPU mode is no longer undone by the 3 GiB reserve;
  Llama, Whisper and SenseVoice have runtime CUDA-to-CPU fallback and load fallback;
  model queue room checks use the full payload, removed Qwen entries are dropped and
  stop-then-enqueue works again; VAD timing calibration uses 0.35 s phrase
  boundaries; CloudHearing closes HTTP clients; services keep saved models without a
  saved URL and `check()` closes temporary clients; `Chain`/`Remembered.translate_many`
  handles `None`; Vulkan Whisper decodes UTF-8 with replacement.
- **UI/performance fixes:** monitor/Settings sync no longer re-enumerates audio
  devices/apps or rebuilds rows on every settings change, hidden dialogs are skipped,
  chatbox queueing no longer runs full poll/monitor resolution, failed capture retries
  no longer churn generations/log spam, microphone stop resets the detector, VAD
  slider edits are coalesced/debounced, API keys are redacted in error displays,
  monitor imports are lazy and ctypes prototypes cached, expressive CJK false
  positives are fixed, missing i18n keys are filled, and local-device changes use an
  explicit backend + worker-thread reload with `SpeechEngine.release_local_hearing(reload=True)`
  so local hearing reloads on device change. Duplicate preset selection was removed.
- **Export/ignore hygiene:** `tools/export_public.py` also excludes the historical
  driver prototype, local agent planning files and internal build comparison, rejects
  targets equal to/parent of the repo or containing symlinks, and detects GitHub/HF
  tokens. `.gitignore` covers local editor/agent caches. Public docs no longer use the
  private hosted-service name or local tooling evidence paths in current text.

## Unreleased - 29 December 2026 - Recommended local translators and GPU/CPU choice

The local translation list now keeps Index-Translate 2B (Q4_K_M), Hy-MT3 1.8B
(Q4_K_M), Hy-MT3 7B (Q4_K_M), Hy-MT2 1.8B and NLLB-200. First-run setup now
offers Index-Translate 2B and Hy-MT3 1.8B alongside NLLB and Hy-MT2. Local Qwen3
1.7B and Qwen3.8 27B were removed from the active list and their download
entries/translators were removed; existing Qwen files stay on disk as cleanup
cards in Settings → Models, and old saved Qwen choices fall back to NLLB.

The Local Model dialog now has two tabs: **Manual** (the existing per-model
download/use/delete list) and **Presets** (Low-end PC: SenseVoice Small +
NLLB-200; Mid-range PC: Whisper turbo + Hy-MT3 1.8B; High-end PC: Whisper
turbo + Hy-MT3 7B). Applying a preset saves both model choices, activates
already-downloaded models, and queues missing downloads. **Local device**
(Auto/GPU/CPU) moved from the Models page into this dialog. Auto keeps the
existing 3 GiB VRChat reserve; GPU prefers the GPU when the model fits without
that reserve; CPU always uses the processor. The choice is saved in the local
service settings, releases resident local translation weights on change, and
`VRCT_LOCAL_DEVICE` still overrides it.
Local Qwen runtime code and its focused test file were removed. Targeted
verification: **608 passed** across local choices, GPU budget, local model,
local delete, first-run, UI and engine tests, plus **29 passed** across model
queue, domains and translation-target tests. Live VRChat, real CUDA/llama.cpp
offload and packaged builds were not tested.

## Unreleased - 23 December 2026 - Add Thai to the source-language list

Thai is now one of the app's own languages: it appears in the I Hear / They Speak /
Translated To pickers and Send menu, and survives settings save/load. It is accepted as a
main source language by local Whisper, Whisper Vulkan, and cloud recognition, including
script checking and mixed Thai/Latin lines. Translation prompts and local runtime maps
support Thai for NLLB, Hy-MT2/Hy-MT3, Index-Translate, Qwen local models, and online chat
services. The short log label is TH. Languages outside the supported list still show only
`【Speaking <language>】` instead of being translated (for example Spanish remains
announced). Thai text is also no longer mistaken for already-English/Vietnamese text by the
original-text shortcut. Focused verification: **754 passed** across the engine, UI, local
choice, Vulkan Whisper, translation-target, VR and first-run tests; ZH/VI tables remain at
521 keys each. Live Thai speech recognition accuracy is not verified.

## Unreleased - 18 December 2026 - Optional Index-Translate and Hy-MT3 translators

Added three optional local translation downloads from the December model replay:
Index-Translate 2B Q4_K_M (1.31 GB), Hy-MT3 1.8B Q4_K_M (1.35 GB), and Hy-MT3 7B
Q4_K_M (5.15 GB). Each uses its publisher's prompt and greedy chat completion through the
existing shared llama.cpp runtime and lock. Index-Translate names the source and target
language in its Chinese prompt; Hy-MT3 reuses Tencent's English/Chinese prompt. Both new
families reject detected meta-commentary and leaked Vietnamese output, including Hangul
and romanized Japanese, with zero-cooldown errors matching the existing chat translators.
Downloads stay pinned to revisions and SHA-256 hashes, remain optional (no saved selection
or default changes), and use the existing Hugging Face → HF-Mirror fallback. Settings
shows the new models and marks Hy-MT3 7B as large. Focused verification: **307 passed**
(`test_local_choices`, `test_local_qwen`, `test_local_model`, `test_local_delete`,
`test_ui`). Full weights were not downloaded; live inference, quality, latency and
packaged builds remain unverified.

## Unreleased - 2026-11-25 - Monitor resizing and application mute (source only)

Selected applications now have individual speaker buttons to mute translation
input while Windows playback continues. Mute state is saved without removing an
application; unmute resumes capture with a fresh resolved process identity.
Capture teardown invalidates pending results and leaves other apps and the
microphone running. Muting every selected app shows an intentional muted status.

The application picker and action buttons use separate rows, long names elide with
full tooltips, and combo boxes no longer size themselves to the longest device/app
name. The detector-reset action sits below its description. Settings supplies
horizontal scrolling at very narrow sizes so wider controls remain reachable.
English, Chinese and Vietnamese labels and styled previews were checked.

The final full suite passed **1036 tests in 81.14 s**. This is a source change requiring a restart;
no live application-audio test, packaged rebuild or publication was performed.

## Unreleased - 2026-11-25 - Multiple application audio monitoring (source only)

Settings → Sound can now monitor several applications independently (up to 8) instead of
only VRChat or one playback device. Each selected application keeps its own executable
identity (never a bare PID), verified process creation timestamp, detector state,
resampling, unknown-language announcement timer and repeat history, while all of them share
the existing recognizer, sentence queue and translation budget. Overlapping parent/child
process trees are deduplicated via Windows process ancestry so a child process is not
captured twice under process-tree loopback, and system-wide proc-tap fallbacks are rejected.
The subtitle row still uses `source="speaker"` and carries the application identity,
readable name and generation separately. Removing an application, changing source mode or
restarting a capture (including PID reuse with a new creation time) increments generations,
drops queued/in-flight chatbox and translation work, and resets its detector on the cutter
thread without losing reset markers under queue saturation. Playback-device/VRChat capture
and application capture are exclusive, so an app is not heard twice through its speaker
output. Selected applications must be running and individually capturable; a missing app or
Windows 10 shows an error instead of silently falling back to all system sound. App capture
uses the installed proc-tap process loopback and is limited to Windows 11, like the existing
mixer.

Settings migration keeps old `speaker_device` choices as playback-device mode (including
direct `Settings(speaker_device=...)` construction). The toolbar source menu switches
between VRChat and playback devices while leaving application monitoring in Settings → Sound
and preserving microphone checks. Calibration
targets the only active application, cancels active app calibrations cleanly, or explains why
it is unavailable when none or several are active. All new UI text has Chinese and Vietnamese
translations (513 keys each).

No model, provider, threshold, download or chatbox-limit changes. Full suite:
**1030 passed in 49.94 s**. This is source implementation validation with fake captures,
detectors and recognizers; live process audio, Windows 10, headsets and packaged builds
were not exercised. Details: `.tools/multi-app-monitor-2026-11-25/RESULT.md`.

## Unreleased - 2026-11-24 - Reject Chinese-script leaks in HU/EN recognition

Fixed mixed Chinese/English transcription being displayed and translated when only
Hungarian/English was selected. The recognizer could label the whole line English,
bypassing the label filter. The hearing pipeline now checks for Han characters before
accepting or rescuing a result, and rejects the entire line if none of the explicit
source languages uses them. The check also covers single-language selections and
microphone output. Auto-detect and selected Chinese/Cantonese/Japanese/Korean retain
their existing handling, including mixed-language text.

No model/provider/settings changes, calibration-trial edits, build or publication.
Restart the source app to use the fix. Evidence and limitations:
[recognition report](RECOGNITION_REPORT.md).
Full suite: **1006 passed**; live recognition quality remains unverified.

## Unreleased - 2026-11-23 - Finish update recovery and language routing

Completed the asset-download recovery described in earlier notes but missing from the
current source. After a GitHub download fails, `ui/updater.py` asks configured HTTPS
`VRCT_UPDATE_API` mirrors for the same release tag, filename and size, retaining the
original SHA-256. Each asset host is tried at most once. Interrupted, failed and corrupt
downloads discard partial files; local disk errors stop without downloading again.
Successful downloads and verified pending files avoid mirror requests. A release must
provide a valid SHA-256 digest or an exact filename entry in its `SHA256SUMS.txt` asset.
Mirrors cannot replace the original integrity requirements. No mirror is configured by
default; the source Git updater does not download release assets and is unchanged.

Fixed two incomplete language paths: Hungarian now reaches the Vulkan Whisper adapter,
and selected Arabic participates in cloud recognition retries. Default retry languages
are unchanged. Regression tests reproduced both failures before the fixes and cover
update interruptions, hash/size mismatches, unsafe URLs, manifest parsing, cache reuse,
bounded attempts and disk errors. Reversing the hash comparison in memory was detected
by the corrupt-backup test.

Source only. Existing models, providers, settings and packaged artifacts are preserved.
No hosted mirror, mainland connectivity, live recognition, headset or packaged-build
validation is implied by these tests.

Validation: **950 tests passed in 45.37 s**.

## 1.3.1 build - 2026-11-12

**2026-11-23 correction:** source review found asset-level recovery absent despite the
claim below. It is now implemented in source. The existing 1.3.1 binaries were not rebuilt
or re-audited during this correction; do not use this paragraph as proof they contain it.

First packaged build containing the mixed Mandarin–English recognition changes and the
microphone-isolation changes described below, plus the update-asset recovery that retries the
same version and file from a checked backup address. The app reports **1.3.1**. Existing models,
providers, microphone choices, saved settings and earlier `dist/<version>/` artifacts are
preserved. Validation: **907 source tests passed** and the packaged self-check passed on this PC.
No model download, provider change, public export or GitHub publication is included.

## Unreleased - 2026-11-11 - Mixed Mandarin–English recognition losses

Added a focused mixed-language benchmark (`bench/mixed_data.py`, `bench/mixed_check.py`) that
replays 32 ms capture through the production cutter and hearing path with OSC off and an isolated
`APPDATA`. It separates Chinese character errors, English word/name errors, whole-sentence drops,
part drops and false subtitles on noise, and times recognition and translation apart.

Fixed three losses that were not recognition-model errors:

- a real reply containing a short sign-off (`谢谢观看我的直播，大家晚安`,
  `Thanks for watching my stream…`) was deleted by `is_phantom`'s substring match; only a
  whole-line sign-off is now dropped;
- a genuinely mixed line (`let's go … 我们走吧`) whose single engine label is `en` was rejected
  under a multi-language `They speak` list; a mixed-script line is kept when its writing shows a
  configured language, while pure unrelated languages are still filtered;
- a legitimate repeated long sentence was suppressed as a music loop; repeat suppression now
  applies only to short lines.

Mixed lines no longer get a forced Chinese rewrite in Whisper/Vulkan/cloud hearing when the
selected language is Chinese; pure English lines keep the existing forced-Chinese behavior.
Sentence cuts now record `reason` (`silence`, `max_length`, `flush`, `clock`) and rejections are
logged in `engine.log`.

Before/after: `long` pipeline CER 17.9 % → 0.8 %; four real sign-off replies 4/4 dropped → 0/4;
`code_switch` under `zh,vi` 2/2 dropped → 0/2. The 56 clips present in both full runs have
identical CER (5.7 %), English accuracy (58.8 %) and noise rejection. Same working tree cost:
CPU 10.4 → 10.5 s and GPU delta unchanged on 34 no-drop clips. SenseVoice name errors remain
model-level (`Shri Shyam` → `莎里沙雅`); Whisper turbo is measured as an alternative, not switched.
The 0.8 s silence setting, VAD thresholds, models, providers, queues and chatbox limits are
unchanged. No automatic audio recording, version bump, model download or release.

Validation: **907 tests passed in 45.14 s**. Details, rejected experiments and limits:
[RECOGNITION_REPORT.md](RECOGNITION_REPORT.md).

## Unreleased - 2026-11-05 - Keep microphone work tied to the selected capture

Switching the selected microphone or turning the app's microphone capture off now
invalidates callbacks, buffered audio, unfinished sentences, recognition/translation
results and pending chatbox messages from the previous capture. The voice detector
resets before receiving the new microphone's samples. Typed messages and other-player
audio keep their existing routing. A failed capture startup closes its source and
invalidates its callbacks; microphone selection/start failures are recorded in `engine.log`.

The existing exact-name device selection already rejected missing inputs without
falling back to another microphone. Regression tests now cover that behavior, stale
callbacks, failed startup, queued/in-flight speech, detector reset, new-input recovery
and late chatbox results. Tests use fake devices and model services. The reported live
VR/physically-muted microphone symptom has not been reproduced; no Windows or VRChat
mute synchronization was added. Saved input/provider settings are unchanged. Source
only: no version bump, binary rebuild or publication.

Validation: all **899 tests passed in 59.26 s**. The new regressions failed before
their fixes; an in-memory reversal of the capture-generation comparison also failed
the regression checks, without changing production files.

## 1.2.0 - 2026-11-05 - Required setup, compact spotlights, startup focus and version banner

The microphone picker no longer gets a blue outline automatically at startup.
Qt was assigning initial focus to the first toolbar control; the window now takes
that initial focus instead. Tab navigation and keyboard focus outlines remain.
Regression tests cover startup and reaching the picker with Tab; the isolated
native Windows demo confirms the picker is unfocused in `startup-focus.log` and
`startup-focus.png` under `.tools/spotlight/`.

First-run setup now has only Get Started: Skip and the setup card's Close button
are removed, and Escape cannot dismiss it. Completion is recorded only when the
setup choices are applied. Other embedded dialogs keep their Close buttons.

The tutorial's circular highlight now surrounds the entire hovered button, including
its corners. Its click-through mask stays inside the clear opening so the binary
mask cannot clip the antialiased edge; larger controls retain rounded highlights.
The spotlight remains clickable and has no added outline. Enlarging the painted
circle alone would leave the mask's jagged edge, so both boundaries were corrected.
The follow-up reduces circular padding to 2 px and wide-control padding to 4 px
per side, keeping the hover clearance and smooth-edge protection.

Regression coverage checks button clearance, click-through and identical rendering
with and without the input mask at 100%, 150% and 200% image scaling. Native Qt
previews cover English, Chinese and Vietnamese in idle/hover states at those scales;
evidence is retained in `.tools/spotlight/`. The 855-test run that covered this work
passed in 56.64 s. An existing Whisper thread-budget test also now fakes its CUDA
device selection instead of depending on the host GPU.

The chat panel now opens with a small version banner (`This is 1.2.0` inside ASCII
stationery and the cat face) as its first line. It follows the interface language in
English, Chinese and Vietnamese, ignores the mouse, and scrolls up as new subtitle
rows arrive; clearing the log removes it. The banner shrinks from 16 px down to 6 px
to fit narrow windows; its first version used `setFont()`, which the theme's global
`font-size` rule overrides, so it now sets its own font size. Native previews of the
first line alone and after new rows are in `.tools/spotlight/greeting-row/`.
The final tree passed all **859 source tests in 52.97 s**.

The packaged `VRChat-Translator-1.2.0.exe` (138,963,259 bytes; SHA-256
`a5c833eb181df4012e5633af9b6ea639ad88c449c1955c4cd279f7dedd0d3893`) and the folder build
both passed `--selfcheck` with every part working under isolated AppData, including
the production mixer files, VR assets, local runtimes and an HTTPS 200. The EXE and
folder ZIP, installer helper, usage notes and SHA-256 manifest are in `dist/1.2.0/`.
Live VRChat, headset, game-FPS and Windows 10 behavior remain unverified.

## 1.1.0 - 2026-11-04 - First-run language picker, guided manual and server setup

The first launch now asks for **中文, Tiếng Việt or English** before setup, and the
rest of the first-run flow uses that language. Local AI models are selected by
default with **Whisper large-v3-turbo** and **NLLB-200** marked Recommended. The
Whisper build that does not match the installed graphics card is disabled, and
the selected local models are equipped immediately while their downloads continue
in the background.

Choosing Self-hosted shows the online setup instead: enter the server URL, an
optional API key, and fetch the model list. A small name window then saves the
service under **Services/API** with the selected hearing and translation models.
Changing those model choices updates the saved service. The setup dialog now fits
narrow windows without a horizontal scrollbar.

A guided manual explains the main controls with a dimmed window and a bright
target. It has **Skip** and **Next**, keeps highlighted controls clickable, and
no longer includes the minimise, maximise or close buttons. The blue ring was
removed so only the highlighted control area stays bright. Toolbar utilities
moved into the **More actions** arrow at the right of the language row; the
Settings gear remains beside the pin. The music dialog now shows a red warning
under the volume slider when very loud music may affect translation.

Validation: **844 source tests passed in 49.80 s**. The packaged
`VRChat-Translator-1.1.0.exe` passed `--selfcheck` with all parts working,
including the local runtimes, mixer files, VR texture path and a live HTTPS
answer, using isolated AppData. Artifacts are in `dist/1.1.0/`; live VRChat,
headset, game-FPS, Windows 10 and fresh-PC behavior were not tested.

## 1.0.8 — 2026-11-02 — SteamVR cursor response, smooth scrolling and redraw cap

Controller input now uses a precise 8 ms cursor timer while active, with the existing 1000 ms polling while disabled or disconnected. Cursor feedback precedes expensive panel drawing once the first texture exists. Continuous panel redraws are capped at 30 Hz; pending changes remain queued for the next eligible redraw. Cursor input runs each tick.

Scrolling and fading use elapsed time (600 pixels/second and 5 opacity units/second), with fractional scrolling and a 100 ms stall limit. Repeated or recovered backward timestamps cannot add duplicate motion. Tiny edge misses retain only the last cursor image for up to 75 ms within 3 pixels of the panel; clicks and drags cancel immediately, and a held trigger cannot activate a button on re-entry. Invalid tracking, gaze or geometry hides the cursor immediately. Optional `VRCT_VR_DIAGNOSTICS=1` adds aggregate timing/input-loss summaries to the existing log, at most once every five seconds.

The source passed **810 tests**, including 116 VR cases, and **600 native GPU uploads/readbacks** passed. The backward-clock regression was reproduced by two failing tests before the fix. The packaged EXE passed its isolated self-check and **236 bundled VR/UI tests**, with native/privacy/ZIP/checksum checks. English, Chinese and Vietnamese bundled update notices were rendered and inspected. Artifact: `dist/1.0.8/VRChat-Translator-1.0.8.exe`. Package verification and headset limits are recorded in [VR_OVERLAY_INVESTIGATION.md](VR_OVERLAY_INVESTIGATION.md) and the release records; evidence is in `.tools/release-1.0.8/`. Models, providers, inference budgets and GPU synchronization are unchanged. Published as v1.0.8 on 2026-11-02. Live headset smoothness and game FPS remain unverified.

## 1.0.7 — 2026-10-30 — Gaming budget, bounded speech, and an update check that explains itself

The first published build after **0.12.14**. It carries the gaming CPU/GPU budget and bounded-speech work written on 2026-10-27 (kept below, unchanged) plus the update-check changes in this section. Package: `dist/1.0.7/` — one-file EXE and folder ZIP.

### Update check

`ui/updater.py` now writes every failed step of the packaged update check to `engine.log` — no answer, a non-200 answer, an unreadable answer, a damaged download, an answer without a digest — instead of returning nothing. Previously a single empty result could mean "up to date", "rate limited", "GitHub blocked" or "asset not ready", which is exactly what the release records could not tell apart after 0.12.7. `VRCT_UPDATE_API` adds one or more mirror addresses, separated by commas or semicolons, with `{source}` replaced by the repository. GitHub is still asked first; a mirror only answers where GitHub is blocked (mainland China without a VPN). The download link is taken from whatever answer wins, so a mirror needs no code change beyond serving the same JSON as `/releases/latest`.

Two crash paths are fixed. A half-finished download is deleted when the transfer raises, instead of waiting on disk as `.part` until the next start truncates it. A `.old` copy that is still held open by a closing instance no longer blocks the pending update forever: the running program is backed up as `.old2` (then `.old3`…) and the older copies are cleared on the next start. This does not change the rule that only a complete, size- and digest-checked `.new` is ever swapped in.

Validation: **756 source tests passed** on the documented environment (Python 3.12.15, PySide6 6.11.2), with 6 new updater tests (mirror fallback, GitHub still first, `{source}` substitution, interrupted-download cleanup, held-open `.old`, leftover cleanup). The packaged `VRChat-Translator-1.0.7.exe` passed `--selfcheck` with every part reported working, including the music mixer and a live `api.github.com` answer (HTTP 200). A real **1.0.6 → 1.0.7** GitHub upgrade downloaded 138,898,575 bytes, matched the published SHA-256, replaced the program through `apply_pending`, and the upgraded copy passed `--selfcheck` as 1.0.7; all five published asset digests match `SHA256SUMS.txt`. Not verified: a real mirror and any mainland-China network. Published as v1.0.7 on 2026-10-30. Separately, a copied `.venv-app` had a `pyvenv.cfg` pointing at a path that did not exist on this PC; it was repaired by installing CPython 3.12.15 under `.tools\python` and relinking the environment with `uv venv --allow-existing`.

## 2026-10-27 — Gaming CPU/GPU budget and bounded speech (shipped in 1.0.7)

Written after 1.0.6 and shipped in the 1.0.7 package above. It reduces contention with a running game and makes the speech path degrade predictably when recognition or translation falls behind.

### CPU and scheduling

Local inference uses **one thread by default** instead of two: Whisper's CPU side, PhoWhisper, SenseVoice, NLLB/Qwen and Hy-MT2 all read `engine.runtime.cpu_threads()`. `VRCT_CPU_THREADS=2` restores the previous two-thread behavior. Native pools now sleep between work (`OMP_WAIT_POLICY=PASSIVE`, `KMP_BLOCKTIME=0`, one OpenMP/MKL/OpenBLAS/NumExpr thread) and tokenizer parallelism is off, unless those variables were already set. On Windows the process starts below normal priority so game threads run first; `VRCT_PROCESS_PRIORITY=normal` opts out. This reintroduces a setting rejected during the 1.0.5 whole-app replay, which found lower translation throughput when the CPU was saturated. It is a gaming tradeoff, not a measured speed win, and was not re-benchmarked here.

### GPU translation with a game reserve

NLLB and Qwen can use CUDA `int8_float16` when exactly one unmapped CUDA device is visible, both cuBLAS 12 DLLs are present, the runtime supports that compute type, and free VRAM is at least the model estimate plus **3 GiB**. NLLB estimates 1.5 GiB and Qwen 3 GiB, including the CUDA context and decoding workspace. Otherwise the model stays on CPU. `VRCT_LOCAL_DEVICE=cpu` forces CPU.

Free VRAM is checked before loading, immediately after CUDA loading, then before inference and during idle polling at most once every 10 seconds. These checks cannot guarantee a continuous reserve during inference. A CUDA load failure, failed post-load reserve check or pre-inference memory-pressure check switches the current request to CPU. Idle pressure unloads GPU weights without allocating CPU weights until the next request. A CUDA/OOM inference failure reports a `TranslateError` for the current line and loads CPU on the next request; the failed line is not retried automatically. GPU failures/pressure pin that model to CPU until another local model is loaded or the app restarts, avoiding repeated CUDA attempts.

Switching Translating away from Local Model releases its weights, cache and threads on the translate worker; when online hearing recovers after a local fallback, the fallback recognizer is released on the hearing thread. Queued releases recheck the current provider, with the translation check under the shared model lock, so reselecting Local Model before cleanup preserves its weights.

### Bounded speech and honest completion

Capture callbacks never wait for recognition. The audio queue holds at most 128 chunks and drops audio older than 2 seconds, resetting only that source's detector and resampler. Pending sentences are capped at 8, keeping microphone priority and discarding the oldest speaker sentence first. At most 4 translations per source may run or wait. Stale microphone speech is now dropped like speaker speech and cancels the typing dots instead of producing a late chatbox message. When capacity is exhausted, a stale line expires or shutdown arrives, the row is finalized with a localized note and is never sent. Saved settings are applied before speech attachment, so startup respects the selected hearing provider and capture switches. If both the microphone and subtitles are off at startup, the hearing model is not loaded; the first use loads it.

### Display and Settings

The wrist display ticks once a second while disabled or SteamVR is absent, instead of every 50 ms. While look-only hides the wrist, text and appearance changes wait; revealing draws the latest state immediately instead of waiting for the normal debounce. Settings stops its model-label refresh timer while hidden and refreshes on show. NLLB/Qwen model cards now say **GPU / CPU**. The CUDA DLL search path is kept alive without duplicating PATH entries.

### Validation

All **750 source tests passed** (734 before the final regression tests), including fake CUDA runtimes/OOM, VRAM pressure, startup settings, provider-reselection races, queue overload, shutdown, stale audio, online-hearing fallback and wrist idle rendering. An isolated offscreen startup/shutdown passed with `OMP_NUM_THREADS=1` and `KMP_BLOCKTIME=0`. Real installed NLLB/Qwen lifecycle checks matched CPU/CUDA output for one English-to-Vietnamese sentence, unloaded under injected low-memory telemetry, and returned to CPU. The observed free-VRAM decrease was about 1.1 GiB for NLLB and 2.2 GiB for Qwen; this is not isolated process-memory accounting or a real game-pressure test.

One pass over three synthetic lines after loading and an excluded warm-up took NLLB GPU 0.21 s, CPU one thread 1.74 s, CPU two threads 1.06 s (summed wall time); Hy-MT2 took one thread 4.55 s, two threads 2.50 s. These totals exclude model loading and are not per-line averages. Lifecycle timings include loading and are not comparable warm speed measurements. Evidence: `.tools/gaming-validation/`, `.tools/gaming-cpu1.json`, `.tools/gaming-cpu2.json` and `.tools/gaming-gpu.json`; [LATENCY_REPORT.md](LATENCY_REPORT.md) separates load, warm wall time and CPU time. These are component checks, not end-to-end latency, game FPS, live VRChat, headset or Windows 10 checks. The priority tradeoff was not re-measured.

## 1.0.6 — 2026-10-26 — Compact local model list

Local model cards are grouped under Hearing and Translating section headings, with spacing between categories and one shared scrollbar. Native previews verified both groups in English, Chinese and Vietnamese; all 116 UI tests passed.

Removed the model picker's introduction and model explanations. Cards show `Hearing/Translating - model name - GPU/CPU`, supported languages and download status. Download/stop, use and delete/cancel actions use compact icons with translated tooltips and accessible names. Inline delete confirmation remains. Translation model display names omit runtime/vendor suffixes; model IDs and saved selections are unchanged.

Follow-up: removed the duplicate introduction from the parent Models settings card too, including its unused translation entries and empty description space. All 116 UI tests passed; the actual Models page and embedded picker were previewed in all three interface languages.

All 146 focused UI/model tests passed before release preparation. Native Windows previews passed 27 combinations of interface language, width and display scaling, including delete confirmation previews, and closed automatically. Evidence: `.tools/model-list-ui/`. Version 1.0.6 is exported as a new local package with updated English/Chinese/Vietnamese release notices; existing 1.0.5 artifacts are preserved. Release verification is recorded in `.tools/release-1.0.6/`.

## 1.0.5 — 2026-10-26 — Hy-MT2 translation and lower CPU use

Today's combined local release includes the SteamVR wrist integration and responsive main window from 0.12.14, the CPU improvements below, and the existing local speech/translation fixes. The English, Chinese and Vietnamese update notices describe this version. GitHub publication is separate; 0.12.14 remains the published package.

Settings → Models can download Tencent Hy-MT2 1.8B (Q4_K_M, llama.cpp, CPU only) as a translation choice. On 31 local sentences it kept meaning better than the existing Qwen3 1.7B and than Qwen2.5 3B, which also left Chinese untranslated, so Qwen2.5 is not offered. It takes about three times longer than NLLB and more CPU, so NLLB remains the default and the saved selection was not changed. The verified file is already in the local model cache.

### Local translation reliability

Punctuation-only recognition is discarded before translation or chatbox output. Local translators return punctuation-only typed text unchanged. NLLB/Qwen inference failures can retry on the next sentence instead of blocking the model for a long cooldown. Qwen uses a shorter translation-only prompt and rejects common reasoning preambles; existing completed-output, repetition and script checks remain.

### Lower background CPU

The user reported PC lag whenever ART is open with local SenseVoice + Qwen and the voice detector off. A whole-app replay measured Qwen as about 94% of ART's CPU; details and limits are in LATENCY_REPORT.md (26 October).

- Local Qwen passes the target-language instructions as CTranslate2's cached static prompt when they are an exact token prefix; otherwise the whole prompt is sent as before. Output was byte-identical in 45 real calls; CPU per call fell 8.6% (20% for short lines).
- The local translation chain remembers the last 256 lines per target/source/heard flag. Greedy local decoding repeats its answer, so repeated lines such as "T." skip the model. Errors are not remembered; cooldowns and chain names are unchanged.
- The Music dialog stops its 50 ms poll when hidden with no music or check running, and checks VRChat's microphone only while shown. The log reader keeps its byte position and scans only appended lines: 61.9 → 0.21 ms per check on an 8 MB log. A new session or truncated log is read again from the last 8 MB.
- Level bars repaint only when the drawn line changes; the repeated 2-second VRChat status no longer restyles the header; the music glow re-renders its icon only when its size changes.
- `engine/__init__.py` sets `KMP_BLOCKTIME=1` unless already set: CTranslate2's OpenMP threads no longer spin 200 ms after each step. Output was identical, with the same speed and 15–16% less CPU for the app with SenseVoice + NLLB (0.21 → 0.17 cores in the replay). The 27 October gaming pass later uses `0` with one inference thread.
- With the user's approval, the saved settings were switched to local NLLB with the voice detector on; SenseVoice, the QQ loopback, languages and other services were kept. GPU hearing/translation was measured and not adopted (see LATENCY_REPORT.md).

Rejected after measurement: below-normal process priority (a third less translation throughput under realistic load, no measurable probe gain) and forced AVX-512/MKL CTranslate2 backends (slower and changed outputs). All **668 source tests passed**, covering Qwen static prompts, local translation caching, growing/truncated logs, hidden/playing music timers, the OpenMP default, Hy-MT2 routing/output validation and punctuation-only recognition. Built from the 1.0.5 development source. All **495 bundled-code checks** passed; actual EXE self-check, source/privacy/native-asset checks, localized notices and ZIP integrity passed. Bundled Hy-MT2 code and extracted DLLs matched three real-model source outputs in development Python. An isolated packaged **0.12.14 → 1.0.5** replacement/restart/self-check passed. Saved settings were unchanged. Artifacts are in `dist/1.0.5/`, evidence in `.tools/release-1.0.5/`; no push or GitHub publication. Live headset, Windows 10 and fresh-PC checks remain outstanding.

## 0.12.14 — 2026-10-26 — SteamVR wrist display and main window resizing

The main app now includes the SteamVR wrist display and the resizing fixes below. Its standard EXE keeps the existing GitHub auto-update path. The separate uncommitted local translation/speech experiments are excluded. Saved settings, selected services/models and downloaded model files are preserved. Package and actual GitHub upgrade checks passed.

The published release passed 647 source tests and 380 checks against bundled UI/VR/update/translation bytecode. The actual EXE self-check, VR assets/OpenVR/native/runtime checks, source/privacy scans, ZIP integrity and all five GitHub asset digests passed. Bundled VR texture code passed 600 native GPU uploads/readbacks. Update notices and VR settings rendered correctly in English, Chinese and Vietnamese. The real 0.12.13 → 0.12.14 GitHub upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. Saved user settings and the four uncommitted local translation/speech files were unchanged. Live headset/controller behavior, Windows 10 and fresh-PC installation remain unverified. Evidence: `.tools/release-0.12.14/`.

### Main window resizing

Narrow windows now place audio controls on a second toolbar row, keeping icons and the VR/settings/window buttons readable. Widening restores the single row. Minimum dimensions follow the controls and language labels, preventing the language selectors from being clipped when the window is shortened or languages change. Audio-device arrows retain their full icon size, and menus and typed text survive reflow.

Before packaging: 197 UI/VR tests passed. Native Windows checks passed 54 resize/language/visibility states in English, Chinese and Vietnamese at 100%, 150% and 200% scaling.

### SteamVR wrist display in the main app

Imported the VR project's wrist overlay, hand model, placement/settings preview, opposite-controller controls, persistent GPU textures and connection recovery. The normal app now exposes a **VR** button and manages the overlay alongside its existing backend, update checks and service-health checks. Existing `vr.json` placements are reused.

Adapted the wrist I / They pickers to the current three-language settings. The wrist uses the shared subtitle view, including progressive translations and same-language mixed-text results. Panel output languages, custom chatbox destinations, selected services/models and the newer speech/translation implementation are preserved. Added OpenVR and the explicit VR assets to the existing build and self-check.

Before packaging: 645 working-tree tests passed, including 81 VR checks; source self-check and isolated Windows startup/shutdown passed. Native OpenGL checks passed 600 uploads/readbacks, and previews were checked in English, Chinese and Vietnamese. The original VR folder and pre-existing local translation/speech fixes were preserved. Live headset/controller behavior remains unverified.

## 0.12.13 — 2026-10-25 — Keep the requested release scope

The user's scope reply was received after 0.12.12 was published: include only latency and translation fixes. This release restores the previous Sound-page detector reset card and the earlier compact project guide. The expanded Obsidian guide is preserved locally outside the release. Version 0.12.12 remains an unchanged historical artifact; 0.12.13 supersedes it.

Online target concurrency, background local translation weight loading, mixed-language translation and display fixes remain unchanged. No model selections, saved settings, detector thresholds or inference parameters are changed. Package and actual GitHub upgrade checks passed.

The published release passed 560 source tests and 323 checks against bundled translation/local-model/UI bytecode, including the restored detector reset control. Actual EXE self-check, source/native/runtime checks, ZIP integrity and all five GitHub asset digests passed. The real 0.12.12 → 0.12.13 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. Saved settings were unchanged. Latency/translation implementation is unchanged from 0.12.12; the reset card matches 0.12.11. The compact guide is bundled; the expanded guide is preserved locally outside the release. Live audio and game performance were not retested. Evidence: `.tools/release-0.12.13/` and `.tools/scope-0.12.13/`.

## 0.12.12 — 2026-10-25 — Mixed-language translation and local startup

Mixed Chinese/Japanese/Korean text labelled as English or Vietnamese was previously copied unchanged when the target matched that label. It now reaches the selected translator, including NLLB/Qwen, and its completed translation remains visible even when source/target labels match. Ordinary same-language text still reuses the original. This script check is deliberately limited to English/Vietnamese outputs; it does not solve every code-switching pair or distinguish foreign proper names.

Installed local NLLB/Qwen weights now load on the existing background translation worker at startup, sharing the same lock and models used by typed and spoken text. Missing models are skipped; a failed preload remains retryable on the first request. This moves weight loading out of a later first request when preparation finishes in time; it does not accelerate steady-state decoding or shorten speech capture.

Removed the Voice detector help/reset card and its Restore detector defaults button from Settings → Sound. The existing detector toggle and strictness sliders remain available; saved settings and speech processing are unchanged.

The Obsidian guide now covers setup, architecture, models, latency, costs, release workflow and known limitations in one file. Validation: 559 source tests passed. Real local NLLB replay loaded weights in 1,225 ms before the first request and translated three formerly skipped mixed examples in 199–287 ms. A repeated Chinese input still changed meaning; that model limitation is unresolved. The replay used supplied text and fake recognition, not live audio. EN/ZH/VI Sound-page renders preserved custom settings. Package and actual GitHub upgrade validation passed.

The published release passed 559 source tests, 170 subsequent focused checks and 322 checks against bundled translation/local-model/UI bytecode. Actual EXE self-check, source/native/runtime checks, ZIP integrity and all five GitHub asset digests passed. The real 0.12.11 → 0.12.12 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. User settings were unchanged. The local mixed-text replay is a text/model/rendering check, not a live recognition or game-FPS test. NLLB still changes meaning on a repeated Chinese example. Evidence: `.tools/release-0.12.12/` and `.tools/local-translation-diagnosis/`.

## 0.12.11 — 2026-10-25 — Faster multi-language online translation

Online translations previously ran destination by destination. They now run up to two at once per utterance and display whichever completes first. Panel languages are processed before chatbox-only destinations; the original is immediately reused for a source-language output. Duplicate requests, partial-failure handling, panel language order and the single final ordered microphone/chatbox message are preserved.

HTTP client and service-chain initialization are synchronized. Concurrent failures keep their cooldown even if another language succeeds. Local models retain their shared lock and CPU limits. Speech detection, recognition models, prompts and decoding settings are unchanged. New timing logs separate hearing wait, recognition and per-target translation to help diagnose remaining delay.

Five warm paired EN/ZH/VI examples through the selected online service: two-output median **188.8 → 102.8 ms** (~46% less); first output **90.5 → 93.2 ms**. All twelve paired target outputs across six examples were identical; the first phrase's 4.14-second startup pair was excluded from warm timing. This is a small component test, not an end-to-end/FPS or accuracy guarantee. See [LATENCY_REPORT.md](LATENCY_REPORT.md) for method, limits, diagnosis and regression coverage. All 544 tests passed, including per-target timing output to engine.log. Release and upgrade validation passed; see below.

The published release passed 544 tests and 43 checks against bundled translation bytecode for concurrent targets, partial results, cooldowns, local isolation and ordered chatbox messages. The actual EXE self-check, bundled native DLL hashes, source/asset scans and ZIP checks passed. All five uploaded GitHub assets matched local sizes/digests. The real 0.12.10 → 0.12.11 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. User settings were unchanged. Live recognition errors, game FPS and end-to-end speech latency were not tested. Evidence: `.tools/release-0.12.11/`.

## 0.12.10 — 2026-10-25 — Whisper turbo through Vulkan for AMD PCs

- Added a separate **Whisper turbo · Vulkan (AMD)** hearing choice. Existing NVIDIA CUDA, SenseVoice, PhoWhisper and translation choices are preserved.
- Bundled a pinned whisper.cpp runtime behind a small C ABI; the SDK is only a developer dependency. Downloads use a separate ~547 MiB Q5 model with pinned size/SHA-256 and existing HF-Mirror fallback. Model deletion remains scoped to its own files.
- Keep one GPU context loaded, warm it once, use independent utterances, and release it on model switches/normal worker shutdown. Native GPU failures become hearing errors. Audio stays in memory; no local server or child inference process is used.
- Added regression coverage for selection/reuse/cleanup, GPU errors, Chinese routing, silence/repetition, invalid audio and missing files/runtime. 536 tests passed. Actual RTX 3080 Vulkan inference passed six EN/ZH/VI recorded-clip calls; this is not a SenseVoice comparison or AMD benchmark.
- Initial load/warmup took 20.4 s; later recorded calls took 403–1,625 ms with uncontrolled concurrent GPU load. AMD hardware, mixed-language accuracy and VRChat performance remain unverified. See [native integration notes](native/whisper_vulkan/README.md).


The published release passed 536 tests, EXE/source/runtime/license checks, actual packaged Vulkan model load/warmup and a no-compatible-GPU failure without a crash. All five GitHub assets matched their local sizes/digests. The actual 0.12.9 → 0.12.10 GitHub upgrade passed download/SHA-256, replacement/restart, new-version self-check and no-update checks. Real Vulkan recognition was tested on RTX 3080, not AMD. User settings were preserved. Evidence: `.tools/release-0.12.10/` and `.tools/whisper-vulkan/`.

## 0.12.9 — 2026-10-24 — Remove hidden translation fallback for every service

The 0.12.7 fix protected Local Model only. A selected custom domain could still load a legacy per-PC Gemini add-on after its configured model failed. Gemini's error then replaced the actual service error. ART now removes the automatic add-on loader entirely: `ServiceChain` uses only the selected local model or the models explicitly configured for the selected online service. Existing add-on files are preserved but ignored. Explicit comma-separated alternatives within the selected service retain their cooldown/fallback behavior. Switching services remains a user choice.

The Switch Model dialog now shows the configured custom-domain name instead of its internal `custom_…` identifier. Hearing and Translating remain separate selections. A speech-generation model selected for Translating still requires the user to choose a text-capable model; the fix does not silently change settings or make incompatible models work.

The new regression suite installs a legacy Gemini file in an isolated profile and verifies that custom domains, a built-in online service and local translation do not import it. It checks original errors during cooldown, explicit same-service model fallback and switching back to local/another domain. Four cases failed before the fix with the reported Gemini error or unwanted add-on membership. The full suite passed **528 tests**. Release evidence is recorded in the handoff after packaging.

The published release passed 528 tests, bundled routing/error/cooldown and same-service alternative checks, actual EXE startup with an ignored legacy add-on trap, EXE self-check, source/runtime/native DLL checks, ZIP integrity and uploaded asset digests. The actual GitHub upgrade 0.12.8 → 0.12.9 passed download/checksum, replacement/restart, new-version self-check and no-update checks. Provider/model choices and legacy files were preserved; successful inference against the user's custom endpoint remains unverified.

## 0.12.8 — 2026-10-24 — Stable detector adjustment and restore defaults

Changing detector strictness during speech could discard a phrase already in progress or promote a short noise burst into speech. `Segmenter` now captures strictness when each sentence starts and applies later slider changes to the next sentence. Normal fixed-threshold detection is unchanged. Settings → Sound adds **Restore detector defaults**: detection on, microphone 50%, other players 70%. It preserves models/devices/languages and existing saved values until clicked. Help text explains the tradeoff between noise rejection and missed quiet words; all new UI and update-notice text is translated to Chinese and Vietnamese.

The detector code/weights and capture code were unchanged between 0.12.2 and 0.12.7. This is a fix for an existing adjustment defect, not a confirmed post-0.12.2 detector regression. Two regression cases reproduced the defect before the fix; the full suite then passed **524 tests**. Replaying 494 recordings at four fixed thresholds matched 0.12.2 in all 1,976 comparisons. A more permissive speech-counting change was rejected because it admitted additional noise. See [VOICE_DETECTION.md](VOICE_DETECTION.md) for evidence, settings guidance and limits. Release validation is recorded in the handoff after completion.

The published release passed 524 tests, 1,976 fixed-threshold comparisons, packaged adjustment/defaults/persistence checks in all three UI languages, EXE self-check, source/runtime/native DLL checks, ZIP integrity and uploaded asset digests. Long Settings labels now wrap, and the Vietnamese restore label is shorter; all 107 UI tests were rerun after that layout correction. Native Windows packaged previews and control-boundary checks confirmed EN/ZH/VI controls fit. The actual GitHub upgrade 0.12.7 → 0.12.8 passed download/checksum, replacement/restart, new-version self-check and no-update checks. Live recognition quality remains unverified; use Restore detector defaults to compare microphone 50% with a previously raised setting.

## 0.12.7 — 2026-10-24 — Keep local translation local

An installed Gemini add-on could run after NLLB or Qwen failed, even with **Local Model** selected. Its error replaced the local error, so the overlay could report Gemini while Settings still showed NLLB. `ServiceChain` now includes add-on fallbacks only for online services and loads add-ons only when an online chain is first needed. Local failures retain the original model error, including during the existing cooldown. Switching from an online service back to local also excludes add-ons.

This shared fix covers typed messages and both speech queues. It preserves selected providers, installed models, local inference parameters, cooldowns and online-service fallback behavior. It does not fix every possible local inference error; those errors are now visible instead of being hidden by a later Gemini failure.

Regression checks reproduce the old Gemini error for both local translators, verify zero add-on calls after local success/failure/cooldown/recovery, and cover lazy loading plus online → local switching. All three new cases failed before the routing fix; the full suite passed **521 tests** after it. Packaging and release validation are recorded in the handoff after completion.

The published release passed 521 tests, packaged local routing/error/cooldown/recovery/service-switch checks, EXE self-check, source/runtime/native DLL checks, ZIP integrity and all uploaded asset digests. The real GitHub upgrade from 0.12.6 to 0.12.7 passed download/SHA-256 verification, replacement/restart, new-version self-check and no-update checks. Live VRChat audio was not retested; local inference behavior is unchanged.

## 0.12.6 — 2026-10-23 — Delete local models and Obsidian project guide

Local model cards now show **Delete** when app-managed weights or partial downloads exist. The first click offers **Confirm delete / Cancel** in the same card. Deletion is disabled while any model download is active. A cleanup-only card offers deletion of retired non-turbo Whisper large-v3 files without restoring its download option. Successful deletion refreshes Settings and allows available models to be downloaded again.

`engine/local_model.py` enumerates only the chosen model's pinned file paths and partials, validates every resolved target before unlinking, and removes only empty parent directories. It preserves other models, unknown files, shared NVIDIA libraries and provider settings. Redirected paths are refused; file-in-use errors are shown and can be retried. Explicit turbo deletion creates `whisper.deleted` so the existing source-install fallback does not immediately fetch weights again. The Delete action does not clean external Hugging Face caches or unload model objects already held in memory; stop using the model/restart if Windows holds a file open. Repair pointers: inspect `_owned_files`, `delete`, `missing`, and `LocalModelDialog.delete_model` together; never replace this with deletion of the entire cache.

Added [ART Project Guide](ART%20Project%20Guide.md), a self-contained Obsidian-ready note with YAML metadata, diagrams, architecture and folder maps, language controls, storage paths, model tradeoffs, release workflow and troubleshooting. It contains no API credentials. Companion links work when the repository's Markdown notes are also in the vault.

Validation for 0.12.6: 518 tests passed, including all model deletion targets, incomplete downloads, preserved shared files/settings, validation before mutation, redirected paths, file-in-use errors, cache redownload suppression, inline confirmation/cancel, download blocking and retired-model cleanup. Published from the release source. Packaged self-check and isolated UI deletion/cancel/retired-cleanup checks passed; native DLL/runtime/manifest/source checks, ZIP integrity and all five uploaded asset digests passed. The ZIP includes the Obsidian guide. Actual GitHub upgrade 0.12.5 → 0.12.6, restart, self-check and no-update check passed. See the release records for hashes/evidence.

## 0.12.5 — 2026-10-23 — PhoWhisper, Qwen and clearer model choices

Removed the non-turbo Whisper large-v3 chooser entry at the user's request. Existing files remain intact; a saved removed choice resolves to turbo. Added PhoWhisper Small for Vietnamese hearing on CPU INT8 (no NVIDIA download), plus Qwen3 1.7B INT8 as an optional CPU translator. Each model card explains supported app languages, specialization and hardware/speed tradeoffs in English, Vietnamese and Chinese. NLLB stays the low-latency default; merely installing this update does not select a new provider.

`LocalWhisper` loads PhoWhisper's own pinned folder with two CPU threads and Vietnamese warm-up. It rejects explicitly unsupported languages and drops Auto results detected as non-Vietnamese. Turbo's GPU behavior is preserved. `LocalQwenTranslator` uses CTranslate2 Generator and the pinned non-thinking Qwen3 prefix; source and target prompts reuse `chat_messages`. Greedy output is limited to 512 tokens, input to 1,024 tokens. Incomplete EOS, repeated/empty/reasoning or obvious wrong-script output fails through `TranslateError`. `services.translate_models` resolves the local selection and `ServiceChain` routes both typed and speech translation correctly. Both local translators share a lock, releasing the other weights when loading.

Validation: **505 tests passed**, including selection migration, CPU readiness, PhoWhisper routing, translator switching/reuse, non-thinking prompts, truncation/repetition guards and translated model cards. Real downloads passed SHA-256 and both new models ran on CPU. Two Vietnamese recording replays matched reference words. The 0.6B Qwen conversion failed basic translation checks; the selected 1.7B option performed better but remains slower than NLLB. See LATENCY_REPORT.md and LOCAL_TRANSLATION_PLAN.md for evidence and limits. Model wording, broad accent coverage, mixed speech and mainland-China downloads still need real-world checking. Published v0.12.5 from the release source. The packaged self-check and real PhoWhisper/Qwen inference passed, along with native-DLL/runtime/manifest checks, source scanning, ZIP integrity and all five GitHub asset digests. Actual GitHub upgrade 0.12.4 → 0.12.5, restart, self-check and no-update check passed. Hashes and evidence are recorded in the release records. Previews closed automatically after 12 seconds.

Repair pointers: compare model IDs across `MODELS`, `local_models.json`, `services.translate_models` and `ServiceChain`; verify CTranslate2 >=4.8.2 and the exact pinned tokenizer before changing Qwen's prompt. Never remove the empty thinking prefix or accept a length-capped answer as complete. NLLB's sentence and loop handling is unchanged. If CPU latency is too high, choose NLLB for translation and GPU turbo for multilingual hearing; do not silently lower decoding quality or activate a different provider.

### HF-Mirror fallback and agent handoff

The user authorized keeping Hugging Face and using `https://hf-mirror.com/` when the original model download cannot connect. `engine/local_model.py::_fetch` now switches to the same pinned file path on HF-Mirror after a connection interruption, short response or refused HTTP response. Partial files retain Range resume; a full 200 response restarts safely. The original size and SHA-256 still gate installation. Cancellation and file-open/write errors do not switch hosts; mirror retries are bounded. Oversized responses are discarded rather than repeatedly downloaded. Non-Hugging-Face hosts are unchanged.

Validation: **490 tests passed**, including 39 focused downloader/local-model/offline-installer tests. Added cases cover primary success, HTTP/network failure, resume across sources, ignored Range, mirror corruption, both sources unavailable, bounded retries, cancellation, disk failure and oversized output. A real pinned NLLB `config.json` download passed SHA-256 after simulated primary failure, but the mirror redirected back to Hugging Face. This does not prove availability in mainland China or a full weights download.

The release records cover current release/source status, completed behavior, measured latency, open model choices, safe export/build steps and next checks. The fallback was committed after v0.12.4 and is included in v0.12.5. No provider setting or prior release asset was changed. The model additions/removal above were authorized by the later request; Hy-MT2 is still a candidate.

## 0.12.4 — 2026-10-22 — Multiple chatbox languages

Your microphone and typed Send → Auto now follow every selected **They speak** language, rather than only one destination. With English speech and Chinese + Vietnamese listeners, one microphone chatbox message contains English, Chinese and Vietnamese on separate lines. **Settings → Translation → Chatbox languages** offers Follow 'They speak' (default) or up to three Custom languages. **Translated to** continues to control only panel outputs. An explicit Send language still overrides destinations for typed messages only. Auto-detect follows the last heard language, or English before one is heard. Optional Add Speaker words keeps its existing first-panel-language behavior.

`Settings.chatbox_languages` resolves these choices; the config loader validates custom selections. `Utterance.chatbox_targets` captures each message's destinations before queued work starts. `SpeechEngine.finish` and `LiveBackend._run` pass the ordered union of chatbox and panel targets through `translate_targets`, reusing shared results and original text for matching source languages. Successful outputs survive errors in other targets. `LiveBackend._queue_for_chatbox` uses `fit_lines` to deduplicate and share the 144-character budget across original plus up to three translations. No separate OSC messages are created. Single-language typed messages retain their existing optional `translation (original)` format.

Latency: overlapping languages add no translation calls. A new distinct target still adds inference time; requests remain sequential and chatbox delivery waits for completion. Speech recognition, inference settings, fallback handling and OSC pacing are unchanged. To investigate missing chatbox languages, inspect captured `chatbox_targets`, per-target `chatbox_translations`, the explicit Send override and each utterance's error note. Changing choices during a queued message affects subsequent messages only.

Validation: all 479 tests passed. Regression checks cover reuse, source-language matches, partial/all failures, custom targets, typed overrides, captured choices, saved settings, UI synchronization, four-line truncation and duplicate removal. A native Windows preview verified the Settings control and update notice, then closed automatically after 12 seconds. Live reception by another VRChat player is not verified for this change.

## 0.12.3 — 2026-10-22 — Local translation and microphone setup fixes

### Optional offline NLLB installation package

Added `ART-NLLB-200-CT2-offline.zip` as a separate release asset for PCs unable to download the model from Hugging Face. This does not change the v0.12.3 EXE or its update behavior. Download once on a working connection, transfer/extract the ZIP, and run `Install-NLLB.cmd` on the destination PC. The installer is fully offline, needs no administrator or Python, checks source and copied files with SHA-256, and preserves a previous model folder before replacement. No microphone, API or app preferences are changed.

`tools/package_nllb_offline.py` packages only the four files pinned in `engine/assets/local_models.json`, plus the installer, manifest, instructions and model attribution. `tools/install_nllb_offline.ps1` installs into the current user's model cache. The package contains the original pinned CTranslate2 INT8 files, with the model's CC BY-NC 4.0 notice. `tests/test_nllb_offline.py` covers installation, repeat installation, backups, damaged/missing files, duplicate entries and unsafe filenames. A mirror probe redirected to Hugging Face/CDN hosts on the test connection; mainland-China connectivity has not been verified. The offline package avoids that dependency during installation, but still needs a working download or file-transfer route to reach the PC.

Validation: 44 focused installer, model-download and updater tests passed. The final ZIP passed CRC and checksum verification, installed into an isolated cache using Windows PowerShell, was detected as Ready by ART, and translated the two-sentence VR example with the real model. The current user's installed model was left intact.

### Local translation repeats or drops a later sentence

**Cause:** replaying the reported text with the installed NLLB/CTranslate2 model reproduced both failures before rendering: a short, stuttered Chinese input expanded into a 256-token English repetition loop, and “Can you wait a bit? I want to move to VR first.” returned only the first Chinese sentence. The overlay and chatbox did not remove the missing sentence.

**Fix:** `engine/local_inference.py::LocalTranslator.translate` batches separately punctuated sentences, keeping their order and language prefixes. `translation_sentences` preserves common abbreviations, initials, decimal points, URLs and closing quotes. A missing or empty sentence result raises an error instead of returning an incomplete success.

`translation_loop` detects a four-token sequence repeated at least six times in output that has grown to at least 48 tokens and twice its source length. Only that sentence is retried once with `no_repeat_ngram_size=4`; persistent repetition becomes an ordinary translation error. A warning in `engine.log` identifies the retry. Normal single-sentence decoding, CPU thread counts and the shared model lock are unchanged. The repetition setting is documented in the [CTranslate2 API](https://opennmt.net/CTranslate2/python/ctranslate2.Translator.html).

**Verification and limits:** the real-model replay retained both sentences, including VR, and replaced the large repeated block with a bounded answer. Three ordinary single-sentence outputs were unchanged. Regression tests in `tests/test_local_translation_quality.py` cover punctuation, legitimate repetitions, ordered sentence results, empty/missing results and the one-retry limit. All 463 tests passed. Sentence boundaries are conservative punctuation rules and may miss ambiguous abbreviations or unpunctuated speech. Translating sentences separately can lose context between sentences. A repetition retry adds latency to the failed sentence; it does not correct misrecognized speech or guarantee the model's wording. No live microphone/VRChat audio was replayed.

**To diagnose or undo:** check the original recognition first, then look for `Local NLLB repetition detected` in the log. The behavior is confined to `engine/local_inference.py`; cloud providers, speech recognition and the progressive subtitle change in 0.12.2 are separate. Reverting this change should also update its tests and release notice, and any published replacement binary needs a new version.

### Mixer installed on a different microphone

**Cause:** setup treated a selected microphone with no attachment as a new installation, even when the mixer was already registered on another device. The registration guard then refused installation with a generic backup/removal error. A read-only check on the affected PC found a validated Virtual Desktop Audio attachment with all 19 registry entries matching its journal; HyperX QuadCast was selected in the dialog.

**Fix:** `vrc/apo_install.py::registered_microphone` identifies the validated installation and checks its files and registry. `MusicDialog.refresh` shows the existing device and a **Use [microphone]** button instead of another Install prompt. Clicking it rechecks the installation and active endpoint, changes the translator microphone, and signals `MainWindow.settings_changed` to save/apply the selection. The installer also names the existing device if invoked directly.

**To troubleshoot:** choose the installed microphone in both the translator and VRChat, select a running app under Music source, then press Play. Moving the mixer to another microphone still requires removing the old attachment using its rollback journal; this fix does not silently move it or restart Windows audio. If the saved configuration differs from Windows, the existing guard still refuses to overwrite it.

Regression tests in `tests/test_apo_install.py` and `tests/test_music_dialog.py` cover suppression of a second installation/UAC, validation of existing state, saving the selected device, enabling Play after selecting a source app, and rejecting a disconnected microphone before changing settings. These are included in the 463 passing tests above. A native Windows check verified the existing-device message and selection button against the actual saved attachment, then closed the window. No installation or music playback was performed on the affected PC for this fix.

## 0.12.2 — 2026-10-22 — Earlier multilingual subtitles

The implementation and development commits are recorded in the project history.

### What changed and why

Previously, choosing three translation languages made the panel wait for all three requests to finish before showing any translation. The first result was already available but remained hidden while the next requests ran.

Now each completed panel translation appears while the remaining languages continue. The same subtitle row is updated, with a “translating…” indicator until completion. This applies to microphone speech, other players and typed messages.

This reduces the wait for the first visible translation. It does not make model inference faster, shorten the total time for all translations, or send chatbox messages earlier. Requests still run in their original order. Recognition thresholds, model parameters, request counts, fallback cooldowns and OSC pacing are unchanged.

### Code to inspect when fixing it

| File / function | Responsibility |
|---|---|
| [`vrc/translate.py`](vrc/translate.py), `translate_targets` | Optional `on_result` callback receives a dictionary snapshot after an intermediate successful result. The final result and errors still return normally. Targets remain deduplicated; source-language matches reuse the original text. |
| [`engine/speech.py`](engine/speech.py), `SpeechEngine.finish` | Callback emits a separate `Utterance` copy with the same ID, `final=False`, and completed `panel_translations`. The normal completion path handles errors and chatbox sending. |
| [`ui/live_backend.py`](ui/live_backend.py), `LiveBackend._run` | Performs the same partial updates for typed messages through Qt signals. `_on_translated` retains final processing and sending. |
| [`ui/log_view.py`](ui/log_view.py), `LogRow.refresh` | Renders available translations even when `final=False`, hides unfinished outputs, and removes the indicator at completion. |

### Troubleshooting

- **Still waits for every language:** check that both worker paths pass `on_result`, then check the non-final rendering condition in `LogRow.refresh`. A slow first request still delays the first translated output; this change does not parallelize requests.
- **Duplicate rows or chatbox messages:** partial updates must retain the original utterance ID and emit only the display signal. Never route a partial update through `_queue_for_chatbox` or `send_to_chatbox`.
- **Earlier subtitles change unexpectedly:** keep separate utterance copies and immutable translation tuples. Do not mutate an object already emitted to the UI.
- **A later translation fails:** successful outputs must remain visible; the final update reports errors. Preserve the existing fallback chain.
- **Timing logs still show the old delay:** the speech log’s `done in … ms` measures final completion, not the first visible translation. That total is expected to remain similar.

To disable only the earlier display, remove `on_result=show_progress` from both translation call sites and remove their now-unused callbacks. Final rendering and translation results can remain as they are. Do not execute a whole-commit revert unless you also intend to undo the version, notice, tests and documentation bundled in that commit. Any rebuilt release should get a new version number.

### Evidence and regression checks

Controlled benchmark: five runs per case, with a simulated 120 ms delay per translation. Values are medians, not live API or speech-recognition measurements.

| Selected destinations | First visible result before / after | All results before / after |
|---|---|---|
| 1 | 120.3 / 120.5 ms | 120.3 / 120.5 ms |
| 3 | 361.0 / 120.5 ms | 361.0 / 361.2 ms |

All **443 tests passed** for the release. Relevant regression tests:

- `tests/test_engine.py::test_panel_results_arrive_before_later_translations_without_extra_sends`
- `tests/test_typing.py::test_typed_partial_results_do_not_send_or_mutate_earlier_updates`
- `tests/test_typing.py::test_worker_delivers_first_subtitle_while_later_language_is_blocked`
- `tests/test_ui.py::test_panel_partial_results_update_one_row_and_keep_selection`

Run the affected suites after a fix:

```powershell
.venv-app/Scripts/python.exe -m pytest tests/test_engine.py tests/test_typing.py tests/test_ui.py -q
```

The packaged self-check, uploaded checksums and automatic upgrade from 0.12.1 to 0.12.2 also passed. Live VRChat audio and external-service latency were not tested for this change.
