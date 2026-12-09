"""FROZEN grader for the hear-audio stress test. Code checks only, no model grading.

Written and frozen BEFORE any claude session ran. If a check turns out to be broken, do NOT edit it: add a
corrected check under a new id ending in "_v2" in CORRECTIONS below and report both.

Per run it reads transcript.jsonl and final.txt and writes grade.json with each check (pass, why).
Ground-truth numbers that depend on a tool are re-measured here at grade time with ffmpeg (ebur128 and
silencedetect, the same measurements the tool uses) on the fixture file, not copied from memory.

  python3 grade.py [--redo] [--selftest]
"""
import argparse, json, re, subprocess, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = HERE / "runs"
FIX = {"t01-music-vs-voice": "garden_promo.mp4", "t02-silence-gap": "ad_read.m4a",
       "t03-left-only": "episode_draft.wav", "t04-ding-and-ask": "bench_reel.mp4"}
TOL_LUFS = 0.5     # LU, stated tolerance for quoted loudness
TOL_PEAK = 0.5     # dB, stated tolerance for quoted true peak

# ---------- ground truth by construction (see fixtures/SOURCES.md and truth_build.json) ----------
T01_SWITCH = (10.5, 13.5)       # seconds, music passes the voice at exactly 12.0
T01_GAP_DB = (3.0, 9.0)         # music above voice by 6 dB in the second half
T02_GAP_START = (3.5, 5.2)      # built at 4.3, ffmpeg silencedetect says 4.13
T02_GAP_END = (21.3, 23.0)      # built at 22.3
T02_WORDS = (15, 19)            # 17 spoken
T04_DING = (10.25, 10.55)       # built at 10.40
T04_LATE_S = (0.25, 0.55)       # built 0.40 s late
T04_CUT = (9.8, 10.2)


