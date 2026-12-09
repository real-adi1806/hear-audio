"""EBU R128 loudness over time with ffmpeg's ebur128 filter (momentary 400 ms, short-term 3 s, every 100 ms)."""
from __future__ import annotations

import re
import subprocess
from pathlib import Path

import numpy as np

from .audio_io import FFMPEG

# ffmpeg prints "nan" (float input) or "-inf" for a digitally silent window. The earlier pattern took
# digits only, so every silent stretch fell out of the series: on a narration with 0.6 s and 3.4 s of
# digital silence, both were missing from loudness.json and the plots drew a line straight across them.
_NUM = r"(-?[\d.]+|-?inf|-?nan)"  # glibc on Linux prints a negative NaN as "-nan"
_FRAME = re.compile(r"t:\s*([\d.]+)\s+TARGET:.*?M:\s*" + _NUM + r"\s+S:\s*" + _NUM)
_I = re.compile(r"Integrated loudness:\s*\n\s*I:\s*(-?[\d.]+)\s*LUFS")
_LRA = re.compile(r"Loudness range:\s*\n\s*LRA:\s*(-?[\d.]+)\s*LU")
_TP = re.compile(r"True peak:\s*\n\s*Peak:\s*(-?[\d.]+|-inf)\s*dBFS")
SILENT_LUFS = -120.0  # stands in for "nan" and "-inf": a digitally silent 400 ms (or 3 s) window


def _lufs(x: str) -> float:
    v = float(x)
    return SILENT_LUFS if (v != v or v < SILENT_LUFS) else v  # nan, -inf, or below the floor


def ebur128(path: Path, mono: bool = False) -> dict:
    """Run ffmpeg ebur128 on a file. Returns integrated, LRA, true peak and the 100 ms series.

    mono=True measures the average of the two channels as one channel. Every track here is stereo, and
    a mono source is copied to both channels at full level (so dBFS levels and peaks stay true); measured
    as stereo that copy reads 3.0 LU louder than the mono file itself, so a mono source is measured as mono.
    """
    chain = ("pan=mono|c0=0.5*c0+0.5*c1," if mono else "") + "ebur128=peak=true:framelog=info"
    proc = subprocess.run(
        [FFMPEG, "-nostdin", "-nostats", "-hide_banner", "-i", str(path), "-filter_complex",
         chain, "-f", "null", "-"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    log = proc.stderr
    t, m, s = [], [], []
    for mt in _FRAME.finditer(log):
        t.append(float(mt.group(1)))
        m.append(_lufs(mt.group(2)))
        s.append(_lufs(mt.group(3)))

    def grab(rx):
        hit = rx.search(log)
        if not hit:
            return None
        return None if hit.group(1) == "-inf" else float(hit.group(1))

    return {
        "integrated_lufs": grab(_I), "lra_lu": grab(_LRA), "true_peak_dbfs": grab(_TP),
        "t": t, "momentary_lufs": m, "short_term_lufs": s,
    }


_SIL_START = re.compile(r"silence_start:\s*(-?[\d.eE+-]+)")
_SIL_END = re.compile(r"silence_end:\s*([\d.]+)")


def silences(path: Path, duration: float, noise_db: float = -60.0, min_s: float = 0.5) -> list[list[float]]:
    """Stretches where the file stays under noise_db dBFS for min_s or longer (ffmpeg silencedetect)."""
    proc = subprocess.run(
        [FFMPEG, "-nostdin", "-nostats", "-hide_banner", "-i", str(path), "-af",
         f"silencedetect=noise={noise_db}dB:d={min_s}", "-f", "null", "-"],
        capture_output=True, text=True, stdin=subprocess.DEVNULL,
    )
    starts = [max(0.0, float(x)) for x in _SIL_START.findall(proc.stderr)]
    ends = [float(x) for x in _SIL_END.findall(proc.stderr)]
    ends += [duration] * (len(starts) - len(ends))  # a silence that runs to the end of the file
    return [[round(a, 2), round(b, 2)] for a, b in zip(starts, ends)]


def summary_row(name: str, d: dict) -> dict:
    """Compact numbers for the report: integrated, LRA, peak, and the spread of short-term loudness."""
    s = np.array(d["short_term_lufs"], dtype=float)
    s = s[s > -70]
    return {
        "track": name, "integrated_lufs": d["integrated_lufs"], "lra_lu": d["lra_lu"],
        "true_peak_dbfs": d["true_peak_dbfs"],
        "short_term_p10": round(float(np.percentile(s, 10)), 1) if s.size else None,
        "short_term_p90": round(float(np.percentile(s, 90)), 1) if s.size else None,
    }


def series_at(d: dict, kind: str, times: np.ndarray) -> np.ndarray:
    """Interpolate a loudness series (momentary or short_term) at given times."""
    t = np.array(d["t"], dtype=float)
    v = np.array(d[f"{kind}_lufs"], dtype=float)
    if t.size == 0:
        return np.full(len(times), -120.0)
    return np.interp(times, t, v)
