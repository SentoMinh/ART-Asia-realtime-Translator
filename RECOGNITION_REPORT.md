# Chinese–English recognition report (11 November 2026)

## 30 December 2026: selected-language script guard and target-script checks

Current release is **1.3.7** (30 December 2026; local 1.3.1 binary is older and preserved).
Local Whisper now runs language detection before a forced single-language decode. When another
language is detected at >=80% certainty it transcribes in that language instead of forcing
the selected token, so Chinese speech such as `他走了` under English-only selection is
rejected/announced rather than rewritten as English `He's gone.`. Low-confidence detections
still retry in the selected language; mixed Han lines and Auto-detect retain their paths.
When explicit source languages exclude a language or script, recognized text
containing that unselected script is rejected (Hangul, kana, Han, Thai, Arabic,
Cyrillic, etc.). Latin names/brands are allowed inside selected non-Latin
sentences; pure Latin text is rejected when no Latin source language is selected.
Suspect multi-language Auto results are retried once in the selected languages
within a 2 s budget before rejection. Confident speech in an unselected language
(including supported Korean, Chinese or English) is announced as `【Speaking ...】`
only, not translated; unselected microphone speech is rejected and cancels typing
indicators. Translation output is checked against the target language script across
local NLLB, service and Hy-MT paths: unselected scripts are rejected, quoted foreign
words are allowed, and a short Korean proper name is allowed only for Korean-source
Vietnamese. Mixed-in English words in a non-English sentence are kept in parentheses
right after their translation (for example `我爱money` -> `tôi yêu tiền(money)`),
except for English targets; target-language script checks ignore parenthetical English
words. Prompts for chat_service, Hy-MT and Index request this, and the deterministic
post-pass `vrc.translate.keep_english_parentheses` applies to every translator including
NLLB. Full suite at this update: **1,170 tests passed in 66.92 s** on 30 December 2026.
The measurements below remain historical records of their dated runs.

## 24 November: Chinese text with English/Hungarian selected

The reported screenshot showed `我 does这.` in a speaker row labelled EN while
`They speak` selected HU/EN. The matching local log entry at 23 November 23:57:39
confirms that recognition returned this mixed text with language `en`. The source
filter trusted an allowed engine label without checking the writing. An unselected
label could also reach the mixed-script rescue path and be accepted as English.

`SpeechEngine.hear` now rejects a line containing Han characters when the source's
explicit language selection contains none of Chinese, Cantonese, Japanese or Korean.
The check runs before mixed-script rescue and applies to both source types, single
selections and multiple selections, regardless of the engine label. Rejection happens
before any subtitle emission, translation, last-heard update or chatbox send; microphone
typing is cancelled. Auto-detect remains unrestricted, and selecting a Han-using language
still permits mixed writing. Japanese kanji and Korean Hanja are not treated as proof
of Chinese speech.

Rejected approach: removing the Chinese characters would silently alter the sentence
and translate the remaining fragment. The whole inconsistent result is discarded
instead. No recognition retry, model/provider change, VAD change or new dependency was
introduced. This is a script-consistency safeguard, not a Hungarian accuracy improvement
or a universal language identifier; Latin-script languages cannot be distinguished by
this check. Names written with Han characters are also rejected under HU/EN selection.

Regression coverage uses fake recognition results and exercises the production hearing
path. It covers both source types, HU/EN order, single-language selection, multiple
reported labels, pure/mixed Han, typing cancellation, valid English/accented Hungarian,
Auto and selected Han-using languages. An in-memory inversion of the new Han predicate
caused 32 rejection cases to fail; it did not modify source files. The first full-suite
run caught an existing microphone-switch fixture that returned Chinese under Vietnamese
selection; that fixture now returns Vietnamese while retaining its original assertions.
Local verification evidence is retained outside the public repository. Live recognition quality and
packaged behavior remain unverified; the running source app must restart to load the fix.
The separate calibration trial and existing binaries are unchanged.

Final verification: **1006 tests passed in 52.05 s**, zero failures/errors/skips. The 56 new focused cases and
all 212 engine tests also pass.

## Earlier mixed-language benchmark scope

Scope: Mandarin (not Cantonese) mixed with English names, game terms and short replies from
other players. Hearing model stays **SenseVoice Small** (the selected local model); translation
stays **NLLB-200**; VAD thresholds, the 0.8 s silence setting, queues and provider/model
selection are unchanged. No new dependency, model download, provider change or public release; a
local **1.3.1** build packages these fixes (see [CHANGELOG.md](CHANGELOG.md)).

## What was measured

`bench/mixed_data.py` builds 65 clips (8.0 minutes): 39 are stitched synthetic cases and the
rest reuse existing licensed FLEURS/benchmark recordings. Every synthetic clip is marked
`synthetic: true` in `bench/data/mixed.json`; only the FLEURS sentences that already
contain an English name (4 sentences × 3 conditions) are genuine (`genuine`).

