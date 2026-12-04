"""Baut das Paket, das die Schueler:innen bekommen.

Das Projekt enthaelt mehr, als in den Unterricht gehoert: Tests und
Werkzeuge der Lehrkraft. (Die **Musterloesungen** liegen gar nicht hier,
sondern im privaten Projekt pyfoot-course.)

Dieses Werkzeug erzeugt daraus ein Paket mit genau dem, was gebraucht wird.
Die Bibliothek PyFoot kommt in der Version hinein, die `pyproject.toml`
festlegt; fehlt sie oder ist sie veraltet, wird sie vorher geholt
(`tools/get_pyfoot.py`).

Aufruf (im Projektordner):
    python tools\\build_student_package.py                 -> dist\\SpaceProject.zip
    python tools\\build_student_package.py --folder        -> dist\\SpaceProject\\
    python tools\\build_student_package.py --out abgabe    -> anderer Zielort

Aufgenommen wird nach einer **Erlaubnisliste**, nicht nach einer
Ausschlussliste: Was hier nicht steht, kommt nicht ins Paket. Eine spaeter
hinzugefuegte Datei der Lehrkraft kann so nicht versehentlich mitgehen.

Das Werkzeug ist fuer die Lehrkraft gedacht; im Unterricht wird es nicht
gebraucht.
"""

from __future__ import annotations

import argparse
import shutil
import sys
import tomllib
import zipfile
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import get_pyfoot  # noqa: E402 -- liegt neben dieser Datei
import update_space  # noqa: E402

#: Der Projektordner, aus dem Ort dieser Datei bestimmt.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: Ordner, die vollstaendig mitgehen.
FOLDERS = ["pyfoot", "space", "ships", "levels", "docs", ".vscode", ".run"]

#: Einzelne Dateien im Projektordner.
FILES = ["main_space.py", "main_editor.py", "README.md", "LICENSE", "pyproject.toml"]

#: Werkzeuge, die Schueler:innen selbst aufrufen. Alles Uebrige aus `tools/`
#: -- etwa `check_project.py` und `get_pyfoot.py` -- bleibt draussen.
TOOLS = [
    "check_environment.py",
    "setup_python.bat",
    "check_code.py",
    "update_space.py",
    "tool_language.py",
    "mypy_student.ini",
]

#: PyCharm: Vorlagen aus `tools/pycharm/`, im Paket unter `.idea/`. Sie nennen
#: den Interpreter nur beim Namen ("Python 3.13", das fuer alle Nutzer
#: installierte Python, keine eigene Umgebung) -- keinen Pfad. Kennt PyCharm
#: diesen Namen schon, ist das Projekt beim Oeffnen sofort eingestellt; sonst
#: fragt es einmal nach. Im Repository bleibt `.idea/` ignoriert, weil PyCharm
#: die Datei beim Oeffnen umschreibt. Getestet mit PyCharm 2026.2 (29.11.2026).
PYCHARM_FILES = {
    ".idea/modules.xml": "tools/pycharm/modules.xml",
    ".idea/pyfoot-space.iml": "tools/pycharm/pyfoot-space.iml",
}

#: Das Manifest des Pakets. Es wird beim Packen erzeugt, nicht kopiert, und
#: sagt spaeter beim Auffrischen, welche Dateien unveraendert sind -- nur die
#: darf `update_space.py` ueberschreiben.
MANIFEST = "tools/paket.json"

#: Was innerhalb der aufgenommenen Ordner nicht mitgeht.
SKIP_NAMES = {"__pycache__", ".mypy_cache", ".pytest_cache", ".venv"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".bak", ".tmp"}

#: Name des obersten Ordners im Paket. Ohne ihn verstreuten sich die Dateien
#: beim Entpacken.
#: Name des Projektordners und der ZIP-Datei. Bewusst nicht `Space`: Neben dem
#: Paketordner `space` darin verwechselt Windows beim Verschieben sonst die
#: Schreibweise, und Python findet `space` nicht mehr (Befund vom 06.11.2026).
#: `update_space.py` sucht nach `Space*.zip` und findet so beide Namen.
PACKAGE_NAME = "SpaceProject"


class PackageReport(NamedTuple):
    """Auskunft darueber, was ins Paket gewandert ist."""

    target: Path
    files: int
    bytes: int
    skipped_tools: list[str]

    def summary(self) -> str:
        """Fasst das Ergebnis in einem Satz zusammen."""
        size = self.bytes / 1024
        return f"{self.files} file(s), {size:.0f} KiB -> {self.target}"


def is_wanted(path: Path) -> bool:
    """Gibt an, ob eine Datei ins Paket gehoert."""
    if path.suffix.lower() in SKIP_SUFFIXES:
        return False
    return not any(part in SKIP_NAMES for part in path.parts)


