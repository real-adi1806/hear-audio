"""The scored effect benchmark on its synthetic mixes (scripts/sfx_bench.py), plus the scoring rules.

The synthetic mixes need no models and no downloads: 30 s of generated music, the eight test effects at
known onsets, run on their true stems. Thresholds are the measured numbers in
references/sfx-bench-after.json with one event of slack each way, because FFT and NMF round slightly
differently on other machines; they are not stricter than measured. The real mixes (film, Chopin,
Egmont) need HTDemucs and Whisper, so they are not run here: `scripts/pyenv sfx_bench.py` runs them.
"""
import json

import pytest

from conftest import ROOT

pytest.importorskip("scipy")
pytest.importorskip("librosa")

import sfx_bench as B  # noqa: E402

AFTER = json.loads((ROOT / "references" / "sfx-bench-after.json").read_text())["mixes"]
SLACK = 1  # events


@pytest.fixture(scope="module")
def results():
    quiet = lambda *_: None  # noqa: E731
    return {name: B.run_synth(name, quiet) for name in B.MIXES if name.startswith("synth")}


@pytest.mark.parametrize("name", [n for n in B.MIXES if n.startswith("synth")])
def test_synthetic_mix_scores_at_least_as_well_as_measured(results, name):
    got, want = results[name], AFTER[name]
    assert got["hits"] >= want["hits"] - SLACK, got["missed"]
    assert got["false_alarms"] <= want["false_alarms"] + SLACK


def test_nmf_gate_cuts_false_alarms_on_music_with_no_effects():
    # synth-pop with no effects: every event is a false alarm. Measured 50 without the gate, 25 with it.
    from hearlib import effects as EF

    mix, truth, secs = B.synth_mix("synth-pop")
    res, _ = EF.music_residual(mix, B.SR, log=lambda *_: None)
    quiet = lambda *_: None  # noqa: E731
    without, _, _ = EF.find_events(res, mix, 0 * mix, B.SR, [], [], nmf_gate_db=None, log=quiet)
    with_gate, _, counts = EF.find_events(res, mix, 0 * mix, B.SR, [], [], log=quiet)
    assert len(without) >= 50 - SLACK
    assert len(with_gate) <= 25 + SLACK
    assert counts["nmf_gated"] == len(without) - len(with_gate)


def test_score_counts_hits_false_alarms_and_events_inside_an_effect():
    truth = [{"kind": "ticks", "onset": 10.0, "length": 1.6}, {"kind": "pop", "onset": 20.0, "length": 0.04}]
    events = [{"onset": 10.1}, {"onset": 10.5}, {"onset": 11.0}, {"onset": 20.2}, {"onset": 30.0}]
    s = B.score(events, truth, 60.0)
    # 10.1 hits the ticks; 10.5 and 11.0 are later ticks (neither); 20.2 is 200 ms late (a miss and a
    # false alarm); 30.0 is a false alarm
    assert s["hits"] == 1 and s["recall"] == 0.5
    assert s["false_alarms"] == 2 and s["false_alarms_per_min"] == 2.0
    assert s["precision"] == pytest.approx(1 / 3, abs=1e-3)
    assert s["missed"] == ["pop@20.0"]


def test_music_with_no_effects_has_no_recall_and_every_event_is_a_false_alarm():
    s = B.score([{"onset": 1.0}, {"onset": 2.0}], [], 30.0)
    assert s["recall"] is None and s["false_alarms"] == 2 and s["false_alarms_per_min"] == 4.0
