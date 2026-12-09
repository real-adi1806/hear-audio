"""Stress runner for hear-audio. Adapted from pixel-truth/evals/skill/run_evals.py.

Clean room: fresh sandbox, no CLAUDE.md, no user settings or skills (--setting-sources project), no MCP.
BOTH arms get the task files and the `hear` tool on PATH (a wrapper around this repo's scripts/hear).
NEITHER arm gets README.md, docs/ or references to them. Only the "with" arm gets .claude/skills/hear-audio/
holding SKILL.md, references/ and scripts/.

  python3 run_evals.py --models claude-sonnet-5-5 claude-haiku-5-5 --jobs 2 [--tasks t01 t02] [--arms with without]
"""
import argparse, json, os, shutil, subprocess, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
SCRATCH = Path(os.environ.get("HEAR_EVAL_SCRATCH", tempfile.gettempdir())) / "hear-audio-stress" / "hear-audio"
RUNS = HERE / "runs"
TIMEOUT = 1200
BUDGET = "2"
SHORT = {"claude-sonnet-5-5": "sonnet", "claude-haiku-5-5": "haiku"}


def make_bin() -> Path:
    b = SCRATCH / "bin"
    b.mkdir(parents=True, exist_ok=True)
    p = b / "hear"
    p.write_text(f'#!/bin/sh\nexec "{REPO}/scripts/hear" "$@"\n')
    p.chmod(0o755)
    return b


def clean_env(bin_dir):
    env = {k: v for k, v in os.environ.items() if k not in ("CLAUDECODE", "CLAUDE_CODE_ENTRYPOINT")}
    env["PATH"] = f"{bin_dir}:{env['PATH']}"
    return env


def install_skill(sbx: Path):
    d = sbx / ".claude" / "skills" / "hear-audio"
    d.mkdir(parents=True)
    shutil.copy(REPO / "SKILL.md", d / "SKILL.md")
    ign = shutil.ignore_patterns("__pycache__", "*.pyc")
    shutil.copytree(REPO / "references", d / "references", ignore=ign)
    shutil.copytree(REPO / "scripts", d / "scripts", ignore=ign)


def parse(stdout):
    final, cost, failed = "", None, False
    for line in stdout.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "result":
            final = ev.get("result") or ""
            cost = ev.get("total_cost_usd")
            failed = bool(ev.get("is_error"))
    return final, cost, failed


def run_one(job):
    task, model, arm, k, preamble, bin_dir = job
    out = RUNS / task["id"] / SHORT[model] / arm / f"run{k}"
    if (out / "final.txt").exists():
        return f"skip {out}"
    out.mkdir(parents=True, exist_ok=True)
    sbx = SCRATCH / "sbx" / f"{task['id']}-{SHORT[model]}-{arm}-{k}"
    if sbx.exists():
        shutil.rmtree(sbx)
    shutil.copytree(HERE / "fixtures" / task["id"], sbx)
    if arm == "with":
        install_skill(sbx)
    prompt = preamble + "\n\n" + task["prompt"]
    cmd = ["claude", "-p", prompt, "--model", model, "--setting-sources", "project", "--strict-mcp-config",
           "--no-session-persistence", "--permission-mode", "bypassPermissions", "--max-budget-usd", BUDGET,
           "--output-format", "stream-json", "--verbose"]
    t0 = time.time()
    try:
        r = subprocess.run(cmd, cwd=sbx, env=clean_env(bin_dir), capture_output=True, text=True, timeout=TIMEOUT)
        stdout, stderr, rc = r.stdout, r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        stdout = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
        stderr, rc = "TIMEOUT", -9
    (out / "transcript.jsonl").write_text(stdout)
    final, cost, failed = parse(stdout)
    note = ""
    if rc != 0 or failed:
        note, final = (final or stderr)[-300:], ""
    meta = {"task": task["id"], "model": model, "arm": arm, "run": k, "seconds": round(time.time() - t0, 1),
            "returncode": rc, "cost_usd": cost, "stderr_tail": stderr[-500:], "error": note}
    (out / "meta.json").write_text(json.dumps(meta, indent=1))
    if final:
        (out / "final.txt").write_text(final)
    return f"done {task['id']} {SHORT[model]} {arm} run{k} rc={rc} {meta['seconds']}s cost={cost} final={'yes' if final else 'NO'}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["claude-sonnet-5-5", "claude-haiku-5-5"])
    ap.add_argument("--arms", nargs="+", default=["with", "without"])
    ap.add_argument("--jobs", type=int, default=2)
    ap.add_argument("--tasks", nargs="*", default=None)
    a = ap.parse_args()
    spec = json.loads((HERE / "evals.json").read_text())
    tasks = [t for t in spec["tasks"] if not a.tasks or any(t["id"].startswith(p) for p in a.tasks)]
    bin_dir = make_bin()
    jobs = [(t, m, arm, 1, spec["preamble"], bin_dir) for t in tasks for m in a.models for arm in a.arms]
    print(f"{len(jobs)} runs, {a.jobs} at a time", flush=True)
    with ThreadPoolExecutor(a.jobs) as ex:
        for msg in ex.map(run_one, jobs):
            print(msg, flush=True)


if __name__ == "__main__":
    main()
