# hear-audio: method and thresholds

Everything below is what `scripts/hear.py` does, in order, with the number behind each choice.

## 1. Decode and stems
- Input decoded by ffmpeg to 44.1 kHz float32 stereo (`stems/mix.wav`). A mono input is copied to both
  channels at full level (ffmpeg's `-ac 2` puts it at -3 dB in each, which made true peak and every dBFS
  level read 3.0 dB low), and every track of a mono input is measured as mono (the two channels averaged).
  A file without an audio stream stops with a message.
- Stems: `--voice-stem/--music-stem`, else `--stems-dir` (files starting with the input's name and
  containing voice/vocal and music/instrumental; BS-RoFormer files preferred), else HTDemucs (`htdemucs`,
  MPS with CPU fallback, shifts=1, overlap 0.25, Python and torch seeded with 0 so a run repeats).
- Non-voice = the separator's own music estimate (given music stem, or HTDemucs drums+bass+other).
  Never mix minus voice: on Video-10543 that left the narration's lows and sibilants, 26 dB more residual
  inside words than between them. `sum_check_db` = level of (voice + music - mix) against the mix.

## 2. Words and voice
- Whisper medium (mlx-community/whisper-medium-mlx), word timestamps, condition_on_previous_text off.
  A segment is marked doubtful and left out of everything downstream when: no_speech_prob >= 0.7 and mean
  word probability < 0.5 (Whisper's "Thank you." over music); or the voice stem's RMS over the segment is
  more than 15 dB under the mix's (words written over instrumental music: real speech and singing measured
  0 to -8.2 dB, invented lines -18 to -62 dB); or the mix there is under -60 dBFS. Segments shorter than
  0.3 s are measured over 0.3 s around their centre. The reason is written into `words.json` and
  `transcript.txt`.
- Pace: words per second in a 4 s window every 0.5 s; overall words per minute over first word to last.
- Pauses: gaps between words of 0.12 s or more.
- Pitch: librosa pYIN 60 to 600 Hz on the voice stem at 16 kHz, 10 ms hop, kept only inside words.
- Word levels: RMS of the voice stem inside each word.

## 3. Loudness
ffmpeg `ebur128=peak=true:framelog=info`: momentary (400 ms) and short-term (3 s) every 100 ms,
integrated, LRA, true peak; for mix, voice, non-voice, effect track and (if given) the fitted bed. A
digitally silent window (ffmpeg prints `nan` or `-inf`) is stored as -120 LUFS; earlier versions dropped
it, so silences vanished from the series. Silent stretches: ffmpeg `silencedetect=noise=-60dB:d=0.5` on
the mix.
"Music under voice" = median of (voice M minus non-voice M) over 100 ms steps inside words.

