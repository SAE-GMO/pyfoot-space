"""Prueft das Paket, das die Schueler:innen bekommen.

Editor-Anforderungsdokument E12. Der Anlass war handfest: Die
**Musterloesungen** der Hausaufgaben standen frueher in diesem Projekt, und wer
den Projektordner unveraendert hochlud, lieferte sie mit. Heute liegen sie im
privaten Projekt pyfoot-course.

Diese Tests bleiben das Sicherheitsnetz dafuer. Sie bauen das Paket in einen
Testordner und sehen nach, was drin ist.
"""

from __future__ import annotations

import ast
import re
import sys
import zipfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

from build_student_package import (  # noqa: E402
    FOLDERS,
    PYCHARM_FILES,
    TOOLS,
    build_folder,
    build_zip,
    collect,
    missing_tools,
    package_version,
)

#: Namen, die im Paket nichts zu suchen haben: die Klassen der
#: Musterloesungen (heute in pyfoot-course, `tests/solutions/`).
SOLUTIONS = [
    "WaveShip",
    "SquareShip",
    "ChainShip",
    "RowHarvester",
    "FigureEightShip",
    "NormalSpaceshipSolution",
    "EightFigure",
    "WaveLineFigure",
    "MoveShipSolution",
    "SquareFigure",
    "ChainFigure",
    "ScoutShipSolution",
    "LoopScoutSolution",
    "FieldScoutSolution",
    "CountingScoutSolution",
]


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """Baut das Paket als Ordner in einen Testordner."""
    return build_folder(tmp_path / "Space").target


# ----------------------------------------------------------------------
# Was nicht mitgehen darf
# ----------------------------------------------------------------------


def test_solutions_stay_out(package: Path) -> None:
    """Der Grund, aus dem es dieses Werkzeug gibt."""
    found: list[str] = []
    for file in package.rglob("*.py"):
        text = file.read_text(encoding="utf-8")
        for name in SOLUTIONS:
            if name in text:
                found.append(f"{file.name}: {name}")

    assert not found, "Loesungen im Schuelerpaket: " + ", ".join(found)


def test_tests_folder_is_missing(package: Path) -> None:
    assert not (package / "tests").exists()


def test_teacher_tools_are_missing(package: Path) -> None:
    for name in ("check_project.py", "get_pyfoot.py", "build_student_package.py"):
        assert not (package / "tools" / name).exists(), name


def test_no_intermediate_state_is_included(package: Path) -> None:
    """Zwischenordner und Sicherungskopien gehoeren niemandem sonst."""
    for file in package.rglob("*"):
        assert "__pycache__" not in file.parts, file
        assert file.suffix not in (".pyc", ".bak", ".tmp"), file


def test_packing_follows_an_allow_list() -> None:
    """Eine spaeter hinzugefuegte Datei der Lehrkraft darf nicht mitgehen."""
    targets = {target for _, target in collect()}

    for target in targets:
        top_level = target.split("/")[0]
        assert (top_level in FOLDERS or top_level == "tools" or "/" not in target
                or target in PYCHARM_FILES), target
    for target in targets:
        if target.startswith("tools/"):
            assert Path(target).name in TOOLS, target


# ----------------------------------------------------------------------
# Was drin sein muss
# ----------------------------------------------------------------------


def test_everything_needed_for_work_is_included(package: Path) -> None:
    for name in ("pyfoot", "space", "ships", "levels"):
        assert (package / name).is_dir(), name
    for name in ("main_space.py", "main_editor.py"):
        assert (package / name).is_file(), name


def test_student_tools_are_included(package: Path) -> None:
    """Die Anleitung verweist auf sie -- ohne waere sie falsch."""
    for name in TOOLS:
        assert (package / "tools" / name).is_file(), name


def test_manifest_is_included(package: Path) -> None:
    """Ohne ihn wuesste `update_space.py` nicht, woran gearbeitet wurde."""
    import json

    content = json.loads((package / "tools" / "paket.json").read_text(encoding="utf-8"))

    assert content["version"]
    assert content["dateien"]["main_space.py"]
    assert "tools/paket.json" not in content["dateien"]


def test_version_is_named_like_tag(package: Path) -> None:
    """Aus `version = "0.1.2"` wird `v0.1.2` -- wie der Tag auf GitHub.

    Nur dann erkennt `update_space.py` nach dem Entpacken einer `Space.zip`,
    dass die neueste Version schon da ist.
    """
    import json
    import tomllib

    with (PROJECT_ROOT / "pyproject.toml").open("rb") as file:
        version = tomllib.load(file)["project"]["version"]
    content = json.loads((package / "tools" / "paket.json").read_text(encoding="utf-8"))

    assert content["version"] == f"v{version}"


def test_without_version_time_is_used(tmp_path: Path) -> None:
    """Ein Projekt ohne lesbare `pyproject.toml` bekommt trotzdem eine Version."""
    assert package_version(tmp_path)[:2] == "20"


def test_manifest_matches_package(package: Path) -> None:
    """Jede Pruefsumme muss zu der Datei passen, die daneben liegt."""
    import json

    sys.path.insert(0, str(PROJECT_ROOT / "tools"))
    from update_space import file_hash

    content = json.loads((package / "tools" / "paket.json").read_text(encoding="utf-8"))
    wrong = [
        target
        for target, checksum in content["dateien"].items()
        if file_hash(package / target) != checksum
    ]

    assert wrong == []


