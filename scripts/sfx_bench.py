#!/usr/bin/env python3
"""Scored benchmark for the sound-effect detector: known effects at known times, and music with none.

    sfx_bench.py --work sfx-bench-work --label after [--synthetic-only] [--json results.json]

Each mix is a clean bed (synthetic music, a public-domain film or public-domain music recordings) with
the eight synthetic test effects of inject_test.py added at known onsets, 10 dB under the bed's loud
level (90th percentile of its 46 ms RMS). The same beds with NO effects are scored too: every
detection there is a false alarm.

Synthetic mixes are run on their true stems (non-voice = music + effects, voice = silence), so they
need no models and run in seconds: tests/test_sfx_bench.py runs them. The real mixes are downloaded
from the Internet Archive (md5 checked), separated by HTDemucs and transcribed by Whisper exactly as
hear.py does, and cached in --work, so a second run only repeats the detection.

Scoring, per mix: a detection HITS an effect when its onset is within 150 ms of the effect's onset.
Recall = effects hit / effects. A detection is a FALSE ALARM when it hits nothing and does not start
inside an effect that is still sounding (the 2nd to 4th clock tick are not false alarms, nor hits).
Precision = hitting detections / (hitting detections + false alarms). Tags are not run: this scores
where events are, not what they are called.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np  # noqa: E402

import inject_test as IT  # noqa: E402
from hearlib import audio_io as aio  # noqa: E402

SR = aio.SR
KINDS = ("pop", "whoosh", "thud", "glide", "ding", "ticks", "sparkle", "riser")
LEVEL_DB = -10.0
ONSET_TOL_S = 0.15
TAIL_S = 0.15  # a detection starting this long after an effect ends still counts as inside it

ARCHIVE = "https://archive.org/download/"
SOURCES = {
    "film": {"title": "Duck and Cover (1951), first 160 s", "start": 0.0, "seconds": 160.0,
             "url": ARCHIVE + "DuckandC1951/DuckandC1951.mp4", "md5": "a5f2942d292783f366f23edd1e2a600d",
             "licence": "Public Domain (archive.org item DuckandC1951)"},
    "chopin": {"title": "Chopin, Fantaisie-Impromptu Op. 66 (Musopen), first 60 s", "start": 0.0, "seconds": 60.0,
               "url": ARCHIVE + "musopen-chopin/Fantasie%20Impromptu%20Op.%2066.mp3",
               "md5": "9fb0100c77714aff26d58b20796a6d95", "licence": "CC0 (archive.org item musopen-chopin)"},
    "egmont": {"title": "Beethoven, Egmont Overture Op. 84 (Musopen), 120 to 180 s", "start": 120.0, "seconds": 60.0,
               "url": ARCHIVE + "MusopenKickstarterRecordings/Musopen%20DVD.zip/Musopen%20DVD%2FBeethoven%20-%20"
                                "Egmont%20Overture%20Op.%2084%2FEgmont%20Overture%20Op.%2084.mp3",
               "md5": "e7174c51d028fb956c3dc2058f6afb74", "licence": "CC0 (archive.org item MusopenKickstarterRecordings)"},
}
# name -> (bed, with effects, role). "tune" mixes were looked at while changing the detector; the
# "held out" ones were only scored, before and after, to check that the change carries over.
MIXES = {
    "synth-pop+fx": ("synth:pop:1", True, "tune"), "synth-pop": ("synth:pop:1", False, "tune"),
    "synth-arp+fx": ("synth:arp:2", True, "held out"), "synth-arp": ("synth:arp:2", False, "held out"),
    "film+fx": ("film", True, "tune"),
    "chopin+fx": ("chopin", True, "tune"), "chopin": ("chopin", False, "tune"),
    "egmont+fx": ("egmont", True, "held out"), "egmont": ("egmont", False, "held out"),
}
SYNTH_SECONDS = 30.0


# ---------------------------------------------------------------- synthetic music
def _t(n):
    return np.arange(n) / SR


def _band(rng, n, lo, hi):
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / SR)
    X[(f < lo) | (f > hi)] = 0
    y = np.fft.irfft(X, n=n)
    return y / (np.max(np.abs(y)) + 1e-12)


def _midi(m):
    return 440.0 * 2 ** ((m - 69) / 12)


def _tone(f, dur, decay, bright, rng, attack=0.004, release=0.05):
    """Additive tone: harmonics falling as 1/k**bright, each decaying faster than the one below."""
    n = int(dur * SR)
    t = _t(n)
    x = np.zeros(n)
    for k in range(1, 12):
        if f * k > 11000:
            break
        x += k ** -bright * np.sin(2 * np.pi * f * k * t + rng.uniform(0, 2 * np.pi)) * np.exp(-t * k / decay)
    env = np.minimum(1.0, t / attack) * np.minimum(1.0, (dur - t) / release).clip(0, 1)
    return x * env


def _kick(rng):
    t = _t(int(0.35 * SR))
    f = 45 + 75 * np.exp(-t / 0.04)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * np.exp(-t / 0.12) + _band(rng, len(t), 1500, 5000) * np.exp(-t / 0.004) * 0.2


def _snare(rng):
    t = _t(int(0.2 * SR))
    return _band(rng, len(t), 900, 7000) * np.exp(-t / 0.05) * 0.8 + np.sin(2 * np.pi * 185 * t) * np.exp(-t / 0.03) * 0.5


def _hat(rng, open_=False):
    t = _t(int((0.25 if open_ else 0.05) * SR))
    return _band(rng, len(t), 6000, 14000) * np.exp(-t / (0.08 if open_ else 0.012))


def _add(out, x, at_s, gain, pan):
    a = int(at_s * SR)
    if a >= len(out) or a < 0:
        return
    x = x[: len(out) - a] * gain
    out[a:a + len(x), 0] += x * np.cos(pan * np.pi / 2)
    out[a:a + len(x), 1] += x * np.sin(pan * np.pi / 2)


def synth_music(seconds: float, style: str, seed: int) -> np.ndarray:
    """Through-composed synthetic music, [n, 2] float32 at -20 dBFS RMS.

    pop: drums on a grid (kick, snare, hats, a fill every 4th bar), 8th-note bass, chord pads and a
    plucked melody that never repeats. arp: 16th-note arpeggios, a string pad, a half-note bass, a
    shaker and a low timpani-like hit on some downbeats. Chords are drawn at random every bar, timing
    and velocity are jittered, so neither style is a loop."""
    rng = np.random.default_rng(seed)
    out = np.zeros((int(seconds * SR), 2))
    root = int(rng.integers(45, 53))
    scale = np.array([0, 2, 4, 5, 7, 9, 11]) if style == "pop" else np.array([0, 2, 3, 5, 7, 8, 10])
    tempo = rng.uniform(96, 124) if style == "pop" else rng.uniform(72, 90)
    beat = 60.0 / tempo
    bar = 4 * beat

    def j():  # timing jitter, s
        return rng.normal(0, 0.006)

    mel = 4  # melody position in scale steps
    nbar = int(np.ceil(seconds / bar))
    for b in range(nbar):
        t0 = b * bar
        deg = int(rng.choice([0, 3, 4, 5])) if style == "pop" else int(rng.choice([0, 2, 3, 5, 6]))
        chord = [root + 12 + scale[(deg + s) % 7] + 12 * ((deg + s) // 7) for s in (0, 2, 4)]
        for m in chord:  # pad
            for det in (-0.003, 0.003):
                pad = _tone(_midi(m) * (1 + det), bar + 0.3, 6.0, 1.0, rng, attack=0.3 if style == "pop" else 0.6, release=0.3)
                _add(out, pad, t0, 0.05, 0.5 + det * 60)
        if style == "pop":
            for k in range(8):  # drums and bass on 8ths
                at = t0 + k * beat / 2
                if k in (0, 4) or (k == 3 and rng.random() < 0.3):
                    _add(out, _kick(rng), at + j(), rng.uniform(0.8, 1.0), 0.5)
                if k in (2, 6):
                    _add(out, _snare(rng), at + j(), rng.uniform(0.5, 0.7), 0.45)
                _add(out, _hat(rng, open_=rng.random() < 0.08), at + j(), rng.uniform(0.08, 0.18), 0.7)
                bm = chord[0] - 24 + (12 if rng.random() < 0.2 else 0)
                _add(out, _tone(_midi(bm), beat / 2, 0.5, 1.5, rng), at + j(), 0.35, 0.5)
            if b % 4 == 3:  # fill
                for k in range(4):
                    _add(out, _snare(rng), t0 + 3 * beat + k * beat / 4 + j(), rng.uniform(0.3, 0.6), 0.4)
            pos = 0.0
            while pos < 4 * beat - 1e-6:  # melody
                dur = float(rng.choice([0.5, 1.0, 1.5, 2.0])) * beat
                if rng.random() > 0.2:
                    mel = int(np.clip(mel + rng.integers(-2, 3), 0, 13))
                    m = root + 24 + scale[mel % 7] + 12 * (mel // 7)
                    _add(out, _tone(_midi(m), dur, 0.6, 1.2, rng), t0 + pos + j(), rng.uniform(0.18, 0.28), 0.3)
                pos += dur
        else:
            notes = chord + [c + 12 for c in chord]
            order = notes if rng.random() < 0.5 else notes[::-1]
            for k in range(16):  # arpeggio
                m = order[k % len(order)] + (12 if rng.random() < 0.1 else 0)
                _add(out, _tone(_midi(m), beat / 2, 0.35, 0.9, rng), t0 + k * beat / 4 + j(), rng.uniform(0.12, 0.2), 0.35 + 0.3 * (k % 2))
            for k in range(8):  # shaker
                _add(out, _band(rng, int(0.06 * SR), 4000, 11000) * np.exp(-_t(int(0.06 * SR)) / 0.02),
                     t0 + k * beat / 2 + j(), rng.uniform(0.02, 0.05), 0.8)
            for k in (0, 2):  # bass
                _add(out, _tone(_midi(chord[0] - 24), 2 * beat, 1.5, 1.6, rng), t0 + k * beat + j(), 0.3, 0.5)
            if rng.random() < 0.5:  # timpani-like hit
                tt = _t(int(0.8 * SR))
                hit = np.sin(2 * np.pi * _midi(chord[0] - 24) * tt) * np.exp(-tt / 0.3) + _band(rng, len(tt), 60, 400) * np.exp(-tt / 0.05) * 0.4
                _add(out, hit, t0 + j(), 0.45, 0.5)
    out *= 10 ** (-20 / 20) / (np.sqrt(np.mean(out ** 2)) + 1e-12)
    return out.astype(np.float32)


# ---------------------------------------------------------------- mixing and truth
def place(seconds: float, n: int, seed: int) -> list[tuple[str, float]]:
    """n effects spread evenly from 3 s to the end minus 3 s, jittered by up to 0.4 s, kinds in the
    inject_test.py order (the second pass of the eight in a new order)."""
    rng = np.random.default_rng(seed)
    times = np.linspace(3.0, seconds - 3.0, n) + rng.uniform(-0.4, 0.4, n)
    k = len(KINDS)
    return [(KINDS[(i + (i // k) * (k // 2)) % k], round(float(t), 3)) for i, t in enumerate(times)]


def loud_level_db(bed: np.ndarray) -> float:
    return float(np.percentile(aio.frame_rms_db(aio.mono(bed), 2048, 512), 90))


def add_effects(bed: np.ndarray, plan: list[tuple[str, float]], level_db: float, seed: int) -> tuple[np.ndarray, list[dict]]:
    rng = np.random.default_rng(seed)
    ref = loud_level_db(bed)
    mix = bed.astype(np.float64).copy()
    truth = []
    for kind, t0 in plan:
        x = IT.make(kind, rng)
        g = 10 ** ((ref + level_db - IT.peak46_db(x)) / 20)
        a = int(t0 * SR)
        seg = x[: max(0, min(len(x), len(mix) - a))] * g
        mix[a:a + len(seg)] += seg[:, None]
        truth.append({"kind": kind, "onset": t0, "length": round(len(x) / SR, 3)})
    return mix.astype(np.float32), truth


# ---------------------------------------------------------------- scoring
def score(events: list[dict], truth: list[dict], seconds: float) -> dict:
    onsets = np.array(sorted(e["onset"] for e in events))
    hit_truth = [bool(np.any(np.abs(onsets - t["onset"]) <= ONSET_TOL_S)) if onsets.size else False for t in truth]
    hitting = fa = 0
    for o in onsets:
        if any(abs(o - t["onset"]) <= ONSET_TOL_S for t in truth):
            hitting += 1
        elif not any(t["onset"] <= o <= t["onset"] + t["length"] + TAIL_S for t in truth):
            fa += 1
    n = len(truth)
    return {"effects": n, "detections": int(onsets.size), "hits": int(sum(hit_truth)),
            "recall": round(sum(hit_truth) / n, 3) if n else None,
            "precision": round(hitting / (hitting + fa), 3) if hitting + fa else None,
            "false_alarms": fa, "false_alarms_per_min": round(fa / (seconds / 60.0), 1),
            "missed": [t["kind"] + f"@{t['onset']}" for t, h in zip(truth, hit_truth) if not h]}


# ---------------------------------------------------------------- running the detector
def detect(mix: np.ndarray, voice: np.ndarray, nonvoice: np.ndarray, words: list[dict], log=print) -> list[dict]:
    from hearlib import effects as EF
    res, _ = EF.music_residual(nonvoice, SR, log=log)
    evs, _, _ = EF.find_events(res, mix, voice, SR, words, [], log=log)
    return evs


def synth_mix(name: str) -> tuple[np.ndarray, list[dict], float]:
    bed_id, with_fx, _ = MIXES[name]
    _, style, seed = bed_id.split(":")
    bed = synth_music(SYNTH_SECONDS, style, int(seed))
    if not with_fx:
        return bed, [], SYNTH_SECONDS
    mix, truth = add_effects(bed, place(SYNTH_SECONDS, len(KINDS), int(seed)), LEVEL_DB, int(seed))
    return mix, truth, SYNTH_SECONDS


def run_synth(name: str, log=print) -> dict:
    """True stems: the separator is taken out of the test, only the detector is scored."""
    mix, truth, secs = synth_mix(name)
    evs = detect(mix, np.zeros_like(mix), mix, [], log=log)
    return {**score(evs, truth, secs), "onsets": [e["onset"] for e in evs], "truth": truth}


def _md5(p: Path) -> str:
    h = hashlib.md5()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def fetch_bed(key: str, work: Path, log=print) -> np.ndarray:
    src = SOURCES[key]
    cut = work / "beds" / f"{key}.wav"
    if not cut.exists():
        raw = work / "downloads" / Path(src["url"]).name.replace("%20", "_").replace("%2F", "_")
        raw.parent.mkdir(parents=True, exist_ok=True)
        if not raw.exists():
            log(f"downloading {src['url']}")
            urllib.request.urlretrieve(src["url"], raw)
        got = _md5(raw)
        if src["md5"] and got != src["md5"]:
            raise SystemExit(f"{raw.name}: md5 {got}, expected {src['md5']}")
        cut.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([aio.FFMPEG, "-nostdin", "-y", "-v", "error", "-ss", str(src["start"]), "-t", str(src["seconds"]),
                        "-i", str(raw), "-vn", "-ac", "2", "-ar", str(SR), "-c:a", "pcm_f32le", str(cut)],
                       check=True, stdin=subprocess.DEVNULL)
    return aio.load(cut)


def run_real(name: str, work: Path, log=print) -> dict:
    from hearlib import stems as ST
    from hearlib import voice as V
    bed_key, with_fx, _ = MIXES[name]
    bed = fetch_bed(bed_key, work, log)
    secs = len(bed) / SR
    d = work / name
    d.mkdir(parents=True, exist_ok=True)
    seed = sum(map(ord, bed_key))
    mix, truth = add_effects(bed, place(secs, 16, seed), LEVEL_DB, seed) if with_fx else (bed, [])
    mix_wav = d / "mix.wav"
    if not mix_wav.exists():
        aio.save(mix_wav, mix, subtype="FLOAT")
    mix = aio.load(mix_wav)
    if (d / "voice.wav").exists() and (d / "nonvoice.wav").exists():
        voice, nonvoice = aio.load(d / "voice.wav"), aio.load(d / "nonvoice.wav")
    else:
        voice, nonvoice = ST.run_htdemucs(mix, SR, log)
        aio.save(d / "voice.wav", voice, subtype="FLOAT")
        aio.save(d / "nonvoice.wav", nonvoice, subtype="FLOAT")
    wdata = json.loads((d / "words.json").read_text()) if (d / "words.json").exists() else V.transcribe(mix_wav, d, None, log)
    V.flag_no_voice(wdata, voice, mix, SR)
    words = [w for w in wdata.get("words", []) if not w.get("doubtful")]
    evs = detect(mix, aio.fit_length(voice, len(mix)), aio.fit_length(nonvoice, len(mix)), words, log=log)
    return {**score(evs, truth, secs), "onsets": [e["onset"] for e in evs], "truth": truth, "words_used": len(words)}


def table(results: dict) -> str:
    rows = ["| Mix | Role | Effects | Detections | Recall | Precision | False alarms per min |", "|---|---|---|---|---|---|---|"]
    for name, r in results.items():
        rec = "n/a" if r["recall"] is None else f"{r['hits']}/{r['effects']}"
        pre = "n/a" if r["precision"] is None else f"{r['precision']:.2f}"
        rows.append(f"| {name} | {MIXES[name][2]} | {r['effects']} | {r['detections']} | {rec} | {pre} | {r['false_alarms_per_min']} |")
    return "\n".join(rows)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--work", type=Path, default=Path("sfx-bench-work"), help="downloads, stems and words are cached here")
    ap.add_argument("--label", default="run")
    ap.add_argument("--synthetic-only", action="store_true", help="only the synthetic mixes (no downloads, no models)")
    ap.add_argument("--only", default=None, help="comma list of mix names")
    ap.add_argument("--json", type=Path, help="write the results here")
    a = ap.parse_args()
    names = a.only.split(",") if a.only else [n for n in MIXES if not a.synthetic_only or n.startswith("synth")]
    quiet = lambda *_: None  # noqa: E731
    results = {}
    for name in names:
        t0 = time.time()
        results[name] = run_synth(name, quiet) if name.startswith("synth") else run_real(name, a.work, quiet)
        r = results[name]
        print(f"{name}: {r['hits']}/{r['effects']} hit, {r['detections']} detections, {r['false_alarms']} false alarms "
              f"({r['false_alarms_per_min']}/min), {time.time() - t0:.0f} s", flush=True)
    print(table(results))
    if a.json:
        out = {"label": a.label, "level_vs_bed_loud_db": LEVEL_DB, "onset_tolerance_s": ONSET_TOL_S,
               "sources": SOURCES, "mixes": {n: {"role": MIXES[n][2], **r} for n, r in results.items()}}
        a.json.write_text(json.dumps(out, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))


if __name__ == "__main__":
    main()
