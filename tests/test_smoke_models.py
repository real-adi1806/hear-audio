"""End to end on a short generated clip with the real models (Whisper, HTDemucs, CLAP, AST).

Marked `models`: skip with -m "not models". Needs the models in the Hugging Face cache (about 3.2 GB).
"""
import json
import shutil
import subprocess

import pytest

from conftest import ffmpeg, run_hear

pytestmark = pytest.mark.models

# Every output the README's table lists.
EXPECTED_FILES = ["REPORT.md", "words.json", "transcript.txt", "voice.json", "loudness.json", "cues.json",
                  "overview.png", "contact_sheet.png"]


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    if not shutil.which("say"):
        pytest.skip("macOS `say` is needed to make a spoken test clip")
    d = tmp_path_factory.mktemp("smoke")
    subprocess.run(["say", "-o", str(d / "v.aiff"), "The quick brown fox jumps over the lazy dog."], check=True)
    ffmpeg("-i", str(d / "v.aiff"), "-f", "lavfi", "-i", "sine=f=220:d=6", "-filter_complex",
           "[1:a]volume=-30dB[m];[0:a]aresample=44100,apad=pad_dur=1[v];[v][m]amix=inputs=2:duration=shortest:normalize=0",
           "-ac", "2", str(d / "clip.wav"))
    return d / "clip.wav"


def test_end_to_end_exit_zero_and_every_listed_output_exists(clip, tmp_path):
    out = tmp_path / "out"
    r = run_hear(clip, out)
    assert r.returncode == 0, r.stderr[-1500:] + r.stdout[-1500:]
    for name in EXPECTED_FILES:
        assert (out / name).is_file(), f"missing {name}"
    assert (out / "strips").is_dir() and any((out / "strips").glob("*.png"))
    words = " ".join(w["w"].strip().lower() for w in json.loads((out / "words.json").read_text())["words"])
    assert "fox" in words
