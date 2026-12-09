# Hearing report: clip.mp4

## Verdict
**35 clear and 24 probably audible candidate sound effects** that neither the music model nor the voice explains (music model: repeat (REPET-SIM)); 0 clear and 0 audible of them sit where the music was removed exactly or in the voice stem, the rest may be music leak, so check `strips/`. 11 faint candidates (under -20 dB of the mix) are mostly leftovers. 10 other detections were set aside (1 probably music (no clean music model here, AST hears music), 9 music (same pattern in the music track)).
Most common labels among the clear and audible candidates (CLAP guesses, not heard): record scratch x32, heartbeat x13, cartoon boing x7, glitch x4, punch x1, beep x1.
The narrator speaks 156 words per minute at a median pitch of 117 Hz; the music sits about 34.1 dB under the voice while words are spoken.

**Warning: weak music model.** No bed was given and the music does not repeat inside this file (or the file is shorter than one loop), so melody notes the model cannot explain show up as candidates. Treat every candidate here as music until the spectrogram says otherwise.

Everything here is MEASURED by tools on the audio. Nobody listened. Labels are model guesses: check them against `contact_sheet.png` (frame, mix and residual spectrogram for every event).

## Files
| File | What it is |
|---|---|
| `words.json, transcript.txt` | Whisper medium words with start and end times |
| `voice.json` | pace (words per second over time), pauses, pitch, word levels |
| `loudness.json` | EBU R128 momentary and short-term loudness every 100 ms, per track; silent stretches |
| `cues.json` | every sound event with all measurements and labels |
| `sfx.wav` | the sound-effect residual (non-voice minus music), to compare or reuse |
| `stems/word_gaps.wav, stems/voice_tones.wav` | between-word track, and tones found in the voice stem |
| `overview.png` | whole file: mix, residual with numbered events, loudness, pace |
| `contact_sheet.png` | every event: video frame, mix and residual spectrogram, labels |
| `strips/` | every 10 s: mix, and the mix with the music removed, with words, cuts and events |
| `events/` | one small spectrogram PNG per event (and its video frame) |
| `stems/` | the voice and non-voice stems used |

## Voice
- 416 words, 0.0 s to 159.98 s, **156.0 words per minute**.
- Pauses of 0.12 s or more: 51 (median 0.48 s, 90th percentile 1.0 s); 24 of 0.5 s or more.
- Longest pauses: 2.16 s after "cover." at 36.98 s; 1.22 s after "do." at 113.82 s; 1.18 s after "Incorporated." at 63.14 s; 1.12 s after "bomb." at 129.18 s.
- Pitch: median **117.3 Hz**, 10th to 90th percentile 67.3 to 181.9 Hz (17.2 semitones).
- Voice level inside words: median -24.1 dBFS RMS (10th to 90th percentile -29.7 to -20.4).

## Loudness (EBU R128, ffmpeg)
| Track | Integrated LUFS | LRA LU | True peak dBFS | Short-term 10th to 90th pct |
|---|---|---|---|---|
| mix | -20.4 | 4.8 | -7.4 | -23.5 to -19.4 |
| voice | -20.7 | 4.3 | -7.5 | -23.6 to -19.8 |
| nonvoice | -29.0 | 27.4 | -12.5 | -61.0 to -28.4 |
| sfx | -35.2 | 26.6 | -17.6 | -69.5 to -35.5 |

Silent stretches (whole mix under -60 dBFS for 0.5 s or more, ffmpeg silencedetect): 0.

While words are spoken: voice momentary median -21.0 LUFS, non-voice -56.4 LUFS, so the music bed sits **34.1 dB under the voice**.

