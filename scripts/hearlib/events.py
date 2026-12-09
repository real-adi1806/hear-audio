"""Turn detected spans into measured events: timing, levels against voice, music and mix, spectrum, context.

Two places an effect can hide:
- the non-voice residual (music explained away), the main track;
- the gaps between spoken words, for effects a separator filed under "voice" (a gasp, a pop, a whoosh).
  With a bed this uses (mix minus music), so it does not depend on the separator at all.
"""
from __future__ import annotations

import numpy as np
import scipy.ndimage as ndi

from . import audio_io as aio
from . import sfx as S
from . import voice as V


def tier(share_db: float) -> str:
    """How much of the mix the effect is at its own peak (46 ms RMS power share)."""
    if share_db >= -10:
        return "A clear"
    if share_db >= -20:
        return "B audible"
    return "C faint"


def gap_mask(words: list[dict], n: int, sr: int, pre_s: float = 0.2, post_s: float = 0.1,
             ramp_s: float = 0.02) -> np.ndarray:
    """1 between words, 0 inside, with short ramps so edges do not click.

    Whisper starts words late: on 10543 the four loudest "gap" events sat 0.1 to 0.2 s before a
    phrase's first word and were its breath and onset. So the guard is 0.2 s before a word, 0.1 s after.
    """
    m = np.ones(n, dtype=np.float32)
    for w in words:
        a, b = max(0, int((w["start"] - pre_s) * sr)), min(n, int((w["end"] + post_s) * sr))
        m[a:b] = 0.0
    k = max(1, int(ramp_s * sr))
    return ndi.uniform_filter1d(m, k)


def detect_gaps(gap_audio: np.ndarray, mix: np.ndarray, sr: int, min_share_db: float = -25.0) -> dict:
    """Spans between words where the gap track is a real share of the mix (no rolling floor: gaps are sparse)."""
    gm = aio.mono(gap_audio)
    lvl = aio.frame_rms_db(gm, S.N_FFT, S.HOP)
    mix_lvl = aio.frame_rms_db(aio.mono(mix), S.N_FFT, S.HOP)[: len(lvl)]
    share = lvl - mix_lvl
    hi = (share >= min_share_db) & (lvl > -60)
    lo = share >= min_share_db - 6
    lab, _ = ndi.label(lo)
    keep = set(np.unique(lab[hi & (lab > 0)]).tolist())
    spans = [(sl[0].start, sl[0].stop - 1) for k, sl in enumerate(ndi.find_objects(lab), start=1)
             if sl is not None and k in keep and sl[0].stop - sl[0].start >= 2]
    R = np.abs(S.stft(gm))
    flux = S.onset_flux(R, sr)
    peaks = np.where((flux[1:-1] > flux[:-2]) & (flux[1:-1] >= flux[2:]) & (flux[1:-1] > np.median(flux) * 3))[0] + 1
    t = S.frame_times(len(lvl), sr)
    return {"t": t, "level_dbfs": lvl, "spans": spans, "flux_peaks": peaks, "R": R}


