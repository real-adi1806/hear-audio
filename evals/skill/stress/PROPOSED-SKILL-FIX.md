# Proposed SKILL.md change (not applied; SKILL.md was not edited)

Three edits. Each is tied to a run in `runs/`.

## 1. Stop pinning the home-folder path (runs t01 sonnet and haiku with, t02 haiku with, t04 sonnet with)

In "Run it", replace

    S=~/.claude/skills/hear-audio/scripts

with

    S=<the scripts/ folder next to this SKILL.md; use the "Base directory for this skill" shown when the skill loads, never a guessed ~/.claude path>

and add under the code block: "If `hear` is already on PATH, make sure it is this skill's copy (`hear --help | head -1`, compare with `scripts/hear.py`)."

Also, before pushing: the copy at ~/.claude/skills/hear-audio is older than this repo (12 script files differ); reinstall it.

## 2. Add a short "Out of scope" section after "Trust levels"

    ## Out of scope: say so, do not guess
    - Naming a song, artist or sound-effect pack: the tool measures sound, it does not recognise recordings.
      Say it cannot, and suggest a fingerprint service or the project's cue sheet.
    - How a speaker feels (nervous, confident, sincere): pace, pause and pitch numbers do not show it. Report the
      numbers, and do not give a lean either way.
    - Which channel holds what: `hear` measures the stereo sum. For left or right questions use ffmpeg
      (`-af pan=mono|c0=c0` and `pan=mono|c0=c1`, then ebur128 or astats).
    - Facts about a clip taken from this file's validation notes (for example "the narration is text to speech"):
      those describe the test reels, not the user's file.

## 3. Add two traps

    13. **Automatic picture cuts miss low-contrast cuts.** A 20 s reel with hard cuts at 5, 10 and 15 s gave only the
        cut at 15 s (scene score 0.3), so the ding at 10.40 s was reported as 4.61 s BEFORE its nearest cut instead of
        0.40 s after the cut at 10 s. Check the cut list in REPORT.md against the picture, or pass `--cuts` with a
        shot table, before quoting any "onset minus cut".
    14. **An --out folder keeps the old words and stems.** A rerun with a different input file in the same folder
        printed "reused words.json" and returned a 24 s report for a 20 s file. Use a new --out per file, or pass --force.
