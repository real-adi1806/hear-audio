"""Voice vs non-voice stems: reuse given stems if present, else run HTDemucs (two-stem: vocals vs rest).

Non-voice is the separator's OWN music estimate (the given music stem, or HTDemucs drums+bass+other),
not mix minus voice. Measured on Video-10543: mix minus the BS-RoFormer voice stem leaves the narration's
lows (<250 Hz) and sibilants (>6 kHz) behind, so the residual sat 26 dB higher inside words than between
them; the music stem itself showed 6.7 dB. Mix minus voice is only used when no music stem exists, and
the energy neither stem holds (mix - voice - music) is reported as `sum_check_db`.
"""
from __future__ import annotations

import random
import re
from pathlib import Path

import numpy as np

from . import audio_io as aio

VOICE_WORDS = ("voice", "vocal", "vocals", "speech", "narration", "dialog")
REST_WORDS = ("music", "instrumental", "no_vocals", "accompaniment", "other", "rest", "bed")


def _score(name: str) -> int:
    """Prefer the stronger separator when several stem sets exist (BS-RoFormer beat Demucs on 10543)."""
    n = name.lower()
    return (3 if "roformer" in n else 0) + (2 if "mdx" in n else 0) + (1 if "htdemucs" in n else 0)


def find_stems(stems_dir: Path, stem_of: str) -> tuple[Path | None, Path | None]:
    """Find voice and non-voice stem files in stems_dir whose names start with the input's stem."""
    if not stems_dir or not stems_dir.is_dir():
        return None, None
    voice, rest = [], []
    for p in sorted(stems_dir.glob("*.wav")):
        name = p.name.lower()
        if not name.startswith(stem_of.lower()):
            continue
        tail = name[len(stem_of):]
        if any(re.search(rf"(^|[^a-z]){w}([^a-z]|$)", tail) for w in VOICE_WORDS):
            voice.append(p)
        elif any(w in tail for w in REST_WORDS) and "side-channel" not in tail and "approx" not in tail:
            rest.append(p)
    voice.sort(key=lambda p: -_score(p.name))
    rest.sort(key=lambda p: -_score(p.name))
    # keep the pair from the same separator when possible
    if voice and rest:
        best_v = voice[0]
        same = [r for r in rest if _score(r.name) == _score(best_v.name)]
        return best_v, (same[0] if same else rest[0])
    return (voice[0] if voice else None), (rest[0] if rest else None)


def run_htdemucs(mix: np.ndarray, sr: int, log=print) -> tuple[np.ndarray, np.ndarray]:
    """HTDemucs (vocals, drums+bass+other) for a [n, 2] mix at 44.1 kHz. Weights from the HF cache."""
    import torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model

    model = get_model("htdemucs")
    model.eval()
    # apply_model's shift trick picks a random offset (Python's random): two runs of the same file gave
    # stems 13 dB apart (non-voice, Reel A) and a different event list. Seeded, a run can be repeated.
    random.seed(0)
    torch.manual_seed(0)
    if model.samplerate != sr:
        raise RuntimeError(f"htdemucs expects {model.samplerate} Hz, got {sr}")
    wav = torch.from_numpy(mix.T.copy()).float()
    ref = wav.mean(0)
    mean, std = ref.mean(), ref.std() + 1e-8
    x = ((wav - mean) / std)[None]
    device = "mps" if torch.backends.mps.is_available() else "cpu"
    log(f"  htdemucs on {device} ({len(mix) / sr:.1f} s)")
    try:
        with torch.no_grad():
            out = apply_model(model, x, device=device, split=True, overlap=0.25, shifts=1, progress=False)
    except Exception as exc:  # MPS op gaps: fall back to CPU rather than fail
        log(f"  htdemucs on {device} failed ({exc!r}); retrying on cpu")
        with torch.no_grad():
            out = apply_model(model, x, device="cpu", split=True, overlap=0.25, shifts=1, progress=False)
    out = (out[0] * std + mean).cpu().numpy()
    iv = model.sources.index("vocals")
    vocals = out[iv].T
    rest = sum(out[i] for i in range(len(model.sources)) if i != iv).T
    return (np.ascontiguousarray(vocals.astype(np.float32)), np.ascontiguousarray(rest.astype(np.float32)))


def get_stems(mix: np.ndarray, sr: int, out_dir: Path, stem_of: str, stems_dir: Path | None,
              voice_path: Path | None, rest_path: Path | None, log=print) -> dict:
    """Return {'voice', 'nonvoice', 'source', 'sum_check_db'} and write both stems into out_dir/stems/."""
    n = len(mix)
    sdir = out_dir / "stems"
    cached_v, cached_r = sdir / "voice.wav", sdir / "nonvoice.wav"
    if not voice_path and not rest_path and stems_dir:
        voice_path, rest_path = find_stems(stems_dir, stem_of)
    info = {"source": None, "voice_file": None, "rest_file": None, "sum_check_db": None}

    if voice_path:
        voice = aio.fit_length(aio.load(voice_path, sr), n)
        info.update(source="given", voice_file=str(voice_path))
        nonvoice = mix - voice
        info["nonvoice_is"] = "mix minus voice stem (no music stem given)"
        if rest_path:
            rest = aio.fit_length(aio.load(rest_path, sr), n)
            info["rest_file"] = str(rest_path)
            err = aio.rms_db(voice + rest - mix) - aio.rms_db(mix)
            info["sum_check_db"] = round(err, 1)
            nonvoice = rest
            info["nonvoice_is"] = "given music stem"
            if err > -15.0:
                log(f"  WARNING: given stems do not sum to this mix ({err:.1f} dB vs mix): wrong file or shifted?")
    elif cached_v.exists() and cached_r.exists():
        voice, nonvoice = aio.fit_length(aio.load(cached_v, sr), n), aio.fit_length(aio.load(cached_r, sr), n)
        info.update(source="cached stems in out/stems (from an earlier run)", nonvoice_is="cached non-voice stem")
        return {"voice": voice, "nonvoice": nonvoice, **info}
    else:
        voice, nonvoice = run_htdemucs(mix, sr, log)
        voice, nonvoice = aio.fit_length(voice, n), aio.fit_length(nonvoice, n)
        info.update(source="htdemucs (vocals vs drums+bass+other), run here", nonvoice_is="htdemucs drums+bass+other")
        info["sum_check_db"] = round(aio.rms_db(voice + nonvoice - mix) - aio.rms_db(mix), 1)

    aio.save(cached_v, voice, sr)
    aio.save(cached_r, nonvoice, sr)
    return {"voice": voice, "nonvoice": nonvoice, **info}
