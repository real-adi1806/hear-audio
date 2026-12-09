"""Words (mlx-whisper medium, word timestamps) and voice prosody: pace, pauses, pitch, loudness."""
from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from . import audio_io as aio

WHISPER = "mlx-community/whisper-medium-mlx"


def transcribe(wav: Path, out_dir: Path, language: str | None, log=print) -> dict:
    """Run Whisper medium with word timestamps; write words.json and transcript.txt."""
    import mlx_whisper

    log(f"  whisper medium on {wav.name}")
    res = mlx_whisper.transcribe(
        str(wav), path_or_hf_repo=WHISPER, word_timestamps=True, language=language,
        condition_on_previous_text=False, verbose=None,
    )
    words, segs = [], []
    for s in res.get("segments", []):
        ws = s.get("words", [])
        nsp = float(s.get("no_speech_prob", 0.0))
        mean_p = float(np.mean([w.get("probability", 0) for w in ws])) if ws else 0.0
        # Whisper invents "Thank you." over music: on a music-only clip that segment had no_speech 0.80 and
        # mean word probability 0.47, while real narration under music peaked at no_speech 0.56
        doubtful = nsp >= 0.7 and mean_p < 0.5
        segs.append({"start": round(s["start"], 3), "end": round(s["end"], 3), "text": s["text"].strip(),
                     "no_speech_prob": round(nsp, 3), "doubtful": doubtful})
        if doubtful:
            segs[-1]["doubtful_why"] = "Whisper no-speech score"
        for w in ws:
            words.append({"w": w["word"].strip(), "start": round(float(w["start"]), 3),
                          "end": round(float(w["end"]), 3), "prob": round(float(w.get("probability", 0)), 3),
                          "doubtful": doubtful, "seg": len(segs) - 1})
    data = {"model": WHISPER, "language": res.get("language"), "words": words, "segments": segs}
    write_words(out_dir, data)
    return data


def write_words(out_dir: Path, data: dict):
    """words.json, and transcript.txt with one line per segment (empty segments left out)."""
    (out_dir / "words.json").write_text(json.dumps(data, indent=1))
    lines = [f"[{s['start']:7.2f} to {s['end']:7.2f}] {s['text']}"
             + (f"   (doubtful: {s.get('doubtful_why', 'probably not speech')})" if s["doubtful"] else "")
             for s in data.get("segments", []) if s["text"].strip()]
    (out_dir / "transcript.txt").write_text(aio.no_dashes("\n".join(lines)) + "\n")


NO_VOICE_DB = -15.0
SILENT_DBFS = -60.0


def flag_no_voice(data: dict, voice: np.ndarray, mix: np.ndarray, sr: int, thr_db: float = NO_VOICE_DB) -> int:
    """Mark a segment doubtful when the voice stem holds almost none of the mix while it is "spoken".

    Whisper writes words over instrumental music, and its no-speech score misses most of them. Measured
    on 9 files: real speech and singing sat 0 to -8.2 dB (voice stem RMS minus mix RMS over the segment),
    the invented segments -18 to -59 dB (an instrumental song intro, a music-only stem, a song's
    instrumental break). So a segment under thr_db is doubtful, and so is one where the mix itself is
    under SILENT_DBFS (Whisper also writes words over a fade-out). A real voice more than 15 dB under the
    music would be marked too: it stays in words.json, flagged, and is left out of pace and pitch.
    Returns the number of segments newly marked.
    """
    v, m = aio.mono(voice), aio.mono(mix)
    segs = data.get("segments", [])
    new = 0
    for s in segs:
        if not s["text"].strip():
            continue
        # Whisper also squeezes invented lines into a few ms (5 words in 0.02 s on the film), so a short
        # segment is measured over a 0.3 s window around it
        mid, half = (s["start"] + s["end"]) / 2, max(0.15, (s["end"] - s["start"]) / 2)
        a, b = max(0, int((mid - half) * sr)), min(len(v), int((mid + half) * sr))
        mix_db = aio.rms_db(m[a:b]) if b > a else -120.0
        share = round(aio.rms_db(v[a:b]) - mix_db, 1) if b > a else None
        s["voice_share_db"] = share
        if s["doubtful"]:
            continue
        if mix_db < SILENT_DBFS:  # the share of near-silence means nothing: "I'm sorry" over a fade-out
            s["doubtful"], s["doubtful_why"] = True, f"silence (mix {mix_db:.0f} dBFS)"
            new += 1
        elif share is not None and share < thr_db:
            s["doubtful"], s["doubtful_why"] = True, f"no voice in the voice stem ({share} dB of the mix)"
            new += 1
    for w in data.get("words", []):
        i = w.get("seg")
        if i is None:  # words.json from an earlier version: find the segment by time
            i = next((k for k, s in enumerate(segs) if s["start"] - 0.05 <= w["start"] <= s["end"] + 0.05), None)
        if i is not None and segs[i]["doubtful"]:
            w["doubtful"] = True
    return new


