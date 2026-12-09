# hear-audio

[![tests](https://github.com/real-adi1806/hear-audio/actions/workflows/tests.yml/badge.svg)](https://github.com/real-adi1806/hear-audio/actions/workflows/tests.yml)
[![licence: MIT](https://img.shields.io/badge/licence-MIT-blue.svg)](LICENSE)

A Claude Code skill that turns the sound of a video or audio file into numbers and pictures Claude can read.
Claude cannot listen, so the skill gives it the words with start times, pace and pitch, EBU R128 loudness every
100 ms for the voice, the music and the effects, the silent stretches, a list of sound events and spectrograms.
It runs on your machine: macOS on Apple Silicon, with ffmpeg and uv.

![overview of the first 160 s of a 1951 film](docs/overview-demo.png)

`overview.png` from one run on the first 160 s of *Duck and Cover* (1951, public domain). On 12 real files with
sound its loudness readings equalled ffmpeg run on the original file, and in a narrated reel (text-to-speech
narration) 309 of 319 words matched, 93.5% of those starting within 0.10 s of the reference timing. Finding sound
effects is still the weak part: on music with no effects it lists 20 to 59 false events per minute (see the
effect benchmark under Results).

## Install

```bash
git clone https://github.com/real-adi1806/hear-audio ~/.claude/skills/hear-audio
brew install uv ffmpeg
```

Needs macOS on Apple Silicon (Whisper runs on MLX), [uv](https://docs.astral.sh/uv/) and ffmpeg. Python and the
packages are installed by `scripts/pyenv` into a throwaway uv environment with pinned versions. The first run
downloads four models (3.2 GB measured) into the Hugging Face cache; after that every run is offline. The first run also
needs the internet for about 2.7 GB of Python packages (and Python 3.12 if uv has none), no account, token or licence prompt;
on a 20 s file it took 3 min 49 s, and 21 s on the second run.

## Use

In Claude Code, ask about a file ("how loud is reel.mp4, and where does the narration stop?"). The skill's
description tells Claude when to use it. You can also run it yourself:

```bash
~/.claude/skills/hear-audio/scripts/hear reel.mp4 --out reel-hearing
```

## Example output

The picture above is `overview.png` for the first 160 s of *Duck and Cover* (1951, public domain; credits below), run with
no extra options. Rows, top to bottom: the mix as a spectrogram; what is left once the voice and the
modelled music are removed, with numbered events; momentary (400 ms) loudness for the mix (black), voice
(blue), non-voice (green) and effect track (red); words per second. The sung opening (0 to about 38 s)
shows as dense music in the mix and a high green line; after that the green line falls, and from about
61 s it stays below -50 LUFS while the narrator speaks. The quiet gaps between sentences are the dips of the blue line.
The matching part of `REPORT.md` (the whole file is [docs/REPORT.md](docs/REPORT.md)):

```
- 416 words, 0.0 s to 159.98 s, 156.0 words per minute.
- Longest pauses: 2.16 s after "cover." at 36.98 s; 1.22 s after "do." at 113.82 s; 1.18 s after "Incorporated." at 63.14 s; 1.12 s after "bomb." at 129.18 s.
- Pitch: median 117.3 Hz, 10th to 90th percentile 67.3 to 181.9 Hz (17.2 semitones).

| Track    | Integrated LUFS | LRA LU | True peak dBFS |
| mix      | -20.4           | 4.8    | -7.4           |
| voice    | -20.7           | 4.3    | -7.5           |
| nonvoice | -29.0           | 27.4   | -12.5          |

Silent stretches (whole mix under -60 dBFS for 0.5 s or more, ffmpeg silencedetect): 0.
```

The report finds no silent stretch (0 in the line above) and lists 32 clear and 16 audible effect
candidates, 71 detections in all (the numbers in row 2 of the picture). Read the report's own warning:
no clean music track was given and the music does not repeat inside the clip, so many of those are
the song and music leftovers. That is the honest output for a file with no clean music track.

![10 s strips of the same film with test effects added](docs/strip-demo.png)

One page of `strips/` (60 to 90 s) from the same 160 s with eight kinds of synthetic test effects added
10 dB under the voice by `scripts/inject_test.py`, run with no music bed (the clean run's words set the
voice level; the injected file is transcribed again). In
each pair the top row is the mix and the lower row is the mix with the music removed; green lines are
the detector's events, cyan words are the transcript. Three of the test effects fall on this page. The
sparkle at 65.0 s (bright dots above the speech) was detected as event 51 at 65.02 s, but the clean
run already had an event there, so it is not counted as a hit. The riser at 75 s is the thin rising
line from 75.0 to 76.5 s; the nearest event, 56 at 74.71 s, also has a clean-run event there, so
it is not counted either. The ding at 85.0 s (the flat lines at the top) was found as event 61 at
84.94 s and its top label was "ding". Over the whole 160 s, 3 of the 16 test effects counted as true
hits against the clean run (the ding at 85 s, a sparkle at 105 s and a thud at 145 s), and 9 had some event
near them. The clean run's report is [docs/REPORT.md](docs/REPORT.md) and the injection score is
[docs/score.json](docs/score.json).

## What Claude can answer with it, and without it

Three questions asked of real files, with what each answer rests on.

**1. "How loud is this reel, and how far under the voice does the music sit?"** (a 98 s narrated reel)
- Without the skill: Claude can run ffmpeg by hand and get -14.0 LUFS and a true peak of -1.2 dBTP for
  the whole file. It has no separate voice and music, so it cannot answer the second half.
- With it: mix -14.0 LUFS, true peak -1.2 dBTP, and the music 10.1 dB under the voice
  while words are spoken. Measured on the reel's true stems the same way, the music sits 9.2 dB under
  (so the separated answer is 0.9 dB off; on a second reel 11.8 against 11.2).

**2. "Where does this film go silent, and what plays in the two minutes after?"** (the 5.4 minute film, measured on the author's own files)
- Without: Claude can find the silence with ffmpeg by hand (170.90 to 171.90 s). It cannot tell whether
  anyone speaks afterwards.
- With: the same silence in `REPORT.md`; the voice line drops out in `overview.png`; the transcript
  shows whether any words follow it. Whisper also wrote 76 words over the song's instrumental intro, which
  nobody sings; 66 of them are now marked doubtful (the voice stem is silent there) and 10 remain.

**3. "Are there any sound effects in this reel, and where?"** (the 98 s reel, which has none: its mix
equals voice plus music to -125 dB)
- Without: no way to tell.
- With, default mode: a list of candidates, each marked "music leak possible". On music with no effects
  the effect benchmark below still gets 20 to 59 of them per minute, so read the list as places to look,
  not as effects. (The count for this reel was measured before the NMF gate and the reel is private, so
  it is not repeated here.) With the clean music track given as `--music-bed`: 8 candidates, 3 of them
  in the trusted class (false alarms).
  With 16 test effects added at 10 dB under the voice it found 5 (both dings, both sparkles, a riser)
  and no whoosh.

## What it measures

| Output | What is in it |
|---|---|
| `REPORT.md` | the verdict first, then voice, loudness, silent stretches and the event table, in plain words |
| `words.json`, `transcript.txt` | every word with start and end time (Whisper medium); lines Whisper probably invented are marked doubtful, with the reason |
| `voice.json` | pace (words per second over a 4 s window), pauses, pitch (pYIN, inside words only), word levels in dBFS |
| `loudness.json` | integrated loudness, loudness range and true peak, and momentary and short-term loudness every 100 ms, for the mix, voice, music and effect tracks; silent stretches |
| `cues.json` | every sound event: onset, length, level against the voice and the music, share of the mix, spectrum, the word being spoken, the nearest picture cut, two model labels, a verdict |
| `overview.png` | the whole file: mix spectrogram, effect track with numbered events, loudness of each track, pace |
| `contact_sheet.png` | one cell per event: video frame, mix and effect spectrograms, labels, verdict |
| `strips/` | every 10 s: the mix, and the mix with the music removed, with words, cuts and events marked |

## Results

Stress test on 13 real files on 7 Dec 2026: mp4, mov, wav, mp3 and m4a; 1.6 s to 5.4 min; narration
over music, voice alone, music alone, songs with vocals, an instrumental cue, and a video with no sound
track. Ground truth is ffmpeg run on the original file, the reels' own word timings from their build,
and their true stems. The narration in both test reels (A and B) is text-to-speech, which is the easy case for word timing; real human speech was not scored against a reference. Every number below is from those runs: per file in
[references/stress-test-2026-12-07.json](references/stress-test-2026-12-07.json), explained, with the
earlier tests on third-party reels, in [references/validation.md](references/validation.md). The 13 files are private, so there is no command that reproduces the table; the one demo you can re-run is the *Duck and Cover* run above (see Credits).

| What | Checked against | Result |
|---|---|---|
| Loudness: integrated, true peak, range | ffmpeg `ebur128` on the original, 12 files with sound | equal on all 12 (0.0 difference) |
| Silent stretches | ffmpeg `silencedetect` (-60 dB, 0.5 s) on the original | 9 of 9 (in 6 files), edges within 0.01 s |
| Word start times | the reel's build timings, 319 words | 309 of 319 matched; median error 0.01 s; 93.5% of those within 0.10 s; 99% within 0.25 s |
| Music under the voice | the reels' true voice and music stems | 10.1 vs 9.2 dB, and 11.8 vs 11.2 dB |
| Words invented over music | the same transcripts, without and with the voice-stem check | film's instrumental intro 76 kept, now 10; instrumental cue 389, now 0; real speech and singing 1,850 kept, still 1,850; a song with vocals 174 words, 168 kept, now 96 (the 72 dropped words were not checked against the lyrics, so some may be sung words) |
| False effect alarms on a reel with no effects | mix = voice + music | with the music bed: 8, 3 trusted (default mode: see the effect benchmark below) |
| Effects found, 16 test effects at -10 / -20 dB under the voice | `scripts/inject_test.py` | with the music bed 5 and 3; no whoosh in 4 placements |

Loudness and silence come from ffmpeg itself, so the match mostly proves the decoding and reading are
right. Two bugs there were found by this test: a mono file read 3.0 dB low on its true peak and every
dBFS level, and digital silence was dropped from the loudness series. The word reference is Whisper run
on the clean voice track, corrected onto the true onsets, not hand marking.

### Effect benchmark

`scripts/sfx_bench.py` adds the eight test effects of `inject_test.py` at known onsets, 10 dB under each
bed's loud level (90th percentile of its 46 ms RMS), and also scores the same beds with no effects, where
every event is a false alarm. An effect is found when an event starts within 150 ms of it. Precision is
the events that start on an effect over those plus the false alarms (later ticks of a clock-tick effect
count as neither). The beds: two kinds of synthetic music made by the
script (30 s each, run on their true stems), the first 160 s of *Duck and Cover*, the first 60 s of
Chopin's Fantaisie-Impromptu and 60 s of Beethoven's Egmont Overture (Musopen recordings, CC0, Internet
Archive; the script downloads them and checks the md5). The real mixes go through HTDemucs and Whisper as
in a normal run. Before is the detector without the NMF gate, after is with it. Numbers from
[references/sfx-bench-before.json](references/sfx-bench-before.json) and
[references/sfx-bench-after.json](references/sfx-bench-after.json).

| Mix | Used to tune the gate | Effects found, before / after | Precision, before / after | False alarms per min, before / after |
|---|---|---|---|---|
| synthetic pop + effects | yes | 4 / 4 of 8 | 0.10 / 0.14 | 74 / 50 |
| synthetic pop, no effects | yes | | | 100 / 50 |
| synthetic arpeggios + effects | seen once | 5 / 5 of 8 | 0.14 / 0.26 | 60 / 28 |
| synthetic arpeggios, no effects | seen once | | | 68 / 20 |
| film + effects | yes | 9 / 9 of 16 | 0.11 / 0.12 | 27.4 / 25.5 |
| Chopin + effects | yes | 7 / 7 of 16 | 0.23 / 0.25 | 24 / 21 |
| Chopin, no effects | yes | | | 36 / 28 |
| Egmont + effects | no | 5 / 5 of 16 | 0.15 / 0.15 | 35 / 35 |
| Egmont, no effects | no | | | 59 / 59 |

The gate lost no found effect on any mix. False alarms on music with no effects fell by half on synthetic
pop, by 71% on synthetic arpeggios and by 22% on Chopin, and not at all on Egmont, the one mix kept out of
tuning (only its before and after scores were run). So effects stay the weakest part: 20 to 59 false alarms per minute on music
alone, and 5 to 9 of 16 test effects found on the real clips. The arpeggio mix was scored once while
tuning (a stricter gate, -14 dB, kept only 1 of its 5 hits, which is why the gate is -16 dB), so it is not
a clean hold-out. On the film, false alarms include the film's own sounds and breaths found between
words, so its precision is a lower bound. The test effects are synthetic, so recall here is a best case.
To rerun: `scripts/pyenv sfx_bench.py --json out.json`. The first run took 305 s on an Apple M5 (measured
before the gate was added), most of it downloads, separation and transcription, which are then cached in
`sfx-bench-work/`.

## How it works

1. **Separate.** HTDemucs splits the file into voice and non-voice (or you give stems). Whisper medium
   writes the words with times. A segment where the voice stem holds almost none of the mix is marked
   doubtful: that is Whisper writing words over instrumental music.
2. **Measure.** ffmpeg's `ebur128` filter gives loudness for every track every 100 ms, `silencedetect`
   gives the silent stretches, pYIN gives pitch. The music is explained away by a clean music bed if you
   have one (fitted in 1 s windows), else by the loop's own repeats, else by repetition; what is left is
   the effect track, and events are where it rises 9 dB over its own floor. Without a bed, an event is
   then dropped if a 40-part NMF of the non-voice stem explains it (the music's own notes and hits in a
   new combination).
3. **Draw and report.** Every event gets a level against the voice, a spectrogram, two model labels
   (CLAP, AST) and a verdict. `REPORT.md` puts the verdict first and says how far to trust each part.

All thresholds and the maths are in [references/method.md](references/method.md); what was tested and
how it scored is in [references/validation.md](references/validation.md).

## Limits

- **macOS on Apple Silicon only.** Whisper runs on MLX. Not tested anywhere else.
- **Sound effects are still the weakest part.** Without a clean music track it lists 20 to 59 false
  events per minute on music with no effects, and finds 5 to 9 of 16 test effects placed 10 dB under the
  bed's loud level (effect benchmark). The NMF gate changed nothing on the orchestral clip. Whooshes and
  pops are filed under voice by the separator and are rarely found. "No effects found" is not proof;
  look at `strips/`.
- **Labels are guesses.** CLAP named the test dings "ding" (and clock ticks "clock tick" in earlier
  tests) and little else reliably; "cash register" and "glitch" turned up on music leftovers and on
  real test effects alike. The spectrogram is the evidence.
- **Whisper invents words over music** and is not deterministic there. The voice-stem check removed most
  of them in testing (76 to 10, 389 to 0), not all, and on a song with vocals it dropped 72 of 174 words
  that may include sung ones (not checked). A real voice more than 15 dB under its music would be
  marked doubtful too (not seen in these files).
- **The separator's randomness is fixed by a seed**, but the event list still depends on which random
  shift that seed picks: an earlier unseeded run of the same injection test found 7 of 16, not 5.
- **Multichannel files** (5.1) are folded to stereo first, so their loudness is the stereo fold's. Not
  tested.
- **Length.** Tested up to 5.4 minutes. The effect list is capped at 120 (`--max-events`).
- **HTDemucs weights have an unclear licence** (below). Give your own stems to avoid them.

## Requirements and licences

macOS on Apple Silicon (Whisper runs on MLX), Python 3.12 through uv, ffmpeg and ffprobe on PATH.
Package versions: [requirements.txt](requirements.txt). Every licence below was read from the
installed package metadata or the model card on 7 Dec 2026.

| Part | Licence |
|---|---|
| numpy, scipy, soundfile, scikit-learn, librosa (ISC), numba | BSD-style or ISC |
| matplotlib | PSF-style matplotlib licence |
| torch | BSD-3-Clause with bundled Apache-2.0, MIT and others |
| transformers, huggingface_hub, tokenizers, safetensors | Apache-2.0 |
| mlx, mlx-whisper, demucs | MIT |
| soxr (pulled in by librosa), lameenc (pulled in by demucs) | LGPL-2.1+, LGPL-3.0+ (installed as separate packages, not copied into this repo) |
| ffmpeg | LGPL or GPL depending on the build; called as a separate program, not linked |
| Whisper medium weights (MLX conversion of OpenAI's model) | MIT (OpenAI's Whisper README: "code and model weights are released under the MIT License"); the MLX conversion's card states no licence |
| HTDemucs weights | **unclear.** The demucs code is MIT, but its author writes that the licence of the weights "is not clear" (part of the training data was for research use only) and that a non-commercial licence likely applies to models trained on Meta's internal data |
| CLAP `laion/clap-htsat-unfused` | Apache-2.0 |
| AST `MIT/ast-finetuned-audioset-10-10-0.4593` | BSD-3-Clause |

None of these stops the code in this repo from being MIT: the models are downloaded by the user, not
shipped here. If you use the output commercially, read the HTDemucs note first. You can skip HTDemucs
entirely by giving your own stems (`--voice-stem` and `--music-stem`, or `--stems-dir`).

## Development

```bash
git clone https://github.com/real-adi1806/hear-audio && cd hear-audio
uv run --no-project --python 3.12 --with pytest --with numpy==2.5.5 --with soundfile==0.14.0 \
  --with scipy==1.18.1 --with librosa==1.0.1 python -m pytest tests -m "not models"
```

Needs uv and ffmpeg. On macOS this runs the launcher tests too (they use `scripts/hear`, so the pinned
environment is built the first time). Drop `-m "not models"` for the end-to-end run with the real models,
which needs the cached models and macOS `say`. On Linux the launcher and model tests skip themselves, and
the GitHub Actions workflow runs what is left: loudness and silence maths against ffmpeg, the SKILL.md
rules, and the effect benchmark on its four synthetic mixes (`tests/test_sfx_bench.py`, about 30 s). The
five real mixes of the benchmark need the models and downloads, so CI does not run them; run
`scripts/pyenv sfx_bench.py --json out.json` for those. There is no linter configured.

## Licence

MIT. See [LICENSE](LICENSE).

## Credits for the demo

The two images, `docs/REPORT.md` and `docs/score.json` were made from the first 160 s of *Duck and Cover* (Archer Productions for
the U.S. Federal Civil Defense Administration, 1951), item `DuckandC1951` in the Prelinger Archives
collection at https://archive.org/details/DuckandC1951 . The item page states "Usage: Public Domain"
(public domain licence link http://creativecommons.org/licenses/publicdomain/ ). The film is not
included in this repo. To repeat the run: download `DuckandC1951.mp4` from that page, cut the first 160 s
with `ffmpeg -t 160 -i DuckandC1951.mp4 -c:v libx264 -crf 28 -c:a aac clip.mp4`, then
`scripts/hear clip.mp4 --out run` and `scripts/pyenv inject_test.py clip.mp4 --out inj --level-db -10 --words run/words.json --baseline run/cues.json`
from the repo folder. Whisper is not deterministic, so counts can differ a little between runs.

The effect benchmark also downloads two Musopen recordings from the Internet Archive, both marked CC0 on
their item pages: *Fantasie Impromptu Op. 66* from https://archive.org/details/musopen-chopin and
*Egmont Overture Op. 84* from https://archive.org/details/MusopenKickstarterRecordings . They are not
included in this repo either.
