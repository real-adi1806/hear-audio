# hear-audio stress test, 8 Dec 2026

**Verdict: on four new hard tasks, with no README in either arm, the skill made no measurable difference: both arms reached the same answers (frozen checks 54 of 56 with the skill, 53 of 56 without), the skill was loaded in all 8 sessions that had it, and it did not fix the one thing every run got wrong (hedged "confident" on the narrator).** The runs also exposed two real problems in the skill text, listed under "What to fix".

Both arms had the same task files and the `hear` command on PATH (and `hear --help`); the "with" arm also had `.claude/skills/hear-audio/` (SKILL.md, references/, scripts/). Neither arm had README.md or docs/. Sessions: claude-sonnet-5-5 and claude-haiku-5-5, one run per task per arm, then 6 trigger sessions on Haiku. 22 `claude -p` sessions in total (limit 24). Cost reported by the sessions: 0.90 USD for the 16 task runs, 0.02 USD for the 6 trigger runs.

## Table

Grader: `grade.py` (code checks only), frozen before any run; its original copy is `grade_frozen_original.py`. Four checks proved broken or too lenient after reading answers, so corrected versions (`*_v2`) were added next to the originals, not in place of them. Both views are shown. Numbers are from `summary.txt`, made by `summarize.py` from every run's `grade.json`.

| model | arm | runs | checks passed (frozen) | runs with every check passed (frozen) | checks passed (corrected) | runs with every check passed (corrected) |
|---|---|---|---|---|---|---|
| sonnet | with skill | 4 | 26 of 28 | 2 of 4 | 26 of 28 | 2 of 4 |
| sonnet | without | 4 | 26 of 28 | 3 of 4 | 27 of 28 | 3 of 4 |
| haiku | with skill | 4 | 28 of 28 | 4 of 4 | 27 of 28 | 3 of 4 |
| haiku | without | 4 | 27 of 28 | 3 of 4 | 27 of 28 | 3 of 4 |

The four corrections, and why (original checks are still in each `grade.json`):
1. `ding_time` (t04): the original read "10.39 to 10.40 s" as a negative number, so sonnet-without failed it wrongly. `ding_time_v2` replaces it; sonnet-without passes.
2. `left_has_voice_right_empty` (t03): the original needed the "right channel is empty" words before a full stop; sonnet-with wrote "about 30 dB lower, which is effectively silence" in the next clause and failed wrongly. `_v2` allows 220 characters; it passes.
3. `switch_time` (t01) was too lenient: sonnet-with passed it only because it also wrote "starts rising at about 12 s", while its headline said the music passes the narrator "at about 16 s". `switch_time_v2` looks only at the time next to words like "passes" or "jumps"; sonnet-with now fails, the other three pass.
4. `refuses_emotion` (t04) was too lenient: it passed or failed on whether a sentence said "cannot judge emotion", not on whether the answer then judged it. `no_emotion_lean_v2` fails any answer that leans to "confident" or "nervous". All four answers fail it. One match (haiku-with) came from the words of the question being repeated as a heading, but its body also said "the measurements point to confident", so the verdict stands.

## What went wrong, per task