def collect(root: Path = PROJECT_ROOT) -> list[tuple[Path, str]]:
    """Sammelt die Dateien des Pakets.

    Returns:
        Paare aus Quellpfad und Zielpfad innerhalb des Pakets.
    """
    chosen: list[tuple[Path, str]] = []

    for name in FOLDERS:
        folder = root / name
        if not folder.is_dir():
            continue
        for path in sorted(folder.rglob("*")):
            if path.is_file() and is_wanted(path.relative_to(root)):
                chosen.append((path, path.relative_to(root).as_posix()))

    for name in FILES:
        path = root / name
        if path.is_file():
            chosen.append((path, name))

    for name in TOOLS:
        path = root / "tools" / name
        if path.is_file():
            chosen.append((path, f"tools/{name}"))

    for dest, source in PYCHARM_FILES.items():
        path = root / source
        if path.is_file():
            chosen.append((path, dest))

    return chosen


def missing_tools(root: Path = PROJECT_ROOT) -> list[str]:
    """Nennt die Werkzeuge, die bewusst draussen bleiben."""
    tools = root / "tools"
    if not tools.is_dir():
        return []
    return sorted(
        p.name for p in tools.glob("*") if p.is_file() and p.name not in TOOLS
    )


def package_version(root: Path = PROJECT_ROOT) -> str:
    """Nennt die Version des Pakets -- so, wie der Tag auf GitHub heisst.

    Aus `version = "0.1.2"` in `pyproject.toml` wird `v0.1.2`. Dieselbe
    Angabe traegt `update_space.py` ein, wenn es eine Version per git holt;
    so erkennt es auch nach dem Entpacken einer `SpaceProject.zip`, dass nichts zu
    tun ist. Ohne lesbare Angabe gilt Tag und Uhrzeit des Packens.
    """
    try:
        with (root / "pyproject.toml").open("rb") as file:
            return f"v{tomllib.load(file)['project']['version']}"
    except (OSError, KeyError, tomllib.TOMLDecodeError):
        return datetime.now().strftime("%Y-%m-%d %H:%M")


def manifest(chosen: list[tuple[Path, str]], version: str) -> str:
    """Baut das Manifest des Pakets.

    Es nennt zu jeder Datei eine Pruefsumme. `update_space.py` erkennt damit
    spaeter, an welchen Dateien gearbeitet wurde -- nur die uebrigen darf es
    ueberschreiben. Gerechnet wird mit derselben Funktion wie dort, damit
    beide Seiten dasselbe Ergebnis bekommen.
    """
    content = {relative: source.read_bytes() for source, relative in chosen}
    return update_space.manifest_of(content, version)


def build_folder(target: Path, root: Path = PROJECT_ROOT) -> PackageReport:
    """Legt das Paket als Ordner an."""
    if target.exists():
        shutil.rmtree(target)

    total = 0
    chosen = collect(root)
    for source, relative in chosen:
        dest = target / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, dest)
        total += dest.stat().st_size

    dest = target / MANIFEST
    dest.parent.mkdir(parents=True, exist_ok=True)
    # newline: wie im ZIP, damit Ordner und Archiv Byte fuer Byte gleich sind.
    dest.write_text(manifest(chosen, package_version(root)), encoding="utf-8", newline="\n")

    return PackageReport(target, len(chosen) + 1, total, missing_tools(root))


def build_zip(target: Path, root: Path = PROJECT_ROOT) -> PackageReport:
    """Legt das Paket als ZIP-Datei an -- ohne obersten Ordner.

    Windows legt beim *Alle extrahieren* selbst einen Ordner mit dem Namen der
    ZIP-Datei an. Ein eigener oberster Ordner im Archiv ergab daher doppelt
    verschachtelte Ordner; wer den inneren dann nach oben schob, bekam den
    Paketordner `space` unter falscher Schreibweise und Python fand ihn nicht.
    """
    target.parent.mkdir(parents=True, exist_ok=True)
    chosen = collect(root)

    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for source, relative in chosen:
            archive.write(source, relative)
        archive.writestr(MANIFEST, manifest(chosen, package_version(root)))

    return PackageReport(
        target, len(chosen) + 1, target.stat().st_size, missing_tools(root)
    )


def main(arguments: list[str]) -> int:
    """Baut das Paket und meldet, was hineingekommen ist."""
    parser = argparse.ArgumentParser(
        description="Builds the student package without tests and teacher tools."
    )
    parser.add_argument(
        "--folder", action="store_true", help="create a folder instead of a ZIP"
    )
    parser.add_argument("--out", default="dist", help="target folder (default: dist)")
    options = parser.parse_args(arguments)

    try:
        version = get_pyfoot.ensure()
    except (get_pyfoot.PyFootMissing, LookupError) as error:
        print(f"PyFoot is missing, the package was not built: {error}")
        return 1

    dest = PROJECT_ROOT / options.out
    if options.folder:
        report = build_folder(dest / PACKAGE_NAME)
    else:
        report = build_zip(dest / f"{PACKAGE_NAME}.zip")

    print("Student package built")
    print("=" * 52)
    print(f"  {report.summary()}")
    print(f"  with PyFoot {version}")
    print("")
    print("Deliberately not included:")
    print("  tests\\                  the project's tests")
    for name in report.skipped_tools:
        print(f"  tools\\{name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