def pace(words: list[dict], duration: float, win: float = 4.0, hop: float = 0.5) -> dict:
    """Words per second in a sliding window, overall words per minute, and the pauses between words."""
    if not words:
        return {"n_words": 0}
    starts = np.array([w["start"] for w in words])
    ends = np.array([w["end"] for w in words])
    centres = np.arange(0, duration + hop, hop)
    wps = [float(np.sum((starts >= c - win / 2) & (starts < c + win / 2)) / win) for c in centres]
    gaps = starts[1:] - ends[:-1]
    pauses = [{"after_word": words[i]["w"], "at": round(float(ends[i]), 2), "length": round(float(g), 2)}
              for i, g in enumerate(gaps) if g >= 0.12]
    speaking = float(ends[-1] - starts[0])
    plen = np.array([p["length"] for p in pauses]) if pauses else np.array([0.0])
    return {
        "n_words": len(words), "first_word": round(float(starts[0]), 2), "last_word_end": round(float(ends[-1]), 2),
        "words_per_minute": round(60.0 * len(words) / max(speaking, 1e-6), 1),
        "wps_window_s": win, "wps_t": [round(float(c), 2) for c in centres], "wps": [round(v, 2) for v in wps],
        "pauses_over_0.12s": len(pauses), "pauses_over_0.5s": int(np.sum(plen >= 0.5)),
        "pause_median_s": round(float(np.median(plen)), 2), "pause_p90_s": round(float(np.percentile(plen, 90)), 2),
        "longest_pauses": sorted(pauses, key=lambda p: -p["length"])[:8], "pauses": pauses,
    }


def word_mask(words: list[dict], times: np.ndarray, pad: float = 0.0) -> np.ndarray:
    """True where a time falls inside any word (optionally padded)."""
    m = np.zeros(len(times), dtype=bool)
    for w in words:
        m |= (times >= w["start"] - pad) & (times <= w["end"] + pad)
    return m


def pitch(voice: np.ndarray, sr: int, words: list[dict]) -> dict:
    """pYIN fundamental frequency on the voice stem, kept only inside spoken words."""
    import librosa

    y = librosa.resample(aio.mono(voice), orig_sr=sr, target_sr=16000)
    hop = 160
    f0, voiced, _ = librosa.pyin(y, fmin=60, fmax=600, sr=16000, frame_length=1024, hop_length=hop)
    t = np.arange(len(f0)) * hop / 16000
    keep = voiced & np.isfinite(f0)
    if words:
        keep &= word_mask(words, t)
    f = f0[keep]
    if f.size < 20:
        return {"voiced_frames": int(f.size)}
    p10, p50, p90 = np.percentile(f, [10, 50, 90])
    step = 10  # store a 10 Hz series (every 0.1 s) for plots
    series = [[round(float(t[i]), 2), (round(float(f0[i]), 1) if keep[i] else None)] for i in range(0, len(t), step)]
    return {
        "method": "librosa.pyin 60-600 Hz on the voice stem, word-covered voiced frames only",
        "voiced_frames": int(f.size), "median_hz": round(float(p50), 1),
        "p10_hz": round(float(p10), 1), "p90_hz": round(float(p90), 1),
        "range_semitones_p10_p90": round(float(12 * np.log2(p90 / p10)), 1),
        "series_t_hz": series,
    }


def word_levels(voice: np.ndarray, sr: int, words: list[dict]) -> dict:
    """RMS level of the voice inside each word (dBFS), and its spread."""
    x = aio.mono(voice)
    lv = []
    for w in words:
        a, b = int(w["start"] * sr), int(w["end"] * sr)
        if b > a:
            lv.append(aio.rms_db(x[a:b]))
    if not lv:
        return {}
    arr = np.array(lv)
    return {"word_rms_dbfs_median": round(float(np.median(arr)), 1),
            "word_rms_dbfs_p10": round(float(np.percentile(arr, 10)), 1),
            "word_rms_dbfs_p90": round(float(np.percentile(arr, 90)), 1)}


def word_at(words: list[dict], t: float) -> dict:
    """The word being spoken at time t (or the nearest one) plus a little context."""
    if not words:
        return {}
    starts = np.array([w["start"] for w in words])
    ends = np.array([w["end"] for w in words])
    inside = np.where((starts <= t) & (ends >= t))[0]
    i = int(inside[0]) if inside.size else int(np.argmin(np.minimum(np.abs(starts - t), np.abs(ends - t))))
    ctx = " ".join(w["w"] for w in words[max(0, i - 3): i + 4])
    return {"word": words[i]["w"], "word_start": words[i]["start"], "inside_word": bool(inside.size),
            "next_word_start_after": next((round(w["start"] - t, 2) for w in words if w["start"] >= t), None),
            "context": ctx}
