"""scripts/hear must run its own hear.py, never one that happens to sit in the caller's folder."""
import json

from conftest import run_hear, sine, write_wav


def test_stray_hear_py_in_the_current_folder_does_not_run(tmp_path):
    marker = tmp_path / "STRAY_RAN"
    (tmp_path / "hear.py").write_text(f"open({str(marker)!r}, 'w').write('x')\nprint('STRAY')\n")
    wav = write_wav(tmp_path / "s.wav", sine(3.0, -20.0))
    r = run_hear(wav, tmp_path / "o", "--voice-stem", str(wav), "--music-stem", str(wav), "--no-asr", "--no-tags",
                 cwd=tmp_path)
    assert not marker.exists()
    assert "STRAY" not in r.stdout
    assert r.returncode == 0, r.stderr[-800:]
    assert (tmp_path / "o" / "REPORT.md").is_file()


def test_launcher_works_from_an_unrelated_folder(tmp_path):
    wav = write_wav(tmp_path / "s.wav", sine(3.0, -20.0))
    other = tmp_path / "elsewhere"
    other.mkdir()
    r = run_hear(wav, tmp_path / "o", "--voice-stem", str(wav), "--music-stem", str(wav), "--no-asr", "--no-tags",
                 cwd=other)
    assert r.returncode == 0, r.stderr[-800:]


def test_rerun_with_a_different_input_in_the_same_out_folder_does_not_reuse_the_old_file(tmp_path):
    # A stale --out folder once returned a 24 s report for a 20 s file: the decode and stems of the
    # earlier input were reused. Different input, same folder: the report must describe the new file.
    out = tmp_path / "o"
    first = write_wav(tmp_path / "first.wav", sine(6.0, -20.0))
    second = write_wav(tmp_path / "second.wav", sine(3.0, -20.0))
    flags = ("--voice-stem", None, "--music-stem", None, "--no-asr", "--no-tags")

    def run(wav):
        args = [str(wav) if x is None else x for x in flags]
        r = run_hear(wav, out, *args)
        assert r.returncode == 0, r.stderr[-800:]
        return r

    run(first)
    assert round(json.loads((out / "probe.json").read_text())["duration"]) == 6
    r = run(second)
    assert round(json.loads((out / "probe.json").read_text())["duration"]) == 3
    assert "different input file" in (r.stdout + r.stderr)
    assert json.loads((out / "source.json").read_text())["path"] == str(second.resolve())
    # report length follows the new file, not the old one
    cues = json.loads((out / "cues.json").read_text())
    dur = cues.get("duration") or cues.get("probe", {}).get("duration")
    if dur is not None:
        assert round(dur) == 3


def test_rerun_with_the_same_input_keeps_the_cached_files(tmp_path):
    out = tmp_path / "o"
    wav = write_wav(tmp_path / "s.wav", sine(3.0, -20.0))
    args = ("--voice-stem", str(wav), "--music-stem", str(wav), "--no-asr", "--no-tags")
    assert run_hear(wav, out, *args).returncode == 0
    r = run_hear(wav, out, *args)
    assert r.returncode == 0, r.stderr[-800:]
    assert "different input file" not in (r.stdout + r.stderr)
