# Voice detection: behavior and repair notes

Detector evidence: 24 October 2026, version 0.12.8. The reset-card instructions apply again in later releases, including **1.2.0** and **1.3.2**. The measurements below remain historical; no detector threshold change was made for 1.2.0. Since 30 December 2026 source 1.3.2, VAD timing calibration uses 0.35 s phrase boundaries so normal pauses are detected during calibration; defaults and thresholds are unchanged.

## 24 November 2026: calibration trial status

The calibration improvement is **local trial only**, in the separate
`.tools/vad-calibration-trial-2026-11-23/source/` snapshot. It has not replaced the current
app's calibration described below. The trial distinguishes no incoming audio, no detected
voice, insufficient evidence, and interrupted/changed capture; shows evidence counts;
and can extend observation once from 20 to at most 60 seconds. The three-completed-phrase /
three-second voice requirement and explicit Apply remain. Normal detector thresholds and
default timing are preserved. The isolated launcher disables OSC writes; its `-Off` option
hides the experimental panel and restores fixed timing without disabling voice detection.

Fresh focused checks: **12 passed on 24 November**. Earlier trial full-suite verification:
**965 passed**. Archived detector-probability replay with artificial pauses produced
suggestions in 160/160 constructed speech groups, versus 12/160 under the old time cap;
all four noise-only groups still produced none. This measures sufficient observation
time in that replay, not optimum timings, live accuracy, or proof of the screenshot's cause.
Details: `.tools/vad-calibration-trial-2026-11-23/FINAL_CHECK.md`.

Live microphone/monitor/headset validation remains outstanding. The snapshot also predates
the current app's 24 November language-filter fix: use it only for calibration evaluation,
not as a replacement version. Closing it and returning to the current app abandons the
trial; main settings and models need no restoration.

## 22 November 2026: independent timing and calibration (source only)

Settings → Sound → VAD timing now has separate **Microphone VAD** and **Monitor audio VAD**
cards. Each has editable numeric fields, sliders and a Calibrate button. Minimum silence
is adjustable from **0.10 to 2.00 seconds**; maximum segment length from **2.0 to 30.0 seconds**.
Existing profiles keep the prior **0.80-second silence / 12-second maximum** defaults for
both sources. The existing strictness controls and thresholds are unchanged. Timing and
threshold changes are held until the next sentence, including after a maximum-length cut.
Detector-off mode retains its fixed four-second chunks.

Calibration is explicitly started for one source and observes up to **20 seconds** of its
existing Silero probabilities on the cutter worker. It does not capture a second audio
stream, change thresholds, retain audio recordings or stop normal translation/chatbox
output. The UI polls the bounded result on its Qt timer; workers never update widgets.
It requires three completed phrases and at least three seconds of detected voice.
Insufficient speech, a changed source/threshold, interrupted queued capture, cancellation
or leaving the panel cannot apply settings. A successful result stays a suggestion until
the user clicks **Apply suggested timing**. Manual edits cancel that source's calibration.

The heuristic uses 0.35-second phrase boundaries to identify completed phrases so normal pauses work during calibration.
Suggested silence is the 90th percentile of observed within-phrase pauses plus 0.2 seconds,
clamped to 0.4–1.5 seconds (0.8 if no pauses were observed). Suggested maximum is 1.5 times
the longest completed phrase, rounded up and clamped to 5–30 seconds. These are starting
suggestions, not measured optimum settings or a guarantee against music/noise. A short
sample can misrepresent later conversation; values remain directly editable.

Validation: **303 focused tests** and **922 full-suite tests (45.88 s)** passed, including
close/hide cancellation and the final lazy audio-dependency import. Synthetic
speech probabilities cover independent source timing, changes during a sentence, bounded
calibration data, insufficient speech, cancellation, explicit apply and unchanged thresholds.
Settings tests cover persistence, old profiles, numeric limits and nonfinite values.
English/Chinese/Vietnamese layouts and calibration states were rendered with isolated AppData
under `.tools/vad-timing/`. No live microphone/VRChat calibration, recognition-quality
benchmark, packaged rebuild or publication was performed. No user settings were changed.

