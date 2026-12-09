#!/usr/bin/env python3
"""Sensitivity test: hide synthetic sound effects in a real mix, run hear.py, count what comes back.

    inject_test.py <video_or_audio> --out <dir> --level-db -10 [--music-bed bed.wav] [--words words.json]
                   [--times 7.6,14.1,...] [--hear-args "..."]

The effects are plain synthetic test signals (pop, whoosh, thud, glide, ding, clock ticks, sparkle,
riser), scaled so their loudest 46 ms sits `--level-db` relative to the narrator's median word level.
They are NOT real library sounds: real effects are messier, so treat the result as a best case.
Writes injected.wav, truth.json, the hear.py outputs, and score.json (hits, misses, labels, levels).
"""
from __future__ import annotations

import argparse
import json
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

from hearlib import audio_io as aio  # noqa: E402

SR = aio.SR
RNG = np.random.default_rng(7)
EXPECT = {
    "pop": {"pop", "bubble pop"}, "whoosh": {"whoosh", "swoosh", "whip", "wind"},
    "thud": {"thud", "impact hit", "punch", "boom", "door"}, "glide": {"slide whistle", "whistle", "cartoon boing"},
    "ding": {"ding", "chime", "bell", "notification"}, "ticks": {"clock tick", "clock ticking", "typing"},
    "sparkle": {"magic sparkle", "shimmer", "chime"}, "riser": {"riser", "whoosh", "swoosh", "wind"},
}


def _t(d):
    return np.arange(int(d * SR)) / SR