def test_license_notices_are_included(package: Path) -> None:
    """MIT verlangt den Hinweis in jeder Kopie: fuer Space und fuer PyFoot."""
    assert (package / "LICENSE").is_file()
    assert (package / "pyfoot" / "LICENSE").is_file()
    assert (package / "docs" / "LICENSE.md").is_file()


def test_guides_are_included(package: Path) -> None:
    """`check_environment.py` verweist auf die Installationsanleitungen."""
    for name in ("ANLEITUNG", "SUPPORT_PYTHON", "SUPPORT_VSCODE", "SUPPORT_VSCODE_PORTABLE"):
        assert (package / "docs" / f"{name}.md").is_file(), name
        assert (package / "docs" / f"{name}.pdf").is_file(), name


def test_start_ship_is_included(package: Path) -> None:
    assert (package / "ships" / "normal_spaceship.py").is_file()


def test_images_are_included(package: Path) -> None:
    images = list((package / "space" / "assets" / "images").glob("*.png"))

    assert len(images) >= 4


def test_editor_settings_are_included(package: Path) -> None:
    """`typeCheckingMode: basic` liefert die Typwarnungen im Editor."""
    settings = package / ".vscode" / "settings.json"

    assert settings.is_file()
    assert "typeCheckingMode" in settings.read_text(encoding="utf-8")


# ----------------------------------------------------------------------
# Ist das Paket brauchbar?
# ----------------------------------------------------------------------


def test_every_file_in_package_compiles(package: Path) -> None:
    for file in sorted(package.rglob("*.py")):
        source = file.read_text(encoding="utf-8")
        ast.parse(source, filename=str(file))


def test_no_reference_is_dangling(package: Path) -> None:
    """Kein Startskript darf eine Datei nennen, die nicht mitgekommen ist."""
    for name in ("main_space.py", "main_editor.py"):
        text = (package / name).read_text(encoding="utf-8")
        for line in text.splitlines():
            if "tools\\" in line:
                tool = line.split("tools\\")[1].split()[0].strip("`\"' ")
                assert (package / "tools" / tool).is_file(), tool


# ----------------------------------------------------------------------
# Das ZIP
# ----------------------------------------------------------------------


def test_zip_has_no_top_folder(tmp_path: Path) -> None:
    """Befund vom 06.11.2026: *Alle extrahieren* legt den Ordner selbst an.

    Mit eigenem obersten Ordner entstand `Space\\Space\\space`. Schob man den
    mittleren Ordner nach oben, hiess `space` danach `Space` -- und Python fand
    das Paket nicht mehr.
    """
    target = build_zip(tmp_path / "Space.zip").target

    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()

    assert names, "Das Archiv ist leer."
    assert "main_space.py" in names
    assert "space/__init__.py" in names
    assert not any(name.startswith("Space/") for name in names)


def test_zip_contains_same_files(tmp_path: Path) -> None:
    folder = build_folder(tmp_path / "als_ordner").target
    archive_path = build_zip(tmp_path / "Space.zip").target

    with zipfile.ZipFile(archive_path) as archive:
        in_archive = set(archive.namelist())
    in_folder = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}

    assert in_archive == in_folder


def test_report_names_what_was_skipped(tmp_path: Path) -> None:
    report = build_zip(tmp_path / "Space.zip")

    assert report.files > 20
    assert "check_project.py" in report.skipped_tools
    assert "Space.zip" in report.summary()


def test_second_run_overwrites(tmp_path: Path) -> None:
    """Die Lehrkraft baut das Paket mehrfach -- das darf nicht scheitern."""
    build_folder(tmp_path / "Space")
    (tmp_path / "Space" / "alt.txt").write_text("veraltet", encoding="utf-8")

    build_folder(tmp_path / "Space")

    assert not (tmp_path / "Space" / "alt.txt").exists()


def test_list_of_skipped_tools_is_correct() -> None:
    skipped = missing_tools()

    assert "check_project.py" in skipped
    assert "check_environment.py" not in skipped


def test_pycharm_run_configurations_are_included(package: Path) -> None:
    """Damit in PyCharm oben rechts 'Editor' und 'Raumschiff' zur Wahl stehen."""
    for name in ("Editor", "Raumschiff"):
        assert (package / ".run" / f"{name}.run.xml").is_file(), name


def test_pycharm_gets_python_only_by_name(package: Path) -> None:
    """`.idea/` nennt den Interpreter nur beim Namen, nie mit Pfad -- der Pfad ist
    auf jedem Rechner ein anderer. Sonst geht nichts aus `.idea/` mit."""
    idea = package / ".idea"
    assert sorted(p.name for p in idea.iterdir()) == ["modules.xml", "pyfoot-space.iml"]
    module = (idea / "pyfoot-space.iml").read_text(encoding="utf-8")
    assert 'jdkName="Python 3.13"' in module
    # Laufwerk wie C:\ oder D:/ -- ein einzelner Buchstabe, nicht das "file:/" der URL.
    assert not re.search(r"(?<![A-Za-z])[A-Za-z]:[\\/]", module), "kein Laufwerkspfad"
    assert "homePath" not in module
    assert "pyfoot-space.iml" in (idea / "modules.xml").read_text(encoding="utf-8")