## 4. Music model (three ways)
STFT 2048 / hop 512 (46 ms frames, 11.6 ms hop). Analysis band 40 Hz to 14 kHz (below is rumble and
separation noise, above is the AAC encoder's own top end).

**Bed** (`--music-bed`, best): global lag by |cross-correlation| within 2 s; then 1 s Hann windows at
50% overlap: lag search +-15 ms on |normalised correlation| (so a polarity flip is found), parabolic
sub-sample peak, fractional shift by FFT phase ramp, signed least-squares gain per channel. Effect track
= energy that NONE of three explanations removes:
1. |N - B| (waveform subtraction with the fitted bed; exact where the bed matches sample for sample);
2. max(|N| - maxfilter3x3(|B|), 0) (survives sub-sample phase error);
3. max(|N| - maxfilter3x3(G x |U|), 0), U = aligned bed with unit gain, G = per band (40, 150, 400,
   1000, 2500, 6000, 14000 Hz) and per 1 s window median of |N|/|U| over the louder half of the bed's
   bins (for stretches where the waveform match is poor and the least-squares gain shrinks).
`bed_fit.json` has lag, gains and correlation per window: read it.

**Self-bed** (no bed given, default): for each 1 s window, normalised waveform correlation against the
whole non-voice stem (FFT), excluding +-2 s around itself, takes the 3 best other places with
|corr| >= 0.85 (0.5 s apart), sub-sample lag, signed gain. The search is coarse to fine: each window is
correlated with the whole stem at 1/8 of the rate (one FFT of the stem, reused), the 8 best places with
|corr| >= 0.5 are refined at the full rate within +-16 samples, and the 0.85 rule is applied there. On a
98 s reel it returned the same copies as a full-rate search (195 of 195 windows, 532 of 532 positions
within 1 ms); on a 5.4 minute film the same copy count in 650 of 650 windows, 23 s instead of 248 s. Effect track = min over the copies of
|N - copy|, so an effect sitting in one copy cannot leave a ghost here. Windows with fewer than 2 copies
fall back to REPET-SIM. Works when the music is a loop: 66526 found copies for 91% of windows, 13100 for
100%, 10543 (Numbers looped 3 times, then a song) 28%.

**REPET-SIM** (`--no-self-bed`, or no repeats found): each frame's music = median magnitude of its 20
most similar frames (cosine on 64 log-mel bands) at least 1 s away.

Effect audio (`sfx.wav`) = non-voice STFT times the soft mask (effect magnitude / non-voice magnitude).

## 5. Events
- Residual: 46 ms RMS of the effect track; rolling 20th-percentile floor over 6 s; an event starts
  9 dB above the floor (and above -60 dBFS), extends while 4 dB above, gaps under 80 ms merged, at least
  30 ms long, kept at a share of the mix of -30 dB or more (`--hi-db`, `--lo-db`, `--min-share-db`).
- NMF gate (no bed only): a rank-40 NMF (Kullback-Leibler, 200 iterations, `random_state` 0) of the
  whole non-voice magnitude spectrogram explains each frame as a sum of 40 learned parts. An event of
  the effect track is kept only if, in at least one of its frames, the part of the non-voice energy
  (40 Hz to 14 kHz) that the NMF leaves unexplained is -16 dB or more (`nmf_unexplained_db` in
  cues.json; `--nmf-gate-db`). REPET-SIM explains a frame only if the whole frame recurs, so a new chord
  over a familiar beat was left over as an event; NMF explains it from its parts. -16 dB is the
  strictest value that kept every hit on the tuning mixes of `scripts/sfx_bench.py`; results in
  `references/sfx-bench-before.json` and `references/sfx-bench-after.json`. With a bed the gate is off.
- Onset = first spectral-flux peak (log magnitude, positive change, flux over 1.5 x its 1 s median) at
  or after the start; later peaks inside the event are `sub_onsets`.
- Word gaps: (voice stem + effect track) between words, 0.2 s clear before and 0.1 s after any Whisper word (Whisper starts words late), 20 ms ramps;
  spans where it is at least -25 dB of the mix (`--gap-min-share-db`).
- Voice-stem tones: frames where one partial at 900 Hz or above holds 60% or more of the voice stem's
  300 Hz to 8 kHz energy within +-2 bins (+-43 Hz), 60 ms or longer, within 30 dB of the stem's 90th
  percentile frame. Speech spreads energy over many harmonics; a whistle or glide does not. Reports the
  start and end pitch.
- Duplicates across the three passes are merged (an onset inside an existing event).

## 6. Measurements per event
level (loudest 46 ms RMS), peak dBFS, vs voice (against the narrator's median 46 ms level inside words
within 2 s), vs music (music RMS within 1 s), share of mix (event power over mix power at the event's
loudest frame; tiers A >= -10 dB, B -10 to -20, C below), above local median (vs the effect track's
median within 3 s), centroid and band shares, voice-spectrum similarity (cosine of mean magnitude
spectra 100 Hz to 8 kHz), music-pattern correlation (Pearson between the event's magnitude and the
music track's magnitude over the event's loudest time-frequency bins), word being spoken, nearest cut.

## 7. Labels and verdict
- CLAP laion/clap-htsat-unfused zero-shot over 51 effect prompts plus 5 reject prompts (music, piano
  music, guitar music, a person speaking, silence), "the sound of X", softmax at the model's own
  temperature. Clip = event audio from its own track, 50 ms before to 100 ms after, peak-normalised,
  ZERO padded (repeat padding turns one pop into a ticking clock).
- AST MIT/ast-finetuned-audioset-10-10-0.4593: top 3 AudioSet tags plus P(Music), P(Speech),
  P(Sound effect), sigmoid scores.
- Verdict: voice-stem tracks (gaps, tones) whose time-frequency pattern matches the music track
  (corr >= 0.6) = music filed under voice; voice leak (AST Speech >= 0.5, or voice-shaped spectrum while a
  word is spoken; between words Speech >= 0.3 or a breath-type tag); CLAP reject label with p >= 0.3 =
  leak; otherwise candidate effect. `music_fit` says exact (bed or copies correlate >= 0.95 within 1 s),
  approximate, or modelled. In modelled stretches (no bed, no repeat) AST P(Music) >= 0.5 sets an event
  aside as "probably music", and REPORT.md warns when the whole file is modelled.

## 8. Cuts and pictures
Cuts from ffmpeg `select='gt(scene,0.3)'` (hard cuts only) or a shot table (`--cuts file.tsv`, the
start column). Pictures: mel spectrograms (96 bands to 16 kHz, 70 dB range from the mix's 99.5th
percentile), one PNG and one video frame per event, the contact sheet, the overview, and `strips/`
(10 s rows: mix, then voice + effect track, with words, cuts and events).
