"""The same short signal as wav, mp3, m4a, mp4 (blank video) and mov, through the real tool."""
import json

import pytest

from conftest import ffmpeg, reference_integrated_lufs, run_hear, sine, write_wav

# Lossy codecs (mp3, aac) move the level a little and add encoder delay; the container formats that
# carry aac (mp4, mov, m4a) must agree with each other. Tolerance against the wav: 0.5 LU.
LOSSY_TOL = 0.5
CONTAINER_TOL = 0.1
FORMATS = ["wav", "mp3", "m4a", "mp4", "mov"]


@pytest.fixture(scope="module")
def clips(tmp_path_factory):
    d = tmp_path_factory.mktemp("clips")
    wav = write_wav(d / "clip.wav", sine(5.0, -20.0))
    ffmpeg("-i", str(wav), "-c:a", "libmp3lame", "-b:a", "192k", str(d / "clip.mp3"))
    ffmpeg("-i", str(wav), "-c:a", "aac", "-b:a", "192k", str(d / "clip.m4a"))
    for ext in ("mp4", "mov"):
        ffmpeg("-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=5", "-i", str(wav),
               "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
               str(d / f"clip.{ext}"))
    return d


@pytest.fixture(scope="module")
def runs(clips, tmp_path_factory):
    """Run scripts/hear once per format. The signal is its own voice and music stem, so no model is
    loaded; this exercises probing, decoding, loudness, silences, events, pictures and the report."""
    out = {}
    for ext in FORMATS:
        src = clips / f"clip.{ext}"
        o = tmp_path_factory.mktemp(f"out_{ext}")
        stem = clips / "clip.wav"
        r = run_hear(src, o, "--voice-stem", str(stem), "--music-stem", str(stem), "--no-asr", "--no-tags")
        out[ext] = (r, o)
    return out


@pytest.mark.parametrize("ext", FORMATS)
def test_format_runs_and_writes_a_report(runs, ext):
    r, o = runs[ext]
    assert r.returncode == 0, r.stderr[-800:] + r.stdout[-800:]
    assert "Traceback" not in r.stderr
    assert (o / "REPORT.md").is_file() and (o / "loudness.json").is_file()


@pytest.mark.parametrize("ext", FORMATS)
def test_format_mix_loudness_matches_ffmpeg_on_the_file_itself(runs, clips, ext):
    _, o = runs[ext]
    rows = {r["track"]: r for r in json.loads((o / "loudness.json").read_text())["summary"]}
    # decoded to 44.1 kHz stereo then measured, against ffmpeg on the original container
    assert rows["mix"]["integrated_lufs"] == pytest.approx(reference_integrated_lufs(clips / f"clip.{ext}"), abs=0.1)


@pytest.mark.parametrize("ext", FORMATS)
def test_format_loudness_agrees_with_the_wav(runs, ext):
    def mix(e):
        rows = json.loads((runs[e][1] / "loudness.json").read_text())["summary"]
        return next(r for r in rows if r["track"] == "mix")["integrated_lufs"]
    tol = {"wav": 0.0, "mp3": LOSSY_TOL, "m4a": LOSSY_TOL, "mp4": LOSSY_TOL, "mov": LOSSY_TOL}[ext]
    assert mix(ext) == pytest.approx(mix("wav"), abs=max(tol, 1e-6))


def test_mp4_and_mov_agree_with_each_other(runs):
    def mix(e):
        rows = json.loads((runs[e][1] / "loudness.json").read_text())["summary"]
        return next(r for r in rows if r["track"] == "mix")["integrated_lufs"]
    assert mix("mp4") == pytest.approx(mix("mov"), abs=CONTAINER_TOL)


def test_video_with_no_audio_track_fails_with_a_clear_message(clips, tmp_path):
    silent_video = tmp_path / "novideoaudio.mp4"
    ffmpeg("-f", "lavfi", "-i", "color=c=black:s=160x90:r=10:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           str(silent_video))
    r = run_hear(silent_video, tmp_path / "o")
    assert r.returncode != 0
    assert "Traceback" not in r.stderr
    assert "no audio stream" in r.stderr


def test_missing_file_fails_with_a_clear_message(tmp_path):
    r = run_hear(tmp_path / "nope.wav", tmp_path / "o")
    assert r.returncode != 0 and "Traceback" not in r.stderr and "no such file" in r.stderr


def test_unreadable_file_fails_with_a_clear_message(tmp_path):
    junk = tmp_path / "junk.wav"
    junk.write_bytes(b"this is not audio")
    r = run_hear(junk, tmp_path / "o")
    assert r.returncode != 0 and "Traceback" not in r.stderr and "hear:" in r.stderr