def detect_tones(voice: np.ndarray, sr: int, fmin: float = 900.0, conc_min: float = 0.6,
                 min_len_s: float = 0.06, rel_db: float = -30.0) -> dict:
    """Non-speech TONES in the voice stem: one narrow partial (a whistle, a glide, a ding) above fmin.

    Speech spreads its energy over many harmonics; a whistle-like effect puts most of the 300 Hz to 8 kHz
    energy within +-2 bins (+-43 Hz) of one peak. Found on 10543: two rising glides ending near 1.57 kHz
    that the separator had filed under voice.
    """
    vm = aio.mono(voice)
    X = S.stft(vm)
    A = np.abs(X)
    f = S.freqs(sr)
    rows = np.where((f >= 300) & (f <= 8000))[0]
    P = A[rows] ** 2
    tot = P.sum(axis=0) + 1e-20
    pk = np.argmax(P, axis=0)
    cs = np.vstack([np.zeros((1, P.shape[1])), np.cumsum(P, axis=0)])
    cols = np.arange(P.shape[1])
    near = cs[np.minimum(pk + 3, len(rows)), cols] - cs[np.maximum(pk - 2, 0), cols]
    conc = near / tot
    f0 = f[rows][pk]
    ltot = 10 * np.log10(tot)
    m = (conc >= conc_min) & (f0 >= fmin) & (ltot > np.percentile(ltot, 90) + rel_db)
    m = ndi.binary_closing(m, np.ones(3))
    lab, _ = ndi.label(m)
    minlen = max(2, int(min_len_s * sr / S.HOP))
    spans, M = [], np.zeros_like(A)
    for sl in ndi.find_objects(lab):
        a, b = sl[0].start, sl[0].stop - 1
        if b - a + 1 < minlen:
            continue
        spans.append((a, b))
        for j in range(a, b + 1):
            r = rows[pk[j]]
            M[max(0, r - 3): r + 4, j] = 1.0
    tone = S.istft(X * M, len(vm))
    track = np.stack([tone, tone], axis=1).astype(np.float32)
    R = A * M
    lvl = aio.frame_rms_db(tone, S.N_FFT, S.HOP)
    flux = S.onset_flux(R, sr)
    peaks = np.where((flux[1:-1] > flux[:-2]) & (flux[1:-1] >= flux[2:]) & (flux[1:-1] > 0))[0] + 1
    pitch = {(a, b): (round(float(f0[a])), round(float(f0[b]))) for a, b in spans}
    return {"t": S.frame_times(len(lvl), sr), "level_dbfs": lvl, "spans": spans, "flux_peaks": peaks,
            "R": R, "track": track, "pitch": pitch}