def _bandnoise(d, lo, hi, rng=None):
    x = (rng or RNG).standard_normal(int(d * SR))
    X = np.fft.rfft(x)
    f = np.fft.rfftfreq(len(x), 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    return np.fft.irfft(X, n=len(x))


def make(kind: str, rng: np.random.Generator | None = None) -> np.ndarray:
    """One test effect, peak-normalised. `rng` (default: this module's seeded generator) sets the noise."""
    rng = rng or RNG
    if kind == "pop":
        t = _t(0.04)
        ph = 2 * np.pi * np.cumsum(np.linspace(900, 300, len(t))) / SR
        x = np.sin(ph) * np.exp(-t / 0.008)
        x[: int(0.002 * SR)] += rng.standard_normal(int(0.002 * SR)) * 0.5
    elif kind == "whoosh":
        d = 0.6
        t = _t(d)
        x = np.zeros(len(t))
        blk = int(0.02 * SR)
        for i in range(0, len(t) - blk, blk // 2):  # moving band, overlap-added
            c = 400 * (5000 / 400) ** (i / len(t))
            x[i:i + blk] += _bandnoise(0.02, c * 0.6, c * 1.6, rng)[:blk] * np.hanning(blk)
        x *= np.sin(np.pi * t / d) ** 2
    elif kind == "thud":
        t = _t(0.3)
        x = np.sin(2 * np.pi * 65 * t) * np.exp(-t / 0.08) + _bandnoise(0.3, 30, 400, rng) * np.exp(-t / 0.02) * 0.6
    elif kind == "glide":
        d = 0.35
        t = _t(d)
        x = np.sin(2 * np.pi * np.cumsum(np.linspace(1000, 1500, len(t))) / SR) * np.sin(np.pi * t / d)
    elif kind == "ding":
        t = _t(1.2)
        x = sum(a * np.sin(2 * np.pi * 1318 * r * t) * np.exp(-t / dc)
                for r, a, dc in ((1, 1, 0.5), (2.76, 0.5, 0.3), (5.40, 0.25, 0.15), (8.93, 0.12, 0.08)))
        x[: int(0.002 * SR)] *= np.linspace(0, 1, int(0.002 * SR))
    elif kind == "ticks":
        x = np.zeros(int(1.6 * SR))
        for k in range(4):
            a = int(k * 0.5 * SR)
            c = _bandnoise(0.008, 2000, 5000, rng) * np.exp(-_t(0.008) / 0.002)
            x[a:a + len(c)] += c
    elif kind == "sparkle":
        x = np.zeros(int(0.8 * SR))
        for _ in range(25):
            a = int(rng.uniform(0, 0.75) * SR)
            t = _t(0.03)
            b = np.sin(2 * np.pi * rng.uniform(4000, 9000) * t) * np.exp(-t / 0.01)
            x[a:a + len(b)] += b * rng.uniform(0.3, 1)
    elif kind == "riser":
        d = 1.5
        t = _t(d)
        x = (np.sin(2 * np.pi * np.cumsum(np.linspace(200, 1800, len(t))) / SR) * 0.6
             + _bandnoise(d, 300, 6000, rng) * 0.4) * (t / d) ** 2
    else:
        raise ValueError(kind)
    return (x / (np.max(np.abs(x)) + 1e-12)).astype(np.float32)


def peak46_db(x: np.ndarray) -> float:
    return float(np.max(aio.frame_rms_db(x, 2048, 512)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--level-db", type=float, default=-10.0)
    ap.add_argument("--music-bed", type=Path)
    ap.add_argument("--words", type=Path, help="words.json from an earlier hear.py run (skips Whisper)")
    ap.add_argument("--stems-from", type=Path, help="reuse stems/voice.wav and stems/nonvoice.wav of an earlier injected run")
    ap.add_argument("--times", default=None, help="comma list of onset times; types cycle through the list")
    ap.add_argument("--kinds", default="pop,whoosh,thud,glide,ding,ticks,sparkle,riser")
    ap.add_argument("--hear-args", default="", help="extra arguments passed to hear.py")
    ap.add_argument("--baseline", type=Path, help="cues.json of the SAME pipeline on the clean file: hits that "
                    "were already there (a leak or a real effect at that time) do not count")
    ap.add_argument("--rescore", action="store_true", help="only rescore an existing --out folder")
    a = ap.parse_args()
    out = a.out
    if a.rescore:
        truth = json.loads((out / "truth.json").read_text())["effects"]
        return score(out, truth, a)
    out.mkdir(parents=True, exist_ok=True)
    tmp = out / "orig.wav"
    aio.decode(a.input, tmp)
    mix = aio.load(tmp)
    dur = len(mix) / SR
    kinds = a.kinds.split(",")
    if a.times:
        times = [float(x) for x in a.times.split(",")]
    else:
        times = [float(x) for x in np.round(np.linspace(5, dur - 5, 2 * len(kinds)), 2)]  # JSON-safe floats
    words = json.loads(a.words.read_text())["words"] if a.words else []
    # voice reference: median 46 ms RMS of the mix inside words (or the mix's 90th percentile)
    lv = aio.frame_rms_db(aio.mono(mix), 2048, 512)
    tt = np.arange(len(lv)) * 512 / SR
    inw = np.zeros(len(tt), bool)
    for w in words:
        inw |= (tt >= w["start"]) & (tt <= w["end"])
    ref = float(np.median(lv[inw])) if inw.any() else float(np.percentile(lv, 90))
    truth = []
    inj = mix.copy()
    for i, t0 in enumerate(times):
        kind = kinds[(i + (i // len(kinds)) * (len(kinds) // 2)) % len(kinds)]  # second pass in a new order
        x = make(kind)
        g = 10 ** ((ref + a.level_db - peak46_db(x)) / 20)
        a0 = int(t0 * SR)
        seg = x[: max(0, min(len(x), len(inj) - a0))] * g
        inj[a0:a0 + len(seg)] += seg[:, None]
        truth.append({"kind": kind, "onset": t0, "length": round(len(x) / SR, 3), "level_vs_voice_db": a.level_db})
    peak = np.max(np.abs(inj))
    if peak > 0.999:
        print(f"note: injected mix peaks at {20 * np.log10(peak):.2f} dBFS (float wav, not clipped)")
    aio.save(out / "injected.wav", inj, subtype="FLOAT")
    (out / "truth.json").write_text(json.dumps({"voice_ref_dbfs": round(ref, 1), "effects": truth}, indent=1))
    tmp.unlink(missing_ok=True)

    hear_out = out / "hear"
    hear_out.mkdir(exist_ok=True)
    if a.words:
        shutil.copy(a.words, hear_out / "words.json")
    cmd = [sys.executable, str(Path(__file__).resolve().parent / "hear.py"), str(out / "injected.wav"),
           "--out", str(hear_out), "--cuts", "none"]
    if a.music_bed:
        cmd += ["--music-bed", str(a.music_bed)]
    if a.stems_from:
        cmd += ["--voice-stem", str(a.stems_from / "stems" / "voice.wav"),
                "--music-stem", str(a.stems_from / "stems" / "nonvoice.wav")]
    cmd += shlex.split(a.hear_args)
    print(" ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, stdin=subprocess.DEVNULL)

    return score(out, truth, a)


def _match(evs: list[dict], t: float) -> list[dict]:
    hit = [e for e in evs if e["start"] - 0.15 <= t <= e["end"] + 0.1 or abs(e["onset"] - t) <= 0.25]
    return sorted(hit, key=lambda e: abs(e["onset"] - t))


def score(out: Path, truth: list[dict], a):
    hear_out = out / "hear"
    cues = json.loads((hear_out / "cues.json").read_text())
    evs = cues["events"]
    base = json.loads(a.baseline.read_text())["events"] if a.baseline else None
    rows = []
    for tr in truth:
        hit = _match(evs, tr["onset"])
        row = {**tr, "found": bool(hit)}
        if base is not None and hit:
            bh = _match(base, tr["onset"])
            row["baseline_event_there"] = bool(bh)
            row["level_gain_over_baseline_db"] = round(hit[0]["level_dbfs"] - bh[0]["level_dbfs"], 1) if bh else None
            row["true_hit"] = (not bh) or (hit[0]["level_dbfs"] - bh[0]["level_dbfs"] >= 6.0)
        if hit:
            e = hit[0]
            labs = [c["label"] for c in e.get("clap_top3", [])]
            row.update(event_id=e["id"], event_onset=e["onset"], onset_error_s=round(e["onset"] - tr["onset"], 3),
                       measured_vs_voice_db=e["vs_voice_db"], tier=e["tier"], verdict=e.get("verdict"),
                       found_in=e["found_in"], clap_top3=labs, ast_top3=[c["label"] for c in e.get("ast_top3", [])],
                       label_top1_ok=bool(labs) and labs[0] in EXPECT[tr["kind"]],
                       label_top3_ok=any(l in EXPECT[tr["kind"]] for l in labs))
        rows.append(row)
    found = [r for r in rows if r["found"]]
    near = {r.get("event_id") for r in found}
    result = {
        "level_vs_voice_db": truth[0]["level_vs_voice_db"] if truth else None, "music_model": cues["method"],
        "stems": cues["stems"].get("source"), "n_injected": len(rows),
        "found": len(found),
        "true_hits_vs_baseline": (sum(r.get("true_hit", False) for r in rows) if a.baseline else None),
        "baseline": str(a.baseline) if a.baseline else None,
        "found_within_0.15s": sum(abs(r.get("onset_error_s", 9)) <= 0.15 for r in found),
        "found_as_candidate": sum(str(r.get("verdict", "")).startswith("candidate effect") for r in found),
        "label_top1_ok": sum(r.get("label_top1_ok", False) for r in found),
        "label_top3_ok": sum(r.get("label_top3_ok", False) for r in found),
        "label_top3_ok_on_true_hits": (sum(r.get("label_top3_ok", False) for r in rows if r.get("true_hit"))
                                       if a.baseline else None),
        "other_events": len([e for e in evs if e["id"] not in near]),
        "rows": rows,
    }
    # numpy numbers (np.bool_ sums are int64) are not JSON: a first run crashed here after the whole
    # hear.py run had finished, and only --rescore could recover it
    (out / "score.json").write_text(json.dumps(result, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
    print(json.dumps({k: v for k, v in result.items() if k != "rows"}))


if __name__ == "__main__":
    main()