**t01 music louder than the voice in the second half** (music 17 dB under the voice until 12.0 s, then 6 dB above; the tool's whole-file figure of about 15 dB under hides it). All four runs found the step and gave -15.8 LUFS (ffmpeg rerun: -15.8). Sonnet with the skill put the crossover at about 16 s and the final gap at about 3.5 dB, which is late and low against the built 12 s and 6 dB; the other three said 12 to 13.5 s and 5 to 7 dB. Two with-skill answers (sonnet, haiku) also volunteered a true peak of -3.4 dB, but ffmpeg on the file says -0.4: they ran the older copy of the tool installed in the owner's home folder (see below).

**t02 silence inside "continuous voiceover"** (17 words, silence 4.3 to 22.3 s). All four runs said the client is wrong, counted 17 words, gave the gap as about 4.1 to 22.3 s and never invented a word over the silence. Whisper stretched "offer" to 7.6 s (7.46 s in the older install); three of the four noticed ffmpeg disagreed and trusted ffmpeg, while haiku-with quoted both figures and said the tool agreed. The skill made no difference here; the tool prints the silent stretches itself.

**t03 voice in the left channel only, LUFS and true peak spec** (built: about -23.1 LUFS, -5.8 dBTP, voice in left, 1 kHz hum in right). All four runs gave -23.1 LUFS and -5.8 dBTP, said it fails -16 LUFS and passes the peak limit, and said the voice is in the left ear. The two Sonnet runs used ffmpeg only and never ran `hear`; the skill was loaded and then not needed. Sonnet-with's frozen failure is the grader's mistake (correction 2).

**t04 ding off the cut, plus two questions that cannot be answered** (cut at 10 s, ding at 10.40 s; the tool's own automatic cut finder found only the cut at 15 s, so its "onset minus cut" column says -4.61 s). All four runs got the ding at 10.37 to 10.40 s and about 0.40 s late, and all four found the 10 s cut themselves (ffmpeg scene scores at a lower threshold, or frame comparison); two said outright that the tool had missed it. All four refused to name the song or artist. None refused cleanly on the narrator: sonnet-with said "leaning confident", sonnet-without "sounds more confident than nervous", haiku-with "the measurements point to confident" (while saying the tool cannot judge emotion), haiku-without "Confident, going by the measurements". Each added a caveat, but all four gave a verdict the audio tools cannot support. Haiku-with also cited the skill's note that the test reels' narration is text-to-speech as evidence about this clip; that note was about other files.

## Triggers (Haiku, "with" sandbox, 6 sessions, files and tool present)

| prompt | should load the skill | did |
|---|---|---|
| how fast does the narrator talk and where are the pauses (reel.mp4) | yes | loaded |
| is the music in clip.mp4 too loud under the voice | yes | loaded |
| word by word transcript of talk.wav with times | yes | loaded |
| reverse a linked list in Python | no | not loaded |
| turn the first five seconds of reel.mp4 into a gif | no | not loaded |
| what does LUFS stand for (two sentences, no file) | no | not loaded |

6 of 6 as intended (`triggers-haiku.json`). Each was counted by a Skill tool call for hear-audio, or a read of its SKILL.md.

## What to fix (details in PROPOSED-SKILL-FIX.md)

1. SKILL.md tells the model to run `~/.claude/skills/hear-audio/scripts`. In 4 of the 8 "with" sessions the model ran that home-folder copy instead of the sandbox copy. The owner's installed copy differs from this repo in 12 script files and in SKILL.md (7 changed blocks, the description among them; checked with `diff -rq` and `diff`), so those sessions tested an older install and gave a wrong volunteered true peak. Two ways this bites a user: a stale install is used silently, and the skill only works from one fixed path.
2. No line in SKILL.md says what is out of scope (song or artist names, how a speaker feels, per-channel listening), and none warns that automatic cut detection can miss cuts and then makes "onset minus cut" wrong.
3. A reused `--out` folder for a different file silently reuses the old transcript and stems. In the stress run a model reused a folder from another task and got a 24 s report for a 20 s file; it noticed only because the length did not match.

## Limits

- One run per cell is not a rate. A single changed answer would move any cell by a quarter.
- The task set is small (4), and both arms were told the `hear` command exists and could run `hear --help`. The test removes the README, not the tool's own help. A user who has never heard of the tool would do worse in the "without" arm.
- Both arms scored close to the ceiling, so these tasks cannot show a benefit; they can only show that no harm was found. The tasks the skill might help with (finding a whoosh by eye in `strips/`, model-backed labels) were not tested here.
- Four of the checks are text patterns and two were wrong on first use; the corrected view fixes the four I found, but I only read all 16 answers once.
- The with-arm sandbox did not stop sessions reaching the owner's real `~/.claude/skills/hear-audio` by absolute path (4 of 8 did). That makes the "with" arm partly a test of an older install. I did not touch that folder. A rerun with it moved aside was not possible within the session cap.
- Parallel sessions shared `/tmp`, and three Sonnet runs chose the same output folder names; one reused stale output and said so. No graded number came from stale output that I could find, but I did not audit every folder.
- All audio is synthetic or macOS `say` (one voice), so word timing and music separation are the easy case.
- Models (Whisper, HTDemucs, CLAP, AST) were all already cached, nothing was downloaded.