def build(det: dict, track: np.ndarray, R: np.ndarray, music_mono: np.ndarray, mix: np.ndarray,
          voice: np.ndarray, sr: int, words: list[dict], cuts: list[float], found_in: str) -> list[dict]:
    t, lvl = det["t"], det["level_dbfs"]
    nfr = min(len(t), R.shape[1])
    f = S.freqs(sr)
    hop_s = S.HOP / sr
    mix_lvl = aio.frame_rms_db(aio.mono(mix), S.N_FFT, S.HOP)[:nfr]
    voice_m = aio.mono(voice)
    voice_lvl = aio.frame_rms_db(voice_m, S.N_FFT, S.HOP)[:nfr]
    music_lvl = aio.frame_rms_db(music_mono, S.N_FFT, S.HOP)[:nfr]
    tt = t[:nfr]
    in_word = V.word_mask(words, tt) if words else voice_lvl > np.percentile(voice_lvl, 60)
    word_ref = float(np.median(voice_lvl[in_word])) if in_word.any() else float(np.percentile(voice_lvl, 90))
    Vmag = np.abs(S.stft(voice_m))
    Mmag = np.abs(S.stft(music_mono))
    peaks = det["flux_peaks"]
    tr = aio.mono(track)
    band = (f >= 100) & (f <= 8000)
    out = []
    for a, b in det["spans"]:
        b = min(b, nfr - 1)
        if b < a:
            continue
        start, end = float(t[a]), float(t[b] + hop_s)
        inside = peaks[(peaks >= a - 2) & (peaks <= b)]
        onset = float(t[inside[0]]) if inside.size else start
        sub = [round(float(t[p]), 2) for p in inside[1:]] if inside.size > 1 else []
        k = a + int(np.argmax(lvl[a:b + 1]))
        level = float(lvl[k])
        loc = (tt >= onset - 3.0) & (tt <= onset + 3.0)
        local_med = float(np.median(lvl[:nfr][loc])) if loc.any() else -120.0
        share = level - float(mix_lvl[k])
        near = (tt >= onset - 2.0) & (tt <= onset + 2.0) & in_word
        vref = float(np.median(voice_lvl[near])) if near.sum() > 5 else word_ref
        mwin = (tt >= onset - 1.0) & (tt <= onset + 1.0)
        mus = float(aio.db(np.mean(10 ** (music_lvl[mwin] / 10)))) if mwin.any() else -120.0
        seg = tr[int(start * sr): int(end * sr) + 1]
        peak = float(20 * np.log10(np.max(np.abs(seg)) + 1e-12)) if seg.size else -120.0
        spec = (R[:, a:b + 1] ** 2).sum(axis=1)
        cen = float((f * spec).sum() / (spec.sum() + 1e-20))
        shares = {}
        for name, lo, hi in (("low<250", 0, 250), ("mid250-2k", 250, 2000), ("high2k-6k", 2000, 6000),
                             ("air>6k", 6000, 22050)):
            m = (f >= lo) & (f < hi)
            shares[name] = round(float(spec[m].sum() / (spec.sum() + 1e-20)), 2)
        vs = (Vmag[:, a:b + 1] ** 2).sum(axis=1)
        x, y = np.sqrt(spec[band]), np.sqrt(vs[band])
        sim = float(np.dot(x, y) / (np.linalg.norm(x) * np.linalg.norm(y) + 1e-20))
        ms = np.sqrt((Mmag[:, a:b + 1] ** 2).sum(axis=1))[band]
        msim = float(np.dot(x, ms) / (np.linalg.norm(x) * np.linalg.norm(ms) + 1e-20))
        # does the MUSIC track have this same time-frequency pattern? (leak, or music the separator
        # filed under voice). Pearson correlation over the event's loudest bins, frames a..b.
        Re, Me = R[:, a:b + 1], Mmag[:, a:b + 1]
        sel = Re > Re.max() * 10 ** (-30 / 20)
        mpc = float(np.corrcoef(Re[sel], Me[sel])[0, 1]) if sel.sum() > 8 and Me[sel].std() > 0 else 0.0
        ev = {
            "found_in": found_in,
            "start": round(start, 3), "end": round(end, 3), "length": round(end - start, 3),
            "onset": round(onset, 3), "sub_onsets": sub,
            "peak_dbfs": round(peak, 1), "level_dbfs": round(level, 1),
            "vs_voice_db": round(level - vref, 1), "vs_music_db": round(level - mus, 1),
            "share_of_mix_db": round(share, 1), "tier": tier(share),
            "above_local_median_db": round(level - local_med, 1),
            "centroid_hz": round(cen), "band_share": shares,
            "voice_spectrum_similarity": round(sim, 2),
            "music_spectrum_similarity": round(msim, 2),
            "music_pattern_corr": round(mpc, 2),
            "voice_active": bool(in_word[min(max(int(onset / hop_s), 0), nfr - 1)]),
            "word": V.word_at(words, onset) if words else {},
        }
        if det.get("pitch") and (a, b) in det["pitch"]:
            ev["tone_hz_start_end"] = det["pitch"][(a, b)]
        if cuts:
            d = np.array(cuts) - onset
            j = int(np.argmin(np.abs(d)))
            ev["nearest_cut"] = round(float(cuts[j]), 2)
            ev["onset_minus_cut_s"] = round(float(-d[j]), 2)
        out.append(ev)
    return out


HUMAN = {"Speech", "Breathing", "Gasp", "Sigh", "Sniff", "Cough", "Throat clearing", "Whispering",
         "Male speech, man speaking", "Female speech, woman speaking", "Child speech, kid speaking",
         "Narration, monologue", "Conversation", "Pant", "Wheeze", "Snort", "Humming", "Speech synthesizer"}


MUSIC_PATTERN_LEAK = 0.6  # provisional; see references/validation.md for the measured spread


