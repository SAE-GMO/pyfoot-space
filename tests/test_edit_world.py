"""Welten mit der Maus bearbeiten, sichern und zuruecksetzen (A4c, A5b, A5c, H7).

Anlass (12.09.2026): Beim Sichern kamen nur **neue** Objekte an. Ein
geloeschtes Raumschiff in `Level0` stand nach dem Zuruecksetzen wieder da.
Die Messung fand dazu einen zweiten, schwereren Fehler: `Level1PowerUpRow`
verlor beim Sichern das PowerUp auf (0, 0) -- auch ganz ohne Aenderung.

Die Tests arbeiten in einem eigenen Prozess mit einer Kopie des
Schuelerpakets: Sichern schreibt in `levels/`, und das Projekt selbst soll
dabei unberuehrt bleiben.
"""

from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

from build_student_package import build_folder  # noqa: E402

PREAMBLE = textwrap.dedent(
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path.cwd()))

    from pyfoot import enable_ui, get_engine, set_world
    from levels import Level0, Level1PowerUpRow
    from space import PowerUp

    enable_ui()
    engine = get_engine()

    def inhalt():
        return sorted((type(a).__name__, a.x, a.y) for a in engine.world.objects())

    def sichern():
        engine.request_save()
        if engine.status.startswith("Achtung"):
            engine.request_save()
    """
)


@pytest.fixture
def package(tmp_path: Path) -> Path:
    return build_folder(tmp_path / "Space").target


def execute(package: Path, program: str) -> dict[str, str]:
    """Fuehrt das Programm im Paket aus und liefert seine `NAME wert`-Zeilen."""
    (package / "probe.py").write_text(PREAMBLE + textwrap.dedent(program), encoding="utf-8")
    environment = dict(os.environ)
    environment.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHONIOENCODING="utf-8")
    environment.pop("PYFOOT_UI", None)
    result = subprocess.run(
        [sys.executable, "probe.py"],
        cwd=package,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    assert result.returncode == 0, result.stderr
    return dict(
        line.split(" ", 1) for line in result.stdout.splitlines() if " " in line
    )


def test_deleted_spaceship_stays_deleted(package: Path) -> None:
    lines = execute(
        package,
        """
        set_world(Level0())
        mode = engine.edit_mode
        mode.enable()
        mode.select_at(*Level0.START)
        mode.remove_selected()
        mode.select_class(PowerUp)
        mode.place(3, 3)
        sichern()
        print("STATUS", engine.status)
        engine._perform_reset()
        print("INHALT", inhalt())
        """,
    )
    text = (package / "levels" / "level0.py").read_text(encoding="utf-8")

    assert lines["INHALT"] == "[('PowerUp', 3, 3)]"
    assert "NormalSpaceship vom Startfeld entfernt" in lines["STATUS"]
    assert "NormalSpaceship" not in text, "Weder Anweisung noch Einfuhr bleiben stehen."
    assert "from space import PowerUp" in text, "Der kurze Weg, wie von Hand geschrieben."


def test_saving_without_change_loses_nothing(package: Path) -> None:
    """Der Befund: Das PowerUp auf dem geerbten Startfeld (0, 0) verschwand."""
    lines = execute(
        package,
        """
        set_world(Level1PowerUpRow())
        vorher = inhalt()
        sichern()
        engine._perform_reset()
        print("GLEICH", inhalt() == vorher)
        print("ANZAHL", len(inhalt()))
        """,
    )

    assert lines["GLEICH"] == "True"
    assert lines["ANZAHL"] == "20"


def test_deleted_power_up_stays_deleted(package: Path) -> None:
    lines = execute(
        package,
        """
        set_world(Level1PowerUpRow())
        mode = engine.edit_mode
        mode.select_at(5, 0)
        mode.remove_selected()
        sichern()
        engine._perform_reset()
        print("DA", ("PowerUp", 5, 0) in inhalt())
        print("ANZAHL", len(inhalt()))
        """,
    )

    assert lines["DA"] == "False"
    assert lines["ANZAHL"] == "19"


def test_manual_world_edit_is_applied(package: Path) -> None:
    """H7 fuer Welten: Datei aendern, R -- ohne Neustart."""
    lines = execute(
        package,
        """
        set_world(Level1PowerUpRow())
        datei = Path("levels/level1_power_up_row.py")
        datei.write_text(
            datei.read_text(encoding="utf-8").replace("range(20)", "range(4)"),
            encoding="utf-8",
        )
        engine._perform_reset()
        print("ANZAHL", len(inhalt()))
        print("STATUS", engine.status)
        """,
    )

    assert lines["ANZAHL"] == "4"
    assert lines["STATUS"].startswith("Neu eingebunden: level1_power_up_row.py")


def test_manual_edit_is_reported_before_saving(package: Path) -> None:
    """A4c: Sichern wuerde die Aenderung sonst stillschweigend ueberschreiben."""
    lines = execute(
        package,
        """
        set_world(Level1PowerUpRow())
        datei = Path("levels/level1_power_up_row.py")
        datei.write_text(
            datei.read_text(encoding="utf-8").replace("range(20)", "range(4)"),
            encoding="utf-8",
        )
        engine.request_save()
        print("STATUS", engine.status)
        print("UNVERAENDERT", "range(4)" in datei.read_text(encoding="utf-8"))
        """,
    )

    assert "level1_power_up_row.py wurde von Hand geändert" in lines["STATUS"]
    assert lines["UNVERAENDERT"] == "True"
