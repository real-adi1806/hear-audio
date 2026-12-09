"""Trigger check for hear-audio on Haiku, in the "with" sandbox (skill installed, task files present, hear on PATH).
Counts a run as triggered if the model called the Skill tool for hear-audio, or Read the skill's SKILL.md.
  python3 trigger_check.py [--models claude-haiku-5-5]
Writes triggers-haiku.json."""
import argparse, json, shutil, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import run_evals as R

HERE = Path(__file__).resolve().parent
SPEC = json.loads((HERE / "triggers.json").read_text())


def run_one(job):
    q, model, bin_dir = job
    sbx = R.SCRATCH / "trig" / f"{q['id']}-{R.SHORT[model]}"
    if sbx.exists():
        shutil.rmtree(sbx)
    sbx.mkdir(parents=True)
    for name, src in SPEC["files"].items():
        shutil.copy(HERE / "fixtures" / src, sbx / name)
    R.install_skill(sbx)
    prompt = "The `hear` command is installed and on your PATH, and ffmpeg is available.\n\n" + q["prompt"]
    cmd = ["claude", "-p", prompt, "--model", model, "--setting-sources", "project", "--strict-mcp-config",
           "--no-session-persistence", "--permission-mode", "bypassPermissions", "--max-budget-usd", R.BUDGET,
           "--output-format", "stream-json", "--verbose"]
    try:
        out = subprocess.run(cmd, cwd=sbx, env=R.clean_env(bin_dir), capture_output=True, text=True, timeout=420).stdout
    except subprocess.TimeoutExpired as e:
        out = e.stdout.decode() if isinstance(e.stdout, bytes) else (e.stdout or "")
    d = HERE / "runs" / "triggers" / q["id"]
    d.mkdir(parents=True, exist_ok=True)
    (d / "transcript.jsonl").write_text(out)
    skill = read = False
    cost = None
    for line in out.splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        if ev.get("type") == "result":
            cost = ev.get("total_cost_usd")
        for c in ((ev.get("message") or {}).get("content") or []):
            if isinstance(c, dict) and c.get("type") == "tool_use":
                if c.get("name") == "Skill" and "hear-audio" in str(c.get("input", {})):
                    skill = True
                if c.get("name") == "Read" and "skills/hear-audio" in str(c.get("input", {}).get("file_path", "")):
                    read = True
    res = {"id": q["id"], "model": model, "should_trigger": q["should_trigger"], "skill_tool": skill, "read_skill_md": read,
           "triggered": skill or read, "correct": (skill or read) == q["should_trigger"], "cost_usd": cost}
    (d / "result.json").write_text(json.dumps(res, indent=1))
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["claude-haiku-5-5"])
    ap.add_argument("--jobs", type=int, default=3)
    a = ap.parse_args()
    bin_dir = R.make_bin()
    jobs = [(q, m, bin_dir) for q in SPEC["queries"] for m in a.models]
    with ThreadPoolExecutor(a.jobs) as ex:
        results = list(ex.map(run_one, jobs))
    (HERE / "triggers-haiku.json").write_text(json.dumps(results, indent=1))
    for r in results:
        print(f"{'ok  ' if r['correct'] else 'MISS'} {r['id']:<22} should={r['should_trigger']!s:<5} triggered={r['triggered']} skill_tool={r['skill_tool']} read={r['read_skill_md']}")
    print(sum(r["correct"] for r in results), "/", len(results), "as intended")


if __name__ == "__main__":
    main()
