#!/usr/bin/env python3
"""hear.py: turn the sound of a video or audio file into measurements and pictures.

    hear.py <video_or_audio> --out <dir> [--music-bed <clean aligned music wav>] [--stems-dir <dir>]

Writes words.json, transcript.txt, voice.json, loudness.json, cues.json, sfx.wav, overview.png,
contact_sheet.png, events/*.png and REPORT.md into --out. Each stage writes its files as soon as it
finishes, and a rerun reuses words.json and the stems unless --force is given.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

# The four models this tool loads. Once they are in the Hugging Face cache every run is offline (no
# network calls); on a first run they are downloaded (about 3.2 GB). Forcing offline mode always, as
# earlier versions did, made a first run on a new machine fail with "model not found".
MODELS = ("mlx-community/whisper-medium-mlx", "adefossez/HTDemucs", "laion/clap-htsat-unfused",
          "MIT/ast-finetuned-audioset-10-10-0.4593")


def models_cached() -> bool:
    home = Path(os.environ.get("HF_HOME") or Path.home() / ".cache" / "huggingface")
    hub = Path(os.environ.get("HF_HUB_CACHE") or home / "hub")
    return all((hub / ("models--" + m.replace("/", "--")) / "snapshots").is_dir() for m in MODELS)


if "HF_HUB_OFFLINE" not in os.environ:
    _offline = "1" if models_cached() else "0"
    os.environ["HF_HUB_OFFLINE"] = _offline
    os.environ.setdefault("TRANSFORMERS_OFFLINE", _offline)
    if _offline == "0":
        print("hear: first run, so the models are downloaded once (about 3.2 GB) into the Hugging Face cache",
              flush=True)
sys.path.insert(0, str(Path(__file__).resolve().parent))

import numpy as np  # noqa: E402

from hearlib import audio_io as aio  # noqa: E402
from hearlib import events as E  # noqa: E402
from hearlib import loudness as LD  # noqa: E402
from hearlib import plots as P  # noqa: E402
from hearlib import report as RP  # noqa: E402
from hearlib import sfx as S  # noqa: E402
from hearlib import stems as ST  # noqa: E402
from hearlib import voice as V  # noqa: E402

T0 = time.time()


def log(msg: str):
    print(f"[{time.time() - T0:6.1f}s] {msg}", flush=True)


def jdump(path: Path, obj):
    path.write_text(json.dumps(obj, indent=1, default=lambda o: o.tolist() if hasattr(o, "tolist") else str(o)))


def source_signature(src: Path) -> dict:
    """Who made the cached files in an --out folder: the input's path, size and modification time."""
    st = src.stat()
    return {"path": str(src), "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def out_holds_other_file(out: Path, src: Path) -> bool:
    """True when --out already has cached decode, stems or words that were not made from this input.

    A folder with no source.json but with cached files comes from before this check: it cannot be
    trusted either, so it counts as another file."""
    cached = [out / "stems" / "mix.wav", out / "stems" / "voice.wav", out / "stems" / "nonvoice.wav", out / "words.json"]
    if not any(f.exists() for f in cached):
        return False
    marker = out / "source.json"
    try:
        return json.loads(marker.read_text()) != source_signature(src)
    except (OSError, ValueError):
        return True


def scene_cuts(video: Path, threshold: float = 0.3) -> list[float]:
    """Picture cuts from ffmpeg's scene score (hard cuts only; dissolves are missed)."""
    r = subprocess.run([aio.FFMPEG, "-nostdin", "-hide_banner", "-i", str(video), "-an", "-vf",
                        f"select='gt(scene,{threshold})',metadata=print:file=-", "-f", "null", "-"],
                       capture_output=True, text=True, stdin=subprocess.DEVNULL)
    return [round(float(x), 3) for x in re.findall(r"pts_time:([\d.]+)", r.stdout)]


def load_cuts(arg: str | None, src: Path, has_video: bool) -> tuple[list[float], str]:
    if arg == "none":
        return [], "none"
    if arg and arg != "auto":
        p = Path(arg)
        nums = []
        for line in p.read_text().splitlines()[1:] if p.suffix == ".tsv" else p.read_text().splitlines():
            parts = re.split(r"[\t,]", line.strip())
            for x in parts:
                try:
                    nums.append(float(x))
                    break
                except ValueError:
                    continue
        if p.suffix == ".tsv":  # shot tables list start times; cuts are the starts after the first
            nums = [x for x in nums if x > 0]
        return sorted(set(nums)), f"file {p.name}"
    if has_video:
        return scene_cuts(src), "ffmpeg scene score > 0.3"
    return [], "no video"


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("input", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--music-bed", type=Path, help="clean music bed, sample-aligned to the input")
    ap.add_argument("--stems-dir", type=Path, help="folder with <name>*voice*.wav and <name>*music*.wav stems")
    ap.add_argument("--voice-stem", type=Path)
    ap.add_argument("--music-stem", type=Path)
    ap.add_argument("--stem-name", help="file-name prefix to match in --stems-dir (default: input stem)")
    ap.add_argument("--language", default=None, help="Whisper language code, e.g. en (default: detect)")
    ap.add_argument("--cuts", default="auto", help="auto | none | a .tsv/.txt of cut or shot-start times")
    ap.add_argument("--hi-db", type=float, default=9.0, help="event start: dB above the residual's rolling floor")
    ap.add_argument("--lo-db", type=float, default=4.0, help="event extends while this far above the floor")
    ap.add_argument("--min-share-db", type=float, default=-30.0,
                    help="drop events quieter than this share of the mix at their peak")
    ap.add_argument("--gap-min-share-db", type=float, default=-25.0,
                    help="between words: keep sounds at least this share of the mix")
    ap.add_argument("--max-events", type=int, default=120)
    ap.add_argument("--no-self-bed", action="store_true",
                    help="without a bed, skip the search for the loop's own repeats (REPET-SIM only)")
    ap.add_argument("--no-asr", action="store_true")
    ap.add_argument("--no-tags", action="store_true")
    ap.add_argument("--force", action="store_true", help="redo transcription and stems")
    a = ap.parse_args()

    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    (out / "events").mkdir(exist_ok=True)
    src = a.input.resolve()
    name = a.stem_name or src.stem
    if not src.is_file():
        sys.exit(f"hear: no such file: {src}")
    try:
        facts = aio.probe(src)
    except subprocess.CalledProcessError as exc:
        sys.exit(f"hear: ffprobe cannot read {src.name}: {(exc.stderr or '').strip()[:300]}")
    if "audio" not in facts:
        # a video with no sound track (a screen recording, an overlay render) has nothing to hear;
        # without this check ffmpeg failed later with a traceback and no plain reason
        sys.exit(f"hear: {src.name} has no audio stream (video only), so there is nothing to measure.")
    log(f"input {src.name}: {facts['duration']:.2f} s, video={facts['has_video']}")
    jdump(out / "probe.json", facts)
    if not a.force and out_holds_other_file(out, src):
        log("out folder holds results from a different input file (or an unmarked earlier run): redoing decode, stems and words")
        a.force = True
    jdump(out / "source.json", source_signature(src))

    mix_wav = out / "stems" / "mix.wav"
    if a.force or not mix_wav.exists():
        aio.decode(src, mix_wav)
    mix = aio.load(mix_wav)
    sr, n = aio.SR, len(mix)
    dur = n / sr

    # ---------------- stems
    if a.force:
        for f in ("voice.wav", "nonvoice.wav"):
            (out / "stems" / f).unlink(missing_ok=True)
    log("stems")
    st = ST.get_stems(mix, sr, out, name, a.stems_dir, a.voice_stem, a.music_stem, log)
    stem_info = {k: v for k, v in st.items() if k not in ("voice", "nonvoice")}
    log(f"  {stem_info}")
    voice, nonvoice = st["voice"], st["nonvoice"]

    # ---------------- words
    words, wdata = [], {}
    if not a.no_asr:
        wj = out / "words.json"
        if wj.exists() and not a.force:
            wdata = json.loads(wj.read_text())
            log("words: reused words.json")
        else:
            log("words")
            wdata = V.transcribe(mix_wav, out, a.language, log)
        n_nv = V.flag_no_voice(wdata, voice, mix, sr)
        V.write_words(out, wdata)
        if n_nv:
            log(f"  {n_nv} segments with no voice in the voice stem marked doubtful (Whisper over music)")
        words = [w for w in wdata.get("words", []) if not w.get("doubtful")]
        if len(words) < len(wdata.get("words", [])):
            log(f"  {len(wdata['words']) - len(words)} doubtful words (probably not speech) left out")
    # ---------------- voice prosody
    log("voice prosody")
    pace = V.pace(words, dur) if words else {"n_words": 0}
    pitch = V.pitch(voice, sr, words)
    wl = V.word_levels(voice, sr, words) if words else {}
    jdump(out / "voice.json", {"pace": pace, "pitch": pitch, "word_levels": wl})

    # ---------------- music model and sfx residual
    bed_info = {}
    if a.music_bed:
        log("sfx: fitting the music bed")
        bed = aio.load(a.music_bed, sr)
        fitted, aligned, diag, glag = S.fit_bed(nonvoice, bed, sr, log=log)
        corr = np.array([d["corr"] for d in diag])
        bed_info = {"bed": str(a.music_bed), "global_lag_samples": glag, "windows": diag,
                    "median_abs_corr": round(float(np.median(np.abs(corr))), 3),
                    "share_windows_negative_polarity": round(float(np.mean(corr < 0)), 3)}
        jdump(out / "bed_fit.json", bed_info)
        aio.save(out / "stems" / "bed_fitted.wav", fitted, sr)
        res = S.residual(nonvoice, sr, fitted, aligned)
    elif a.no_self_bed:
        log("sfx: no bed, modelling the music by repetition (REPET-SIM)")
        res = S.residual(nonvoice, sr, None)
    else:
        log("sfx: no bed, looking for the loop's own repeats (self-bed)")
        copies, cdiag = S.self_copies(nonvoice, sr, log=log)
        good = float(np.mean([d["copies"] >= 2 for d in cdiag])) if cdiag else 0.0
        bed_info = {"self_bed_windows": cdiag, "self_bed_share_2plus_copies": round(good, 3)}
        jdump(out / "self_bed.json", bed_info)
        res = S.residual(nonvoice, sr, None, copy_beds=copies, copy_diag=cdiag) if good >= 0.2 else \
            S.residual(nonvoice, sr, None)
    aio.save(out / "sfx.wav", res["sfx"], sr)

    # ---------------- loudness
    log("loudness (ebur128)")
    mono = facts.get("audio", {}).get("channels") == 1  # a mono source is measured as mono
    loud = {"mix": LD.ebur128(mix_wav, mono), "voice": LD.ebur128(out / "stems" / "voice.wav", mono),
            "nonvoice": LD.ebur128(out / "stems" / "nonvoice.wav", mono), "sfx": LD.ebur128(out / "sfx.wav", mono)}
    if a.music_bed:
        loud["bed"] = LD.ebur128(out / "stems" / "bed_fitted.wav", mono)
    rows = [LD.summary_row(k, v) for k, v in loud.items()]
    mvv = RP.music_vs_voice(loud, words)
    silent = LD.silences(mix_wav, dur)
    jdump(out / "loudness.json", {"summary": rows, "music_vs_voice_in_words": mvv,
                                  "silences_mix_under_-60dBFS_0.5s": silent, "series": loud})

    # ---------------- events
    log("detecting events")
    det = S.detect(aio.mono(res["sfx"]), res["R"], sr, hi_db=a.hi_db, lo_db=a.lo_db)
    cuts, cut_src = load_cuts(a.cuts, src, facts["has_video"])
    evs = E.build(det, res["sfx"], res["R"], res["music_mono"], mix, voice, sr, words, cuts, "residual")
    tracks = {"residual": res["sfx"]}
    n_raw = len(evs)
    evs = [e for e in evs if e["share_of_mix_db"] >= a.min_share_db]
    n_gap = 0
    if words:  # effects a separator filed under voice: look between the words of (voice + residual)
        gm = E.gap_mask(words, n, sr)
        gap_audio = (voice + res["sfx"]) * gm[:, None]
        aio.save(out / "stems" / "word_gaps.wav", gap_audio, sr)
        gdet = E.detect_gaps(gap_audio, mix, sr, a.gap_min_share_db)
        gevs = E.build(gdet, gap_audio, gdet["R"], res["music_mono"], mix, voice, sr, words, cuts, "word gaps")
        n_gap = len(gevs)
        for g in gevs:
            dup = [e for e in evs if e["start"] - 0.1 <= g["onset"] <= e["end"] + 0.1]
            if dup:
                dup[0]["also_in_word_gaps"] = True
            else:
                evs.append(g)
        tracks["word gaps"] = gap_audio
    tdet = E.detect_tones(voice, sr)
    if tdet["spans"]:
        tevs = E.build(tdet, tdet["track"], tdet["R"], res["music_mono"], mix, voice, sr, words, cuts,
                       "voice-stem tones")
        for g in tevs:
            dup = [e for e in evs if e["start"] - 0.1 <= g["onset"] <= e["end"] + 0.1]
            if dup:
                dup[0]["tone_hz_start_end"] = g.get("tone_hz_start_end")
                dup[0]["also_a_voice_stem_tone"] = True
            else:
                evs.append(g)
        tracks["voice-stem tones"] = tdet["track"]
        aio.save(out / "stems" / "voice_tones.wav", tdet["track"], sr)
    log(f"  voice-stem tones: {len(tdet['spans'])} spans")
    evs = sorted(sorted(evs, key=lambda e: -e["share_of_mix_db"])[: a.max_events], key=lambda e: e["onset"])
    for i, e in enumerate(evs, start=1):
        e["id"] = i
    log(f"  residual: {n_raw} spans; word gaps: {n_gap} spans; {len(evs)} events kept")
    tags_meta = {}
    tracks["_bed_windows"] = bed_info.get("windows") or bed_info.get("self_bed_windows")
    if evs and not a.no_tags:
        tags_meta = E.add_tags(evs, tracks, sr, log)
    else:
        for e in evs:
            e["music_fit"] = E.music_fit(e, tracks["_bed_windows"])
            e["verdict"] = E.verdict(e)
    jdump(out / "cues.json", {"source": str(src), "duration_s": round(dur, 3), "method": res["method"],
                              "stems": stem_info, "cuts_from": cut_src, "cuts": cuts,
                              "params": {"hi_db": a.hi_db, "lo_db": a.lo_db, "min_share_db": a.min_share_db,
                                         "band_hz": S.BAND_HZ, "n_fft": S.N_FFT, "hop": S.HOP},
                              "bed_fit": {k: v for k, v in bed_info.items() if k != "windows"},
                              "tags": tags_meta, "events": evs})

    # ---------------- pictures
    log("pictures")
    Smix = P.mel_db(aio.mono(mix), sr)
    Ssfx = P.mel_db(aio.mono(res["sfx"]), sr)
    Sgap = P.mel_db(aio.mono(tracks["word gaps"]), sr) if "word gaps" in tracks else Ssfx
    Stone = P.mel_db(aio.mono(tracks["voice-stem tones"]), sr) if "voice-stem tones" in tracks else Ssfx
    Strk = {"residual": Ssfx, "word gaps": Sgap, "voice-stem tones": Stone}
    vmax = float(np.percentile(Smix, 99.5))
    thumbs = {}
    for e in evs:
        if facts["has_video"]:
            thumbs[e["id"]] = P.thumb(src, e["onset"] + 0.05, out / "events" / f"e{e['id']:03d}.jpg")
        P.event_png(out / "events" / f"e{e['id']:03d}.png", e, Smix, Strk[e["found_in"]], sr, vmax)
    P.contact_sheet(out / "contact_sheet.png", evs, Smix, Strk, sr, vmax, thumbs,
                    f"{src.name}: {len(evs)} sound events ({res['method']})")
    P.overview(out / "overview.png", dur, Smix, Ssfx, sr, vmax, loud, pace, evs, cuts,
               f"{src.name}: mix, sfx residual, loudness, pace")
    # every 10 s: the mix and the mix with the music taken out (voice + effects, whichever stem they hid in)
    nomusic = aio.mono(voice) + aio.mono(res["sfx"])
    P.strips(out / "strips", dur, Smix, P.mel_db(nomusic, sr), sr, vmax, words, cuts, evs, src.name)

    # ---------------- report
    notes = [
        f"Stems: {stem_info.get('source')}; non-voice track = {stem_info.get('nonvoice_is')}"
        + (f"; voice + music minus mix = {stem_info['sum_check_db']} dB vs the mix" if stem_info.get("sum_check_db") is not None else "") + ".",
        ("Music model: the given bed, fitted in 1 s windows (sub-sample lag, signed gain per channel); "
         f"median |correlation| {bed_info.get('median_abs_corr')}, "
         f"{100 * bed_info.get('share_windows_negative_polarity', 0):.0f}% of windows polarity-inverted. "
         "Residual = energy that neither waveform subtraction nor two magnitude fits explain.")
        if a.music_bed else
        (f"Music model: {res['method']}. Self-bed = for each 1 s window, the 3 best-matching other places in "
         "the file (waveform correlation >= 0.85, lag to a fraction of a sample); the residual is what none "
         "of them explains. REPET-SIM = each moment explained by the median of its 20 most similar moments "
         "at least 1 s away; through-composed music leaks into it as false events."),
        f"Events: residual level {a.hi_db} dB above its rolling 6 s floor (20th percentile), extended while "
        f"{a.lo_db} dB above, gaps under 80 ms merged; {n_raw} spans found, {len(evs)} kept at a share of "
        f"the mix of {a.min_share_db} dB or more.",
        f"Cuts: {cut_src} ({len(cuts)} cuts).",
        "Word gaps: (voice stem + residual) between words (0.2 s clear before a Whisper word, 0.1 s after), kept when at least "
        f"{a.gap_min_share_db} dB of the mix. This catches effects a separator filed under voice, but only "
        "between words: an effect under speech that went into the voice stem is not found.",
    ]
    RP.write(out / "REPORT.md", {"name": src.name}, pace, pitch, wl, rows, mvv, evs, tags_meta,
             res["method"], notes, silent)
    log(f"done: {out / 'REPORT.md'}")


if __name__ == "__main__":
    main()
