import json, glob, collections
from grade import REPLACES
rows = collections.defaultdict(lambda: {"runs": 0, "p": 0, "t": 0, "all": 0, "p2": 0, "t2": 0, "all2": 0, "cost": 0.0, "sec": 0.0, "cmds": 0})
per = []
for p in sorted(glob.glob("runs/t0*/*/*/run1/grade.json")):
    task, model, arm = p.split("/")[1:4]
    g = json.load(open(p)); c = g["checks"]
    orig = {k: v["pass"] for k, v in c.items() if not k.endswith("_v2")}
    corr = {k: v for k, v in orig.items() if k not in REPLACES.values()}
    corr.update({k: c[k]["pass"] for k in c if k.endswith("_v2")})
    r = rows[(model, arm)]
    r["runs"] += 1; r["p"] += sum(orig.values()); r["t"] += len(orig); r["all"] += all(orig.values())
    r["p2"] += sum(corr.values()); r["t2"] += len(corr); r["all2"] += all(corr.values())
    r["cost"] += g["cost_usd"] or 0; r["sec"] += g["seconds"] or 0; r["cmds"] += g["n_commands"]
    per.append((task, model, arm, sum(orig.values()), len(orig), [k for k, v in orig.items() if not v], sum(corr.values()), len(corr), [k for k, v in corr.items() if not v]))
print("| model | arm | runs | checks passed (frozen) | runs all passed (frozen) | checks passed (corrected) | runs all passed (corrected) | cost USD | seconds |")
print("|---|---|---|---|---|---|---|---|---|")
for (m, a), r in sorted(rows.items()):
    print(f"| {m} | {a} | {r['runs']} | {r['p']} of {r['t']} | {r['all']} of {r['runs']} | {r['p2']} of {r['t2']} | {r['all2']} of {r['runs']} | {r['cost']:.2f} | {r['sec']:.0f} |")
print()
for x in per: print(x)
tot = sum(r["cost"] for r in rows.values()); print("total task cost", round(tot, 2))
