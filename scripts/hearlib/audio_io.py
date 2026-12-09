"""File probing, decoding and small audio helpers. Everything runs on 44.1 kHz float32 stereo."""
from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import numpy as np
import soundfile as sf

SR = 44100
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
FFPROBE = shutil.which("ffprobe") or "/opt/homebrew/bin/ffprobe"


def probe(path: Path) -> dict:
    """ffprobe facts: duration, audio and video stream details."""
    out = subprocess.run(
        [FFPROBE, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(path)],
        capture_output=True, text=True, check=True, stdin=subprocess.DEVNULL,
    )
    info = json.loads(out.stdout)
    fmt = info.get("format", {})
    facts = {"path": str(path), "duration": float(fmt.get("duration", 0) or 0), "has_video": False}
    for st in info.get("streams", []):
        if st.get("codec_type") == "audio" and "audio" not in facts:
            facts["audio"] = {
                "codec": st.get("codec_name"), "sample_rate": int(st.get("sample_rate", 0) or 0),
                "channels": st.get("channels"), "bit_rate": st.get("bit_rate"),
            }
        if st.get("codec_type") == "video" and st.get("disposition", {}).get("attached_pic", 0) == 0:
            facts["has_video"] = True
            facts["video"] = {
                "codec": st.get("codec_name"), "width": st.get("width"), "height": st.get("height"),
                "fps": st.get("avg_frame_rate"),
            }
    return facts


def channels(path: Path) -> int:
    """Channel count of the first audio stream (0 if there is none)."""
    out = subprocess.run([FFPROBE, "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                          "-of", "csv=p=0", str(path)], capture_output=True, text=True, stdin=subprocess.DEVNULL)
    try:
        return int(out.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return 0


def decode(path: Path, out_wav: Path, sr: int = SR) -> Path:
    """Decode any audio or video file to a float32 stereo wav at `sr`.

    Mono is copied to both channels at full level. ffmpeg's own upmix (-ac 2) puts it in each channel
    at -3 dB: the loudness stays right but the true peak and every dBFS level read 3.0 dB low
    (measured on a mono 48 kHz narration: true peak -3.6 instead of -0.6 dBTP).
    """
    out_wav.parent.mkdir(parents=True, exist_ok=True)
    mix = ["-af", "pan=stereo|c0=c0|c1=c0"] if channels(path) == 1 else ["-ac", "2"]
    subprocess.run(
        [FFMPEG, "-nostdin", "-y", "-v", "error", "-i", str(path), "-vn", *mix, "-ar", str(sr),
         "-c:a", "pcm_f32le", str(out_wav)],  # float: an injected or hot file may pass 0 dBFS
        check=True, stdin=subprocess.DEVNULL,
    )
    return out_wav


def load(path: Path, sr: int = SR) -> np.ndarray:
    """Load a wav as float32 [n, 2]. Resamples with ffmpeg if the rate differs."""
    info = sf.info(str(path))
    if info.samplerate != sr:
        tmp = Path(str(path) + f".{sr}.tmp.wav")
        decode(path, tmp, sr)
        y, _ = sf.read(str(tmp), dtype="float32", always_2d=True)
        tmp.unlink(missing_ok=True)
    else:
        y, _ = sf.read(str(path), dtype="float32", always_2d=True)
    if y.shape[1] == 1:
        y = np.repeat(y, 2, axis=1)
    return np.ascontiguousarray(y[:, :2])


def save(path: Path, y: np.ndarray, sr: int = SR, subtype: str = "PCM_16") -> Path:
    """16-bit by default (a 2 minute stereo stem is 21 MB, not 42); FLOAT when values may pass 1.0."""
    path.parent.mkdir(parents=True, exist_ok=True)
    data = y.astype(np.float32) if subtype == "FLOAT" else np.clip(y, -1.0, 1.0).astype(np.float32)
    sf.write(str(path), data, sr, subtype=subtype)
    return path


def fit_length(y: np.ndarray, n: int) -> np.ndarray:
    """Trim or zero-pad to n samples."""
    if len(y) >= n:
        return y[:n]
    pad = np.zeros((n - len(y), y.shape[1]), dtype=y.dtype)
    return np.concatenate([y, pad])


def db(x: float | np.ndarray, floor: float = 1e-12) -> np.ndarray:
    """Power ratio to dB."""
    return 10.0 * np.log10(np.maximum(x, floor))


def rms_db(y: np.ndarray) -> float:
    """RMS level in dBFS of a mono or stereo block."""
    if y.size == 0:
        return -120.0
    return float(db(np.mean(np.asarray(y, dtype=np.float64) ** 2)))


def frame_rms_db(y: np.ndarray, frame: int, hop: int) -> np.ndarray:
    """Per-frame RMS in dBFS of a mono signal (frames centred on k*hop)."""
    pad = frame // 2
    yp = np.pad(y.astype(np.float64), (pad, pad))
    n = 1 + (len(yp) - frame) // hop
    csum = np.concatenate([[0.0], np.cumsum(yp ** 2)])
    idx = np.arange(n) * hop
    power = (csum[idx + frame] - csum[idx]) / frame
    return db(power)


def mono(y: np.ndarray) -> np.ndarray:
    return y.mean(axis=1) if y.ndim == 2 else y


def no_dashes(text: str) -> str:
    """Plain punctuation in every file the tool writes: no em or en dashes."""
    return text.replace("\u2014", ", ").replace("\u2013", " to ")