## What strictness changes

The detector decides which audio reaches speech recognition. Strictness is its confidence threshold, not a translation-quality control. Raising it rejects more uncertain audio, including quiet speech; lowering it can admit music or noise that the recognition model then mistakes for words. Translation cannot recover words that recognition never received.

Start with **Settings → Sound → Restore detector defaults**: detection on, microphone **50%**, other players **70%**. In the current source app the button also restores both sources' timing to **0.80-second silence / 12-second maximum**. Model choices, audio devices and languages are preserved. Existing installations retain their saved strictness until the user changes it or clicks Restore.

If words are missing, reduce the affected source's strictness gradually. If music or room noise creates subtitles, raise it gradually. The two sliders are independent. Turning the detector off uses fixed four-second chunks; it can split words and admit background sound.

## Comparison with 0.12.2

The archived 0.12.2 release source and 0.12.7 have identical `engine/vad.py`, detector weights and `vrc/audio.py` after normalizing line endings. Speech scheduling/segmentation was unchanged; later speech changes added chatbox translation targets. Recognition changes added a separate PhoWhisper path without changing existing Whisper turbo decoding. These comparisons do not establish why a particular live session sounded worse.

The 0.12.8 fix addresses an existing defect in `Segmenter`: `configure()` could change the threshold during an active sentence. Raising it could discard a quiet phrase already underway; lowering it could count the rest of a short noise burst as speech. The segmenter now captures the threshold when a sentence starts and uses it until that segment ends. The latest slider value applies to the next segment, including after a maximum-length cut. Switching the detector on/off still clears pending audio as before.

Two parameterized regressions fail before this fix and pass afterward. They check both directions of change and that the next sentence uses the new threshold. A UI regression verifies restoring defaults, saved values and preservation of selected models/device.

## Recorded-audio checks

The existing development corpus contains 494 clips: 120 microphone, 120 player voice, 120 voice plus quieter music, 120 voice plus louder music, and 14 music/noise-only clips. The bundled ONNX detector was run on all recordings. One clip also produced identical probabilities in a whole-clip call and successive three-frame calls.

Replaying those probabilities through the archived 0.12.2 and fixed segmenters at 50%, 70%, 71% and 90% produced **identical segment lengths and forced-cut flags in all 1,976 comparisons** when strictness remained fixed. The fix does not change normal detection thresholds, sentence silence, pre-roll, minimum speech duration or model inference.

Baseline results at two defaults:

| Threshold | Microphone clips detected | Player voice clips detected | Voice + quieter music detected | Voice + louder music detected | Noise-only clips admitted |
| --- | --- | --- | --- | --- | --- |
| 50% | 120/120 | 120/120 | 120/120 | 120/120 | 2/14 |
| 70% | 120/120 | 120/120 | 120/120 | 120/120 | 1/14 |

“Detected” means at least one segment was emitted. It does **not** mean all words were captured, recognized or translated correctly. These are results from the app's segmenter; an older benchmark used the upstream library's segmentation and reported different noise rejection.

A proposed change counting all lower-confidence continuation frames toward minimum speech was rejected: at 50% it admitted a third noise-only clip; at 70% it admitted an additional noise segment. It is not in the release.

Development evidence is under `.tools/vad-0.12.8/`: `probabilities.json`, `comparison.json`, `final-replay.json`, plus the scripts that generated them. Recordings and these large artifacts are not bundled or exported. Packaged and publication evidence is recorded in the release notes and `dist/` artifacts.

## Limits and next diagnosis

No live microphone was recorded, and recognition/translation accuracy was not re-benchmarked for this change. The report does not prove a general accuracy improvement over 0.12.2 or resolve speech that is still missed at an unchanged threshold.

For a remaining problem, distinguish missing original text from a bad translation of correct original text. Check the chosen audio device, hearing model and selected spoken languages. The existing `engine.log` reports audio arriving, peaks, emitted sentences and engine errors. A short, consented failing recording with the threshold/model noted would allow a direct old/new comparison without guessing from translated text.
