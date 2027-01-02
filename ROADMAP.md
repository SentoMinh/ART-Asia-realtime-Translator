# Project priorities

Updated 2027-01-01 for source and release **1.4.1** (published; local `dist/1.3.1/` build is older and preserved). See [CHANGELOG.md](CHANGELOG.md) for current release/source changes and [LATENCY_REPORT.md](LATENCY_REPORT.md) for the research and evidence index.

## Current focus

Improve voice recognition accuracy, responsiveness and reliability while leaving CPU and memory capacity for VRChat and other heavy tasks. Selected-language script guards now reject unselected-script recognition results, retry suspect multi-language Auto results once in selected languages within a 2 s budget, and announce unselected-language speech instead of translating it; translation output is likewise checked against the target script. The gaming resource budget shipped in 1.0.7 and is retained; live game-FPS/headset checks and a fresh process-priority comparison remain outstanding. Keep recognizing speech from the existing audio sources; identifying which person spoke is outside the current scope.

Detailed sequential task tracking and next steps for AI development are maintained in the private development notes. Public follow-up work is tracked in GitHub Issues below.

## Local translation: latency first

Model downloads keep Hugging Face and fall back to HF-Mirror. A small-file probe redirected back to Hugging Face, so a successful test from the friend's connection in China is still needed. The user prefers an online download flow; retain the offline package as an existing alternative without making it the only proposed solution. The user explicitly approved removing non-turbo Whisper large-v3 and adding PhoWhisper plus a light Qwen; PhoWhisper remains active, Hy-MT2 1.8B Q4_K_M was included in local release 1.0.5, and the Qwen local models were removed on 29 December 2026.

The user's preference is **low latency first**, with other model options available as alternatives. Choose the fastest measured local translator that still preserves the meaning; do not select a default by model size, popularity or quality benchmarks alone. Keep translation offline after setup and provide a download/transfer route usable by people in China.

Read [LOCAL_TRANSLATION_PLAN.md](LOCAL_TRANSLATION_PLAN.md) before selecting or integrating another model. Active local translators are NLLB (default), Hy-MT2 1.8B, Index-Translate 2B and Hy-MT3 1.8B/7B; Qwen3 1.7B and Qwen3.8 27B were removed from the active list on 29 December 2026. The tested Qwen 0.6B conversion failed basic checks, and Qwen2.5 3B was slower and left Chinese untranslated, so neither is offered. Other model sizes remain optional research candidates, not approved additions or replacements. Local CUDA offload follows the Local device choice (Auto keeps the 3 GiB reserve; GPU skips it but still requires CUDA support and model budget); CPU forces CPU.

## Deferred: speaker identification

Revisit distinguishing and consistently labeling different people as Speaker 1 / Speaker 2 (speaker diarization) in a future feature discussion. These labels in the demo are examples; the live recognition engine currently receives mixed audio and does not identify individual people.

Remind the user of this deferred idea when planning the next project features. This is a saved project note, not a scheduled notification; no reminder date has been specified.

## Preview handling

Temporary demo previews opened during development should close automatically after a short preview or be closed when verification finishes. Do not leave demo instances running after completing a task.


## Follow-up backlog (GitHub Project & Issues)

Project board: [ART Translator Backlog](https://github.com/users/SentoMinh/projects/3) (linked to the repository's [Projects](https://github.com/SentoMinh/ART-Asia-realtime-Translator/projects) tab)

Tracked publicly so they can be picked up later:

- [#1 Validate live VRChat, SteamVR headset, game FPS, Windows 10 and fresh-PC install](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/1)
- [#2 Add Qwen3-ASR 0.6B FP32 GPU hearing model after public hosting is available](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/2)
- [#3 Re-evaluate rejected GPU hearing experiments and CUDA decoder limits](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/3)
- [#4 Evaluate newer local translation candidates and Cantonese/Hungarian quality](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/4)
- [#5 Fix window resize lag and glitches, especially when shrinking](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/5)
- [#6 Stop skipping recognized speech translations](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/6)
- [#7 Speed up local translation without skipping lines](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/7)
- [#8 Prepare and validate the next release with translation and resize fixes](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/8)
- [#9 Fix clipped Local Model preset descriptions](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/9)
- [#10 Fix long-session resize lag when the chat log fills up](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/10)
- [#11 Add Chatbox languages picker to the main window language row](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/11)
- [#12 Speaker chatbox messages ignore selected Chatbox languages](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/12)
- [#13 Keep the VR wrist panel smooth during long sessions](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/13)
- [#14 Add VR tap-to-copy source/translation and drag scrolling](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/14)
- [#15 Native languages setup](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/15)
- [#15 Native languages setup](https://github.com/SentoMinh/ART-Asia-realtime-Translator/issues/15)

For 1.4.0, local models include Rumble-2-Flash GPU (FP32) with on-demand CUDA runtime downloads, CUDA llama.cpp translation, per-role Auto/CPU/GPU/Both device selectors and tiered Low/Mid/High presets. Live VRChat, headset, game-FPS and Windows 10 checks are still outstanding (issue #1).
