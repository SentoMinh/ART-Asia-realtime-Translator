# Update log

User-facing release highlights. See [CHANGELOG.md](CHANGELOG.md) for implementation details and validation notes.

## What's new in 1.4.1

- **No skipped speech translations:** every recognized line now waits in the translation queue instead of showing `Translation skipped to keep up with live speech` or `Translation skipped after waiting too long`. Microphone priority and chatbox order stay intact.
- **Faster local translation:** **Both** mode uses all free-VRAM layers it can (up to all but one) instead of stopping at half, and CPU translation briefly uses the second allowed thread during a backlog. A native CPU error resets the local model for the next request.
- **Smoother window and full preset text:** resize work no longer reflows the whole chat log while dragging, which fixes resize lag that grew over long sessions; the Local Model preset descriptions now wrap fully with scrolling instead of being clipped.
- **Long VR sessions and wrist controls:** expired chat rows leave the wrist layout immediately, a hidden look-only wrist panel ticks at 30 Hz instead of 125 Hz, and the cursor bytes and render buffer are reused to keep the SteamVR overlay responsive over long sessions. Tap a source or translated line on the wrist panel to copy that line, or drag anywhere in the chat to scroll up or down (raw scrollbar drags stay immediate).
- **Chatbox languages on the main row:** a fourth picker next to **Translated to** controls the languages sent to VRChat with **Auto** (follow **They speak** / last heard) or up to 3 custom languages. **Add Speaker words** now uses those same Chatbox languages and sends the original once with every selected translation, instead of only the first panel language.
- **Update notice:** What's new copy updated for 1.4.1 with Chinese and Vietnamese translations.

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
