"""Sound-effect track: what is left of the non-voice stem once the music is explained.

Two ways to explain the music:
- BED mode (a clean music bed aligned to the video is given): fit the bed to the non-voice stem in 1 s
  windows (lag search to a fraction of a sample, signed least-squares gain per channel, so a polarity
  flip or a slow speed drift is absorbed), then subtract. The spectral residual keeps only energy that
  BOTH the waveform fit and a magnitude fit fail to explain, which survives small phase errors.
- REPEAT mode (no bed): REPET-SIM. Each frame of the non-voice stem is explained by the median of its
  most similar frames at least 1 s away. Looped or repeating music is explained away; one-off sounds are
  not. A sound effect used many times can be partly explained away too: that is the known weakness.
"""
from __future__ import annotations

import numpy as np
import scipy.ndimage as ndi
import scipy.signal as ss

from . import audio_io as aio

N_FFT, HOP = 2048, 512
BAND_HZ = (40.0, 14000.0)  # low rumble and the AAC top end are mostly codec and separation noise


def stft(x: np.ndarray) -> np.ndarray:
    import librosa
    return librosa.stft(x.astype(np.float32), n_fft=N_FFT, hop_length=HOP, center=True)


def istft(X: np.ndarray, n: int) -> np.ndarray:
    import librosa
    return librosa.istft(X, hop_length=HOP, n_fft=N_FFT, length=n)


def freqs(sr: int) -> np.ndarray:
    return np.fft.rfftfreq(N_FFT, 1.0 / sr)


def frame_times(n_frames: int, sr: int) -> np.ndarray:
    return np.arange(n_frames) * HOP / sr


# ---------------------------------------------------------------- bed mode
def _global_lag(a: np.ndarray, b: np.ndarray, sr: int, max_s: float = 2.0) -> int:
    """Lag (samples) that best aligns bed b to signal a, searched within +-max_s, on |correlation|."""
    c = ss.correlate(a, b, mode="full", method="fft")
    mid = len(b) - 1
    L = int(max_s * sr)
    seg = c[mid - L: mid + L + 1]
    return int(np.argmax(np.abs(seg)) - L)


def _frac_shift(y: np.ndarray, delta: float) -> np.ndarray:
    """Delay a [n, ch] block by a fractional number of samples (FFT phase ramp)."""
    n = len(y)
    f = np.fft.rfftfreq(n)
    Y = np.fft.rfft(y, axis=0) * np.exp(-2j * np.pi * f * delta)[:, None]
    return np.fft.irfft(Y, n=n, axis=0)


def fit_bed(nonvoice: np.ndarray, bed: np.ndarray, sr: int, win_s: float = 1.0,
            local_ms: float = 15.0, log=print) -> tuple[np.ndarray, np.ndarray, list[dict], int]:
    """Gain- and lag-match the bed to the non-voice stem window by window.

    Returns (fitted, aligned, diag, global_lag): `fitted` carries the least-squares gains (best where the
    bed matches sample for sample); `aligned` carries only the lag and the polarity, for the magnitude fit
    (a least-squares gain shrinks towards zero wherever the waveform match is poor).
    """
    n = len(nonvoice)
    bed = aio.fit_length(bed, n)
    a, b = aio.mono(nonvoice), aio.mono(bed)
    g_lag = _global_lag(a, b, sr)
    log(f"  bed global lag {g_lag} samples ({1000 * g_lag / sr:.2f} ms)")
    W = int(win_s * sr)
    H = W // 2
    L = int(local_ms * sr / 1000)
    w = np.hanning(W + 1)[:-1]  # periodic: sums to 1 at 50 % overlap
    fitted = np.zeros_like(nonvoice, dtype=np.float64)
    aligned = np.zeros_like(nonvoice, dtype=np.float64)
    bpad = np.pad(bed.astype(np.float64), ((L + abs(g_lag) + W, L + abs(g_lag) + W), (0, 0)))
    off = L + abs(g_lag) + W
    diag = []
    for s in range(-H, n, H):
        lo, hi = max(s, 0), min(s + W, n)
        if hi - lo < W // 4:
            continue
        x = nonvoice[lo:hi].astype(np.float64)
        ext = bpad[off + lo - g_lag - L: off + hi - g_lag + L]
        xm, em = x.mean(1), ext.mean(1)
        c = ss.correlate(em, xm, mode="valid")
        cs = np.concatenate([[0.0], np.cumsum(em ** 2)])
        e = cs[len(xm):] - cs[: len(cs) - len(xm)]
        r = c / np.sqrt((np.dot(xm, xm) + 1e-12) * (e + 1e-12))
        k = int(np.argmax(np.abs(r)))
        delta = 0.0
        if 0 < k < len(r) - 1:  # parabolic peak on |r| for a sub-sample lag
            y0, y1, y2 = np.abs(r[k - 1]), np.abs(r[k]), np.abs(r[k + 1])
            den = y0 - 2 * y1 + y2
            delta = float(0.5 * (y0 - y2) / den) if den != 0 else 0.0
        seg = _frac_shift(ext, -delta)[k: k + len(xm)] if abs(delta) > 1e-3 else ext[k: k + len(xm)]
        gains = []
        for ch in range(x.shape[1]):
            yy = float(np.dot(seg[:, ch], seg[:, ch]))
            g = float(np.dot(x[:, ch], seg[:, ch]) / yy) if yy > 1e-9 else 0.0
            gains.append(float(np.clip(g, -4, 4)))
        ww = w[(lo - s):(hi - s)]
        fitted[lo:hi] += seg * np.array(gains)[None, :] * ww[:, None]
        aligned[lo:hi] += seg * (1.0 if r[k] >= 0 else -1.0) * ww[:, None]
        lag_ms = 1000 * (g_lag + L - k - delta) / sr  # + means the video is later than the bed
        diag.append({"t": round((lo + hi) / 2 / sr, 2), "lag_ms": round(lag_ms, 3),
                     "gain_l": round(gains[0], 3), "gain_r": round(gains[-1], 3),
                     "corr": round(float(r[k]), 3)})
    return fitted.astype(np.float32), aligned.astype(np.float32), diag, g_lag


