# ART – Asia realtime Translator: code map

Updated for release **1.3.9** (30 December 2026; local `dist/1.3.1/` binary is older and preserved). The application has one service registry and one build for everyone. Repository: [ART-Asia-realtime-Translator](https://github.com/SentoMinh/ART-Asia-realtime-Translator).

**30 December 2026 (release 1.3.9):** Local hearing adds optional sherpa-onnx models Qwen3-ASR 0.6B and 1.7B, Fun-ASR-MLT-Nano 2512 and Rumble-2-Flash, pinned by Hugging Face revision and SHA-256 in `engine/assets/local_models.json`; the Local Model dialog shows them as CPU models and `LocalQwen3ASR`/`LocalFunASRNano` route through `from_qwen3_asr`/`from_funasr_nano`. Leading `language <Name>` tags are stripped into language labels; Rumble tag-only Auto results retry with that language prompt; Hungarian cues added to `guess_language`. CPU benchmark medians on 7 clips (1 thread): Rumble 0.13–0.30 RTF, Qwen3-ASR 0.6B 0.27–0.38, Fun-ASR-MLT-Nano 0.15–0.35, Qwen3-ASR 1.7B 0.52–0.91; quality notes recorded in README/CHANGELOG. The notice text is updated/localized. Full suite: **1,268 tests passed in 59.46 s**; packaged EXE/folder passed `--selfcheck`.

**30 December 2026 (release 1.3.8):** `LogRow.other_language` now renders `【Speaking …】` for announcement rows in supported-but-unselected languages (Korean, Japanese, Chinese, Vietnamese, Thai, Arabic, Hungarian, etc.) instead of clearing the row when `src_lang` is in `LANGS`; announcement rows are identified by a language code with no original/translation/panel targets, while normal supported-language lines keep their original and translation. The notice text is updated/localized. Full suite: **1,252 tests passed in 60.09 s**; packaged EXE/folder passed `--selfcheck`.

**30 December 2026 (release 1.3.7):** Local Whisper (`LocalWhisper`) now checks Whisper's detected language before forcing a single selected source language; with at least 80% confidence in another language it transcribes in that detected language instead of forcing the selected token, so unselected microphone speech is rejected and confident unselected speaker speech is announced instead of being translated into the selected language (for example `他走了` under English-only selection no longer becomes `He's gone.`). Low-confidence detections still retry in the selected language; the Chinese selected path keeps confident non-Chinese text without forcing `zh`; mixed Han lines and Auto-detect keep their existing paths. The What's new notice copy is updated and localized.

**30 December 2026 (release 1.3.6):** Qwen (Alibaba Cloud) hearing (`qwen3-asr-flash`) enables Inverse Text Normalization (`asr_options.enable_itn: True`), converting spoken numbers in Chinese and English audio to digits (for example `一百二十三` or `one hundred twenty-three` → `123`). Per the provider API, ITN applies only to Chinese and English audio; other languages and all other hearing providers are unchanged. The What's new notice copy is updated and localized. Full suite: **1,246 tests passed in 54.91 s**; packaged EXE/folder passed `--selfcheck`.

**30 December 2026 (release 1.3.5):** Settings → Translation adds **Capture expressions** (default off). When on, standalone interjections/laughter such as `haizz`, `ummm`, `oh` and `hahaha` are kept in subtitles/chatbox as original text without calling a translation model; when off, those lines are ignored. `engine/expressions.py` classifies standalone expressions across Latin/Vietnamese/Chinese/Japanese/Korean while rejecting ordinary words, greetings, digits and sentences that merely contain an expression. Repeated short expressions still use the 15 s loop guard; expression rows clear translation-language metadata so an unlisted STT label cannot turn the row into a `【Speaking …】` notice; the chatbox sends an expression once. The What's new notice copy is updated and localized.

**30 December 2026 (release 1.3.4):** local `Remembered` cache keys normalize Unicode NFC and whitespace while preserving casing/punctuation, and pure filler lines skip the local model. The VR wrist panel adds `Aa` text-size and `◐` panel-darkness quick controls with saved settings; `WristDisplay` avoids a second settings scan per 125 Hz tick and rounds cursor coordinates to the nearest pixel. Full suite: **1,174 tests passed in 58.87 s**; packaged EXE/folder passed `--selfcheck`.

**30 December 2026 (release 1.3.3):** Windows capture-endpoint software mute is detected through Core Audio `IAudioEndpointVolume::GetMute` on a small polling thread; muted microphone frames are discarded before voice detection and the level meter clears until unmute. Physical headset mute switches are not exposed as Windows endpoint mute and remain unverified.

**30 December 2026 (release 1.3.2):** selected-language script checks reject recognized text containing an unselected script, with one retry in selected languages (2 s budget) for suspect multi-language Auto results; confident unselected-language speech is announced as `【Speaking ...】` only and unselected microphone speech is rejected. Translation output is checked against the target script across local NLLB, service and Hy-MT paths. `VRCT_UPDATE_API` update mirrors were removed: app updates contact GitHub only (HF-Mirror fallback remains for model downloads). Engine/UI fixes cover explicit GPU mode reserve handling, local CUDA-to-CPU fallback, model queue room/removed-entry handling, 0.35 s VAD calibration phrase boundaries, HTTP client cleanup, monitor/Settings sync, API-key redaction and local-device reload. Full suite: **1,170 tests passed in 66.92 s** on 30 December 2026. Mixed English words inside non-English sentences are kept in parentheses after their translation (e.g. `我爱money` -> `tôi yêu tiền(money)`), except for English targets; target-script checks ignore parenthetical English.

**29 December 2026 (source 1.3.1 at the time; current release 1.3.9):** Local Model dialog gained Manual and Presets tabs (Low-end PC: SenseVoice + NLLB; Mid-range PC: Whisper + Hy-MT3 1.8B; High-end PC: Whisper + Hy-MT3 7B) and Local device Auto/GPU/CPU. Index-Translate 2B and Hy-MT3 1.8B/7B are active; Qwen3 1.7B and Qwen3.8 27B were removed and keep cleanup cards. Thai was added to the supported languages on 23 December.

**1.2.0 (published):** first-run setup is required (only Get Started; Skip, Close and Escape cannot dismiss it). The chat log opens with a localized version banner as its first line and pushes it up as new lines arrive. The tutorial's circular highlight contains the whole hovered button with a smooth click-through edge, and the microphone picker no longer takes startup focus. Full validation: **859 tests in 52.97 s**, packaged self-check passed under isolated AppData.

**1.1.0:** first-run language selection (English/中文/Tiếng Việt), guided manual, local-model recommendations and immediate selection, self-hosted URL/key/model fetching saved as named Services/API entries, the More-actions toolbar menu, Settings beside the pin, and the music-volume caution. `ui/first_run_dialog.py` owns language/setup; `ui/tutorial.py` owns the spotlight overlay. The public repository excludes `tests/`; the suite stays in the private checkout. Full validation: **844 tests in 49.80 s**, packaged self-check passed under isolated AppData.

**1.0.6:** `LocalModelDialog` groups cards under localized Hearing/Translating headings in one scroll area. Titles include CPU/GPU, descriptions list supported languages only, and icon buttons retain translated tooltips, accessible names, download progress and inline delete confirmation. The redundant introduction is removed from both Models settings and its embedded picker. Model IDs, selections and inference behavior are unchanged.

**Gaming budget (shipped in 1.0.7, retained in 1.1.0, 2026-10-27):** `engine/runtime.py` reads `VRCT_CPU_THREADS` (one by default, two maximum), configures sleeping native pools before model imports and lowers this process to below normal Windows priority unless `VRCT_PROCESS_PRIORITY=normal`. `engine/gpu_budget.py` manages the Local device choice (Auto/GPU/CPU): Auto allows CUDA `int8_float16` only with one verified CUDA device, cuBLAS 12 DLLs and a 3 GiB reserve above the model estimate; GPU skips the reserve but still requires CUDA support and the model budget; CPU forces CPU; `VRCT_LOCAL_DEVICE` overrides the saved choice. `ui/live_backend.py` releases local translation on the worker when the provider changes; `engine.speech` releases local hearing on the hearing thread after online recovery or provider switch. `engine/speech.py` bounds capture (128 chunks, 2 s backlog), pending sentences (8, microphone priority) and in-flight translations (4 per source), drops stale microphone speech, and finalizes skipped/cancelled/failed rows without sending. `vr/display.py` uses a 1 s idle tick and defers look-only rendering until reveal. Model cards show `GPU / CPU` for NLLB/Qwen. See CHANGELOG/LATENCY_REPORT for measurements and limits.

**1.0.5:** `LocalHyMTTranslator` adds the optional pinned Hy-MT2 1.8B Q4_K_M model through bundled llama.cpp on two CPU threads (one by default after the gaming budget). NLLB remains the default. All three translators share the inference lock and release the previous weights when loading. Local chains cache up to 256 successful translations; Qwen caches fixed prompt tokens. This release used `KMP_BLOCKTIME=1` to reduce OpenMP spinning; the gaming pass changes the default to `0`, preserving explicit environment overrides. Music polling pauses while hidden and idle; VRChat microphone checks read only appended log data. Punctuation-only recognition is dropped, and local inference errors have no sentence-to-sentence cooldown. Model choices and settings are preserved.

**0.12.14 integration, 2026-10-26:** `vr/` and its assets/tests/tools were selectively imported from the VR working folder. `ui.main.run()` attaches and stops `WristDisplay`; its title-bar **VR** button opens the hand/settings preview. Both displays use the current backend and `LogView`. Wrist controls update `my_languages` / `their_languages` through the main window's existing apply/save path, preserving all three choices, panel destinations and custom chatbox routing. `python -m vr.main` delegates to the same main startup; there is no separate VR build or older translation engine. The standard build and `app.py --selfcheck` include the VR assets/runtime. The main window keeps its toolbar on one row by narrowing the level meters as it shrinks, and keeps language selectors within its minimum size. The wrist picture settles its row layout before each render, so a widened language box is never drawn in its old place.

`vrc.translate.can_reuse_original` keeps the same-language shortcut except when English/Vietnamese output contains CJK text. Local adapters use the same guard; speech completion and subtitle rendering preserve a changed translation even if language labels match. `LocalTranslator.prepare()` loads installed selected weights on the existing typed worker under the shared inference lock. Both speech and typed translation reuse those weights; load failures remain retryable.

`vrc.translate.translate_targets` runs up to two online targets concurrently per utterance when the selected `ServiceChain.parallel_targets` opts in. Results are collected on the caller and emitted as complete per-language snapshots, retaining requested order in the final dictionaries. Both typed and speech callers schedule panel targets before chatbox-only targets. Local inference is unchanged and serialized. `engine.translators` synchronizes shared client/chain initialization and cooldown bookkeeping. Timing logs now separate hearing wait, recognition and translation. See [LATENCY_REPORT.md](LATENCY_REPORT.md) for the 0.12.11 comparison and its limits.

`engine/whisper_vulkan.py` adds the separate AMD-compatible turbo hearing option. Its versioned C ABI is in `native/whisper_vulkan/bridge.cpp`; `tools/build-whisper-vulkan.ps1` builds the pinned whisper.cpp runtime. The packaged app includes the DLL/license, while weights use the existing verified downloader. Tests and actual RTX 3080 Vulkan inference passed; AMD hardware remains unverified. See [native notes](native/whisper_vulkan/README.md).

Implementation history and repair notes are in [CHANGELOG.md](CHANGELOG.md), including the 0.12.2 latency change and its regression tests.

For current release/source differences and open decisions, read [CHANGELOG.md](CHANGELOG.md) and the GitHub tags. Version 1.2.0 makes first-run setup required, adds the version banner as the first chat line, tightens the tutorial highlight and removes the startup microphone outline; 1.1.0 added the first-run language/manual flow and named self-hosted services; earlier 1.0.x releases added HF-Mirror fallback, PhoWhisper Small, Qwen3 1.7B INT8 and the compact model list. Current measured performance is in [LATENCY_REPORT.md](LATENCY_REPORT.md).

The Obsidian-ready [ART Project Guide](ART%20Project%20Guide.md) explains the full structure in plain language. Version 0.12.6 adds scoped model deletion with inline confirmation and cleanup-only retired-model cards; `local_model.delete` validates all targets and preserves shared/unknown files.

## What the app does

A Python 3.12 / PySide6 desktop companion for VRChat. It captures VRChat audio, a selected playback device, or selected applications (Windows 11 process loopback) for translated subtitles, translates your microphone into the OSC chatbox, and translates typed messages into that same chatbox. Conversation languages are English, Mandarin, Cantonese, Vietnamese, Japanese, Korean, Arabic, Hungarian and Thai; interface languages remain English, Chinese and Vietnamese.

It is an always-on-top desktop window. Live audio is a mix of the other players: the production engine does not identify individual speakers, although the demo and `Utterance` structure support speaker numbers. Speech recognition and text translation are separate steps. Local hearing offers Whisper turbo on NVIDIA CUDA or a Vulkan GPU (including AMD), SenseVoice, and Vietnamese-focused PhoWhisper Small. Local translation uses the selected online service, NLLB (default), Hy-MT2 1.8B, Index-Translate 2B, or Hy-MT3 1.8B/7B through llama.cpp. The Local Model dialog offers Manual/Presets tabs and a Local device Auto/GPU/CPU choice: Auto reserves 3 GiB for VRChat, GPU skips that reserve when CUDA and the model budget allow, and CPU forces CPU; runtime CUDA-to-CPU and load fallbacks are preserved. Qwen3 1.7B and Qwen3.8 27B are removed from the active list but retain cleanup cards for existing files. Legacy add-ons are ignored. Local translators share a lock and release the other model before loading; a cached ServiceChain follows the current selection. Translation output is checked against the target language script; unselected scripts are rejected, with quoted foreign words allowed.

## Working tree and exports

Source commits, local builds and published releases are separate steps. Keep previous build artifacts when preparing a new release.

Source version 1.3.9 uses one package name, `VRChat-Translator-<version>`. Provider URLs, keys and model selections belong in each user's Windows profile. Custom domain supports any compatible API endpoint.

Version 1.3.9 is the current release, with an EXE, ZIP, usage notes and checksums in `dist/1.3.9/`; the local `dist/1.3.1/` binary is older and preserved. Release tags identify the built source; later source/documentation commits do not change the published binary. Builds use the validated native binaries from the directory supplied to `tools/build.ps1 -MixerBuild`; only `VrctMicApo.dll` and `VrctApoProducer.dll` are bundled, never the test DLL. The public export excludes `tests/` and other private development files; tests remain in the private checkout.

## Current behavior

- **I speak / They speak** each accept up to three recognition languages. **Translated to** independently selects up to three panel outputs. Microphone and typed Send → Auto chatbox messages follow every They speak choice, or custom destinations from Settings → Translation → Chatbox languages. Auto-detect follows last heard, falling back to English. An explicit Send language overrides typed destinations only; typed input uses the first I speak source. Targets are captured per utterance and shared panel/chatbox translations are requested once. `fit_lines` deduplicates and divides one 144-character message budget across microphone original plus up to three translations. Japanese and Korean participate in auto-detection and translation instead of announcement-only handling. `LANGS`, recognition language lists and translation target names must stay aligned.
- **Add Speaker words** optionally sends other players' translated and original text to the OSC chatbox. It is independent of the microphone's original-text option.
- The header shows **VRChat** plus a light, with details on hover. Device arrows select microphone and subtitle audio (VRChat or playback devices); Settings → Sound owns the monitor source mode (VRChat, playback device, or selected applications) and running-app picker. Header labels/meters support dragging with native movement and a manual fallback.
- **Monitor source** has three exclusive modes: VRChat's process, one playback device, or selected applications (up to 8). Application entries store the case-folded executable path plus a readable name, never a PID; each poll resolves running visible windows again. `vrc/monitor.py` queries `QueryFullProcessImageNameW` and `GetProcessTimes` (failing closed when creation time is unavailable), deduplicates one entry per executable (preferring parent processes) and overlapping process trees via `CreateToolhelp32Snapshot`, and validates Windows 11/proc-tap support. Missing apps, overlapping child processes, system-fallback captures or failed starts are reported; the backend never substitutes system-wide sound. `ui/live_backend.py` owns one capture per identity, restarts on `(pid, created)` instance changes, increments generations on stop/remove, and rechecks active generations in `_queue_for_chatbox` and `pump`. `engine/speech.py` creates one `Segmenter` per identity, tags `Segment`/`Utterance` with `capture`, `capture_name` and `capture_generation`, keeps repeat and unknown-language announcement state per stream, and resets removed detectors on the cutter thread without losing reset markers under queue saturation. Monitor streams share the speaker threshold/timing settings, recognizer, 8-sentence queue and 4-slot speaker translation budget. Calibration picks the only active app (and cancels active app calibrations cleanly); with none or several it reports why it cannot start.
- The header’s Move to VRChat button uses `vrc.chatbox.vrchat_window_origin()` to find the largest visible, non-minimized window belonging to a VRChat process. ClientToScreen/SetWindowPos use native coordinates; the overlay moves without resizing or changing z-order. Hidden/minimized/missing windows leave it in place and show a tooltip.
- Below 30% background darkness, `MainWindow.paintEvent()` leaves empty pixels at alpha zero so Windows passes input to other applications. In 0.11.11, `OverlayBackdrop` paints the selected darkness on a separate input-transparent surface directly behind the text, so the body no longer disappears below 30%. It follows overlay position, size and visibility and is disposed with it. Top controls and the typing box retain an interactive background. Native edge hit testing now accepts all four edges and corners at every opacity; the invisible resize border is painted at alpha 1 so it stays grabbable below 30%, and there is no visible size grip. The one-row title toolbar narrows its level meters a pixel at a time and only shows the latency readout when the row has room for it, so mic/volume stay on top, the language row with the trash button keeps its place, the window minimum never changes during a drag, and nothing snaps between two layouts.
- `DialogPanel` embeds domain setup and local downloads in the Settings page stack, reusing the model list’s own scroll area to avoid nested scrolling. The title and sole Close button stay fixed. Closing a panel restores navigation; closing Settings cancels pending model discovery, while active downloads continue through the shared manager.
- `ui.main.run()` schedules an embedded update notice after showing the window. `Settings.last_update_notice` records the version when shown; self-checks do not run GUI startup. Update the notice text with each release.
- **Custom domain** setup saves API credentials and the fetched model catalog. Hearing and Translating each have a Connect button beside the domain selector and a model picker underneath. Each picker has a visible down-arrow action that opens its dropdown; selections save immediately and manual model entry remains available. Catalogs are bound to each domain’s URL and key fingerprint. Entering a URL and key triggers debounced discovery; model-list workers use captured inputs and UI polling, ignoring obsolete results. Settings displays the model currently in use.
- `ui/service_health.py` checks configured APIs silently on normal startup and after saved provider changes. It reports Checking connection / Online / Connection issue in Settings, with a 30-second deadline and stale-result protection. There is no startup popup. Checks use model-list/auth endpoints, not inference; custom 404 responses are reported as connection issues.
- The music dialog uses a physical-microphone APO, one app-source picker with reload, volume, source meter and one Play/Stop button. Play validates before audio starts; success messages and the separate internal-test button were removed. Missing setup asks for consent, then uses the bundled installer helper with UAC if required. See [MUSIC_SETUP.md](MUSIC_SETUP.md).

## Runtime flow

```mermaid
flowchart LR
    A[VRChat process audio] --> C[Segmenter: resampling and voice detection]
    L[Selected applications] --> C
    B[Microphone] --> C
    C --> D[SpeechEngine: prioritized sentence queue]
    D --> E[CloudHearing or LocalHearing]
    E --> F[ServiceChain: selected service and models]
    F --> G[Utterance signals and subtitle log]
    F --> H[LiveBackend chatbox queue]
    I[Typed text] --> J[LiveBackend translation worker]
    J --> F
    H --> K[OSC to VRChat]
```

`run_ui.bat` runs the guarded source updater, then starts `ui.main`. The packaged entry point is `app.py`, which also applies downloaded updates and offers `--selfcheck` and `--mixer-setup`. `ui.main.run()` loads and applies saved settings before attaching speech, then creates the window and schedules background API checks through Qt. This preserves the selected hearing provider and avoids loading hearing weights when both capture switches are off. Demo startup skips these checks.

Audio callbacks only enqueue samples. A cutting thread segments them, a hearing thread prioritizes microphone sentences, two workers translate other players, and one worker translates microphone sentences in order. Typed messages have a separate worker and `ServiceChain` instance. Qt signals deliver results to the window and chatbox queue.

## Reuse these components

| Change | Existing implementation | Relevant tests |
|---|---|---|
| Wrist startup, shared settings and lifecycle | `ui/main.py`, `vr/main.py` | `test_vr.py` |
| Wrist rendering, controller input, placement and preview | `vr/panel.py`, `display.py`, `overlay.py`, `pose.py`, `texture.py`, `settings_dialog.py`, `arm_preview.py` | `test_vr.py`; `tools/check_vr_texture.py`, `tools/snapshot_vr.py` |
| Capture, microphone selection, meters | `vrc/audio.py`, `ui/live_backend.py` | `test_chatbox.py`, `test_ui.py` |
| Application identities and monitor source UI | `vrc/monitor.py`, `ui/monitor_sources.py`, `SettingsWindow` | `test_audio_selection.py`, `test_ui.py` |
| Sentence boundaries and noise rejection | `engine/vad.py`: `Segmenter`, `SileroVad` | `test_engine.py`, `test_typing.py` |
| Recognition or language handling | `engine/stt.py`: `CloudHearing`, `LocalWhisper`, `tidy`; `engine/local_inference.py`: `LocalHearing`, `LocalSenseVoice` | `test_engine.py`, `test_local_choices.py` |
| Local translation | `engine/local_inference.py`: NLLB, Hy-MT2, Index-Translate and Hy-MT3 with shared lock and weight lifetime; CUDA when the selected Local device and budget allow, with CPU fallback | `test_local_choices.py`, `test_gpu_budget.py` |
| Inference CPU/GPU budget and startup settings | `engine/runtime.py`, `engine/gpu_budget.py`, `ui/main.py` | `test_runtime.py`, `test_gpu_budget.py` |
| Provider definitions, keys, models, HTTP errors | `engine/services.py` | `test_engine.py`, `test_ui.py` |
| Startup/provider connection checks | `ui/service_health.py`, `ui/main.py`, `SettingsWindow` | `test_service_health.py` |
| Model discovery, dropdown selection and current-model labels | `ServiceDialog`, `SettingsWindow`, `engine/services.py` | `test_model_controls.py`, `test_ui.py` |
| Translation prompts and fallback | `vrc/translate.py`, `engine/translators.py` | `test_engine.py`, `test_chatbox.py` |
| Speech scheduling and routing | `engine/speech.py` | `test_engine.py`, `test_typing.py` |
| OSC, message limits, send queue, typing dots | `vrc/chatbox.py`, `ui/live_backend.py` | `test_chatbox.py`, `test_typing.py` |
| Model downloads, resume, verification, progress | `engine/local_model.py`, `ui/local_download.py`, `LocalModelDialog` | `test_local_model.py`, `test_ui.py` |
| Window, settings, messages, translations | `ui/main_window.py`, `settings_window.py`, `log_view.py`, `config.py`, `i18n.py` | `test_ui.py` |
| Music capture, native transport, playback | `vrc/apo_music.py`, `apo_transport.py`, `apo_player.py`, `ui/music_dialog.py` | `test_apo_music.py`, `test_apo_transport.py`, `test_apo_player.py`, `test_music_dialog.py` |
| Consent, elevation, attachment, rollback | `vrc/apo_install.py`, `apo_setup.py`, `apo/` | `test_apo_install.py`, `test_apo_setup.py`, `test_apo_endpoint_audit.py` |
| Packaging and updates | `tools/build.ps1`, `tools/update.py`, `ui/updater.py`, `updates/` | `test_update.py`, `test_updater.py` |

Preserve the existing contracts: `Heard(text, lang)` for recognition; `prepare()` / `translate(..., heard=False)` and `TranslateError` for translators; `Backend` signals and same-ID `Utterance` updates for the window. Add service behavior to the registry/adapters, rather than creating another provider layer. Extend `ServiceChain` for fallback and the existing download manager for progress/resume.

Current timing rules include 0.8 seconds of end-of-speech silence, microphone/game VAD thresholds of 0.5/0.7, a 10-second stale-sentence limit for both microphone and speaker speech, and separate ordered microphone translation. The chatbox implementation limits messages to 144 characters and spaces sends by 1.5 seconds. These are code settings, not newly verified external platform limits.

CUDA memory checks run before loading, immediately after loading, then before inference and during idle polling with a 10-second throttle. Load/reserve failures use CPU in the current request; runtime CUDA/OOM errors fail the current line and use CPU on the next request. Idle pressure releases GPU weights without loading CPU. Queued provider cleanup rechecks the selected provider, under the shared translation lock for translation, so a reselected local model survives. See [LATENCY_REPORT.md](LATENCY_REPORT.md) for the distinction between fake-runtime regressions, real-model checks with injected memory telemetry, and warm translation timings.

## Remaining review items

The earlier `local_model.NAME` Settings crash is resolved: the current label uses the selected local model's name. Model discovery no longer reads widgets in the worker or manually pumps the event loop. These older findings should not be treated as open defects.

The following paths still warrant focused tests before changing behavior:

- `_switch_hearing()` still mutates settings before signaling; its legacy fallback path can skip the main window's save path. The normal backend now also supports explicit switch prompts, so distinguish those paths.
- `ServiceChain` has both the `Chain` callback and a post-translation callback. Consumers suppress some duplicate state changes, but callback ownership still overlaps.
- Custom discovery can try `/v1/models` without changing the base URL later used for inference.
- `LiveBackend.stop()` stops capture and UI/backend timers but does not explicitly stop the attached speech engine.

These are code-review observations, not newly reproduced live failures. This documentation update does not change application behavior.

## Validation and commands

Version 0.11.10 passed **422 tests**, including opacity boundaries, top-only resize hit testing, embedded panel lifecycle and once-per-version notices. A Windows check verified an actual top-grip resize drag and, with a separate process, blank-space click-through, text/input hit testing and subtitle copying, plus detection/placement against a separate test application. Actual VRChat placement and mixed-DPI monitors were not tested live. Packaged checks verified the self-check, bundled runtimes, production mixer DLL hashes, committed-source match, source/artifact scans, ZIP integrity and uploaded asset checksums.

The GitHub download and packaged replacement/restart from 0.11.9 to 0.11.10 passed, as did the new-version self-check and no-update check. Earlier source checks exercised SenseVoice and NLLB CPU inference; they were not rerun for this UI update. Whisper large-v3 GPU inference remains untested. Verify each new binary separately.

Prior live tests verified the development HyperX QuadCast APO attachment and selected-app injection on this Windows 11 PC. Fresh-PC installation, live Windows 10 behavior, other microphones and signed public deployment remain unverified. Japanese/Korean routing tests use fake services; there is no new live recognition benchmark for them.

- Launch directly: `.venv-app\Scripts\python.exe -m ui.main`; add `--demo` for example messages. Direct launch skips `run_ui.bat`'s Git updater.
- Build: `powershell -File tools\build.ps1 -MixerBuild .tools\apo-prototype-10`; substitute your validated native build. Add `-Folder` for a folder build. Packaging without a mixer path does not explicitly bundle native mixer binaries.
- UI render tool: `tools/snapshot_ui.py`.
- Quality evaluation: `bench/README.md`, `BENCHMARK.md`, `bench/results/` and [RECOGNITION_REPORT.md](RECOGNITION_REPORT.md). Benchmark adapters are experiments, not a second production engine. Their environments and real service calls are separate from unit tests.
- Build assets are explicitly selected in `tools/build.ps1`; personal provider configuration is never bundled.

Follow the user’s current authorization for commits, builds and GitHub publication; clarify only when the requested scope is unclear. Preserve existing release artifacts and unrelated working-tree edits. A documentation-only commit does not require rebuilding the EXE or moving its release tag.

## Next feature discussion

Read [ROADMAP.md](ROADMAP.md). Voice recognition is the priority; speaker identification is deferred. Mention that saved idea when planning future work. Temporary demo previews must be closed after verification.

Source 0.11.11 passed 424 tests. A native Windows check measured the composed body pixels at 0/28/29/30/31% over a separate white window, verified smooth darkness across the threshold, click-through below 30%, text/input interaction, subtitle copy, and background alignment/visibility. Package and upgrade results belong to the corresponding release notes.

Source 0.11.12 replaces the header resize button with a standard bottom-right `QSizeGrip`, including at low opacity and with hidden controls. `SelectableText` in `ui/log_view.py` uses Qt selection: release after dragging copies only the selection; a plain click retains original-text copying. Original and both translation blocks support selection and Ctrl+C.

Source 0.11.12 passed 428 tests, including corner resizing, partial copying from all three text blocks, click-to-copy compatibility and Ctrl+C. Native Windows checks verified the corner remains interactive with hidden controls/below 30% opacity and that dragging copies only the selected subtitle text.

Source 0.11.13 adds `ui/language_picker.py` checkable dropdowns and migrates legacy scalar/second-language settings into validated lists. `Utterance.panel_targets` captures display choices before translation starts; `panel_translations` carries up to three results. `vrc.translate.translate_targets` deduplicates shared chatbox/panel destinations, reuses the original for a matching source, and keeps successes when another target fails. Both speech and typed jobs use it. Multiple recognition choices use language detection plus a selected-language filter; this does not add simultaneous-speaker identification.

Source 0.11.13 passed 434 tests, covering language selection and limits, legacy migration, recognition preferences/filtering, three panel outputs, partial failures, captured destinations, chatbox separation and partial copying from the third translation. Native Windows captures verified the three pickers fit at 440 pixels in English, Chinese and Vietnamese; all preview windows closed automatically. Live multilingual microphone/VRChat recognition and external translation services were not exercised for this change.

Version 0.12.1 republishes the three-language selection feature under the requested version number. Application behavior is unchanged from 0.11.13; release assets are rebuilt from the versioned source.

Version 0.12.2 displays each completed panel translation while later targets continue. `translate_targets(on_result=...)` reports snapshots after intermediate successes; speech and typed workers emit separate non-final utterance copies with the same ID. `LogRow` renders available outputs and a translating indicator, preserving selections in unchanged labels. Final error handling and one-time chatbox sending remain in the existing completion paths. Request order/count, model parameters, recognition thresholds, fallback cooldowns and OSC pacing are unchanged.

A controlled five-run benchmark with 120 ms per translation measured median first-panel-result latency of 361.0 ms before and 120.5 ms after for three destinations. Total completion was 361.0 / 361.2 ms; one destination was 120.3 / 120.5 ms. This isolates display waiting, not real server or speech-recognition speed. Source checks cover partial failures, immutable snapshots, row reuse, selection retention and Qt worker delivery while a later translation is blocked; live audio and external-service latency require separate measurements.

Version 0.12.3 detects a validated mixer attached to another microphone using `apo_install.registered_microphone()`. The music dialog names it and offers a selection button that revalidates the installed files/registry and resolves an active endpoint before changing and saving the translator microphone. It suppresses the futile second-install prompt; the installer also reports the existing device before requesting UAC. Moving an attachment still requires explicit removal using its journal.

Local NLLB translation in 0.12.3 batches punctuated sentences separately to avoid losing later sentences. `translation_sentences` keeps common abbreviations and decimal points together. `translation_loop` guards pathological expansion with repeated token sequences; only an affected sentence gets one retry with a four-token repetition limit. Empty/missing sentence results or a repeated retry raise `TranslateError`. Greedy decoding and the model lock stay unchanged for normal translations. See `CHANGELOG.md` and `tests/test_local_translation_quality.py` for the reproduced cases, diagnostics and limits.


## 0.12.5 release validation

The published release passed 505 tests. Both new model adapters ran with real pinned weights inside the EXE through an isolated diagnostic add-on; PhoWhisper matched the Vietnamese reference and Qwen translated the English test to Simplified Chinese. The package self-check, production native DLLs, bundled model manifest and runtime extensions, source scans, ZIP integrity and five uploaded asset digests passed. Actual GitHub download and packaged replacement/restart from 0.12.4 to 0.12.5 passed, followed by the new self-check and no-update check. Model-card and notice previews closed automatically. The main-branch documentation follow-up does not alter the tagged binary.


## 0.12.6 release validation

The 0.12.6 release passed 518 tests and was published with the Obsidian guide included in its ZIP. An isolated packaged UI probe exercised confirmation, cancellation, current-model deletion, retired large-v3 partial cleanup and preservation of other models/shared libraries. EXE self-check, native DLL/runtime/manifest/source verification, ZIP integrity and uploaded asset digests passed. The actual GitHub upgrade from 0.12.5 to 0.12.6 passed download/checksum, replacement/restart, self-check and no-update checks. No real user model files were deleted by the checks.

## 0.12.7 local translation boundary

`ServiceChain` loads and appends add-ons only for online services. Local NLLB/Qwen failures retain the local error and cannot call Gemini or other add-ons, including after online-to-local switching. Typed and speech translation share this routing. See CHANGELOG.md for regression and release evidence.

The published release passed 521 tests, packaged local routing/error/cooldown/recovery/service-switch checks, EXE self-check, source/runtime/native DLL checks, ZIP integrity and all uploaded asset digests. The real GitHub upgrade from 0.12.6 to 0.12.7 passed download/SHA-256 verification, replacement/restart, new-version self-check and no-update checks. Live VRChat audio was not retested; local inference behavior is unchanged.

## 0.12.8 detector adjustment

`Segmenter._sentence_threshold` preserves the start threshold until the sentence ends. The 0.12.8 UI added a reset card; 0.12.12 removed it and 0.12.13 restores it to honor the requested latency/translation-only scope. The existing detector toggle and Sound sliders still control the same settings. Read VOICE_DETECTION.md before further threshold tuning; the rejected continuation-count change admitted extra noise.

The published release passed 524 tests, 1,976 fixed-threshold comparisons, packaged adjustment/defaults/persistence checks in all three UI languages, EXE self-check, source/runtime/native DLL checks, ZIP integrity and uploaded asset digests. The actual GitHub upgrade 0.12.7 → 0.12.8 passed download/checksum, replacement/restart, new-version self-check and no-update checks. Live recognition quality remains unverified; use the Sound slider to compare microphone 50% with a previously raised setting.

## 0.12.9 selected-service boundary

The automatic add-on loader and ServiceChain add-on injection are removed. Only selected models are tried; explicitly configured alternatives within one service still work. Legacy files are preserved but ignored. Custom-domain failure dialogs use services.title rather than exposing internal IDs. tests/test_service_boundary.py covers import isolation, original errors/cooldown and service switching. Historical add-on descriptions above are superseded.

The published release passed 528 tests, bundled routing/error/cooldown and same-service alternative checks, actual EXE startup with an ignored legacy add-on trap, EXE self-check, source/runtime/native DLL checks, ZIP integrity and uploaded asset digests. The actual GitHub upgrade 0.12.8 → 0.12.9 passed download/checksum, replacement/restart, new-version self-check and no-update checks. Provider/model choices and legacy files were preserved; successful inference against the user's custom endpoint remains unverified.

The published release passed 536 tests, EXE/source/runtime/license checks, actual packaged Vulkan model load/warmup and a no-compatible-GPU failure without a crash. All five GitHub assets matched their local sizes/digests. The actual 0.12.9 → 0.12.10 GitHub upgrade passed download/SHA-256, replacement/restart, new-version self-check and no-update checks. Real Vulkan recognition was tested on RTX 3080, not AMD. User settings were preserved. Evidence: `.tools/release-0.12.10/` and `.tools/whisper-vulkan/`.

The published release passed 544 tests and 43 checks against bundled translation bytecode for concurrent targets, partial results, cooldowns, local isolation and ordered chatbox messages. The actual EXE self-check, bundled native DLL hashes, source/asset scans and ZIP checks passed. All five uploaded GitHub assets matched local sizes/digests. The real 0.12.10 → 0.12.11 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. User settings were unchanged. Live recognition errors, game FPS and end-to-end speech latency were not tested. Evidence: `.tools/release-0.12.11/`.

The published release passed 559 source tests, 170 subsequent focused checks and 322 checks against bundled translation/local-model/UI bytecode. Actual EXE self-check, source/native/runtime checks, ZIP integrity and all five GitHub asset digests passed. The real 0.12.11 → 0.12.12 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. User settings were unchanged. The local mixed-text replay is a text/model/rendering check, not a live recognition or game-FPS test. NLLB still changes meaning on a repeated Chinese example. Evidence: `.tools/release-0.12.12/` and `.tools/local-translation-diagnosis/`.

The published release passed 560 source tests and 323 checks against bundled translation/local-model/UI bytecode, including the restored detector reset control. Actual EXE self-check, source/native/runtime checks, ZIP integrity and all five GitHub asset digests passed. The real 0.12.12 → 0.12.13 upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. Saved settings were unchanged. Latency/translation implementation is unchanged from 0.12.12; the reset card matches 0.12.11. The compact guide is bundled; the expanded guide is preserved locally outside the release. Live audio and game performance were not retested. Evidence: `.tools/release-0.12.13/` and `.tools/scope-0.12.13/`.

The published release passed 647 source tests and 380 checks against bundled UI/VR/update/translation bytecode. The actual EXE self-check, VR assets/OpenVR/native/runtime checks, source/privacy scans, ZIP integrity and all five GitHub asset digests passed. Bundled VR texture code passed 600 native GPU uploads/readbacks. Update notices and VR settings rendered correctly in English, Chinese and Vietnamese. The real 0.12.13 → 0.12.14 GitHub upgrade passed download/SHA-256, packaged replacement/restart, new-version self-check and no-update checks. Saved user settings and the four uncommitted local translation/speech files were unchanged. Live headset/controller behavior, Windows 10 and fresh-PC installation remain unverified. Evidence: `.tools/release-0.12.14/`.


## 1.0.5 local release validation

The development source passed 668 source tests and 495 checks against bundled bytecode. The EXE self-check, source/privacy/native-asset scans, English/Chinese/Vietnamese notice previews, ZIP integrity and isolated 0.12.14 → 1.0.5 packaged upgrade passed. Bundled Hy-MT2 code and extracted llama.cpp DLLs matched three real-model source outputs in development Python. Saved settings were unchanged. Packages are under `dist/1.0.5/`; evidence is `.tools/release-1.0.5/`. This is a local build and commit, not a GitHub publication. Live VR/headset, Windows 10 and fresh-PC installation remain unverified.


## 1.0.6 local release validation

The development source passed 668 source tests and 495 checks against bundled bytecode. The EXE self-check, source/privacy/native-asset scans, English/Chinese/Vietnamese notice and model-list previews, ZIP integrity and isolated 1.0.5 → 1.0.6 packaged upgrade passed. Saved settings were unchanged. Packages are under `dist/1.0.6/`; evidence is `.tools/release-1.0.6/`. This is a local build and commit, not a GitHub publication. Live VR/headset, Windows 10 and fresh-PC installation remain unverified.

## 1.2.0 published validation

The 1.2.0 source passed **859 tests in 52.97 s**. The packaged `VRChat-Translator-1.2.0.exe` (138,963,259 bytes; SHA-256 `a5c833eb181df4012e5633af9b6ea639ad88c449c1955c4cd279f7dedd0d3893`) and the folder build passed `--selfcheck` under isolated AppData, including the production mixer files, VR assets, local runtimes and a live HTTPS answer. Artifacts and checksums are in `dist/1.2.0/`; live VRChat, headset, game-FPS, Windows 10 and fresh-PC checks remain unverified.

## 1.1.0 published validation

The 1.1.0 source passed **844 tests in 49.80 s**. The packaged `VRChat-Translator-1.1.0.exe` (138,960,536 bytes) passed `--selfcheck` under isolated AppData, including local runtimes, mixer files, VR path and a live HTTPS answer. The public **v1.1.0** release contains the EXE, folder ZIP, usage notes and checksums; the current source export excludes `tests/`, the installer helper and internal agent notes. Artifacts and checksums are in `dist/1.1.0/`; live VRChat, headset, game-FPS, Windows 10 and fresh-PC checks remain unverified.
