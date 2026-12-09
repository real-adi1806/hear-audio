# hear-audio: what was tested, with the numbers (5 Dec 2026)

Verdict: the tool times effects well and labels clean tonal effects (ding, clock ticks, sparkle) well,
but it MISSES most whooshes and pops, because both separators file them under voice, and its labels
on low impacts are noise. A "no effects found" result needs the visual check in `strips/` before you
believe it. Everything below was run; nothing was listened to.

The narration in test reels A and B is text-to-speech, which is the easy case for word timing.

Sections 1 to 6 (5 Dec) were run on third-party reels kept on the author's machine (the reel ids below
are local file names); their score files are not in this repo, and the WAVs were deleted afterwards to
save 3.5 GB. `scripts/inject_test.py` remakes any injection test on your own file. Those injection runs
ran before two later changes (word-gap guard widened from 0.08 s to 0.2 s before a word; stems saved as
16-bit), which only touch between-word events and file size. Section 7 (7 Dec) is a stress test on 13
files with the current code.

## 1. Injection test on the white reel (Video-10543, 120 s, narrated almost throughout)
16 synthetic effects (pop, whoosh, thud, glide, ding, clock ticks, sparkle, riser; each once in the
"Numbers" half where the bed matches sample for sample, once in the "No Surprises" half where it
matches only approximately), loudest 46 ms set 10 or 20 dB under the narrator's median word level.
A TRUE hit = an event within 0.25 s that the clean reel (same pipeline) did not already have there, or
one at least 6 dB louder than the clean reel's.

| Stems + music model | Level vs voice | True hits of 16 | CLAP top 3 right, of true hits |
|---|---|---|---|
| BS-RoFormer + bed | -10 dB | 7 | 5 |
| BS-RoFormer + bed | -20 dB | 5 | 3 |
| HTDemucs + bed | -10 dB | 6 | 3 |
| HTDemucs + bed | -20 dB | 4 | 1 |
| HTDemucs + REPET-SIM (no bed) | -10 dB | 4 | 1 |
| HTDemucs + REPET-SIM (no bed) | -20 dB | 2 | 0 |
| HTDemucs + self-bed (no bed) | -10 dB | 3 | 3 |
| HTDemucs + self-bed (no bed) | -20 dB | 1 | 1 |

- Best case, RoFormer + bed at -10 dB: 5 of 8 in the exact-bed half (thud, glide, ding, ticks, sparkle
  found; pop, whoosh, riser missed), 2 of 8 in the approximate half (ding, sparkle).
- Whoosh: never a true hit, in 16 placements across all eight configurations.
- Onsets of found effects: 10 of 11 within 0.15 s (RoFormer + bed, -10 dB).
- Self-bed is weak HERE because "Numbers" loops only 3 times and "No Surprises" never repeats (copies for
  28% of windows); on the looped reels it covered 91% (66526) and 100% (13100) of windows.
- The effects are clean synthetic test signals, so real library effects will do no better.

## 2. Where the separators put effects (share of the injected waveform found in each stem)
| Effect | HTDemucs vocals (1st, 2nd half) | BS-RoFormer vocals (1st, 2nd half) |
|---|---|---|
| pop | 0.86, 0.62 | 0.89, 0.69 |
| whoosh | 0.90, 0.88 | 0.82, 0.82 |
| thud | 0.97, 0.08 | 0.00, 0.04 |
| glide | 0.24, 0.01 | 0.90, 0.12 |
| ding | 0.02, 0.12 | 0.00, 0.10 |
| clock ticks | 0.71, 1.02 | 0.02, 0.94 |
| sparkle | 0.05, 0.51 | 0.02, 0.26 |
| riser | 0.68, 0.80 | 0.18, 0.58 |
So whooshes and pops land in the VOICE stem with either separator. The between-word pass and the
tone pass catch some of that; an effect under speech in the voice stem is invisible to the detector.

## 3. The visual fallback works
The injected whoosh at 14.1 s (missed by every detector) is plainly visible in
the `strips/` page for 0 to 30 s of that run as a rising noise band in both rows. On the clean
white reel the same strips show no such shape anywhere (all four strip pages, 12 rows of 10 s, looked at).

