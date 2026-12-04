"""Holt die Bibliothek PyFoot in den Projektordner.

Space liefert PyFoot mit, statt es zu installieren: An der Schule hat niemand
Administratorrechte. Im Git-Repository liegt der Ordner `pyfoot/` aber nicht.
Welche Version gebraucht wird, steht in `pyproject.toml` unter
`[tool.sae-gmo.pyfoot]` -- und dieses Werkzeug holt genau sie.

Bewusst als Ordner, **nicht** als ZIP-Datei: Aus einem Archiv koennen weder
mypy noch Pylance die Typangaben lesen. Die Typpruefung meldete dann
faelschlich "keine Fehler", statt die vorhandenen zu zeigen.

Aufruf (im Ordner pyfoot-space):
    python tools\\get_pyfoot.py            festgelegte Version von GitHub holen
    python tools\\get_pyfoot.py --local    Stand des Nachbarprojekts pyfoot
                                           uebernehmen (zum Entwickeln)

Das Schuelerpaket enthaelt PyFoot bereits; im Unterricht wird das Werkzeug
nicht gebraucht.
"""

from __future__ import annotations

import argparse
import re
import shutil
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from neighbours import PyFootPin, neighbour, pyfoot_pin  # noqa: E402 -- liegt daneben

#: Der Projektordner, aus dem Ort dieser Datei bestimmt.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: Wohin die Bibliothek kommt.
TARGET = PROJECT_ROOT / "pyfoot"

MARKER_NAME = "COPY_DO_NOT_EDIT.md"

#: Was beim Kopieren nicht mitgeht.
_SKIP = shutil.ignore_patterns("__pycache__", "*.pyc", ".mypy_cache", ".pytest_cache")

_VERSION = re.compile(r'^__version__\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)

__all__ = [
    "installed_version",
    "install_from_folder",
    "install_from_archive",
    "fetch",
    "ensure",
    "PyFootMissing",
]


class PyFootMissing(RuntimeError):
    """PyFoot liess sich nicht beschaffen."""


def marker_text(version: str, source: str, pin: PyFootPin) -> str:
    """Der Hinweis, der in der Kopie liegt."""
    return f"""# Kopie -- hier bitte nichts aendern / Copy -- please do not edit

Dieser Ordner ist eine Kopie der Bibliothek **PyFoot**, Version {version}
(Quelle: {source}). Er wird mitgeliefert, damit das Projekt ohne Installation
laeuft. **Aenderungen gehoeren in das Projekt PyFoot:** {pin.repository}

This folder is a copy of the library **PyFoot**, version {version}
(source: {source}). It is shipped so that the project runs without
installation. **Changes belong in the project PyFoot:** {pin.repository}

Eine andere Version holen: sie in `pyproject.toml` unter `[tool.sae-gmo.pyfoot]`
eintragen, dann im Projektordner aufrufen. / To fetch another version, enter it
in `pyproject.toml` under `[tool.sae-gmo.pyfoot]`, then run in the project folder:

    python tools\\get_pyfoot.py
"""


def installed_version(target: Path = TARGET) -> str | None:
    """Die Version der vorhandenen Kopie, oder None, wenn keine da ist."""
    init = target / "__init__.py"
    if not init.is_file():
        return None
    found = _VERSION.search(init.read_text(encoding="utf-8"))
    return found.group(1) if found else None


def install_from_folder(
    source: Path, description: str, target: Path = TARGET, pin: PyFootPin | None = None
) -> str:
    """Kopiert den Paketordner `source` nach `target`.

    Erst in einen Nachbarordner, dann getauscht: Bricht das Kopieren ab, bleibt
    die bisherige Kopie stehen.

    Returns:
        Die Version der neuen Kopie.
    """
    version = installed_version(source)
    if version is None:
        raise PyFootMissing(f"There is no PyFoot library in {source}.")

    new = target.with_name(target.name + ".neu")
    if new.exists():
        shutil.rmtree(new)
    shutil.copytree(source, new, ignore=_SKIP)
    # Die MIT-Lizenz verlangt ihren Hinweis in jeder Kopie. Er liegt im
    # Repository neben dem Paketordner, nicht darin.
    license_file = source.parent / "LICENSE"
    if license_file.is_file():
        shutil.copyfile(license_file, new / "LICENSE")
    (new / MARKER_NAME).write_text(
        marker_text(version, description, pin or pyfoot_pin()), encoding="utf-8"
    )
    if target.exists():
        shutil.rmtree(target)
    new.rename(target)
    return version


def install_from_archive(
    archive: Path, description: str, target: Path = TARGET, pin: PyFootPin | None = None
) -> str:
    """Entpackt ein Archiv des PyFoot-Repositorys und uebernimmt `pyfoot/` daraus.

    GitHub legt alles in einen Ordner `pyfoot-<version>/`; darin liegt das
    Paket `pyfoot/`.
    """
    with tempfile.TemporaryDirectory() as folder:
        with zipfile.ZipFile(archive) as zip_file:
            zip_file.extractall(folder)
        packages = sorted(Path(folder).glob("*/pyfoot/__init__.py"))
        if not packages:
            raise PyFootMissing(f"The archive {archive.name} contains no package pyfoot/.")
        return install_from_folder(packages[0].parent, description, target, pin)


def _download(url: str, target: Path) -> None:
    try:
        with urllib.request.urlopen(url, timeout=60) as answer:
            target.write_bytes(answer.read())
    except urllib.error.HTTPError as error:
        raise PyFootMissing(
            f"{url} cannot be fetched ({error.code}). Does the version exist yet?"
        ) from error
    except (urllib.error.URLError, TimeoutError) as error:
        raise PyFootMissing(
            f"No connection to {url}. Is there an internet connection?"
        ) from error


def fetch(local: bool = False, target: Path = TARGET) -> str:
    """Holt PyFoot: die festgelegte Version von GitHub oder den lokalen Stand.

    Returns:
        Die Version der neuen Kopie.
    """
    pin = pyfoot_pin()
    if local:
        source = neighbour("pyfoot") / "pyfoot"
        return install_from_folder(source, "Nachbarprojekt pyfoot (lokal)", target, pin)

    with tempfile.TemporaryDirectory() as folder:
        archive_path = Path(folder) / "pyfoot.zip"
        _download(pin.archive_url, archive_path)
        version = install_from_archive(archive_path, pin.archive_url, target, pin)
    if version != pin.version:
        raise PyFootMissing(
            f"The archive contains version {version} instead of {pin.version}."
        )
    return version


def ensure(target: Path = TARGET) -> str:
    """Sorgt dafuer, dass die festgelegte Version vorliegt; holt sie sonst.

    Returns:
        Die Version der Kopie.
    """
    existing = installed_version(target)
    if existing == pyfoot_pin().version:
        return existing
    return fetch(target=target)


def main(arguments: list[str]) -> int:
    """Holt PyFoot und meldet, welche Version jetzt vorliegt."""
    parser = argparse.ArgumentParser(description="Fetches the library PyFoot into this project.")
    parser.add_argument(
        "--local",
        action="store_true",
        help="take the state of the neighbouring project pyfoot (for development)",
    )
    options = parser.parse_args(arguments)

    pin = pyfoot_pin()
    try:
        version = fetch(local=options.local)
    except (PyFootMissing, LookupError) as error:
        print(f"PyFoot could not be fetched: {error}")
        return 1

    print(f"PyFoot {version} is now in {TARGET}")
    if version != pin.version:
        print(f"Note: the pinned version is {pin.version} (pyproject.toml).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