## Sound events
Columns: onset (s); length (s); tier (share of the mix at the event's loudest 46 ms: A at least -10 dB, B -10 to -20, C below); level vs the narrator's median word level within 2 s; level vs the music around it; CLAP best label and probability; AST AudioSet top tag; the word being spoken; distance from the nearest picture cut (if a video was given).

| # | onset | len | where | verdict | music removed | tier | share dB | vs voice dB | vs music dB | CLAP label (p) | AST top (P music) | word | onset minus cut s |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 0.22 | 2.14 | residual | candidate effect | modelled by repetition | A clear | -9.2 | 18.8 | 5.3 | record scratch (0.57) | Sound effect (0.04) | Dum, | -85.73 |
| 2 | 2.45 | 0.57 | residual | candidate effect | modelled by repetition | A clear | -7.9 | -1.0 | 3.9 | record scratch (0.51) | Roar (0.12) | dum | -83.5 |
| 3 | 3.08 | 1.39 | residual | candidate effect | modelled by repetition | A clear | -5.9 | 9.4 | 8.2 | heartbeat (0.28) | Sound effect (0.03) | dum, | -82.88 |
| 4 | 4.72 | 1.32 | residual | probably music (no clean music model here, AST hears music) | modelled by repetition | A clear | -7.9 | 5.9 | 6.7 | record scratch (0.40) | Music (0.51) | dum, | -81.23 |
| 5 | 6.35 | 0.33 | residual | candidate effect | modelled by repetition | B audible | -12.5 | 1.6 | -1.2 | heartbeat (0.33) | Sound effect (0.05) | dum, | -79.6 |
| 6 | 6.65 | 0.29 | residual | candidate effect | modelled by repetition | B audible | -18.5 | -11.9 | -12.1 | record scratch (0.22) | Sound effect (0.23) | deedle | -79.3 |
| 7 | 7.06 | 0.73 | residual | candidate effect | modelled by repetition | B audible | -15.9 | -4.9 | -2.9 | record scratch (0.50) | Music (0.22) | deedle | -78.89 |
| 8 | 7.88 | 0.38 | residual | candidate effect | modelled by repetition | B audible | -10.9 | -10.8 | -4.7 | record scratch (0.48) | Music (0.42) | There | -78.07 |
| 9 | 8.65 | 1.26 | residual | candidate effect | modelled by repetition | B audible | -10.3 | -4.9 | 9.1 | record scratch (0.43) | Music (0.24) | was | -77.3 |
| 10 | 10.30 | 0.80 | residual | candidate effect | modelled by repetition | A clear | -8.4 | -2.8 | 7.8 | record scratch (0.36) | Sound effect (0.10) | the | -75.65 |
| 11 | 11.25 | 0.38 | residual | candidate effect | modelled by repetition | A clear | -4.9 | -3.9 | 6.4 | record scratch (0.51) | Music (0.11) | of | -74.7 |
| 12 | 11.88 | 0.78 | residual | candidate effect | modelled by repetition | B audible | -17.6 | -15.1 | -2.1 | record scratch (0.69) | Music (0.15) | and | -74.08 |
| 13 | 12.76 | 1.08 | residual | candidate effect | modelled by repetition | C faint | -21.0 | -17.2 | -5.6 | record scratch (0.77) | Music (0.17) | turtle | -73.19 |
| 14 | 14.35 | 0.41 | residual | candidate effect | modelled by repetition | B audible | -13.0 | -19.1 | -3.3 | record scratch (0.67) | Speech (0.10) | alert | -71.6 |
| 15 | 15.19 | 1.17 | residual | candidate effect | modelled by repetition | A clear | -6.8 | -3.3 | 9.8 | record scratch (0.32) | Speech (0.08) | When | -70.77 |
| 16 | 16.81 | 0.77 | residual | candidate effect | modelled by repetition | A clear | -5.1 | -1.7 | 8.9 | cartoon boing (0.38) | Sound effect (0.10) | never | -69.14 |
| 17 | 17.64 | 0.36 | residual | candidate effect | modelled by repetition | A clear | -6.4 | -4.6 | 8.4 | record scratch (0.37) | Sound effect (0.03) | got | -68.32 |
| 18 | 18.29 | 0.38 | residual | candidate effect | modelled by repetition | B audible | -12.5 | -9.2 | 9.8 | cartoon boing (0.26) | Sound effect (0.04) | he | -67.67 |
| 19 | 18.94 | 0.22 | residual | candidate effect | modelled by repetition | B audible | -11.4 | -17.0 | -3.8 | cartoon boing (0.17) | Sound effect (0.11) | just | -67.02 |
| 20 | 19.30 | 1.92 | residual | candidate effect | modelled by repetition | A clear | -7.3 | -1.6 | 9.9 | record scratch (0.42) | Music (0.32) | what | -66.66 |
| 21 | 21.93 | 1.11 | residual | candidate effect | modelled by repetition | A clear | -6.8 | 5.4 | 11.8 | record scratch (0.28) | Frog (0.04) | ducked | -64.02 |
| 22 | 23.27 | 1.29 | residual | candidate effect | modelled by repetition | A clear | -6.4 | 4.0 | 7.6 | heartbeat (0.46) | Sound effect (0.03) | covered, | -62.69 |
| 23 | 25.26 | 0.37 | residual | candidate effect | modelled by repetition | A clear | -9.4 | -0.3 | 5.2 | record scratch (0.34) | Grunt (0.04) | ducked | -60.69 |
| 24 | 25.70 | 0.55 | residual | candidate effect | approximate (bed corr 0.43) | A clear | -9.4 | -1.0 | -0.2 | record scratch (0.55) | Music (0.20) | ducked | -60.25 |
| 25 | 26.41 | 1.16 | residual | candidate effect | modelled by repetition | A clear | -1.7 | 4.6 | 8.1 | heartbeat (0.18) | Speech (0.06) | covered | -59.54 |
| 26 | 28.00 | 1.15 | residual | candidate effect | modelled by repetition | A clear | -7.5 | -5.8 | 4.3 | heartbeat (0.27) | Music (0.17) | did | -57.95 |
| 27 | 29.48 | 1.32 | residual | candidate effect | modelled by repetition | B audible | -11.6 | -8.0 | 1.8 | heartbeat (0.19) | Music (0.23) | must | -56.48 |
| 28 | 31.17 | 0.72 | residual | candidate effect | modelled by repetition | B audible | -13.6 | -5.7 | 3.7 | heartbeat (0.26) | Sound effect (0.04) | You | -54.78 |
| 29 | 32.03 | 1.15 | residual | candidate effect | modelled by repetition | B audible | -15.0 | -12.8 | -1.6 | heartbeat (0.34) | Speech (0.10) | you | -53.92 |
| 30 | 33.59 | 0.72 | residual | candidate effect | modelled by repetition | B audible | -18.6 | -19.7 | 3.1 | record scratch (0.21) | Speech (0.04) | you. | -52.37 |
| 31 | 34.28 | 0.41 | gap | candidate effect | modelled by repetition | A clear | -0.0 | -2.4 | 12.8 | punch (0.19) | Burst, pop (0.00) | you. | -51.67 |
| 32 | 35.17 | 1.01 | residual | candidate effect | modelled by repetition | B audible | -10.5 | -6.4 | 7.3 | heartbeat (0.40) | Speech (0.10) | and | -50.79 |
| 33 | 36.39 | 1.33 | residual | candidate effect | modelled by repetition | B audible | -12.4 | -6.5 | 3.9 | heartbeat (0.27) | Stomach rumble (0.05) | cover. | -49.57 |
| 34 | 38.00 | 0.49 | residual | candidate effect | modelled by repetition | A clear | -9.8 | -11.5 | 3.4 | heartbeat (0.42) | Music (0.32) | cover. | -47.95 |
| 35 | 38.77 | 0.27 | residual | candidate effect | modelled by repetition | B audible | -14.4 | -19.7 | -2.0 | record scratch (0.35) | Grunt (0.20) | Be | -47.19 |
| 36 | 39.51 | 0.66 | residual | candidate effect | modelled by repetition | C faint | -21.4 | -23.5 | 1.0 | record scratch (0.24) | Speech (0.12) | sure | -46.44 |
| 37 | 41.17 | 0.69 | residual | candidate effect | modelled by repetition | B audible | -18.2 | -15.6 | 4.7 | heartbeat (0.30) | Sound effect (0.10) | just | -44.78 |
| 38 | 43.57 | 0.37 | residual | candidate effect | modelled by repetition | C faint | -25.8 | -25.2 | -3.2 | record scratch (0.54) | Roar (0.12) | remember | -42.38 |
| 39 | 44.29 | 0.19 | residual | candidate effect | modelled by repetition | B audible | -18.7 | -22.5 | 0.7 | record scratch (0.19) | Speech (0.05) | do | -41.66 |
| 40 | 44.63 | 0.23 | residual | candidate effect | modelled by repetition | C faint | -23.3 | -33.6 | -9.9 | record scratch (0.68) | Speech (0.15) | same | -41.32 |
| 41 | 45.17 | 0.92 | residual | candidate effect | modelled by repetition | C faint | -24.4 | -24.6 | -1.9 | record scratch (0.26) | Grunt (0.09) | thing. | -40.78 |
| 42 | 46.64 | 0.36 | residual | candidate effect | modelled by repetition | C faint | -28.3 | -21.5 | 6.3 | record scratch (0.47) | Speech (0.06) | is | -39.32 |
| 43 | 47.39 | 0.26 | gap | candidate effect | modelled by repetition | A clear | -0.4 | -6.7 | 16.8 | cartoon boing (0.39) | Music (0.35) | about. | -38.56 |
| 44 | 48.27 | 0.71 | residual | candidate effect | modelled by repetition | C faint | -23.4 | -20.8 | -2.9 | record scratch (0.82) | Music (0.19) | and | -37.68 |
| 45 | 49.17 | 0.12 | gap | candidate effect | modelled by repetition | A clear | -0.7 | -10.2 | 7.4 | cartoon boing (0.29) | Sound effect (0.09) | Cover. | -36.78 |
| 46 | 51.00 | 0.24 | residual | candidate effect | modelled by repetition | C faint | -28.0 | -26.0 | 0.7 | record scratch (0.44) | Grunt (0.21) | defense | -34.95 |
| 47 | 53.01 | 0.33 | residual | candidate effect | modelled by repetition | B audible | -14.0 | -12.1 | 12.8 | record scratch (0.22) | Grunt (0.05) | with | -32.94 |
| 48 | 53.98 | 0.30 | residual | candidate effect | modelled by repetition | C faint | -21.3 | -25.5 | -9.8 | record scratch (0.39) | Speech (0.11) | Civil | -31.98 |
| 49 | 54.57 | 0.13 | residual | candidate effect | modelled by repetition | C faint | -29.7 | -28.9 | -12.7 | heartbeat (0.26) | Sound effect (0.13) | Administration | -31.39 |
| 50 | 55.74 | 0.64 | residual | candidate effect | modelled by repetition | B audible | -17.3 | -12.1 | 6.9 | record scratch (0.37) | Stomach rumble (0.04) | in | -30.21 |
| 51 | 56.91 | 0.67 | residual | candidate effect | modelled by repetition | B audible | -16.6 | -12.8 | -2.5 | record scratch (0.24) | Heart sounds, heartbeat (0.05) | the | -29.04 |
| 52 | 57.67 | 0.43 | residual | candidate effect | modelled by repetition | B audible | -17.8 | -17.5 | -7.0 | heartbeat (0.24) | Music (0.26) | Commission | -28.29 |
| 53 | 58.13 | 1.72 | residual | candidate effect | modelled by repetition | A clear | -8.9 | -13.9 | -2.5 | record scratch (0.18) | Sound effect (0.15) | the | -27.82 |
| 54 | 60.09 | 0.34 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -1.0 | -6.5 | 21.0 | cartoon boing (0.50) | Music (0.25) | Association. | -25.86 |
| 55 | 63.23 | 0.94 | gap | candidate effect | modelled by repetition | A clear | 0.2 | -9.0 | 29.1 | record scratch (0.35) | Hum (0.07) | Incorporated. | -22.73 |
| 56 | 64.95 | 0.08 | gap | candidate effect | modelled by repetition | A clear | -5.3 | -12.8 | 26.8 | beep (0.51) | Squeak (0.03) | Bert, | -21.01 |
| 57 | 67.04 | 0.44 | residual | candidate effect | modelled by repetition | C faint | -23.1 | -31.2 | 7.2 | record scratch (0.14) | Grunt (0.12) | people, | -18.92 |
| 58 | 67.91 | 0.66 | residual | candidate effect | modelled by repetition | B audible | -17.1 | -28.4 | 10.3 | cartoon boing (0.22) | Speech (0.17) | please. | -18.05 |
| 59 | 69.79 | 0.27 | residual | candidate effect | modelled by repetition | B audible | -19.8 | -31.7 | 5.7 | record scratch (0.32) | Music (0.26) | right, | -16.17 |
| 60 | 71.36 | 0.27 | gap | candidate effect | modelled by repetition | A clear | -0.1 | -14.8 | 22.9 | record scratch (0.29) | Music (0.49) | you. | -14.6 |
| 61 | 74.71 | 0.23 | gap | candidate effect | modelled by repetition | A clear | -0.2 | -4.4 | 34.0 | cartoon boing (0.32) | Music (0.28) | fellow. | -11.24 |
| 62 | 76.01 | 0.14 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -0.4 | -8.9 | 29.2 | glitch (0.15) | Sound effect (0.19) | danger, | -9.94 |
| 63 | 78.37 | 0.76 | gap | candidate effect | modelled by repetition | A clear | -0.1 | -6.1 | 24.2 | record scratch (0.21) | Music (0.37) | hurt. | -7.59 |
| 64 | 81.77 | 0.56 | gap | music (same pattern in the music track) | approximate (bed corr 0.88) | A clear | -6.4 | -31.6 | -2.7 | record scratch (0.60) | Burst, pop (0.08) | life. | -4.18 |
| 65 | 88.05 | 0.67 | gap | candidate effect | approximate (bed corr 0.44) | A clear | -5.5 | -33.4 | 0.3 | record scratch (0.69) | Rain (0.01) | school. | -1.91 |
| 66 | 91.77 | 0.24 | gap | candidate effect | modelled by repetition | A clear | -5.1 | -31.1 | -0.1 | glitch (0.76) | Sound effect (0.03) | dangerous. | -0.19 |
| 67 | 99.47 | 0.27 | gap | candidate effect | approximate (bed corr 0.43) | A clear | -7.0 | -33.0 | -1.8 | glitch (0.50) | Sound effect (0.04) | time. | -3.19 |
| 68 | 101.09 | 0.22 | gap | candidate effect | approximate (bed corr 0.44) | A clear | -5.0 | -32.4 | -1.8 | record scratch (0.49) | Sound effect (0.03) | danger. | -1.58 |
| 69 | 104.49 | 0.50 | gap | candidate effect | approximate (bed corr 0.44) | A clear | -5.7 | -30.6 | -1.7 | glitch (0.43) | Explosion (0.03) | careless. | 1.82 |
| 70 | 113.92 | 0.99 | gap | candidate effect | modelled by repetition | A clear | -2.0 | 2.9 | 38.1 | pop (0.37) | Static (0.02) | do. | -5.1 |
| 71 | 124.08 | 0.64 | gap | candidate effect | modelled by repetition | A clear | -4.3 | -26.1 | 2.8 | glitch (0.31) | Static (0.02) | obey. | 0.39 |
| 72 | 129.28 | 0.87 | gap | music (same pattern in the music track) | approximate (bed corr 0.43) | A clear | -6.8 | -30.0 | -1.9 | record scratch (0.38) | Static (0.02) | bomb. | 3.85 |
| 73 | 135.93 | 0.14 | gap | candidate effect | modelled by repetition | A clear | -2.0 | -19.4 | 6.0 | record scratch (0.52) | Quack (0.02) | comes. | 1.56 |
| 74 | 138.53 | 0.36 | gap | candidate effect | approximate (bed corr 0.43) | A clear | -4.3 | -26.5 | 0.2 | record scratch (0.54) | Whoosh, swoosh, swish (0.01) | ready. | -3.18 |
| 75 | 140.35 | 0.31 | gap | music (same pattern in the music track) | approximate (bed corr 0.43) | A clear | -3.9 | -33.0 | -0.2 | glitch (0.47) | Static (0.05) | this. | -1.35 |
| 76 | 144.78 | 0.67 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -3.1 | -32.7 | 10.5 | record scratch (0.27) | Bang (0.09) | seen. | 3.07 |
| 77 | 148.57 | 0.26 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -2.8 | -29.9 | 9.8 | record scratch (0.42) | Music (0.10) | do, | -3.48 |
| 78 | 150.90 | 0.41 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -3.6 | -31.0 | 7.4 | glitch (0.28) | Music (0.07) | ways. | -1.16 |
| 79 | 155.75 | 0.26 | gap | music (same pattern in the music track) | modelled by repetition | A clear | -2.3 | -30.4 | 11.6 | glitch (0.62) | Bang (0.14) | wall. | 2.76 |
| 80 | 157.63 | 0.20 | gap | candidate effect | modelled by repetition | A clear | -0.8 | -22.9 | 17.6 | record scratch (0.92) | Sound effect (0.06) | explosion, | 4.64 |

Verdict rule: AST P(Speech) at least 0.5, or a voice-shaped spectrum while a word is spoken, means voice leak (between words: P(Speech) at least 0.3 or a breath-type tag means voice or breath); otherwise candidate effect. Music leak is NOT called automatically (no read-out separated it in testing): the 'music removed' column says exact (a bed matched sample for sample there), approximate (leak possible) or modelled (no bed, leak likely). Check `strips/`. Tones found in the voice stem (one narrow partial above 900 Hz, not speech-shaped) are listed as candidate effect (tone) with their start and end pitch.

## How it was measured, and how far to trust it
- Stems: htdemucs (vocals vs drums+bass+other), run here; non-voice track = htdemucs drums+bass+other; voice + music minus mix = -28.4 dB vs the mix.
- Music model: repeat (REPET-SIM). Self-bed = for each 1 s window, the 3 best-matching other places in the file (waveform correlation >= 0.85, lag to a fraction of a sample); the residual is what none of them explains. REPET-SIM = each moment explained by the median of its 20 most similar moments at least 1 s away; through-composed music leaks into it as false events.
- Events: residual level 9.0 dB above its rolling 6 s floor (20th percentile), extended while 4.0 dB above, gaps under 80 ms merged; 65 spans found, 80 kept at a share of the mix of -30.0 dB or more.
- Cuts: ffmpeg scene score > 0.3 (17 cuts).
- Word gaps: (voice stem + residual) between words (0.2 s clear before a Whisper word, 0.1 s after), kept when at least -25.0 dB of the mix. This catches effects a separator filed under voice, but only between words: an effect under speech that went into the voice stem is not found.
- Labels: CLAP `laion/clap-htsat-unfused` zero-shot over 56 prompts ("the sound of {}", clip zero-padded, level-normalised), and AST `MIT/ast-finetuned-audioset-10-10-0.4593` AudioSet tags. Both are guesses from a short, separated, sometimes smeared clip. Treat a label as a hint and the spectrogram as the evidence.
