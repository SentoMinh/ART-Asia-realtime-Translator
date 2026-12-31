# Local translation model plan

Saved 2026-10-22 at the user's request. Scope: text translation after speech recognition, running on the user's PC. Speech-recognition and text-to-speech model variants are separate tasks.

> Current release version: **1.3.9** (30 December 2026). The local `dist/1.3.1/` build is older and preserved. Active local translators are NLLB, Hy-MT2 1.8B, Index-Translate 2B and Hy-MT3 1.8B/7B; Qwen3 1.7B and Qwen3.8 27B were removed on 29 December 2026 and retain cleanup-only cards. The Local Model dialog has Manual/Presets tabs and a Local device Auto/GPU/CPU choice (Auto keeps the 3 GiB reserve, GPU skips it, CPU forces CPU). The evaluation below remains historical evidence.

## Decision rule

**Low latency first; other models remain alternatives.** Choose the lowest measured delay among models that preserve meaning, retain every sentence, use the requested language and avoid repeated or explanatory output. Keep the existing translator available while comparing candidates. A smaller model or faster token rate does not automatically produce a usable complete translation sooner.

Translation must work offline after setup. Download accessibility from China is a requirement for installation. The user prefers in-app online downloads: Hugging Face first, HF-Mirror on failure, with pinned revisions and hashes. Keep the existing offline package as an optional fallback. No mainland-China connection has been tested. Download size is not runtime RAM/VRAM usage.

## Shortlist and proposed evaluation order

### 20 November 2026: optional Qwen3.8 27B local download

> **Historical (superseded):** Qwen3.8 27B (and Qwen3 1.7B) were removed from the active local model list on 29 December 2026 and now appear only as cleanup cards for existing files.

Added the requested `qwen/qwen3.8-27b` counterpart as **Qwen3.8 27B (Q4_K_M)** in
the local translation downloads (`qwen3.8-27b-gguf`). It uses the existing resumable,
SHA-256-verified downloader and shared llama.cpp translation lock/lifecycle. It does
not change saved hearing/translation choices or automatically download weights.

