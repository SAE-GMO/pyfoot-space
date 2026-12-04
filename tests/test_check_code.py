"""Tests fuer die Typpruefung der Loesungsdateien."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import check_code  # noqa: E402

PROJECT = Path(__file__).resolve().parent.parent

FAULTY = """from levels import Level0
from space import Spaceship


class MyShip(Spaceship):
    def init(self):
        self.move("drei")
"""

ERROR_FREE = """from space import Spaceship


class MyShip(Spaceship):
    def init(self) -> None:
        self.move()
"""


def test_configuration_exists() -> None:
    assert check_code.CONFIG.is_file()


def test_configuration_checks_unannotated_bodies() -> None:
    """Ohne diese Einstellung findet die Pruefung bei Schuelercode nichts."""
    text = check_code.CONFIG.read_text(encoding="utf-8")
    assert "check_untyped_defs = True" in text
    # Annotationen sind bewusst keine Pflicht.
    assert "disallow_untyped_defs" not in text
    assert "strict = True" not in text


def test_errors_are_found(tmp_path: Path, monkeypatch: object) -> None:
    file = tmp_path / "aufgabe.py"
    file.write_text(FAULTY, encoding="utf-8")

    code, output = check_code.run_mypy([file])

    assert code != 0
    assert "incompatible type" in output.lower()


def test_error_free_file_reports_nothing(tmp_path: Path) -> None:
    file = tmp_path / "sauber.py"
    file.write_text(ERROR_FREE, encoding="utf-8")

    code, output = check_code.run_mypy([file])

    assert code == 0
    assert "no issues found" in output.lower()


def test_project_folders_are_skipped() -> None:
    """Nur Dateien unmittelbar im Projektordner gelten als Loesungen."""
    found = check_code.solution_files(PROJECT)
    names = {path.name for path in found}

    assert "main_space.py" in names
    # Nichts aus den Ordnern des Projekts selbst
    assert all(path.parent == PROJECT for path in found)
    assert "spaceship.py" not in names


def test_return_code_is_always_zero(tmp_path: Path, capsys: object) -> None:
    """Die Pruefung ist ein Hinweis, kein Verbot -- sie blockiert nie."""
    file = tmp_path / "kaputt.py"
    file.write_text(FAULTY, encoding="utf-8")

    assert check_code.main([str(file)]) == 0


def test_missing_file_does_not_abort() -> None:
    assert check_code.main(["gibt_es_nicht_98765.py"]) == 0
