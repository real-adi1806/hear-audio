---
name: hear-audio
description: Turn the sound of any video or audio file into measurements and pictures Claude can read, because Claude cannot listen. Use it any time a file must be "heard": voice (words with timings, pace, pauses, pitch, loudness), music (level under the voice, loudness over time) or sound effects (what effect, when, how loud, against which word and which picture cut). For example, use it to copy a reel's sound design, check a mix, or find the cue sheet of a video someone sent.
---

# hear-audio

Claude cannot hear. This skill converts sound into numbers and images, then says how far to trust them.
One command produces the transcript with word times, the voice's pace and pitch, EBU R128 loudness over
time for every track, a sound-effect track with every effect measured and named by two audio models, a
contact sheet (video frame + spectrograms per effect) and a REPORT.md with the verdict first.

## Run it

```bash
S=<this skill's own scripts/ folder: the "Base directory for this skill" shown when the skill loads, plus /scripts; never a guessed ~/.claude path>
$S/hear <video_or_audio> --out <dir>                                    # anything, no extras needed
$S/hear <video> --out <dir> --music-bed <clean bed aligned to the video> # best: effects = non-voice minus bed
$S/hear <video> --out <dir> --stems-dir <folder with NAME*voice*.wav and NAME*music*.wav>
$S/hear --help                                                           # cuts, thresholds, --no-asr, --no-tags
```
Always run `$S/hear` from that folder, not a `hear` found on PATH: another copy on the machine can be older.
A 98 s reel takes about 1 minute on an Apple M5 (measured 7 Dec: HTDemucs 5 s, Whisper medium 8 s,
self-bed search 3 s, CLAP and AST 30 s for 120 events, pictures 6 s); a 5.4 minute film took 156 s. The
NMF gate added since then took 6.9 s on 160 s of audio (9 Dec). The
first run on a new machine downloads the four models (about 3.2 GB: whisper-medium-mlx, HTDemucs,
laion/clap-htsat-unfused, MIT/ast-finetuned-audioset) into the Hugging Face cache; once they are there
every run is offline. Python runs in an ephemeral uv environment with pinned versions (`scripts/pyenv`).
Reruns reuse `words.json` and the stems (`--force` redoes them); an `--out` folder made from a different input file is detected (`source.json`) and redone. ffmpeg must be on PATH or at
/opt/homebrew/bin. macOS on Apple Silicon only (Whisper runs on MLX). A file with no sound track stops
with a one-line message.

## Read the output in this order
1. `REPORT.md`: verdict first (how many candidate effects, how many leaks), voice, loudness, silent
   stretches (ffmpeg silencedetect, under -60 dBFS for 0.5 s or more), the event table. In
   `transcript.txt` a line marked doubtful says why (Whisper's no-speech score, or no voice in the voice
   stem: words Whisper wrote over music).
2. `contact_sheet.png`: LOOK at it. One cell per event: the video frame at the onset, the mix spectrogram
   and the effect-track spectrogram, time, level against the voice, labels, verdict. The labels are
   guesses; the picture is the evidence. A real effect shows in the effect row as a shape the mix row also
   has (a vertical broadband stripe for a whoosh or hit, stacked horizontal partials for a ding). Thin
   horizontal lines at the music's own pitches are music leaking through, not an effect.
3. `strips/`: every 10 s, the mix and the mix with the music removed, with words (cyan), cuts (white)
   and events (green). This is where an effect the detector missed still shows: a whoosh is a rising or
   falling noise band that does not follow a word, a hit is a short bright column reaching the bottom.
4. `overview.png`: the whole file in four rows (mix, effect track with numbered events, loudness of mix,
   voice, non-voice, effects and bed, words per second).
5. `cues.json`: everything, for code. `voice.json`, `loudness.json`, `bed_fit.json` or `self_bed.json`,
   `words.json`, `stems/` (voice, non-voice, word gaps, voice tones, fitted bed).

