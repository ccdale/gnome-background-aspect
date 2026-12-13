from fractions import Fraction
from pathlib import Path

import pytest

from gnomebackground_aspect.config import Settings, load_settings, parse_ratio


def write_config(home: Path, text: str) -> None:
    (home / ".config").mkdir()
    (home / ".config/gnomebackground").write_text(text, encoding="utf-8")


def test_defaults_without_config(tmp_path: Path) -> None:
    assert load_settings(tmp_path) == Settings(
        tmp_path / "Pictures/gnomebackground", Fraction(16, 9), 0.01
    )


def test_reads_slideshow_and_aspect_sections(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("HOME", str(tmp_path))
    write_config(
        tmp_path,
        "[slideshow]\ndirectory = ~/walls\n[aspect]\nratio = 16:10\ntolerance = 0.05\n",
    )
    assert load_settings(tmp_path) == Settings(tmp_path / "walls", Fraction(8, 5), 0.05)


def test_aspect_section_is_optional(tmp_path: Path) -> None:
    write_config(tmp_path, "[slideshow]\ndirectory = /srv/walls\n")
    assert load_settings(tmp_path) == Settings(Path("/srv/walls"))


@pytest.mark.parametrize(
    "text",
    [
        "[slideshow]\ndirectory = walls\n",
        "[aspect]\nratio = 4/3\n",
        "[aspect]\nratio = 0:3\n",
        "[aspect]\ntolerance = 0.5\n",
        "[aspect]\ntolerance = -0.1\n",
        "[aspect]\ntolerance = nan\n",
    ],
)
def test_rejects_invalid_values(tmp_path: Path, text: str) -> None:
    write_config(tmp_path, text)
    with pytest.raises(ValueError):
        load_settings(tmp_path)


def test_parse_ratio_allows_spaces() -> None:
    assert parse_ratio(" 21 : 9 ") == Fraction(7, 3)