MAG_BANDS_HZ = (40, 150, 400, 1000, 2500, 6000, 14000)


def magnitude_gain(magN: np.ndarray, magB: np.ndarray, sr: int, win_s: float = 1.0) -> np.ndarray:
    """Per band and per 1 s window, the median of |N| / |B| over bins where the bed is significant.

    Robust to a few loud outliers (a sound effect), and biased slightly high when voice bleed or effects
    add energy, which errs towards explaining more as music. Returns a gain per bin and frame.
    """
    f = freqs(sr)
    nf = magN.shape[1]
    W = max(2, int(win_s * sr / HOP))
    centres = np.arange(0, nf, W // 2)
    G = np.ones_like(magN)
    for lo, hi in zip(MAG_BANDS_HZ[:-1], MAG_BANDS_HZ[1:]):
        rows = np.where((f >= lo) & (f < hi))[0]
        if rows.size == 0:
            continue
        gs = []
        for c in centres:
            a, b = max(0, c - W // 2), min(nf, c + W // 2)
            bn, nn = magB[rows, a:b], magN[rows, a:b]
            sig = bn > np.percentile(bn, 50) + 1e-9
            gs.append(float(np.median(nn[sig] / bn[sig])) if sig.sum() > 10 else 0.0)
        G[rows, :] = np.interp(np.arange(nf), centres, np.array(gs))[None, :]
    return G


# ---------------------------------------------------------------- repeat mode
def repet_model(mag: np.ndarray, sr: int, k: int = 20, min_sep_s: float = 1.0, block: int = 400) -> np.ndarray:
    """REPET-SIM: per frame, the median magnitude of its k most similar frames at least min_sep_s away."""
    import librosa
    mel = librosa.feature.melspectrogram(S=mag ** 2, sr=sr, n_mels=64)
    feat = np.log1p(mel * 1e3).T.astype(np.float32)
    feat /= np.linalg.norm(feat, axis=1, keepdims=True) + 1e-9
    nf = feat.shape[0]
    sep = int(min_sep_s * sr / HOP)
    model = np.empty_like(mag)
    idx_all = np.arange(nf)
    for a in range(0, nf, block):
        b = min(a + block, nf)
        sim = feat[a:b] @ feat.T
        rows = np.arange(a, b)
        near = np.abs(rows[:, None] - idx_all[None, :]) < sep
        sim[near] = -np.inf
        kk = min(k, nf - 1)
        nn = np.argpartition(-sim, kk - 1, axis=1)[:, :kk]
        model[:, a:b] = np.median(mag[:, nn], axis=2)
    return model


# ---------------------------------------------------------------- self-bed: the music's own repeats
def _best_copies(a: np.ndarray, energy: np.ndarray, x: np.ndarray, lo: int, cand: list[int], W: int,
                 radius: int, exclude: int, sep: int, k: int, min_corr: float) -> list[tuple[int, float, float]]:
    """Refine coarse candidate offsets at the full rate: exact normalised correlation within +-radius
    samples, a parabolic sub-sample peak, then the k best at |corr| >= min_corr, sep samples apart."""
    ex2 = float(np.dot(x, x))
    refined = []
    for o in cand:
        a0, a1 = max(0, o - radius), min(len(energy) - 1, o + radius)
        cl = ss.correlate(a[a0: a1 + W], x, mode="valid")
        rl = cl / np.sqrt(ex2 * (energy[a0: a0 + len(cl)] + 1e-12))
        j = int(np.argmax(np.abs(rl)))
        oo = a0 + j
        if abs(oo - lo) < exclude or abs(rl[j]) < min_corr:
            continue
        delta = 0.0
        if 0 < j < len(rl) - 1:  # parabolic peak on |r| for a sub-sample lag
            y0, y1, y2 = abs(rl[j - 1]), abs(rl[j]), abs(rl[j + 1])
            den = y0 - 2 * y1 + y2
            delta = float(0.5 * (y0 - y2) / den) if den != 0 else 0.0
        refined.append((oo, delta, float(rl[j])))
    found = []
    for f in sorted(refined, key=lambda f: -abs(f[2])):
        if all(abs(f[0] - g[0]) >= sep for g in found):
            found.append(f)
        if len(found) == k:
            break
    return found


def self_copies(nonvoice: np.ndarray, sr: int, win_s: float = 1.0, k: int = 3, min_corr: float = 0.85,
                exclude_s: float = 2.0, decim: int = 8, coarse_min: float = 0.5, n_cand: int = 8,
                log=print) -> tuple[list[np.ndarray], list[dict]]:
    """Find, for every 1 s window, the k other places in the file where the same music plays.

    Looped beds (most of these reels) repeat sample for sample, so another pass of the loop is a clean
    music reference for this one. Returns k full-length "copy beds" (each window filled from its i-th
    best copy, lag to a fraction of a sample, signed least-squares gain) and per-window diagnostics.
    Windows without a copy of at least min_corr stay zero in every copy bed.

    Search: coarse to fine. Every window is first correlated against the whole file at 1/decim of the
    rate (one FFT of the file, reused), the n_cand best places at |corr| >= coarse_min are kept, and
    each is refined at the full rate within +-2*decim samples, where min_corr is applied. The earlier
    full-rate search did one file-length FFT correlation per window, so its time grew with the square of
    the length (a 5.4 minute film sat in this step for minutes). On a 98 s reel both searches returned
    the same copies (195 of 195 windows, 532 of 532 copy positions within 1 ms).
    """
    import scipy.fft as sfft

    n = len(nonvoice)
    a = aio.mono(nonvoice).astype(np.float64)
    W = int(win_s * sr)
    H = W // 2
    w = np.hanning(W + 1)[:-1]
    cs = np.concatenate([[0.0], np.cumsum(a ** 2)])
    energy = cs[W:] - cs[:-W]  # energy of a[o:o+W] for every offset o
    ac = ss.resample_poly(a, 1, decim)
    Wc = W // decim
    csc = np.concatenate([[0.0], np.cumsum(ac ** 2)])
    ec = csc[Wc:] - csc[:-Wc]
    nfft = sfft.next_fast_len(len(ac) + Wc)
    Ac = np.fft.rfft(ac, nfft)
    beds = [np.zeros_like(nonvoice, dtype=np.float64) for _ in range(k)]
    diag = []
    ex = int(exclude_s * sr)
    sep = int(0.5 * sr)
    for s in range(-H, n, H):
        lo, hi = max(s, 0), min(s + W, n)
        if hi - lo < W:  # edges: skip partial windows (left as zero = unexplained)
            continue
        x = a[lo:hi]
        if float(np.dot(x, x)) < 1e-10:
            continue
        xc = ac[lo // decim: lo // decim + Wc]
        c = np.fft.irfft(Ac * np.conj(np.fft.rfft(xc, nfft)), nfft)[: len(ec)]
        rc = np.abs(c / np.sqrt(float(np.dot(xc, xc)) * (ec + 1e-12) + 1e-30))
        rc[max(0, (lo - ex) // decim): (lo + ex) // decim] = 0.0
        cand = []
        for _ in range(n_cand):
            o = int(np.argmax(rc))
            if rc[o] < coarse_min:
                break
            cand.append(o * decim)
            rc[max(0, o - sep // decim): o + sep // decim] = 0.0
        found = _best_copies(a, energy, x, lo, cand, W, 2 * decim, ex, sep, k, min_corr)
        ww = w[(lo - s):(hi - s)]
        for i, (o, delta, corr) in enumerate(found):
            ext = nonvoice[max(0, o - 2): o + W + 2].astype(np.float64)
            seg = _frac_shift(ext, -delta)[2: 2 + W] if (o >= 2 and abs(delta) > 1e-3) else nonvoice[o:o + W].astype(np.float64)
            if len(seg) < W:
                continue
            xs = nonvoice[lo:hi].astype(np.float64)
            g = [float(np.clip(np.dot(xs[:, ch], seg[:, ch]) / (np.dot(seg[:, ch], seg[:, ch]) + 1e-12), -4, 4))
                 for ch in range(xs.shape[1])]
            beds[i][lo:hi] += seg * np.array(g)[None, :] * ww[:, None]
        diag.append({"t": round((lo + hi) / 2 / sr, 2), "copies": len(found),
                     "corr": [round(f[2], 3) for f in found],
                     "at_s": [round((f[0] + f[1]) / sr, 3) for f in found]})
    good = np.mean([d["copies"] >= 2 for d in diag]) if diag else 0.0
    log(f"  self-bed: {100 * good:.0f}% of windows have 2+ copies at |corr| >= {min_corr}")
    return [b.astype(np.float32) for b in beds], diag


# ---------------------------------------------------------------- residual and detection
def residual(nonvoice: np.ndarray, sr: int, bed_fitted: np.ndarray | None,
             bed_aligned: np.ndarray | None = None, copy_beds: list[np.ndarray] | None = None,
             copy_diag: list[dict] | None = None) -> dict:
    """Spectral residual of the non-voice stem that the music model cannot explain, plus the audio of it."""
    n = len(nonvoice)
    N = stft(aio.mono(nonvoice))
    magN = np.abs(N)
    if copy_beds is not None and bed_fitted is None:
        # self-bed: the residual is what NO copy of the loop explains (min over copies, so an effect
        # that sits in one copy cannot leave a ghost here); frames with fewer than 2 copies fall back
        # to repetition-by-similarity (REPET-SIM)
        Rk = [np.abs(N - stft(aio.mono(b))) for b in copy_beds]
        R = np.minimum.reduce(Rk) if len(Rk) > 1 else Rk[0]
        model = repet_model(magN, sr)
        Rsim = np.maximum(magN - model, 0.0)
        t = frame_times(N.shape[1], sr)
        ok = np.zeros(N.shape[1], dtype=bool)
        for d in copy_diag or []:
            if d["copies"] >= 2:
                ok |= np.abs(t - d["t"]) <= 0.25
        R = np.where(ok[None, :], R, Rsim)
        music_mag = np.maximum(magN - R, 0.0)
        method = (f"self-bed (the loop's own repeats; {100 * ok.mean():.0f}% of frames, "
                  "REPET-SIM elsewhere)")
    elif bed_fitted is not None:
        B = stft(aio.mono(bed_fitted))
        # Three explanations of the music; the residual is the energy NONE of them explains:
        # 1. waveform subtraction, exact where the bed matches sample for sample (Numbers on 10543);
        # 2. magnitude of the least-squares-fitted bed, which survives sub-sample phase error;
        # 3. magnitude of the aligned bed times a per-band median gain, for stretches where the waveform
        #    match is poor and the least-squares gain shrinks (No Surprises on 10543: |corr| 0.6 to 0.9).
        Rc = np.abs(N - B)
        R1 = np.maximum(magN - ndi.maximum_filter(np.abs(B), size=(3, 3)), 0.0)
        magU = np.abs(stft(aio.mono(bed_aligned if bed_aligned is not None else bed_fitted)))
        M = magnitude_gain(magN, magU, sr) * magU
        R2 = np.maximum(magN - ndi.maximum_filter(M, size=(3, 3)), 0.0)
        R = np.minimum(Rc, np.minimum(R1, R2))
        music_mag = None
        method = "bed"
    else:
        model = repet_model(magN, sr)
        R = np.maximum(magN - model, 0.0)
        music_mag = np.minimum(model, magN)
        method = "repeat (REPET-SIM)"
    f = freqs(sr)
    band = (f >= BAND_HZ[0]) & (f <= BAND_HZ[1])
    R[~band] = 0.0
    mask = np.clip(R / (magN + 1e-9), 0.0, 1.0)
    sfx = np.stack([istft(stft(nonvoice[:, ch]) * mask, n) for ch in range(nonvoice.shape[1])], axis=1)
    if music_mag is None:
        music = aio.mono(bed_fitted)
    else:
        music = istft(N * np.clip(music_mag / (magN + 1e-9), 0, 1), n)
    return {"R": R.astype(np.float32), "N": magN.astype(np.float32), "mask": mask.astype(np.float32),
            "sfx": sfx.astype(np.float32), "music_mono": music.astype(np.float32), "method": method}


NMF_RANK = 40
NMF_GATE_DB = -16.0  # the strictest gate that kept every hit on the tuning mixes of scripts/sfx_bench.py


def nmf_unexplained_db(mag: np.ndarray, sr: int, rank: int = NMF_RANK, iters: int = 200) -> np.ndarray:
    """Per frame, the share of the non-voice energy (40 Hz to 14 kHz) that a rank-40 NMF of the whole
    stem cannot explain, in dB: 0 means none of it is explained, -20 means 1% is left over.

    Music is built from a small set of sounds (notes, drum hits) that come back in new combinations;
    NMF learns them as parts and explains each frame as a sum of parts. REPET-SIM needs a whole frame
    to recur, so a new chord or melody note over a familiar beat is left over and became a false event.
    A one-off effect is not one of the parts, so it stays unexplained. Used as a gate only (no bed):
    on the benchmark's tuning mixes, rank 20 kept almost every false alarm and rank 80 also explained
    the effects (both measured; 40 was between)."""
    import warnings

    import librosa
    f = freqs(sr)
    band = (f >= BAND_HZ[0]) & (f <= BAND_HZ[1])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # sklearn's "did not converge" after max_iter: the fit is used as is
        W, H = librosa.decompose.decompose(mag, n_components=rank, beta_loss="kullback-leibler", solver="mu",
                                           max_iter=iters, random_state=0)
    left = np.maximum(mag - W @ H, 0.0)[band]
    return 10.0 * np.log10(((left ** 2).sum(axis=0) + 1e-20) / ((mag[band] ** 2).sum(axis=0) + 1e-20))


def onset_flux(R: np.ndarray, sr: int) -> np.ndarray:
    """Spectral flux of the residual (log magnitude, positive changes, 40 Hz to 14 kHz)."""
    L = np.log1p(1e3 * R)
    d = np.maximum(L[:, 1:] - L[:, :-1], 0.0).sum(axis=0)
    return np.concatenate([[0.0], d])


def detect(sfx_mono: np.ndarray, R: np.ndarray, sr: int, hi_db: float = 9.0, lo_db: float = 4.0,
           floor_win_s: float = 6.0, floor_pct: float = 20.0, abs_min_dbfs: float = -60.0,
           min_len_s: float = 0.03, merge_gap_s: float = 0.08) -> dict:
    """Find events: residual level above its own rolling floor (hysteresis), plus flux onsets inside each."""
    lvl = aio.frame_rms_db(sfx_mono, N_FFT, HOP)[: R.shape[1]]
    t = frame_times(len(lvl), sr)
    size = max(3, int(floor_win_s * sr / HOP) | 1)
    floor = ndi.percentile_filter(lvl, floor_pct, size=size, mode="nearest")
    hi = (lvl > floor + hi_db) & (lvl > abs_min_dbfs)
    lo = lvl > floor + lo_db
    lab, _ = ndi.label(lo)
    keep = set(np.unique(lab[hi & (lab > 0)]).tolist())
    spans = [(sl[0].start, sl[0].stop - 1) for k, sl in enumerate(ndi.find_objects(lab), start=1)
             if sl is not None and k in keep]
    merged = []
    gap = int(merge_gap_s * sr / HOP)
    for a, b in sorted(spans):
        if merged and a - merged[-1][1] <= gap:
            merged[-1] = (merged[-1][0], b)
        else:
            merged.append((a, b))
    minlen = max(1, int(min_len_s * sr / HOP))
    merged = [(a, b) for a, b in merged if b - a + 1 >= minlen]
    flux = onset_flux(R, sr)
    fl_thr = ndi.median_filter(flux, size=int(1.0 * sr / HOP) | 1) * 1.5 + 1e-6
    peaks, _ = ss.find_peaks(flux, height=fl_thr, distance=max(1, int(0.05 * sr / HOP)))
    return {"t": t, "level_dbfs": lvl, "floor_dbfs": floor, "spans": merged, "flux": flux, "flux_peaks": peaks}