## 4. Real effects
- Video-66526 (robot reel, no bed): 15 impact hits, read off the spectrogram image by a model before the run (not marked by a person). The final self-bed run matched 11 of 15 within 0.25 s; the 4 misses are all
  inside the 121 to 123 s rumble. Found hits sit a median 1.7 dB under the voice, 2.1 dB over the music,
  0.53 s from the nearest cut. CLAP called most of them "glitch", AST "Music": timing yes, labels no.
- Video-10543: the one effect-like sound, a rising whistle glide at 19.71 and 40.17 s (same sample,
  r = 0.996, same level), turned out to be inside the song "Numbers" (song 19.65 s, r = 0.98 against
  the bought song), filed under voice by both separators. The music-pattern check now marks it as
  music (corr 0.97 and 1.00). Without the bed this would have been reported as an effect.

## 5. Labels
- Clean tonal effects in a clean residual: right. Ding -> "ding", ticks -> "clock tick", sparkle ->
  "magic sparkle" (CLAP top 1).
- Everything else: weak. Music leak fragments came back as "cartoon boing", "cash register", "glitch",
  "notification" at p 0.1 to 0.4; real impacts as "glitch". AST's top tag is "Music" for most residual
  fragments, effect or not. A label is a hint; the spectrogram is the evidence.

