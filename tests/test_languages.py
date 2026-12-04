"""Texte auf Deutsch und Englisch: Space selbst und die Werkzeuge.

Die Sprache stellt der Editor ein und schreibt sie in `pyproject.toml`
(`[tool.pyfoot] language`). Space und die Werkzeuge lesen dieselbe Angabe.
"""

from __future__ import annotations

import string
import sys
from pathlib import Path

import pytest

from pyfoot import World, texts
from space import Asteroid, Spaceship, SpaceshipError

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import tool_language  # noqa: E402
from build_student_package import collect  # noqa: E402
from update_space import merge_settings, plan  # noqa: E402

SPACE_TEXTS = PROJECT_ROOT / "space" / "texts"


class Drifter(Spaceship):
    """Fliegt einmal vorwaerts."""

    __slots__ = ()

    def init(self) -> None:
        self.move()


def placeholders(template: str) -> set[str]:
    return {name for _, name, _, _ in string.Formatter().parse(template) if name}


def test_space_texts_are_registered() -> None:
    assert SPACE_TEXTS in texts._FOLDERS


def test_space_languages_match() -> None:
    import tomllib

    with (SPACE_TEXTS / "de.toml").open("rb") as file:
        german = tomllib.load(file)["space"]
    with (SPACE_TEXTS / "en.toml").open("rb") as file:
        english = tomllib.load(file)["space"]
    assert set(german) == set(english)
    for key in german:
        assert placeholders(german[key]) == placeholders(english[key]), key


def test_spaceship_message_in_english() -> None:
    world = World(3, 3)
    ship = Drifter()
    world.add_object(ship, 2, 1)
    texts.set_language("en")

    with pytest.raises(SpaceshipError, match=r"Drifter wanted to fly from \(2, 1\) to \(3, 1\)"):
        ship.move()


def test_spaceship_message_in_german() -> None:
    world = World(3, 3)
    world.add_object(Asteroid(), 1, 1)
    ship = Drifter()
    world.add_object(ship, 0, 1)

    with pytest.raises(SpaceshipError, match="aber dort liegt ein Asteroid"):
        ship.move()


# ----------------------------------------------------------------------
# Werkzeuge
# ----------------------------------------------------------------------


def read_language(tmp_path: Path, content: str) -> str:
    (tmp_path / "pyproject.toml").write_text(content, encoding="utf-8")
    tool_language._language = None
    return tool_language.language(str(tmp_path))


def test_tools_default_to_german(tmp_path: Path) -> None:
    assert read_language(tmp_path, '[project]\nname = "x"\n') == "de"


def test_tools_read_the_editor_setting(tmp_path: Path) -> None:
    content = '[project]\nname = "x"\n\n[tool.pyfoot]\nlanguage = "en"\n\n[tool.mypy]\n'
    assert read_language(tmp_path, content) == "en"


def test_tools_ignore_language_of_other_sections(tmp_path: Path) -> None:
    assert read_language(tmp_path, '[tool.other]\nlanguage = "en"\n') == "de"


def test_tool_text_follows_language() -> None:
    tool_language.set_language("en")
    assert tool_language.tr("Ja", "Yes") == "Yes"
    tool_language.set_language("de")
    assert tool_language.tr("Ja", "Yes") == "Ja"


def test_language_files_are_in_student_package() -> None:
    targets = {target for _, target in collect()}
    assert "tools/tool_language.py" in targets
    assert "space/texts/en.toml" in targets
    assert "pyfoot/texts/en.toml" in targets


# ----------------------------------------------------------------------
# Auffrischen: die eigene Spracheinstellung bleibt
# ----------------------------------------------------------------------

NEW = '[project]\nversion = "0.2.0"\n\n[tool.mypy]\nstrict = true\n'
OWN = '[project]\nversion = "0.1.0"\n\n[tool.mypy]\nstrict = true\n\n[tool.pyfoot]\nlanguage = "en"\n'


def test_new_settings_keep_own_language() -> None:
    merged = merge_settings(NEW, OWN)

    assert 'version = "0.2.0"' in merged
    assert merged.endswith('[tool.pyfoot]\nlanguage = "en"\n')


def test_own_language_replaces_the_shipped_one() -> None:
    new = NEW + '\n[tool.pyfoot]\nlanguage = "de"\n\n[tool.pytest]\n'

    merged = merge_settings(new, OWN)

    assert 'language = "en"' in merged
    assert 'language = "de"' not in merged
    assert merged.endswith("[tool.pytest]\n")


def test_without_own_setting_new_file_wins() -> None:
    assert merge_settings(NEW, NEW.replace("0.2.0", "0.1.0")) == NEW


def test_changed_settings_are_merged_not_set_aside(tmp_path: Path) -> None:
    (tmp_path / "pyproject.toml").write_text(OWN, encoding="utf-8")
    known = {"pyproject.toml": "hash of the shipped version"}

    changes = plan(tmp_path, {"pyproject.toml": NEW.encode()}, known)

    assert [change.kind for change in changes] == ["zusammengefuehrt"]