Artifact: [Unsloth Qwen3.8-27B GGUF](https://huggingface.co/unsloth/Qwen3.8-27B-GGUF),
revision `4af51b3542f775b0a8e4b310bfb3f17e01c306c9`, file
`Qwen3.8-27B-UD-Q4_K_M.gguf`, **16,564,259,744 bytes (15.4 GiB)**,
SHA-256 `1bce504dfecd84153666928a41d8a66706f0158d3a317bc5196b72819d7dc529`.
Research metadata follow-up timed out, then a narrower API
query returned the pinned file metadata. Direct artifact validation independently
matched the LFS hash header and ranged response size, and parsed the GGUF header:
architecture `qwen35`. A bounded 16 MiB header probe provided the embedded chat
template; the production prompt exactly matched its `enable_thinking=False` output.
Evidence: `.tools/qwen38/artifact-verification.json` and `download-{en,zh,vi}.png`.

The existing llama-cpp-python 0.3.36 library contains `qwen35` support markers, but
this is not a full model-load test. This PC's installed runtime reports no GPU
offload support, so it will use CPU. CUDA-capable builds require an estimated
18 GiB model/workspace budget plus the existing 3 GiB game reserve; otherwise CPU
is selected. This budget is conservative configuration, not measured peak usage.
The download card warns about RAM use and potentially slow CPU translation with VRChat.
The existing 2,048-token context, bounded output, language checks, incomplete-output
rejection and weight-release behavior are retained. Thinking markup is rejected.

Validation: five new regression cases, **242 focused tests** and **913 full-suite
tests (60.86 s)** passed. English/Chinese/Vietnamese download dialogs rendered under
isolated AppData. Full weights were not downloaded; actual inference, memory use,
translation quality, gaming latency, CUDA and packaged builds remain unvalidated.
Rejected: adding only an API entry (the user requested local), substituting a different
Qwen model, changing the active model, and claiming performance from the hosted
service. Existing packaged artifacts are unchanged.

### 18 December 2026: optional Index-Translate and Hy-MT3 downloads

Added `index-translate-2b` (Index-Translate 2B Q4_K_M, 1.31 GB), `hy-mt3-1.8b`
(Hy-MT3 1.8B Q4_K_M, 1.35 GB), and `hy-mt3-7b` (Hy-MT3 7B Q4_K_M, 5.15 GB) as optional
local translation models. Each is pinned to a Hugging Face revision, size and SHA-256 in
`engine/assets/local_models.json`; the Index file also matches the publisher's
`SHA256SUMS.txt`. Prompts follow the replay: Index names source and target in Chinese, while
Hy-MT3 uses Tencent's existing English/Chinese prompt. All three use the shared llama.cpp
runtime, release other local translators, and only use GPU layers when the free-memory
reserve allows. New-family replies pass the same commentary/leaked-Vietnamese checks as
Qwen and online chat translators. No default or saved selection changed. Validation:
307 focused tests passed; full weights, live inference, latency and packaged builds were
not exercised.

The shortlist below is historical evaluation order, **not a speed ranking**. At the time, Qwen3 1.7B INT8 and, in 1.0.5, Hy-MT2 1.8B Q4_K_M were optional choices; Qwen3 1.7B was removed from the active list on 29 December 2026. NLLB remains default. The tested 0.6B conversion copied source text or changed meaning, so it is not offered.

| Candidate | Role in the comparison | Format and implementation considerations |
| --- | --- | --- |
| Existing NLLB-200 distilled 600M / CTranslate2 INT8 | Measure the current baseline first; retain it as a fallback. | Integrated on CPU, with reserve-gated CUDA since the 27 October gaming pass. The optional offline package solves its Hugging Face installation dependency. Do not assume a decoder-only LLM will beat this encoder-decoder model. |
| Qwen3-0.6B, non-thinking | First small Qwen candidate to test for low latency. Translation accuracy, omissions and all six app languages need evaluation. | Official GGUF repository currently lists Q8_0, approximately 639 MB. The official ModelScope listing was checked. Do not advertise a verified official Q4_K_M file: none was listed in that repository during this check. A separately verified Q4 conversion can be evaluated later. [Model card](https://huggingface.co/Qwen/Qwen3-0.6B), [GGUF files](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/main), [ModelScope](https://modelscope.cn/models/Qwen/Qwen3-0.6B-GGUF). |
| Qwen3.5-0.8B, non-thinking | Another small-model comparison; test whether it improves usable translation within the latency budget. | Its official card says non-thinking is the default. It also supports vision, which ART does not need for text translation. Confirm support in the chosen Windows runtime and verify a suitable converted file before integration; the checked ModelScope page is the base model, not a verified GGUF artifact. [Model card](https://huggingface.co/Qwen/Qwen3.5-0.8B), [ModelScope](https://modelscope.cn/models/Qwen/Qwen3.5-0.8B). |
| Tencent Hy-MT2-1.8B Q4_K_M | Translation-specialized alternative to compare when the small Qwen models miss meaning or languages. It may still win overall latency after failed outputs/retries are counted. | Official GGUF is approximately 1.13 GB. Tencent lists English, Chinese, Cantonese, Vietnamese, Japanese and Korean. The ModelScope file listing and a 1 KiB range download from its CDN were verified during research. Integrated as an optional CPU translator through llama.cpp in 1.0.5; it does not use the NLLB runtime. [Model card](https://huggingface.co/tencent/Hy-MT2-1.8B-GGUF), [ModelScope](https://modelscope.cn/models/Tencent-Hunyuan/Hy-MT2-1.8B-GGUF). |
| Qwen3-1.7B or Qwen3.5-2B, non-thinking | Optional larger Qwen comparison if the smaller candidates fail quality checks. Do not make either the default without measured benefit. | More parameters do not establish the actual delay or quality on this PC. Qwen3 requires thinking to be explicitly disabled; Qwen3.5-2B documents non-thinking as its default. [Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B), [Qwen3.5-2B](https://huggingface.co/Qwen/Qwen3.5-2B). |
| M2M100-418M | Lower-priority encoder-decoder alternative if the GGUF candidates do not meet the latency target. | Its published language list includes English, Chinese, Vietnamese, Japanese and Korean, but no separate Cantonese target. It needs conversion/tokenizer and adapter work; it is not a full replacement for ART's six-language selection. No compatible China-hosted artifact or ART benchmark has been verified. [Model card and language list](https://huggingface.co/facebook/m2m100_418M). |

The original Hy-MT recommendation was a translation-focused candidate. The user's latency-first preference means it is a comparison option, not an already chosen default. General instruction-following benchmarks do not establish translation quality for VRChat speech.

## Settings and integration to evaluate

- For Qwen3, disable thinking in the actual chat template/runtime (`enable_thinking=False` where supported). Removing reasoning text after generation does not save its generation time. Qwen3.5 does not officially support Qwen3's textual thinking switches; verify its non-thinking template instead. See the linked Qwen model cards.
- Use text-only, translation-only prompts and validate model-specific decoding settings. Do not copy one model's temperature or repetition settings into every other model without testing.
- Keep the selected model loaded between utterances and measure startup separately. Current background `prepare()` loads installed weights without dummy generation; any proposed inference warm-up needs separate measurement. Use a short context and a bounded output allowance that still fits the complete translation. Reject truncated output instead of presenting it as successful.
- A localhost inference server is still fully local and can be evaluated through ART's Custom domain path. That path needs prompt/template, model-list and error-handling checks; it is not a claim that these candidates already work correctly in ART. The desired integrated experience remains Download → Use model in Local Model setup.
- The 27 October design used automatic device selection for NLLB/Hy-MT2 with a 3 GiB reserve; current builds use the saved Local device choice (Auto keeps the reserve, GPU skips it, CPU forces CPU; `VRCT_LOCAL_DEVICE` overrides). Checks run immediately after loading and periodically before inference/while idle. Load/reserve failures use CPU in the current request; a CUDA inference error fails that line and uses CPU on the next request. A GPU speedup in isolation may disappear under shared load; live VRChat/headset and game-FPS checks remain outstanding.
- Select one active translator. Do not run every candidate or a second quality pass for every utterance; extra work and fallback delays count against latency.

## Measurements needed before choosing a default

1. Replay the same short conversational texts through each candidate: ordinary sentences, two-sentence messages, names, numbers, negation, VRChat terms, mixed languages, and stuttered recognition. Include the earlier repetition and missing-VR-sentence failures. Use material approved for testing.
2. Cover all six app languages, with particular attention to English/Chinese/Vietnamese and Cantonese. Have language-competent reviewers check meaning, sentence completeness and target language; do not infer quality solely from language-count claims.
3. Record cold startup separately from warm translation. For warm requests, measure median and p95 time from recognized text being ready to the first usable displayed translation and to the complete translation. Also count errors, omissions, repetition, retries and wrong-language results. First-token latency alone is insufficient.
4. Repeat the comparison with VRChat and live recognition sharing the PC. Record CPU, RAM, VRAM and impact on the game. Check one output language and three output languages separately; measure full speech-to-subtitle delay as well as translation-only time.
5. Record the exact model revision, file hash, quantization, runtime version, prompt, generation settings, thread counts and GPU offload. Set the acceptable latency/quality thresholds from the baseline and user experience before choosing a winner. No target milliseconds or performance results are invented here.

## Current status

- Hy-MT2 1.8B Q4_K_M (Tencent, Apache-2.0, GGUF revision `a0c709d9`, SHA-256 `dc5f44fc…6699`) is an optional translator through llama.cpp 0.3.36, greedy decoding and Tencent's own prompt; CPU or GPU offload when the runtime supports it and the device budget allows. On 31 local lines it kept meaning better than NLLB and Qwen2.5 3B Q4, at a median 914 ms versus NLLB's 330 ms and about twice the CPU. NLLB stays the default. Qwen2.5 3B was slower and left Chinese untranslated, so it is not offered.
- Active local translators now include Index-Translate 2B, Hy-MT3 1.8B and Hy-MT3 7B alongside NLLB and Hy-MT2. The Local Model dialog offers Manual/Presets tabs and Local device Auto/GPU/CPU: Auto keeps the 3 GiB reserve, GPU skips it while still requiring CUDA support and the model budget, and CPU forces CPU. Qwen3 1.7B and Qwen3.8 27B were removed from the active list on 29 December 2026; existing files retain cleanup-only cards.
- Translation keeps mixed-in English words in parentheses after their translation for non-English main-language sentences (for example `我爱money` -> `tôi yêu tiền(money)`); English-target translations are not parenthesized. Prompts for chat_service, Hy-MT and Index request this and `vrc.translate.keep_english_parentheses` applies it to every translator including NLLB; target-language script checks ignore parenthetical English words.
- Qwen3 1.7B INT8 was a CTranslate2 Generator/tokenizer translator with a non-thinking prompt, greedy decoding, 1,024-token input limit and 512 output tokens. It is retained here as historical evidence only; it was removed on 29 December 2026 and is no longer an active choice.
- NLLB remains the default and its sentence/repetition handling is preserved. Translation output is checked against the target language script. Switching models releases the previous weights; one shared lock serializes local translation across typed text and speech queues. No provider choices are changed during validation.
- The 27 October gaming pass measured summed warm translation time for one pass over three synthetic lines, excluding loading and a warm-up: NLLB GPU 0.21 s, CPU one thread 1.74 s, CPU two threads 1.06 s; Hy-MT2 one thread 4.55 s, two threads 2.50 s. Historical real NLLB/Qwen lifecycle checks matched one English-to-Vietnamese CPU/CUDA answer per model and fell back to CPU under injected low-memory telemetry; runtime CUDA/OOM failures are covered by fake-runtime tests. These are component checks, not end-to-end latency or game FPS. Load, warm wall/CPU timings and limitations are separated in [LATENCY_REPORT.md](LATENCY_REPORT.md).
- Historical Qwen downloads passed full SHA-256 checks and real CPU inference, but Qwen was removed from the active list on 29 December 2026; Qwen3 1.7B is no longer offered.
- PhoWhisper Small is also integrated for Vietnamese hearing, with CPU INT8 and one thread by default (`VRCT_CPU_THREADS=2` for two). Two existing Vietnamese recordings matched their reference words (case aside) in forced-Vietnamese and Auto modes. Forced decoding took about 2.1–2.4 seconds and Auto 3.6–4.2 seconds in this small replay. Other accents, mixed-language speech and live microphone conditions are unverified.
- Mainland-China connectivity, fresh-machine installation, broad translation quality and controlled game-contention testing remain outstanding.
- Speaker identification remains deferred as recorded in [ROADMAP.md](ROADMAP.md).

## Pinned models and attribution (0.12.5)

- PhoWhisper Small: [VinAI model card](https://huggingface.co/vinai/PhoWhisper-small), BSD-3-Clause; Le, Nguyen and Nguyen, *PhoWhisper: Automatic Speech Recognition for Vietnamese*, ICLR 2024 Tiny Papers. Uses the [qbsmlabs CTranslate2 conversion](https://huggingface.co/qbsmlabs/PhoWhisper-small) at `644a8705b6981de92b10659b105763bdb39b61ef` (970,346,573 download bytes).
- Qwen3 1.7B: [official model card](https://huggingface.co/Qwen/Qwen3-1.7B), Apache-2.0. Uses the [keisuke-miyako CTranslate2 INT8 conversion](https://huggingface.co/keisuke-miyako/Qwen3-1.7B-ct2-int8) at `57df87372886c747d55f2f4d55a4144a7e7893e0` (1,738,916,245 download bytes).
- Exact file sizes, SHA-256 hashes and destinations are in `engine/assets/local_models.json`. These are community conversions of the linked original models. Download size is not runtime memory use. Tests download into `.tools/model-additions/models`, not the user's cache; those weights and audio are never exported or bundled.
- Local evidence: `.tools/model-additions/pho-smoke.json`, `qwen-smoke.json` (rejected 0.6B conversion), `qwen-1.7-smoke.json`, and `comparison.json`. The last file replays the final production prompt, including the heard-speech instruction, against NLLB.