## 6. Known false positives
- Loop joins of a rebuilt bed (10543: 20.56 and 41.03 s, the bed's crossfade points).
- Breaths and word onsets just before a phrase (Whisper starts words late): fixed by the 0.2 s guard.
- Music leak wherever the bed matches only approximately (10543 after 59.8 s: effect-track p95 about
  15 dB under the voice), and everywhere in REPET-SIM mode.
- Music filed under voice by the separator (the Numbers glide; Radiohead's sung line from 83.6 s).
- No bed and no repeats: on a 9 s music-only clip (Video-62868, "Numbers" without narration, shorter than
  one loop) the default run took 13 s end to end and reported 17 candidate "effects" (13 clear), all melody;
  REPORT.md now carries a weak-model warning for this case, and Whisper's invented "Thank you." there
  is marked doubtful.

## 7. Stress test on 13 real files (7 Dec 2026, current code)
Per-file numbers, before and after the fixes, are in `stress-test-2026-12-07.json` next to this file.
Files: two narrated 98 s and 75 s reels as mp4 (voice plus a music bed, no sound effects: the mix equals
voice plus music to -125 dB, checked sample by sample), the first reel's mix, music stem and voice
track as wav, a 5.4 minute mp4 film (narration, a 1 s digital silence, then 120 s of a song alone), a
song with vocals and a 241 s instrumental cue (m4a, mp3), a third-party narrated reel and a short one
(m4a), a 12 s mono speech mp3, a 105 s mov (run with `--no-asr`) and a mov with no sound track.
Ground truth: ffmpeg `ebur128` and `silencedetect` run on the ORIGINAL file, and for words the reel's
own word timings from its build (Whisper on the clean voice track, word starts moved onto the true
onsets, then shifted by the known edit offsets; so this checks agreement with a clean-voice reference,
not a hand-marked one).

| Check | Result |
|---|---|
| Integrated loudness, true peak, LRA vs ffmpeg on the original | equal (0.0 difference) on all 12 files with sound |
| Silent stretches vs ffmpeg silencedetect on the original | 9 of 9 found (6 files), edges within 0.01 s |
| Word starts, reel A (mp4 and wav gave the same) | 309 of 319 reference words matched; median error 0.01 s; 93.5% within 0.10 s; 99% within 0.25 s. The 10 unmatched were spelling only ("ten" written "10", "one-star" split) |
| Word starts, reel A voice track alone | 306 of 319 matched; 94.1% within 0.10 s |
| Word starts, reel B | 195 of 201 matched; median 0.01 s; 83.1% within 0.10 s; 99% within 0.25 s |
| File with no sound track | one-line message, exit 1 |

Sound effects, on reels that have none (false alarms). The default-mode rows here were measured
before the NMF gate (9 Dec), on private reels, and were not repeated; for the default mode now, see
`scripts/sfx_bench.py` and references/sfx-bench-after.json. The rows with a bed are unchanged by the gate.
| Run | Clear or audible "candidate effects" | Of those in the trusted class (bed matched exactly, or found in the voice stem) |
|---|---|---|
| Reel A, default (no bed; the loop's own repeats explain 94% of frames) | 81 | 0 |
| Reel B, default (REPET-SIM) | 76 | 0 |
| Reel A, with the exact music stem as `--music-bed` | 8 | 3 |
| Music stem alone, default (no voice at all) | 38 | 25 |
Every default-mode candidate on the reels was marked "music leak possible", so the report does warn;
but the list itself is noise. On the music stem, melody that changes between passes of the loop is
"not explained" by the loop and shows up even in the trusted class.

Injection on reel A (16 synthetic effects as in section 1, a background with no effects at all;
`inject_test.py`, true hit = not already an event in the clean run of the same mode, or 6 dB louder):
| Mode | -10 dB under the voice | -20 dB |
|---|---|---|
| exact music stem as bed | 5 of 16 (ding x2, sparkle x2, riser); 4 of 5 within 0.15 s | 3 of 16 |
| default (self-bed) | 6 of 16 | 1 of 16 |
An earlier run of the bed test at -10 dB, before HTDemucs was seeded, found 7 of 16: the count moves by
about 2 with the separator's random shift. Whoosh: 0 true hits in 8 placements across the four runs.

Whisper over music. Same transcripts, old rule (no-speech score only) against the new rule (also: the
voice stem holds less than -15 dB of the mix over the segment, or the mix is under -60 dBFS there; a
segment shorter than 0.3 s is measured over 0.3 s around it):
| Stretch | Words | Kept, old rule | Kept, new rule |
|---|---|---|---|
| film, the song's 30 s instrumental intro | 76 | 76 | 10 |
| instrumental cue, 241 s | 421 | 389 | 0 |
| song with vocals | 174 | 168 | 96 |
| film narration (435 + 85 words), film sung verses (55) | 575 | 575 | 575 |
| reel A, reel B, third-party reel, voice track (320, 203, 432, 320) | 1275 | 1275 | 1275 |
No real speech was dropped on these files; 10 invented words in the film intro survive because the
separator put sound into the voice stem there (-5.3 and -3.8 dB of the mix).

Speed (Apple M5, one job at a time, models cached): 98.5 s reel 64 s as wav, 83 s as mp4 (picture cuts
and frames add the rest); 325.8 s film 156 s; 241 s mp3 116 s; 12 s mp3 6 s. The self-bed search on the
film took 23 s; the earlier search took 248 s on the same file (that run shared the machine with one
other job).

Fixed because of this test (each one found by running, then re-run after the fix):
1. ffmpeg read the caller's stdin: in a `while read f; do hear "$f"; done` loop the scene-cut pass on a
   98 s video ate characters of the list ("reelB_mp4" arrived as "B_mp4"). Now `-nostdin`.
2. A video with no sound track ended in a Python traceback. Now a one-line message, exit 1.
3. The self-bed search grew with the square of the length (248 s of one step on the 5.4 minute film).
   Now coarse to fine: 23 s, same copies.
4. A first run on a new machine could not download the models (offline mode was forced): CLAP failed
   with "couldn't connect". Offline mode now switches on only once the models are cached; with an empty
   cache the run downloaded HTDemucs and finished. (The Whisper, CLAP and AST downloads, about 2.5 GB,
   were not exercised.)
5. Mono files: true peak and dBFS levels 3.0 dB low (true peak -3.6 instead of -0.6 dBTP; word level
   -18.8 instead of -15.8 dBFS, checked on the original samples).
6. Digital silence dropped from the loudness series (2 of 4 silent stretches visible on a voice track).
7. Words Whisper wrote over music or silence were kept (table above).
8. HTDemucs gave different stems on each run (non-voice 13.1 dB apart). Seeded; two runs now identical.
9. `inject_test.py` crashed writing score.json on a first run (numpy int64 in JSON).
10. The "weak music model" warning fired at 90% and 100% self-bed coverage (a text test for "0% of
    frames" also matched "90% of frames"). Now: REPET-SIM only, or coverage under 50%.

