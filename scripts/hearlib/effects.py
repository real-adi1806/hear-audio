"""The effect detector as hear.py runs it, in one place so scripts/sfx_bench.py scores the same code.

1. music_residual: explain the music in the non-voice stem (a given bed, the loop's own repeats, or
   repetition by similarity) and keep what is left, the effect track.
2. find_events: events in the effect track, plus effects hidden between words and tones in the voice
   stem, merged, capped at max_events, numbered by onset.
"""
from __future__ import annotations

import numpy as np

from . import audio_io as aio
from . import events as E
from . import sfx as S

SELF_BED_MIN_SHARE = 0.2  # below this share of windows with 2+ copies, the loop search is not used


def music_residual(nonvoice: np.ndarray, sr: int, bed: np.ndarray | None = None, self_bed: bool = True,
                   log=print) -> tuple[dict, dict]:
    """Return (res, info): res from sfx.residual (plus 'bed_fitted' in bed mode), info for the report."""
    if bed is not None:
        log("sfx: fitting the music bed")
        fitted, aligned, diag, glag = S.fit_bed(nonvoice, bed, sr, log=log)
        corr = np.array([d["corr"] for d in diag])
        info = {"global_lag_samples": glag, "windows": diag,
                "median_abs_corr": round(float(np.median(np.abs(corr))), 3),
                "share_windows_negative_polarity": round(float(np.mean(corr < 0)), 3)}
        res = S.residual(nonvoice, sr, fitted, aligned)
        res["bed_fitted"] = fitted
        return res, info
    if not self_bed:
        log("sfx: no bed, modelling the music by repetition (REPET-SIM)")
        return S.residual(nonvoice, sr, None), {}
    log("sfx: no bed, looking for the loop's own repeats (self-bed)")
    copies, cdiag = S.self_copies(nonvoice, sr, log=log)
    good = float(np.mean([d["copies"] >= 2 for d in cdiag])) if cdiag else 0.0
    info = {"self_bed_windows": cdiag, "self_bed_share_2plus_copies": round(good, 3)}
    if good >= SELF_BED_MIN_SHARE:
        return S.residual(nonvoice, sr, None, copy_beds=copies, copy_diag=cdiag), info
    return S.residual(nonvoice, sr, None), info


def _merge(evs: list[dict], extra: list[dict], on_dup) -> None:
    """Add events from another pass unless their onset falls inside an event already found."""
    for g in extra:
        dup = [e for e in evs if e["start"] - 0.1 <= g["onset"] <= e["end"] + 0.1]
        if dup:
            on_dup(dup[0], g)
        else:
            evs.append(g)


def find_events(res: dict, mix: np.ndarray, voice: np.ndarray, sr: int, words: list[dict], cuts: list[float],
                hi_db: float = 9.0, lo_db: float = 4.0, min_share_db: float = -30.0,
                gap_min_share_db: float = -25.0, max_events: int = 120, nmf_gate_db: float | None = S.NMF_GATE_DB,
                log=print) -> tuple[list[dict], dict, dict]:
    """Return (events, tracks, counts). tracks holds the audio each event was found in.

    Without a bed, an event of the effect track is kept only if, somewhere in it, at least nmf_gate_db
    of the non-voice energy is left unexplained by an NMF of the whole stem (None: no gate). With a bed
    the music is known, so the gate is not used."""
    n = len(mix)
    det = S.detect(aio.mono(res["sfx"]), res["R"], sr, hi_db=hi_db, lo_db=lo_db)
    evs = E.build(det, res["sfx"], res["R"], res["music_mono"], mix, voice, sr, words, cuts, "residual")
    tracks = {"residual": res["sfx"]}
    n_raw = len(evs)
    evs = [e for e in evs if e["share_of_mix_db"] >= min_share_db]
    n_gated = 0
    if nmf_gate_db is not None and res.get("method") != "bed" and evs:
        u = S.nmf_unexplained_db(res["N"], sr)
        kept = []
        for e in evs:
            a = int(round(e["start"] * sr / S.HOP))
            peak = float(np.max(u[a: max(a + 1, int(round(e["end"] * sr / S.HOP))) + 1]))
            e["nmf_unexplained_db"] = round(peak, 1)
            if peak >= nmf_gate_db:
                kept.append(e)
        n_gated = len(evs) - len(kept)
        evs = kept
        log(f"  NMF gate: {n_gated} residual events explained by the music's own parts, dropped")
    n_gap = 0
    if words:  # effects a separator filed under voice: look between the words of (voice + residual)
        gap_audio = (voice + res["sfx"]) * E.gap_mask(words, n, sr)[:, None]
        gdet = E.detect_gaps(gap_audio, mix, sr, gap_min_share_db)
        gevs = E.build(gdet, gap_audio, gdet["R"], res["music_mono"], mix, voice, sr, words, cuts, "word gaps")
        n_gap = len(gevs)
        _merge(evs, gevs, lambda e, g: e.update(also_in_word_gaps=True))
        tracks["word gaps"] = gap_audio
    tdet = E.detect_tones(voice, sr)
    if tdet["spans"]:
        tevs = E.build(tdet, tdet["track"], tdet["R"], res["music_mono"], mix, voice, sr, words, cuts,
                       "voice-stem tones")
        _merge(evs, tevs, lambda e, g: e.update(tone_hz_start_end=g.get("tone_hz_start_end"),
                                                 also_a_voice_stem_tone=True))
        tracks["voice-stem tones"] = tdet["track"]
    log(f"  voice-stem tones: {len(tdet['spans'])} spans")
    evs = sorted(sorted(evs, key=lambda e: -e["share_of_mix_db"])[:max_events], key=lambda e: e["onset"])
    for i, e in enumerate(evs, start=1):
        e["id"] = i
    log(f"  residual: {n_raw} spans; word gaps: {n_gap} spans; {len(evs)} events kept")
    return evs, tracks, {"residual_spans": n_raw, "word_gap_spans": n_gap, "nmf_gated": n_gated}
