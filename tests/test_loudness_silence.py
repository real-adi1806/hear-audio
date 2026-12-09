"""Loudness and silence against known signals."""
import numpy as np
import pytest

from conftest import reference_integrated_lufs, sine, write_wav

from hearlib import loudness as LD

# Tolerance for loudness against ffmpeg: both numbers come from the same ebur128 filter on the same
# samples, but the summary prints one decimal, so they can differ by rounding only: 0.05 LU.
LUFS_TOL = 0.05
# One analysis step: loudness is reported every 100 ms.
STEP = 0.1


@pytest.mark.parametrize("level", [-6.0, -20.0, -35.0])
def test_sine_loudness_equals_ffmpeg_ebur128(tmp_path, level):
    f = write_wav(tmp_path / "s.wav", sine(6.0, level))
    got = LD.ebur128(f)["integrated_lufs"]
    assert got == pytest.approx(reference_integrated_lufs(f), abs=LUFS_TOL)


def test_sine_loudness_close_to_the_textbook_value(tmp_path):
    # Stereo 1 kHz sine, peak -20 dBFS: each channel has mean square 0.005, summed -20.69 LUFS before
    # K-weighting, which adds about +0.7 dB at 1 kHz. Loose bound (0.5 LU) because this is hand arithmetic.
    f = write_wav(tmp_path / "s.wav", sine(6.0, -20.0))
    assert LD.ebur128(f)["integrated_lufs"] == pytest.approx(-20.0, abs=0.5)


def test_twenty_db_louder_reads_twenty_lu_louder(tmp_path):
    quiet = LD.ebur128(write_wav(tmp_path / "q.wav", sine(6.0, -40.0)))["integrated_lufs"]
    loud = LD.ebur128(write_wav(tmp_path / "l.wav", sine(6.0, -20.0)))["integrated_lufs"]
    assert loud - quiet == pytest.approx(20.0, abs=LUFS_TOL)


def test_true_peak_matches_the_sine_level(tmp_path):
    # a 1 kHz sine at 44.1 kHz is sampled densely enough that the true peak is the level itself, +-0.2 dB
    f = write_wav(tmp_path / "s.wav", sine(6.0, -12.0))
    assert LD.ebur128(f)["true_peak_dbfs"] == pytest.approx(-12.0, abs=0.2)


def test_silence_start_and_end_match_to_one_step(tmp_path):
    y = sine(10.0, -20.0, silence=[(2.5, 4.0), (8.0, 10.0)])  # the second silence runs to the end
    f = write_wav(tmp_path / "s.wav", y)
    found = LD.silences(f, 10.0)
    assert len(found) == 2
    for (a, b), (ea, eb) in zip(found, [(2.5, 4.0), (8.0, 10.0)]):
        assert abs(a - ea) <= STEP and abs(b - eb) <= STEP


def test_no_silence_reported_in_continuous_sound(tmp_path):
    f = write_wav(tmp_path / "s.wav", sine(5.0, -20.0))
    assert LD.silences(f, 5.0) == []


def test_silence_shorter_than_half_a_second_is_not_reported(tmp_path):
    f = write_wav(tmp_path / "s.wav", sine(5.0, -20.0, silence=[(2.0, 2.3)]))
    assert LD.silences(f, 5.0) == []


def test_digital_silence_stays_in_the_loudness_series(tmp_path):
    # regression: silent windows (ffmpeg prints nan or -inf) used to fall out of the series
    f = write_wav(tmp_path / "s.wav", sine(8.0, -20.0, silence=[(3.0, 5.0)]))
    d = LD.ebur128(f)
    t = np.array(d["t"])
    m = np.array(d["momentary_lufs"])
    assert len(t) == len(m) > 70, "series should have about one point per 100 ms"
    assert np.all(np.diff(t) < 0.15), "no gap in the time axis where the silence is"
    inside = m[(t > 3.6) & (t < 5.0)]
    assert inside.size and np.all(inside <= LD.SILENT_LUFS + 1e-6)


@pytest.mark.parametrize("word", ["nan", "-nan", "-inf"])
def test_frame_line_with_a_silent_window_is_parsed(word):
    # glibc (Linux) prints a negative NaN as "-nan"; macOS prints "nan". Both must stay in the series.
    line = f"[Parsed_ebur128_0 @ 0x1] t: 0.4  TARGET:-23 LUFS    M: {word} S: {word}     I:  -70.0 LUFS"
    hit = LD._FRAME.search(line)
    assert hit is not None
    assert LD._lufs(hit.group(2)) == LD.SILENT_LUFS and LD._lufs(hit.group(3)) == LD.SILENT_LUFS