Every event carries: start, end, onset (spectral-flux peak), sub-onsets, peak dBFS, loudest 46 ms level,
`vs_voice_db` (against the narrator's median word level within 2 s), `vs_music_db`, `share_of_mix_db`
(effect power over mix power at its loudest moment) and a tier (A clear >= -10 dB, B audible -10 to -20,
C faint), spectral centroid and band shares, similarity to the voice and to the music track, the word
being spoken, distance to the nearest picture cut, CLAP top 3 (zero-shot over 51 effect prompts plus 5
rejects: music, piano music, guitar music, speech, silence), AST AudioSet top 3 plus P(Music),
P(Speech), P(Sound effect), a `verdict` (candidate effect, candidate effect (tone), music filed under
voice, voice leak, voice or breath) and `music_fit` (exact, approximate, modelled: how cleanly the music
was removed around it).

## How it works (short; detail in references/method.md)
- **Stems:** given stems are reused (`--stems-dir`, preferring BS-RoFormer files); otherwise HTDemucs.
  The non-voice track is the separator's OWN music estimate, never mix minus voice (trap 1).
- **Music explained away.** With a bed: the bed is fitted in 1 s windows (sub-sample lag, signed gain per
  channel), and the effect track is the energy that none of three fits explains (waveform subtraction,
  fitted-bed magnitude, aligned-bed magnitude with a per-band median gain). Without a bed: the loop's own
  repeats (self-bed: the 3 best-matching other places for each second, |corr| >= 0.85), else REPET-SIM;
  then an event is dropped when a 40-part NMF of the non-voice stem explains it (NMF gate, -16 dB).
- **Events:** effect-track level 9 dB above its rolling 6 s floor (hysteresis down to 4 dB), merged across
  gaps under 80 ms, kept at a share of the mix of -30 dB or more. Two more passes look in the VOICE stem,
  where separators put many effects: between words, and for whistle-like tones (one partial >= 900 Hz).
  Anything found in the voice stem that has the same time-frequency pattern as the music track is music.
- **Cuts:** ffmpeg scene score (or a shot table via `--cuts`), so each effect gets "onset minus cut".

## Trust levels (measured; the numbers and runs are in references/validation.md)
- **Loudness and silence: exact.** They are ffmpeg's own `ebur128` and `silencedetect` on the decoded
  copy. On 12 files with sound: integrated loudness, true peak and LRA equal to ffmpeg on the original;
  9 of 9 silent stretches (6 files) within 0.01 s. Mono files are measured as mono.
- **Words: good.** 93.5% of matched word starts (309 of 319) within 0.10 s of a clean-voice reference (a narrated
  reel; the narration is text-to-speech, the easy case for word timing), 99% within 0.25 s. Over music Whisper invents words: see trap 11.
- **Music under the voice: within about 1 dB.** 10.1 and 11.8 dB, against 9.2 and 11.2 dB from the two
  reels' true stems.
- **Timing: good.** 10 of 11 found test effects had their onset within 0.15 s (5 Dec); 4 of 5 (7 Dec).
- **Detection: partial.** Best case (BS-RoFormer stems + exact bed) found 7 of 16 hidden test effects at
  10 dB under the voice and 5 of 16 at 20 dB under. Whooshes were never found and pops rarely: BOTH
  separators file them under voice (0.8 to 0.9 of a whoosh lands in the vocals stem). Without a bed it
  found 5 of 16 at -10 dB and 3 of 16 at -20 dB with the music bed (7 Dec). With the exact music bed, a
  reel with no effects at all gave 8 false alarms (3 trusted). Without a bed (the default) the scored
  benchmark (`scripts/sfx_bench.py`, results in references/sfx-bench-after.json) still lists 20 to 59
  false alarms per minute on music with no effects, and finds 5 to 9 of 16 test effects 10 dB under the
  bed's loud level. The NMF gate halved the false alarms on synthetic music and cut Chopin piano from 36
  to 28 per minute, with no effect lost; on an orchestral overture it changed nothing (59 per minute).
  So "no effects found" is NOT proof, and a list of candidates is not either. Look at `strips/` (a hidden whoosh is plainly
  visible there) and run `scripts/inject_test.py` on the reel to measure what it can and cannot see.
- **Labels: weak.** Clean tonal effects are named right (ding, clock tick, magic sparkle). Leak and low
  impacts come back as "glitch", "cartoon boing", "cash register" at p 0.1 to 0.4, and AST says "Music"
  for most fragments. A label is a hint; the spectrogram is the evidence.
- Where the bed matches only approximately (No Surprises on 10543), anything quieter than the leak floor
  (there about 15 dB under the voice) cannot be told apart from leak: see `music_fit`.

## Out of scope: say so, do not guess
- Naming a song, artist or sound-effect pack: the tool measures sound, it does not recognise recordings.
  Say it cannot, and suggest a fingerprint service or the project's cue sheet.
- How a speaker feels (nervous, confident, sincere): pace, pause and pitch numbers do not show it. Report the
  numbers and give no lean either way.
- Which channel holds what: REPORT.md does not split left and right. For left or right questions use ffmpeg
  (`-af pan=mono|c0=c0` and `pan=mono|c0=c1`, then ebur128 or astats).
- Facts about a clip taken from this file's validation notes (for example "the narration is text to speech"):
  those describe the test reels, not the user's file.

## Known traps (each one cost a wrong answer once)
1. **Mix minus voice stem is not the music.** On 10543 it left the narration's lows (<250 Hz) and
   sibilants (>6 kHz): the residual was 26 dB higher inside words than between them. The separator's music
   stem showed 6.7 dB. The tool uses the music stem.
2. **A bought bed can be polarity-inverted and drift against the reel.** 10543's No Surprises section:
   49% of all 1 s windows fit with negative gain, lag drifting about 0.8 to 2.8 ms. A plain subtraction ADDS
   music there.
   Read `bed_fit.json` (corr, lag, sign per window) before trusting a residual.
3. **Loop joins in a rebuilt bed look like effects.** 10543's bed restarts Numbers at 20.52 and 40.99 s;
   events appear exactly there. Check event times against the bed's edit points.
4. **Whisper starts words late, so breaths look like effects.** On 10543 the four loudest between-word
   "effects" sat 0.1 to 0.2 s before a phrase's first word: the breath and onset. The guard is now 0.2 s
   before each word; AST (Speech, Breathing) decides the rest, not voice similarity (the gap track IS voice).
   Whisper can also squash a whole word: "families" got 80 ms but is said over about 300 ms (10543,
   23.2 s), so a "between-word" event with harmonics in the voice stem is a word, not an effect.
5. **Music can hide in the voice stem and look exactly like an effect.** 10543 has a rising whistle glide
   at 19.71 and 40.17 s, the same sample at the same level (r = 0.996), landing in pauses: a perfect
   "effect". It is inside the song itself (Numbers at 19.65 s, r = 0.98 against the bought track), and
   both separators file it under voice. Check every voice-stem find against the music (the tool now does,
   when a bed or repeats exist; without them it cannot).
6. **Repeat padding would fake ticking** (reasoning, not tested here): CLAP's default repeats a short clip
   to 10 s, so a single pop would read as a clock. Clips are zero-padded and level-normalised.
7. **AAC reels against clean beds differ above about 2.5 kHz.** On 10543 the per-band median gain read
   0.10 to 0.27 above 2.5 kHz where the waveform gain was 0.92, so one fit alone under-subtracts; that is
   why three fits are combined.
8. **No bed and no repeats = every melody note is an "effect".** A 9 s music-only clip (Video-62868,
   shorter than one loop) gave 17 candidate "effects" (13 clear), all melody. REPORT.md now prints a warning,
   and AST P(Music) >= 0.5 in such stretches is set aside. Get a bed, or a longer stretch of the loop.
9. **Whisper invents "Thank you." over music** (no_speech 0.80, mean word probability 0.47 on that clip;
   real narration under music peaked at 0.56). Such segments are marked doubtful and left out of pace,
   pitch and the word-gap pass.
10. **Whooshes and pops go to the voice stem** (validation section 2). An effect under speech in the voice
   stem is invisible to every detector here; only the eye on `strips/` catches it.
11. **Whisper writes words over instrumental music**, and differently on each run: 76 words over a
   song's 30 s instrumental intro, 421 over a 241 s instrumental cue. Its no-speech score caught few.
   A segment whose voice stem holds under -15 dB of the mix, or that sits in near silence (mix under
   -60 dBFS), is now marked doubtful (76 to 10 kept, 389 to 0); real speech and singing in the same
   files sat at 0 to -8 dB and none was dropped.
12. **HTDemucs is random unless seeded.** Its shift trick picks a random offset: two runs of one file gave
   non-voice stems 13 dB apart and a different event list. It is seeded now, so a run repeats, but an
   injection count can still move by about 2 of 16 with the shift the seed happens to pick.
13. **Automatic picture cuts miss low-contrast cuts.** The scene score (threshold 0.3) lists only hard,
   high-contrast cuts, so a missing cut makes an effect look far from its nearest listed cut. Check the cut
   list in REPORT.md against the picture, or pass `--cuts` with a shot table, before quoting any "onset
   minus cut".

## Files
- `scripts/hear` (entry), `scripts/hear.py` (pipeline), `scripts/hearlib/` (audio_io, stems, voice,
  loudness, sfx, events, tags, plots, report), `scripts/inject_test.py` (sensitivity test:
  `scripts/pyenv inject_test.py <file> --out <dir> --level-db -10 [--music-bed ...] [--words words.json]`,
  then `--rescore --baseline <clean run>/cues.json` to count only effects the clean run did not have),
  `scripts/pyenv` (runs any script in the pinned uv environment).
- `references/method.md`: the maths and every threshold. `references/validation.md`: what was tested,
  with the numbers (section 7: the 7 Dec stress test on 13 files).
- `README.md`, `LICENSE` (MIT), `requirements.txt` (the pinned versions `scripts/pyenv` installs).