def verdict(ev: dict) -> str:
    """Plain call on what an event most likely is.

    Only the voice call is automatic: AST's Speech score and the voice-shaped spectrum were the only
    read-outs that separated leaks from effects in testing. "Music leak" is NOT called automatically:
    on Video-66526 the 11 known impact hits scored AST P(Music) 0.27 to 0.57 and a music-spectrum
    similarity of 0.84 to 0.96, the same as the leaks. The `music_fit` field says how far to trust it.
    Between words the track IS the voice stem, so voice similarity is meaningless there; AST decides.
    """
    w = ev.get("ast_watch", {})
    speech = w.get("Speech", 0)
    # Only for sounds found in the VOICE stem: there a match with the music track means music the
    # separator filed under voice (10543: a glide inside "Numbers" itself, corr 0.97 and 1.00). In the
    # residual the same read-out also fired on 2 of 12 known impacts on 66526, so it is not used there.
    if ev["found_in"] != "residual" and ev.get("music_pattern_corr", 0) >= MUSIC_PATTERN_LEAK:
        return "music (same pattern in the music track)"
    if ev["found_in"] == "voice-stem tones":
        return "candidate effect (tone)"
    if ev["found_in"] == "word gaps":
        if speech >= 0.3 or ev.get("ast_top") in HUMAN:
            return "voice or breath"
    elif speech >= 0.5 or (ev["voice_spectrum_similarity"] >= 0.9 and ev["voice_active"]):
        return "voice leak"
    if ev.get("label_is_reject") and ev.get("label_score", 0) >= 0.3:
        return "leak (CLAP hears music or speech)"
    if str(ev.get("music_fit", "")).startswith("modelled") and w.get("Music", 0) >= 0.5:
        # no bed and no repeat of the loop here: the music model is weakest, so AST's music call counts
        # (a 9 s music-only clip, Video-62868, gave 22 "clear effects" that were all melody notes)
        return "probably music (no clean music model here, AST hears music)"
    return "candidate effect"


def music_fit(ev: dict, bed_windows: list[dict] | None) -> str:
    """How well the music was removed around this event: exact (bed matches sample for sample),
    approximate (bed matches only in level and spectrum), or modelled (no bed: repetition)."""
    if ev["found_in"] == "voice-stem tones":
        return "n/a (voice stem)"
    if not bed_windows:
        return "modelled by repetition: music leak possible"
    if "copies" in bed_windows[0]:  # self-bed: judge by the weakest of the copies used
        near = [min(abs(c) for c in w["corr"]) if w["copies"] >= 2 else 0.0
                for w in bed_windows if abs(w["t"] - ev["onset"]) <= 1.0]
    else:
        near = [abs(w["corr"]) for w in bed_windows if abs(w["t"] - ev["onset"]) <= 1.0]
    c = float(np.median(near)) if near else 0.0
    if c >= 0.95:
        return f"exact (bed corr {c:.2f})"
    if c == 0.0 and "copies" in bed_windows[0]:
        return "modelled by repetition: music leak possible"
    return f"approximate (bed corr {c:.2f}): music leak possible"


def add_tags(events: list[dict], tracks: dict, sr: int, log=print) -> dict:
    """CLAP and AST on each event's own audio (zero padded, level-normalised), then a verdict."""
    from . import tags as T
    if not events:
        return {}
    clips = []
    for ev in events:
        x = aio.mono(tracks[ev["found_in"]])  # residual, word gaps or voice-stem tones
        a = max(0, int((ev["start"] - 0.05) * sr))
        b = min(len(x), int((min(ev["end"], ev["start"] + 9.5) + 0.1) * sr))
        clip = x[a:b]
        peak = np.max(np.abs(clip)) + 1e-9 if clip.size else 1.0
        clips.append((clip / peak * 0.5).astype(np.float32))  # labels judge shape, not loudness
    log(f"  CLAP on {len(clips)} events")
    sc = T.clap_scores(clips, sr)
    log(f"  AST on {len(clips)} events")
    at = T.ast_top(clips, sr)
    for i, ev in enumerate(events):
        top = T.top_labels(sc, i, 3)
        ev["clap_top3"] = [{"label": l, "p": p} for l, p in top]
        ev["label"], ev["label_score"] = top[0]
        ev["label_is_reject"] = top[0][0] in T.REJECT_LABELS
        ev["ast_top3"] = [{"label": l, "p": p} for l, p in at[i]["top"]]
        ev["ast_top"] = at[i]["top"][0][0] if at[i]["top"] else ""
        ev["ast_watch"] = at[i]["watch"]
        ev["music_fit"] = music_fit(ev, tracks.get("_bed_windows"))
        ev["verdict"] = verdict(ev)
    return {"clap_model": T.CLAP_ID, "ast_model": T.AST_ID, "clap_labels": sc["labels"],
            "clap_prompt": T.PROMPT, "clap_padding": sc["padding"]}