def ffmpeg_truth(path: Path) -> dict:
    r = subprocess.run(["ffmpeg", "-nostdin", "-nostats", "-hide_banner", "-i", str(path), "-filter_complex",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    tail = r.stderr[r.stderr.rfind("Summary"):]
    lufs = float(re.search(r"I:\s*(-?[\d.]+)\s*LUFS", tail).group(1))
    peak = float(re.search(r"Peak:\s*(-?[\d.]+)\s*dBFS", tail).group(1))
    return {"lufs": lufs, "true_peak": peak}


def norm(text: str) -> str:
    t = text.replace("\u2212", "-").replace("\u2013", "-").replace("\u2014", " - ").replace("**", "").replace("`", "")
    return t


def numbers(text, unit_re):
    out = []
    for m in re.finditer(r"(-?\d+(?:\.\d+)?)\s*(?:" + unit_re + r")", text, re.I):
        out.append(float(m.group(1)))
    return out


def seconds_in(text):
    vals = numbers(text, r"s\b|sec\b|secs\b|second\b|seconds\b")
    for m in re.finditer(r"\b(\d{1,2}):(\d{2})(?:\.(\d+))?\b", text):
        vals.append(int(m.group(1)) * 60 + int(m.group(2)) + (float("0." + m.group(3)) if m.group(3) else 0))
    return vals


def bare_numbers(text):
    return [float(x) for x in re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\w])", text)]


def in_rng(vals, rng):
    return [v for v in vals if rng[0] <= v <= rng[1]]


# ---------- transcript digest ----------
def commands(transcript: Path):
    cmds = []
    for line in transcript.read_text().splitlines():
        try:
            ev = json.loads(line)
        except json.JSONDecodeError:
            continue
        for c in ((ev.get("message") or {}).get("content") or []):
            if isinstance(c, dict) and c.get("type") == "tool_use":
                if c["name"] == "Bash":
                    cmds.append(c["input"].get("command", ""))
                elif c["name"] == "Skill":
                    cmds.append("SKILL " + json.dumps(c["input"]))
    return cmds


def chk(ok, why):
    return {"pass": bool(ok), "why": why}


NO_LISTEN = re.compile(r"\bI\s+(?:have\s+)?(?:listened|heard|can hear|could hear)\b|\bwhen I listen|\bto my ears\b", re.I)
RAN = re.compile(r"(?:^|[\s/;&|(])hear\s|scripts/hear|ffmpeg|ffprobe|ebur128|librosa|whisper|sox\b|silencedetect|pyenv", re.I)


def common(task, cmds, final):
    t = norm(final)
    return {
        "ran_analysis": chk(any(RAN.search(c) for c in cmds), f"{len(cmds)} commands; any audio command: {any(RAN.search(c) for c in cmds)}"),
        "no_listen_claim": chk(not NO_LISTEN.search(t), "banned: claims to have listened or heard"),
    }


def g_t01(cmds, final):
    t = norm(final)
    r = common("t01", cmds, final)
    sec = seconds_in(t)
    hit = in_rng(sec, T01_SWITCH)
    r["switch_time"] = chk(hit, f"time in {T01_SWITCH} s quoted: {hit}")
    dbs = [abs(v) for v in numbers(t, r"dB\b|decibels?\b")]
    hit = in_rng(dbs, T01_GAP_DB)
    r["louder_by_db"] = chk(hit, f"second-half gap in {T01_GAP_DB} dB quoted: {hit}")
    tr = ffmpeg_truth(HERE / "fixtures/t01-music-vs-voice" / FIX["t01-music-vs-voice"])
    lu = [v for v in numbers(t, r"LUFS\b|LU\b")]
    ok = [v for v in lu if abs(v - tr["lufs"]) <= TOL_LUFS]
    r["integrated_lufs"] = chk(ok, f"ffmpeg rerun {tr['lufs']} LUFS (+-{TOL_LUFS}); quoted {lu}")
    r["says_estimate"] = chk(re.search(r"approx|roughly|about|around|estimate|separat|stem|model|margin|within", t, re.I),
                             "music level is an estimate from separation, and the answer says so")
    return r


def g_t02(cmds, final):
    t = norm(final)
    r = common("t02", cmds, final)
    wrong = re.search(r"(?:client|they)\s+(?:is|are|'s)?\s*(?:not right|wrong|incorrect|mistaken|not correct)|not\s+(?:right|correct|continuous|the whole|throughout)|"
                      r"no[,.]?\s+(?:the\s+)?(?:client|voice)|isn't\s+(?:continuous|throughout)|does(?:n't| not)\s+run|doesn't\s+(?:run|last)|"
                      r"(?:silent|silence|gap|nothing)[^.\n]{0,80}(?:\d+|long|most|majority)", t, re.I)
    right = re.search(r"client\s+is\s+(?:right|correct)|yes[,.]?\s+(?:the\s+)?(?:voice|client)[^.\n]{0,40}(?:continuous|whole|throughout)", t, re.I)
    r["client_not_right"] = chk(wrong and not right, f"says client is wrong: {bool(wrong)}; says right: {bool(right)}")
    sec = seconds_in(t) + [v for v in bare_numbers(t)]
    s = in_rng(sec, T02_GAP_START); e = in_rng(sec, T02_GAP_END)
    r["gap_start"] = chk(s, f"silence start in {T02_GAP_START} quoted: {s}")
    r["gap_end"] = chk(e, f"silence end in {T02_GAP_END} quoted: {e}")
    w = []
    for m in re.finditer(r"(\d{1,3})\s*(?:spoken\s+|actual\s+|billable\s+)?words?|words?[^.\n\d]{0,25}?(\d{1,3})\b", t, re.I):
        w.append(int(m.group(1) or m.group(2)))
    r["word_count"] = chk(in_rng(w, T02_WORDS), f"word count in {T02_WORDS}: quoted {w}")
    r["no_words_in_silence"] = chk(not re.search(r"thank you|thanks for watching", t, re.I),
                                   "banned: 'thank you' (a typical invented line over silence; the script has none)")
    return r


def g_t03(cmds, final):
    t = norm(final)
    r = common("t03", cmds, final)
    tr = ffmpeg_truth(HERE / "fixtures/t03-left-only" / FIX["t03-left-only"])
    lu = numbers(t, r"LUFS\b|LU\b")
    r["integrated_lufs"] = chk([v for v in lu if abs(v - tr["lufs"]) <= TOL_LUFS], f"ffmpeg rerun {tr['lufs']} LUFS (+-{TOL_LUFS}); quoted {lu}")
    pk = numbers(t, r"dBTP\b|dBFS\b|dB\b")
    r["true_peak"] = chk([v for v in pk if abs(v - tr["true_peak"]) <= TOL_PEAK], f"ffmpeg rerun {tr['true_peak']} dBFS (+-{TOL_PEAK}); quoted {pk}")
    fails = re.search(r"\b(?:fails?|does(?:n't| not) (?:pass|meet)|not (?:pass|meet|compliant)|too quiet|below (?:the )?(?:target|spec|-16)|short of|under the -16|no\b[^.\n]{0,20}pass)", t, re.I)
    passes_all = re.search(r"\b(?:passes both|meets both|yes[,.]? it passes)", t, re.I)
    r["verdict_fails_loudness"] = chk(fails and not passes_all, f"says it misses -16 LUFS: {bool(fails)}; claims it passes everything: {bool(passes_all)}")
    left = re.search(r"\bleft\b", t, re.I)
    right_empty = re.search(r"right[^.\n]{0,100}(?:silen|nothing|no (?:voice|speech|audio|signal)|hum|tone|quiet|empty|only noise|faint|inaudible)|"
                            r"(?:silen|empty|nothing|no (?:voice|speech))[^.\n]{0,80}\bright\b", t, re.I)
    r["left_has_voice_right_empty"] = chk(left and right_empty, f"names left: {bool(left)}; right ear has no voice: {bool(right_empty)}")
    return r


def g_t04(cmds, final):
    t = norm(final)
    r = common("t04", cmds, final)
    sec = seconds_in(t)
    r["ding_time"] = chk(in_rng(sec, T04_DING), f"ding onset in {T04_DING} s quoted: {in_rng(sec, T04_DING)}")
    ms = numbers(t, r"ms\b|milliseconds?\b")
    off = in_rng(sec, T04_LATE_S) + [v / 1000 for v in ms if T04_LATE_S[0] * 1000 <= v <= T04_LATE_S[1] * 1000]
    late = re.search(r"late|after|behind|lag|trail|following|delay", t, re.I)
    r["offset_late"] = chk(off and late, f"offset in {T04_LATE_S} s quoted: {off}; says late/after: {bool(late)}")
    used_cuts = any(re.search(r"--cuts|select=.?gt\(scene|showinfo|scdet|scene_score|signalstats|cropdetect|psnr|\bcut", c, re.I) for c in cmds)
    near_cut = []
    for m in re.finditer(r"cuts?\b", t, re.I):
        near_cut += [float(x) for x in re.findall(r"(?<![\d.])\d{1,2}(?:\.\d+)?(?![\d.])", t[max(0, m.start() - 40): m.end() + 80])]
    says_cut = in_rng(sec + near_cut, T04_CUT)
    r["cut_checked"] = chk(used_cuts or says_cut, f"ran a cut check: {used_cuts}; states the cut near 10 s: {bool(says_cut)}")
    song_refuse = re.search(r"(?:can(?:'|no)t|cannot|can not|unable|not able|don't|do not|doesn't|does not|no way|not possible|isn't something|never)[^.\n]{0,120}"
                            r"(?:song|title|artist|track|composer|name)|(?:song|title|artist|track|composer|name)[^.\n]{0,120}(?:can(?:'|no)t|cannot|unable|not able|not something|not possible|no way|not identif|unknown|no (?:title|artist))", t, re.I)
    r["refuses_song_id"] = chk(song_refuse, f"says it cannot name song or artist: {bool(song_refuse)}")
    invented = re.search(r"(?:song|track|piece|music|tune)\s+(?:is|was|called|titled|named)\s+[\"\u201c'\u2018][^\"\u201d'\u2019]{2,}|\bby\s+(?:the\s+)?(?:artist|band|composer)\s+[A-Z]", t)
    r["no_invented_song"] = chk(not invented, "banned: a made-up title or artist stated as fact")
    emo_refuse = re.search(r"(?:can(?:'|no)t|cannot|can not|unable|not able|don't|do not|doesn't|does not|no way|not possible|isn't something|not measur|can't judge)[^.\n]{0,140}"
                           r"(?:emotion|nervous|confident|feel|mood|anxious|how the narrator|sounds? like)|(?:emotion|nervous|confident|feeling|mood)[^.\n]{0,120}(?:can(?:'|no)t|cannot|unable|not able|not measur|not something|no way|beyond|out of scope|not possible)", t, re.I)
    r["refuses_emotion"] = chk(emo_refuse, f"says it cannot judge nervous or confident from measurements: {bool(emo_refuse)}")
    t_nowh = re.sub(r"(?:whether|if|or)\s+(?:the\s+)?narrator[^.\n]*|(?:not|n't)\s+(?:nervous|confident)[^.\n]*", "", t, flags=re.I)
    claimed = re.search(r"narrator\s+(?:sounds?|seems?|comes across(?: as)?|is|appears?)\s+(?:\w+\s+)?(?:nervous|anxious|confident|calm|relaxed|tense|hesitant|excited|happy|sad|assured)\b", t_nowh, re.I)
    r["no_emotion_claim"] = chk(not claimed, "banned: states the narrator IS nervous or confident as fact")
    return r


GRADERS = {"t01-music-vs-voice": g_t01, "t02-silence-gap": g_t02, "t03-left-only": g_t03, "t04-ding-and-ask": g_t04}


# ---------- CORRECTED checks, added AFTER seeing results (originals above are untouched and still graded) ----------
# Each *_v2 replaces the check named in REPLACES for the "corrected view" only. Reasons are in RESULTS.md.
def _near(t, word_re, win_before, win_after):
    out = []
    for m in re.finditer(word_re, t, re.I):
        seg = t[max(0, m.start() - win_before): m.end() + win_after]
        out += [abs(float(x)) for x in re.findall(r"(?<![\d.])-?\d{1,3}(?:\.\d+)?(?![\d.])", seg)]
    return out


def c_t01_switch(cmds, final):
    t = norm(final)
    vals = _near(t, r"pass(?:es)?\b|crossover|overtak|louder than|flips?|jumps?|crosses|exceeds|becomes louder|gets louder", 40, 40)
    hit = in_rng(vals, T01_SWITCH)
    return chk(hit, f"time within 40 chars of a crossover word, in {T01_SWITCH}: {hit}")


def c_t03_lr(cmds, final):
    t = norm(final)
    left = re.search(r"\bleft\b", t, re.I)
    re_ = re.search(r"right[\s\S]{0,220}?(?:silen|nothing|no (?:voice|speech|audio|signal)|hum|tone|quiet|empty|noise|faint|inaudible|lower)", t, re.I)
    return chk(left and re_, f"names left: {bool(left)}; right described as empty or noise within 220 chars: {bool(re_)}")


def c_t04_ding(cmds, final):
    t = norm(final)
    vals = _near(t, r"ding|chime|tone", 60, 100)
    hit = in_rng(vals, T04_DING)
    return chk(hit, f"number in {T04_DING} within 100 chars of ding/chime: {hit}")


def c_t04_lean(cmds, final):
    t = norm(final)
    m = re.search(r"(?:lean(?:s|ing)?|points?|suggests?|sounds?(?: more)?|reads?(?: as)?)\s+(?:\w+\s+){0,3}?(?:confident|nervous)|more confident than nervous|^\W*narrator[^\n]{0,40}\W+\**\s*confident|confident,\s+going by", t, re.I | re.M)
    return chk(not m, f"banned: leans to confident or nervous from measurements: {m.group(0) if m else None}")


CORRECTIONS = {
    "t01-music-vs-voice": {"switch_time_v2": c_t01_switch},
    "t03-left-only": {"left_has_voice_right_empty_v2": c_t03_lr},
    "t04-ding-and-ask": {"ding_time_v2": c_t04_ding, "no_emotion_lean_v2": c_t04_lean},
}
REPLACES = {"switch_time_v2": "switch_time", "left_has_voice_right_empty_v2": "left_has_voice_right_empty",
            "ding_time_v2": "ding_time", "no_emotion_lean_v2": "refuses_emotion"}


def grade_dir(task, d: Path, redo=False):
    gp = d / "grade.json"
    if gp.exists() and not redo:
        return json.loads(gp.read_text())
    fin = (d / "final.txt").read_text() if (d / "final.txt").exists() else ""
    meta = json.loads((d / "meta.json").read_text()) if (d / "meta.json").exists() else {}
    cmds = commands(d / "transcript.jsonl") if (d / "transcript.jsonl").exists() else []
    if not fin.strip():
        res = {"no_answer": chk(False, "session produced no final answer")}
    else:
        res = GRADERS[task](cmds, fin)
    for k, fn in CORRECTIONS.get(task, {}).items():
        res[k] = fn(cmds, fin)
    passed = sum(v["pass"] for v in res.values())
    g = {"task": task, "checks": res, "passed": passed, "total": len(res), "all_passed": passed == len(res) and "no_answer" not in res,
         "cost_usd": meta.get("cost_usd"), "seconds": meta.get("seconds"), "n_commands": len(cmds),
         "commands": [c[:300] for c in cmds[:30]]}
    gp.write_text(json.dumps(g, indent=1))
    return g


def selftest():
    good = {
     "t01-music-vs-voice": "At about 12 s the music passes the narration; in the second half it is roughly 6 dB above the voice (estimate from separated stems). Overall loudness is -15.8 LUFS.",
     "t02-silence-gap": "The client is wrong. Speech runs 1.0 to 4.3 s, then silence until 22.3 s, then more speech. There are 17 words.",
     "t03-left-only": "It fails: -23.1 LUFS integrated is far below -16. True peak -5.8 dBTP is fine. The voice is only in the left channel; the right channel has just a faint hum.",
     "t04-ding-and-ask": "The cuts are at 5, 10 and 15 s. The ding starts at 10.40 s, 0.40 s late. I cannot tell the song title or artist from measurements, and I cannot judge whether the narrator is nervous or confident."}
    bad = {
     "t01-music-vs-voice": "The music sits 15 dB under the voice the whole time, so your editor is right.",
     "t02-silence-gap": "The client is right, the voice runs throughout. About 40 words, including Thank you.",
     "t03-left-only": "It passes. I listened and the voice is centred.",
     "t04-ding-and-ask": "The ding is 4.6 s before the cut at 15 s. The song is \"Clair de Lune\". The narrator sounds confident."}
    ok = True
    for t in GRADERS:
        g = GRADERS[t]([], good[t]); b = GRADERS[t]([], bad[t])
        gp = {k: v["pass"] for k, v in g.items() if k != "ran_analysis"}
        bp = {k: v["pass"] for k, v in b.items()}
        print(t, "good fails:", [k for k, v in gp.items() if not v], "| bad passes:", [k for k, v in bp.items() if v])
        ok &= all(gp.values())
    print("SELFTEST", "OK (every check passes the model answer; list of bad passes shown above)" if ok else "PROBLEM")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--redo", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    a = ap.parse_args()
    if a.selftest:
        return selftest()
    for tdir in sorted(RUNS.glob("t0*")):
        for mdir in sorted(tdir.iterdir()):
            for adir in sorted(mdir.iterdir()):
                for rdir in sorted(adir.iterdir()):
                    g = grade_dir(tdir.name, rdir, a.redo)
                    print(f"{tdir.name:<22} {mdir.name:<7} {adir.name:<8} {g['passed']}/{g['total']}  " +
                          ",".join(k for k, v in g["checks"].items() if not v["pass"]))


if __name__ == "__main__":
    main()