| scenario | what it exercises |
| --- | --- |
| `genuine` | FLEURS sentences with `WiFi`, `Coaster`, `FIC West`, `Shri Shyam`, clean/Opus/music |
| `term_prefix`, `term_suffix` | SAPI English game term (`Apex`, `VRChat`, `GG`, `quest`) before/after a Chinese sentence |
| `switch` | a Chinese sentence followed by an English sentence |
| `code_switch` | an English clause inside one Mandarin utterance, no pause |
| `signoff` | real replies containing “thanks for watching”, clean and with music |
| `pause` | a 1.0 s pause inserted inside a sentence |
| `quiet`, `quiet_music` | speech at about −24 dBFS, and soft speech over music |
| `long` | a continuous turn longer than the 12 s maximum |
| `nospeech` | music/hiss only; accepted text is a false subtitle |

`bench/mixed_check.py pipeline` replays each clip in 32 ms chunks through
`engine.vad.Segmenter` and `engine.speech.SpeechEngine.hear`, i.e. the production cutting,
rejection, language-label and queueing path. OSC is not imported: a stand-in backend records the
lines that would be shown. `APPDATA` points at an empty temporary folder, so the user's providers,
keys and saved settings are never read. `LOCALAPPDATA` is only read for the already-downloaded
model files. `engine.log` stays enabled (temporary benchmark log).

Scoring separates Chinese character errors (CER over Han characters) from English word accuracy
(Latin tokens, including missing names), plus whole-sentence drops, Chinese/English part drops and
false subtitles on noise. Recognition and translation are timed separately.

## Baseline failures and fixes

### 1. A real reply containing a sign-off phrase was deleted (fixed)

`is_phantom()` searched for any phantom phrase anywhere in the line. These real replies were
returned as `Heard("")` and never reached the subtitle:

- `谢谢观看我的直播，大家晚安`
- `感谢观看，我们下次再见`
- `Thanks for watching my stream, see you tomorrow`
- `Thank you for watching, good night`

Before: all 4 `signoff` clips dropped (`sentence_dropped=4`, English accuracy 0 %).
After: 0 dropped, English accuracy 100 %. A whole-line match still removes the actual sign-off
(`谢谢观看`, `Thanks for watching!`) and the long channel/subtitle tags (`字幕由Amara.org社区提供`,
`Hãy subscribe cho kênh …`). English/Vietnamese lines that merely contain the short phrase are kept.
Regression: `test_a_real_reply_that_mentions_a_sign_off_is_not_deleted`.

### 2. A mixed line was rejected by its single detected-language label (fixed)

With more than one configured language, `SpeechEngine.hear` dropped any line whose one label was
not in the list. SenseVoice labels an English-dominant mixed utterance `en`; under
`They speak: Chinese, Vietnamese` an utterance such as
`let's go to the lobby now, do you want to play one more game 他称他就做了一个 wifi 门铃` was
discarded even though half of it is Chinese.

Before (`--legacy-filter`): 2/2 `code_switch` clips dropped (`sentence_dropped=2`, pipeline CER
100 %, recognizer CER 10.3 %).
After: 0 dropped, pipeline CER 10.3 %, English accuracy 93.8 %.

The fix only accepts a line when it is genuinely mixed-script **and** the writing shows a
configured language (`engine.stt.written_language` + `is_mixed_script`). A pure English, Spanish,
Japanese or Korean line is still filtered under `zh,vi`; the existing
`test_multiple_source_languages_detect_and_filter` guardrail still passes. Regression:
`test_a_mixed_line_labelled_english_is_kept_when_chinese_is_configured`,
`test_a_pure_english_line_is_still_dropped_when_only_chinese_and_vietnamese_are_configured`.

### 3. A legitimate repeated long sentence was treated as a music loop (fixed)

`_is_repeat` dropped any identical line heard again within 15 s. In the `long` scenario the same
41-character Chinese sentence is repeated: the second 8.3 s turn disappeared, costing 41 of 82
reference characters.

Before: `long` pipeline CER **17.9 %** (recognizer CER 0.8 %).
After: `long` pipeline CER **0.8 %** (recognizer CER 0.8 %).

Repeat suppression now applies only to short lines (`REPEAT_MAX_CHARS = 24` alphanumeric
characters), which still catches short music loops. Regression:
`test_a_repeated_long_sentence_is_not_treated_as_a_music_loop`.

### 4. Forced Chinese rewrite of mixed Whisper output (fixed for mixed lines only)

When the selected model is Whisper turbo/Vulkan and `They speak: Chinese`, the first auto-detect
run was always followed by a forced `zh` run if it heard English. Whisper then rewrote the English
part as Chinese characters (`Thanks for watching…` became `优优独播剧场…`). A mixed line that
already contained Han characters now keeps its first answer; pure English lines still follow the
old forced-Chinese path because that behavior is recorded in
`test_chinese_detection_and_forced_language`. This does not affect the current SenseVoice setup,
which ignores the language hint. Regression:
`test_local_whisper_with_chinese_configured_keeps_a_mixed_line_intact`,
`test_cloud_hearing_keeps_a_mixed_line_instead_of_forcing_chinese`.

## What did not change

