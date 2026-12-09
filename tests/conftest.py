"""Shared helpers. Every signal is generated here, so every expected answer is known exactly.

The tests run in a small environment (pytest, numpy, soundfile); the tool itself is called through
scripts/hear, which brings its own pinned environment. Nothing in tests/ is read by the skill.
"""
from __future__ import annotations

import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest
import soundfile as sf

ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

SR = 44100


def pytest_configure(config):
    config.addinivalue_line("markers", "models: needs the cached Whisper and source-separation models (slow)")


def ffmpeg(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-y", "-v", "error", *args],
                          capture_output=True, text=True, check=True)


def sine(seconds: float, level_dbfs: float, freq: float = 1000.0, silence: tuple = ()) -> np.ndarray:
    """Stereo float32 sine with the given peak level, and digital silence over each (start, end) pair."""
    t = np.arange(int(seconds * SR)) / SR
    y = (10 ** (level_dbfs / 20) * np.sin(2 * np.pi * freq * t)).astype(np.float32)
    for a, b in silence:
        y[int(round(a * SR)): int(round(b * SR))] = 0.0
    return np.stack([y, y], axis=1)


def write_wav(path: Path, y: np.ndarray) -> Path:
    sf.write(str(path), y, SR, subtype="FLOAT")
    return path


def reference_integrated_lufs(path: Path) -> float:
    """Integrated loudness read straight from ffmpeg's ebur128 summary, independent of hearlib."""
    r = subprocess.run(["ffmpeg", "-nostdin", "-nostats", "-hide_banner", "-i", str(path), "-filter_complex",
                        "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True)
    return float(re.search(r"Integrated loudness:\s*\n\s*I:\s*(-?[\d.]+)\s*LUFS", r.stderr).group(1))


def run_hear(src: Path, out: Path, *extra: str, cwd: Path | None = None) -> subprocess.CompletedProcess:
    # scripts/hear installs mlx-whisper, which needs Apple Silicon; there is nothing to run elsewhere.
    if sys.platform != "darwin":
        pytest.skip("scripts/hear needs macOS on Apple Silicon (MLX)")
    return subprocess.run([str(SCRIPTS / "hear"), str(src), "--out", str(out), *extra],
                          capture_output=True, text=True, cwd=cwd, timeout=1800)


@pytest.fixture(scope="session", autouse=True)
def need_ffmpeg():
    if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
        pytest.skip("ffmpeg and ffprobe are required", allow_module_level=False)
