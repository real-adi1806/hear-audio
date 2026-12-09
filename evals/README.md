# Evals

What ships here, all in `skill/stress/`:
- the four fixtures in `fixtures/`, how each was made (`fixtures/SOURCES.md`), the script that made them (`build_fixtures.py`) and its numbers (`truth_build.json`);
- the tasks (`evals.json`), the runners (`run_evals.py`, and `trigger_check.py` with its prompts in `triggers.json`), which start `claude -p` sessions and so cost money to run;
- the graders (`grade.py`, and `grade_frozen_original.py`, its copy from before any run) and `summarize.py`;
- the results: `RESULTS.md`, `summary.txt`, `run_log.txt` and `triggers-haiku.json`;
- `PROPOSED-SKILL-FIX.md`, the SKILL.md change as proposed on 8 Dec. It says "not applied"; it was applied to SKILL.md afterwards in an edited form, and `tests/test_skill_md.py` checks it.

The raw per-run folders (`skill/stress/runs/`: each run's answer, grade and transcript) are not published, because they hold local scratch paths from the author's machine. They stay on the author's disk and are listed in `.gitignore`. So `RESULTS.md` and `PROPOSED-SKILL-FIX.md` refer to runs a clone does not contain, and `summarize.py` finds nothing to summarise there. The numbers in `RESULTS.md` come from those runs and cannot be re-derived from this repo.

Those raw answers were kept verbatim, including their dashes and temp paths, and were never edited.
