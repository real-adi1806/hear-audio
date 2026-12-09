"""SKILL.md carries the stress-test fixes (8 Dec): own-folder path, out-of-scope list, no stale pins."""
import re
from pathlib import Path

TEXT = (Path(__file__).resolve().parent.parent / "SKILL.md").read_text()


def test_skill_does_not_pin_the_home_folder_install():
    assert not re.search(r"^S=~/\.claude", TEXT, re.M)
    assert "Base directory for this skill" in TEXT


def test_skill_has_the_out_of_scope_section():
    assert "## Out of scope" in TEXT
    for phrase in ("Naming a song", "How a speaker feels", "REPORT.md does not split left and right"):
        assert phrase in TEXT


def test_skill_traps_are_generic_and_the_path_check_is_gone():
    assert "hear --help | head -1" not in TEXT
    assert "10.40" not in TEXT
