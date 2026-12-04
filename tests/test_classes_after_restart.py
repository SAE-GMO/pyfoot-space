"""Angelegte und geloeschte Klassen ueberstehen einen Neustart (Anforderung B4f).

Befund vom 12.09.2026, nachgemessen an einer Kopie des Schuelerpakets:

- Ein in der Oberflaeche angelegtes Raumschiff stand sofort im Klassenbaum,
  fehlte aber nach dem Neustart: `ships/__init__.py` band es nicht ein.
- Nach dem Loeschen von `Level7Grid` **startete der Editor nicht mehr**:
  `levels/__init__.py` band die umbenannte Datei weiter ein.

Jeder Test arbeitet in einer frischen Paketkopie; ein "Neustart" ist ein
eigener Prozess, der die Klassen so einliest wie `main_editor.py`.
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


@pytest.fixture
def package(tmp_path: Path) -> Path:
    return build_folder(tmp_path / "Space").target


def start(package: Path, program: str) -> subprocess.CompletedProcess[str]:
    """Startet einen eigenen Prozess im Paketordner -- ohne Fenster."""
    (package / "probe.py").write_text(
        "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path.cwd()))\n"
        + textwrap.dedent(program),
        encoding="utf-8",
    )
    environment = dict(os.environ)
    environment.update(SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", PYTHONIOENCODING="utf-8")
    environment.pop("PYFOOT_UI", None)
    return subprocess.run(
        [sys.executable, "probe.py"],
        cwd=package,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


RESTART = """
from pyfoot import enable_ui, set_world
from pyfoot.editor.sidebar import class_tree
from levels import Level0

enable_ui()
set_world(Level0())
print("KLASSEN", " ".join(sorted(row.cls.__name__ for row in class_tree())))
"""


def classes_after_restart(package: Path) -> list[str]:
    result = start(package, RESTART)
    assert result.returncode == 0, result.stderr
    line = [z for z in result.stdout.splitlines() if z.startswith("KLASSEN ")][0]
    return line.split()[1:]


def test_created_classes_survive_restart(package: Path) -> None:
    result = start(
        package,
        """
        from pyfoot import enable_ui, get_engine, set_world
        from levels import Level0
        from space import Spaceship, StartWorld

        enable_ui()
        set_world(Level0())
        engine = get_engine()
        engine.create_subclass(Spaceship, "ProbeShip")
        print("STATUS", engine.status)
        engine.create_subclass(StartWorld, "ProbeLevel")
        """,
    )
    assert result.returncode == 0, result.stderr
    assert "in ships/__init__.py eingetragen" in result.stdout

    classes = classes_after_restart(package)

    assert "ProbeShip" in classes
    assert "ProbeLevel" in classes


def test_subclass_of_own_spaceship_survives_restart(package: Path) -> None:
    """Befund vom 18.09.2026: `AlphaShip(NormalSpaceship)` legte den Start lahm.

    Die neue Datei schreibt `from ships import NormalSpaceship`. Stand ihre
    Einfuhr in `ships/__init__.py` alphabetisch **vor** der von
    `normal_spaceship`, gab es diesen Namen dort noch nicht:
    `ImportError: cannot import name 'NormalSpaceship' from partially
    initialized module 'ships'`.
    """
    result = start(
        package,
        """
        from pyfoot import enable_ui, get_engine, set_world
        from levels import Level0
        from ships import NormalSpaceship

        enable_ui()
        set_world(Level0())
        get_engine().create_subclass(NormalSpaceship, "AlphaShip")
        """,
    )
    assert result.returncode == 0, result.stderr

    text = (package / "ships" / "__init__.py").read_text(encoding="utf-8")
    assert text.index("from .normal_spaceship import") < text.index("from .alpha_ship import")
    assert text.index('"NormalSpaceship"') < text.index('"AlphaShip"')
    assert "AlphaShip" in classes_after_restart(package)


def test_editor_still_starts_after_deleting(package: Path) -> None:
    result = start(
        package,
        """
        from pyfoot import enable_ui, get_engine, set_world
        from levels import Level0, Level7Grid

        enable_ui()
        set_world(Level0())
        engine = get_engine()
        engine.delete_class(Level7Grid)
        engine.delete_class(Level7Grid)
        print("STATUS", engine.status)
        """,
    )
    assert result.returncode == 0, result.stderr
    assert "Level7Grid entfernt" in result.stdout

    classes = classes_after_restart(package)

    assert "Level7Grid" not in classes
    assert "Level6ForLoop" in classes


def test_package_files_pass_type_check(package: Path) -> None:
    """Die Eintraege muessen so aussehen, wie sie von Hand geschrieben wuerden."""
    result = start(
        package,
        """
        from pyfoot import enable_ui, get_engine, set_world
        from levels import Level0
        from space import Spaceship

        enable_ui()
        set_world(Level0())
        get_engine().create_subclass(Spaceship, "ProbeShip")
        """,
    )
    assert result.returncode == 0, result.stderr

    check = subprocess.run(
        # Geprueft werden nur die Schuelerordner; die Bibliothek hat ihre
        # eigene, projektbezogene Pruefung (`check_project.py`).
        [sys.executable, "-m", "mypy", "--strict", "--follow-imports=silent", "ships", "levels"],
        cwd=package,
        capture_output=True,
        text=True,
        timeout=300,
    )
    assert check.returncode == 0, check.stdout
    text = (package / "ships" / "__init__.py").read_text(encoding="utf-8")
    assert "from .probe_ship import ProbeShip\n" in text
    assert '    "ProbeShip",\n' in text