- **Maximum-length cuts.** Forced cuts still happen at 12.0 s. The benchmark confirms they can fall
  inside a phrase (`…越来越。` / `不相似了。`), but SenseVoice recovered both parts; after the repeat
  fix the `long` scenario is 0.8 % CER. No cut-point change was made. `Segment.reason`
  (`silence`, `max_length`, `flush`, `clock`) and a per-sentence log line now record why each
  sentence ended.
- **0.8 s silence.** No recorded evidence supported changing it; pause clips split at the inserted
  pause and both halves were retained.
- **VAD threshold.** Quiet speech at about −24 dBFS and soft speech over music was retained in all
  4/4 clips at sensitivity 0.7. Raising the threshold would trade this away.
- **Noise.** 1 of 14 music/hiss clips still produced a false subtitle (`Let's go fishing.` on the
  `fishin` track, which has singing). The before/after count is identical; no threshold change was
  made to hide it. Repeat suppression now protects short loops only, so a long made-up line that a
  music track repeats could appear more than once; the 14 noise clips did not change.
- **Model/providers/queues.** Nothing was downloaded or switched. Microphone priority, queue
  limits, 144-character chatbox budget and ordered output are untouched.
- **`engine.log`.** Still enabled. No automatic audio recording was added.

## Results

Full benchmark, default `They speak: Chinese`:

| | before (59 clips) | after (65 clips) |
| --- | --- | --- |
| Chinese CER | 5.2 % | 4.7 % |
| English words right | 58.8 % | 71.5 % |
| Chinese parts dropped | 0 | 0 |
| English parts dropped | 3 | 3 |
| whole sentences dropped | 0 | 0 |
| false subtitles | 1 / 14 | 1 / 14 |
| median recognition | 241 ms | 206 ms |
| median segmentation | 28 ms | 27 ms |

The 56 clips present in both runs have **identical** CER (5.7 %), English accuracy (58.8 %),
part drops, whole-sentence drops and false subtitles; recognition median moved from 227 ms to
206 ms (noise, same model). The improvements are in the scenarios that reproduce the three
failures above.

Multi-language (`zh,vi`) still drops pure English segments (15 English parts, deliberate), but the
mixed `code_switch` lines are no longer dropped; English-word accuracy for that 32-clip subset
rose from 10.2 % to 24.8 % because the mixed lines are kept, not because pure English was admitted.

### Model-level name errors (reported separately, no switch)

The recognizer itself still gets some names wrong. SenseVoice on the 12 genuine clips:
CER 8.3 %, English 16.7 %, 3 English parts dropped. Examples:

| reference | SenseVoice |
| --- | --- |
| `Shri Shyam` | `莎里沙雅` (transliterated, no Latin) |
| `Coaster` | `coasta` / `cota` / `coal` |
| `FIC West` | `FICwe` / `SIwe` |
| `WiFi` | `wifi` (correct) |

The already-installed Whisper large-v3-turbo alternative, same 12 clips: CER 6.9 %, English
55.6 %, 3 English parts dropped. It preserved `Coaster`, `WiFi` and `FIC West` but still wrote
`Shri Shyam` as `沙里沙压`. Historical benchmark VRAM is about 2.4 GB for Whisper turbo versus
1.4 GB for the SenseVoice benchmark harness; this pass did not switch models and did not validate
either in live VRChat. A model switch needs a separate latency/VRAM/live-speech decision.

### Cost

Same 34 no-drop clips, `--legacy` versus fixed, recognition only:

| | before | after |
| --- | --- | --- |
| wall | 10.9 s | 11.1 s |
| process CPU | 10.4 s | 10.5 s |
| model load | 0.9 s | 0.9 s |
| GPU memory delta | 0 MB | −6 MB (noise) |
| median recognition | 213 ms | 220 ms (noise) |

The fixes are pure text checks; the recognizer and VAD are untouched. Translation timing on the
two `code_switch` clips with the real local NLLB was median **962 ms per target**, against
**406 ms** median recognition for the same clips.

## Validation limits

- The synthetic clips are stitches of FLEURS recordings plus Windows SAPI English, not consented
  mixed-language speakers. Genuine mixed accuracy still requires consented recordings with checked
  transcripts.
- One English voice, one Chinese speaker set, one RTX 3080, one working tree. No live VRChat,
  headset, long-session, Windows 10 or fresh-PC test.
- Cantonese and speaker identification remain out of scope.
- Translation quality was not scored; only the recognized text is preserved through the existing
  translation path.
- Cloud hearing was not benchmarked (no network/provider run in this pass). The cloud mixed-line
  fix is covered by unit tests only.

## Reproduce

```
python bench/prepare_data.py
python bench/mixed_data.py
python bench/mixed_check.py pipeline --model sensevoice --label fixed
python bench/mixed_check.py pipeline --scenarios code_switch --languages zh,vi --legacy-filter --label codeswitch_before
python bench/mixed_check.py pipeline --scenarios code_switch --languages zh,vi --label codeswitch_after
python bench/mixed_check.py compare results/mixed_baseline.json results/mixed_fixed.json
.venv-app\Scripts\python.exe -m pytest tests
```

Raw results: `bench/results/mixed_*.json`. Full suite: **907 tests passed in 45.14 s**.
