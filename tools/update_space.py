"""Frischt das Projekt auf eine neue Version auf -- ohne eigene Arbeit zu verlieren.

Aufruf (im Projektordner):

    python tools\\update_space.py --dry-run        zeigt nur, was geschehen wuerde
    python tools\\update_space.py                  holt die neueste Version von GitHub
    python tools\\update_space.py C:\\Pfad\\SpaceProject.zip   nimmt genau diese Datei

**Woher die neue Version kommt.** Ohne Pfad fragt das Werkzeug per `git` bei
GitHub nach dem neuesten Versions-Tag (`v0.1.1` usw.), holt diesen Stand und
die PyFoot-Version, die er festlegt, und baut daraus das Paket -- mit dem
Werkzeug aus genau diesem Stand, also so, wie es auch im Release liegt. Das
Repository ist oeffentlich; eine Anmeldung ist nicht noetig. Geht das nicht
(kein `git`, kein Netz), nennt das Werkzeug den Grund; dann hilft der Weg
ueber eine heruntergeladene `SpaceProject.zip`.

**Was angefasst wird und was nicht.** Jedes Paket bringt ein Manifest mit
(`tools/paket.json`): darin steht zu jeder Datei eine Pruefsumme. Beim
Auffrischen wird jede Datei mit dem Stand verglichen, der zuletzt ausgeliefert
wurde:

- Datei fehlt          -> wird angelegt.
- Datei unveraendert   -> wird ersetzt; daran hat niemand gearbeitet.
- Datei veraendert     -> **bleibt, wie sie ist.** Die neue Version landet
                          daneben als `name.py.neu` -- zum Vergleichen.
- Datei nur bei dir    -> bleibt unberuehrt; eigene Raumschiffe und Welten
                          gehen nie verloren.

Die beiden Paketdateien `ships/__init__.py` und `levels/__init__.py` sind ein
Sonderfall: Dort steht sowohl Mitgeliefertes als auch Eigenes. Sie werden
**zusammengefuehrt**, damit neue mitgelieferte Klassen im Klassenbaum
erscheinen und die eigenen dort bleiben.

Vor jeder Aenderung legt das Werkzeug ein Backup des ganzen Projekts unter
`backup\\` ab.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib
import zipfile
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import NamedTuple

# Die Sprache der Ausgaben liest ein Modul im selben Ordner.
sys.path.insert(0, str(Path(__file__).resolve().parent))
from tool_language import tr  # noqa: E402

#: Der Projektordner, aus dem Ort dieser Datei bestimmt.
PROJECT_ROOT = Path(__file__).resolve().parent.parent

#: Das Manifest im Paket: Version und Pruefsumme je Datei.
#: Name, Schluessel (`paket`, `dateien`) und Aufbau bleiben deutsch: Jedes
#: bereits ausgelieferte `update_space.py` sucht genau diese Datei im neuen
#: Paket und liest `dateien` aus dem Manifest des Projekts. Eine Umbenennung
#: liesse aeltere Projekte alles als eigene Arbeit oder als neu behandeln.
MANIFEST = "tools/paket.json"

#: Dateien, bei denen Zeilenenden nichts bedeuten. Ein Editor, der aus `\n`
#: ein `\r\n` macht, soll keine Datei als "veraendert" erscheinen lassen.
TEXT_SUFFIXES = {".py", ".md", ".json", ".toml", ".ini", ".txt", ".cfg"}

#: Paketdateien, die Mitgeliefertes **und** Eigenes enthalten.
SHARED_FILES = {"ships/__init__.py", "levels/__init__.py"}

#: Die Einstellungen des Projekts. Kommt eine neue Version, gilt sie -- nur
#: die eigene Einstellung unter `[tool.pyfoot]` (etwa die Sprache) bleibt.
SETTINGS_FILE = "pyproject.toml"

#: Angezeigte Version, wenn sie sich nicht feststellen laesst.
UNKNOWN = tr("unbekannt", "unknown")
UNREADABLE = tr("unlesbar", "unreadable")

#: Die Ordner, in denen die Schueler:innen arbeiten. Alles ausserhalb ist
#: mitgeliefert -- `pyfoot/` traegt sogar ein "do not edit" im Namen der
#: beiliegenden Datei. Das zaehlt nur, solange kein Manifest vorliegt: Mit
#: Manifest entscheidet die Pruefsumme, und zwar ueberall.
STUDENT_FOLDERS = ("ships/", "levels/")

#: Einstellungen des Rechners: PyCharm schreibt `.idea/` beim Oeffnen um (z. B.
#: das gewaehlte Python). Eine vorhandene, abweichende Datei wird deshalb nie
#: ueberschrieben -- auch ohne Manifest nicht.
MACHINE_FOLDERS = (".idea/",)

#: Was nicht mit ins Backup wandert -- Zwischenstaende und alte Backups.
SKIP_NAMES = {"__pycache__", ".mypy_cache", ".pytest_cache", ".venv", "backup", "dist"}

#: Ordner, in denen nach einer `SpaceProject.zip` gesucht wird, wenn GitHub nicht
#: erreichbar ist -- fuer den Hinweis, wie es trotzdem geht.
SEARCH_FOLDERS = [Path.home() / "Downloads", Path.home() / "Desktop", Path.cwd()]

#: Wo die Versionen liegen, falls `pyproject.toml` es nicht sagt. Aeltere
#: Pakete hatten dort noch keine Angabe.
REPOSITORY = "https://github.com/SAE-GMO/pyfoot-space"

#: Wie lange ein einzelner Schritt (Abfrage, Herunterladen, Bauen) dauern
#: darf, in Sekunden.
TIMEOUT = 300

__all__ = [
    "data_hash",
    "file_hash",
    "manifest_of",
    "package_files",
    "plan",
    "merge_init",
    "apply",
    "backup",
    "find_package",
    "FetchFailed",
    "repository_of",
    "newest_tag",
    "latest_tag",
    "fetch_package",
    "download_url",
]


# ----------------------------------------------------------------------
# Pruefsummen
# ----------------------------------------------------------------------


def data_hash(data: bytes, suffix: str) -> str:
    """Berechnet die Pruefsumme eines Inhalts.

    Bei Textdateien werden die Zeilenenden vorher vereinheitlicht: Sonst
    zaehlte jede Datei als veraendert, die ein Editor einmal gespeichert hat.
    """
    if suffix.lower() in TEXT_SUFFIXES:
        data = data.replace(b"\r\n", b"\n")
    return hashlib.sha256(data).hexdigest()


def file_hash(path: Path) -> str:
    """Berechnet die Pruefsumme einer Datei auf der Platte."""
    return data_hash(path.read_bytes(), path.suffix)


def manifest_of(files: dict[str, bytes], version: str) -> str:
    """Baut das Manifest eines Pakets als JSON-Text."""
    content = {
        "paket": "Space",
        "version": version,
        "dateien": {
            target: data_hash(data, Path(target).suffix)
            for target, data in sorted(files.items())
            if target != MANIFEST
        },
    }
    return json.dumps(content, indent=2, ensure_ascii=False) + "\n"


# ----------------------------------------------------------------------
# Das neue Paket lesen
# ----------------------------------------------------------------------


def package_files(source: Path) -> dict[str, bytes]:
    """Liest ein Paket -- als ZIP-Datei oder als Ordner.

    Seit November 2026 hat das ZIP keinen obersten Ordner mehr; aeltere tragen
    oben `Space/`. Ein solcher gemeinsamer Ordner wird abgeschnitten, damit die
    Pfade zu denen im Projekt passen.

    Raises:
        ValueError: Wenn die Quelle weder ZIP noch Ordner ist.
    """
    if source.is_dir():
        found = {
            p.relative_to(source).as_posix(): p.read_bytes()
            for p in sorted(source.rglob("*"))
            if p.is_file() and not any(part in SKIP_NAMES for part in p.parts)
        }
    elif source.is_file() and source.suffix.lower() == ".zip":
        found = {}
        with zipfile.ZipFile(source) as archive:
            for entry in archive.infolist():
                if entry.is_dir():
                    continue
                found[entry.filename] = archive.read(entry)
        found = _without_top_folder(found)
    else:
        raise ValueError(tr("Weder ZIP-Datei noch Ordner: ", "Neither a ZIP file nor a folder: ") + str(source))

    if not found:
        raise ValueError(tr("Das Paket ist leer: ", "The package is empty: ") + str(source))
    return found


def _without_top_folder(files: dict[str, bytes]) -> dict[str, bytes]:
    """Schneidet einen gemeinsamen obersten Ordner ab."""
    top_names = {name.split("/")[0] for name in files if "/" in name}
    if len(top_names) != 1 or any("/" not in name for name in files):
        return files
    cut = len(top_names.pop()) + 1
    return {name[cut:]: data for name, data in files.items()}


def find_package(folders: list[Path] | None = None) -> Path | None:
    """Sucht die neueste `Space*.zip` in den ueblichen Ordnern."""
    found: list[Path] = []
    for folder in folders if folders is not None else SEARCH_FOLDERS:
        if folder.is_dir():
            found.extend(folder.glob("Space*.zip"))
    if not found:
        return None
    return max(found, key=lambda p: p.stat().st_mtime)


# ----------------------------------------------------------------------
# Vergleichen
# ----------------------------------------------------------------------

#: Was mit einer Datei geschieht.
KINDS = ("new", "updated", "merged", "own", "same", "dropped")


class Change(NamedTuple):
    """Eine Datei und das, was mit ihr geschieht."""

    path: str
    kind: str

    def line(self) -> str:
        """Beschreibt den Fall in einem Satz."""
        texts = {
            "new": tr("kommt dazu", "is added"),
            "updated": tr("wird aufgefrischt", "is updated"),
            "merged": tr("wird zusammengefuehrt (Eigenes bleibt)",
                                   "is merged (your own content stays)"),
            "own": tr("bleibt -- du hast sie geaendert; neue Version als .neu daneben",
                         "stays -- you changed it; new version next to it as .neu"),
            "same": tr("ist schon aktuell", "is up to date"),
            "dropped": tr("gehoert nicht mehr zum Paket (bleibt liegen)",
                            "is no longer part of the package (stays)"),
        }
        return f"{self.path}: {texts[self.kind]}"


def plan(project: Path, files: dict[str, bytes], known: dict[str, str]) -> list[Change]:
    """Stellt fest, was mit jeder Datei geschehen soll.

    Args:
        project: Der Projektordner.
        files: Die Dateien des neuen Pakets.
        known: Die Pruefsummen der zuletzt ausgelieferten Version. Fehlt das
            Manifest -- etwa beim ersten Auffrischen eines aelteren
            Projekts --, entscheidet der Ordner: In `ships/` und `levels/`
            wird nichts ueberschrieben, alles Uebrige ist mitgeliefert und
            wird erneuert.

    Returns:
        Je Datei ein `Change`, nach Pfad sortiert.
    """
    changes: list[Change] = []
    for target, data in sorted(files.items()):
        if target == MANIFEST:
            continue
        local_path = project / target
        new = data_hash(data, Path(target).suffix)
        if not local_path.is_file():
            changes.append(Change(target, "new"))
        elif file_hash(local_path) == new:
            changes.append(Change(target, "same"))
        elif known.get(target) == file_hash(local_path):
            changes.append(Change(target, "updated"))
        elif target in SHARED_FILES or target == SETTINGS_FILE:
            changes.append(Change(target, "merged"))
        elif target in known or target.startswith(STUDENT_FOLDERS + MACHINE_FOLDERS):
            changes.append(Change(target, "own"))
        else:
            changes.append(Change(target, "updated"))

    for target in sorted(set(known) - set(files)):
        if (project / target).is_file():
            changes.append(Change(target, "dropped"))
    return changes


# ----------------------------------------------------------------------
# Paketdateien zusammenfuehren
# ----------------------------------------------------------------------

#: Eine Einfuhr in einer Paketdatei: `from .normal_spaceship import NormalSpaceship`.
_IMPORT = re.compile(r"^from \.(\w+) import (\w+)\s*$")


def merge_init(new_text: str, own_text: str) -> str | None:
    """Traegt die eigenen Klassen in die neue Paketdatei ein.

    Grundlage ist die **neue** Datei: Ihre Reihenfolge stimmt, und ein
    Grundklassen-Eintrag steht dort vor denen, die von ihm erben. Die eigenen
    Klassen kommen dahinter, in ihrer bisherigen Reihenfolge.

    Returns:
        Den neuen Text -- oder `None`, wenn die Datei nicht dem erwarteten
        Aufbau folgt. Dann bleibt sie unberuehrt.
    """
    new = _imports(new_text)
    own = [pair for pair in _imports(own_text) if pair not in new]
    if not new:
        return None
    if not own:
        return new_text

    lines = new_text.splitlines(keepends=True)
    newline = "\r\n" if new_text.count("\r\n") > new_text.count("\n") // 2 else "\n"
    last = max(n for n, line in enumerate(lines) if _IMPORT.match(line))
    lines[last + 1 : last + 1] = [
        f"from .{module} import {name}{newline}" for module, name in own
    ]

    extended = _extended_all(lines, [name for _, name in own], newline)
    if extended is None:
        return None
    return "".join(extended)


def _imports(text: str) -> list[tuple[str, str]]:
    """Liefert die Einfuhren einer Paketdatei in ihrer Reihenfolge."""
    hit = (_IMPORT.match(line) for line in text.splitlines())
    return [(m.group(1), m.group(2)) for m in hit if m is not None]


def _extended_all(lines: list[str], names: list[str], newline: str) -> list[str] | None:
    """Haengt Namen an die `__all__`-Liste an."""
    begin = next((n for n, z in enumerate(lines) if z.startswith("__all__")), None)
    if begin is None:
        return None
    end = next((n for n in range(begin, len(lines)) if lines[n].rstrip() == "]"), None)
    if end is None:
        return None
    lines[end:end] = [f'    "{name}",{newline}' for name in names]
    return lines


# ----------------------------------------------------------------------
# Backup und Anwenden
# ----------------------------------------------------------------------


def backup(project: Path, when: str | None = None) -> Path:
    """Legt ein Backup des ganzen Projekts als ZIP unter `backup\\` ab.

    Returns:
        Der Pfad des Backups.
    """
    stamp = when if when is not None else datetime.now().strftime("%Y-%m-%d_%H%M%S")
    target = project / "backup" / f"Space_{stamp}.zip"
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(project.rglob("*")):
            parts = path.relative_to(project).parts
            if path.is_file() and not any(part in SKIP_NAMES for part in parts):
                archive.write(path, "/".join(parts))
    return target


def apply(project: Path, files: dict[str, bytes], changes: list[Change]) -> list[str]:
    """Fuehrt den Plan aus.

    Returns:
        Die Meldungen zu allem, was Aufmerksamkeit braucht.
    """
    hints: list[str] = []
    for change in changes:
        target = project / change.path
        if change.kind in ("new", "updated"):
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(files[change.path])
        elif change.kind == "merged":
            _merge_file(target, files[change.path], change.path, hints)
        elif change.kind == "own":
            beside = target.with_suffix(target.suffix + ".neu")
            beside.write_bytes(files[change.path])
            hints.append(tr(
                f"{change.path} hast du geaendert -- die neue Version liegt als "
                f"{beside.name} daneben.",
                f"You changed {change.path} -- the new version is next to it as "
                f"{beside.name}.",
            ))
        elif change.kind == "dropped":
            hints.append(tr(
                f"{change.path} gehoert nicht mehr zum Kurs. Sie bleibt liegen; "
                "du kannst sie loeschen.",
                f"{change.path} is no longer part of the course. It stays; "
                "you can delete it.",
            ))
    return hints


def _merge_file(target: Path, data: bytes, name: str, hints: list[str]) -> None:
    """Fuehrt eine Paketdatei zusammen -- oder legt die neue daneben.

    Gelesen und geschrieben wird als Bytes: Sonst machte Windows aus jedem
    Zeilenende zwei.
    """
    new_text = data.decode("utf-8")
    own_text = target.read_bytes().decode("utf-8")
    if name == SETTINGS_FILE:
        merged: str | None = merge_settings(new_text, own_text)
    else:
        merged = merge_init(new_text, own_text)
    if merged is None:
        beside = target.with_suffix(target.suffix + ".neu")
        beside.write_bytes(data)
        hints.append(tr(
            f"{name} liess sich nicht zusammenfuehren. Die neue Version liegt "
            f"als {beside.name} daneben.",
            f"{name} could not be merged. The new version is next to it "
            f"as {beside.name}.",
        ))
        return
    target.write_bytes(merged.encode("utf-8"))


#: Der Abschnitt `[tool.pyfoot]` samt Inhalt bis zum naechsten Abschnitt.
_PYFOOT_SECTION = re.compile(r"^\[tool\.pyfoot\][ \t]*\r?\n(?:(?!\[).*(?:\r?\n|$))*", re.MULTILINE)


def merge_settings(new_text: str, own_text: str) -> str:
    """Nimmt die neue `pyproject.toml` und uebertraegt `[tool.pyfoot]`.

    Dort stehen die Einstellungen der Schueler:innen -- etwa die Sprache,
    die der Editor eintraegt. Alles andere kommt aus der neuen Version.
    """
    own = _PYFOOT_SECTION.search(own_text)
    if own is None:
        return new_text
    section = own.group(0).rstrip("\r\n")
    newline = "\r\n" if "\r\n" in new_text else "\n"
    section = section.replace("\r\n", "\n").replace("\n", newline)
    if _PYFOOT_SECTION.search(new_text):
        return _PYFOOT_SECTION.sub(lambda _: section + newline, new_text, count=1)
    return new_text.rstrip("\r\n") + newline + newline + section + newline


# ----------------------------------------------------------------------
# Die neueste Version von GitHub holen
# ----------------------------------------------------------------------

#: Ein Versions-Tag in der Ausgabe von `git ls-remote --tags`.
_TAG = re.compile(r"refs/tags/(v(\d+)\.(\d+)\.(\d+))$")

#: Fuehrt einen Befehl aus und liefert seine Ausgabe: Befehl, Arbeitsordner.
Runner = Callable[[list[str], Path | None], str]


class FetchFailed(Exception):
    """Die neue Version liess sich nicht holen -- der Text sagt, warum."""


def repository_of(project: Path) -> str:
    """Liest die Adresse des Repositorys aus `pyproject.toml`.

    Returns:
        Die Adresse unter `[project.urls]`, sonst `REPOSITORY`.
    """
    try:
        with (project / "pyproject.toml").open("rb") as file:
            data = tomllib.load(file)
    except (OSError, tomllib.TOMLDecodeError):
        return REPOSITORY
    address = data.get("project", {}).get("urls", {}).get("Repository")
    return str(address) if address else REPOSITORY


def newest_tag(ls_remote: str) -> str | None:
    """Findet in der Ausgabe von `git ls-remote --tags` den neuesten Tag.

    Gezaehlt werden nur Tags der Form `v1.2.3`, verglichen Zahl fuer Zahl --
    `v0.10.0` ist also neuer als `v0.9.0`.
    """
    tags: list[tuple[tuple[int, int, int], str]] = []
    for line in ls_remote.splitlines():
        hit = _TAG.search(line.strip())
        if hit:
            number = (int(hit[2]), int(hit[3]), int(hit[4]))
            tags.append((number, hit[1]))
    return max(tags)[1] if tags else None


def _run(command: list[str], cwd: Path | None) -> str:
    """Fuehrt einen Befehl aus; ein Fehler wird zu `FetchFailed`.

    `git` fragt dabei nie nach einem Kennwort: Das Repository ist oeffentlich,
    und eine Rueckfrage liesse das Werkzeug sonst haengen.
    """
    env = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        result = subprocess.run(
            command, cwd=cwd, capture_output=True, text=True,
            env=env, timeout=TIMEOUT,
        )
    except FileNotFoundError as error:
        raise FetchFailed(tr(f"{command[0]} wurde nicht gefunden.",
                             f"{command[0]} was not found.")) from error
    except subprocess.TimeoutExpired as error:
        raise FetchFailed(tr(f"Keine Antwort nach {TIMEOUT} Sekunden.",
                             f"No answer after {TIMEOUT} seconds.")) from error
    if result.returncode != 0:
        message = (result.stderr or result.stdout).strip().splitlines()
        raise FetchFailed(message[-1] if message else tr(f"{command[0]} schlug fehl.",
                                                         f"{command[0]} failed."))
    return result.stdout


def _git(*arguments: str) -> list[str]:
    """Baut einen git-Befehl, der die Einstellungen des Rechners nicht braucht.

    - Keine gespeicherte Anmeldung: Das Repository ist oeffentlich.
    - Keine Umwandlung der Zeilenenden: Mit `core.autocrlf=true`, unter
      Windows ueblich, machte git sonst auch in PDF-Dateien aus jedem
      Zeilenende-Byte zwei -- und die PDFs waeren kaputt. So kommt jede
      Datei Byte fuer Byte an, wie sie im Repository liegt.
    """
    git = shutil.which("git")
    if git is None:
        raise FetchFailed(tr("git ist auf diesem Rechner nicht installiert.",
                             "git is not installed on this computer."))
    return [git, "-c", "credential.helper=", "-c", "core.autocrlf=false", *arguments]


def latest_tag(repository: str, run: Runner = _run) -> str:
    """Fragt bei GitHub nach dem neuesten Versions-Tag.

    Raises:
        FetchFailed: Ohne git, ohne Netz -- oder wenn es noch keinen Tag gibt.
    """
    tag = newest_tag(run(_git("ls-remote", "--tags", "--refs", repository), None))
    if tag is None:
        raise FetchFailed(tr(f"Unter {repository} gibt es noch keine Version.",
                             f"There is no version at {repository} yet."))
    return tag


def fetch_package(
    repository: str, tag: str, workdir: Path, run: Runner = _run
) -> Path:
    """Holt einen Stand von GitHub und baut daraus das Schuelerpaket.

    Gebaut wird mit den Werkzeugen **aus diesem Stand**: Was ins Paket
    gehoert, steht damit an genau einer Stelle, und das Ergebnis gleicht dem
    Release. PyFoot kommt als Nachbarordner dazu, in der festgelegten Version.

    Args:
        repository: Adresse von pyfoot-space.
        tag: Der Versions-Tag, etwa `v0.1.1`.
        workdir: Ein leerer Ordner fuer die Zwischenstaende.
        run: Fuehrt einen Befehl aus (fuer die Tests austauschbar).

    Returns:
        Der Ordner mit dem fertigen Paket.

    Raises:
        FetchFailed: Wenn ein Schritt scheitert.
    """
    space = workdir / "pyfoot-space"
    run(_git("clone", "--quiet", "--depth", "1", "--branch", tag, repository, str(space)), None)

    try:
        with (space / "pyproject.toml").open("rb") as file:
            sae_gmo = tomllib.load(file)["tool"]["sae-gmo"]
        version = str(sae_gmo["pyfoot"]["version"])
        pyfoot_repository = str(sae_gmo["pyfoot"]["repository"])
        neighbour = str(sae_gmo["neighbours"]["pyfoot"])
    except (OSError, KeyError, tomllib.TOMLDecodeError) as error:
        raise FetchFailed(tr(f"{tag}: pyproject.toml nennt keine PyFoot-Version.",
                             f"{tag}: pyproject.toml names no PyFoot version.")) from error

    pyfoot = (space / neighbour).resolve()
    run(
        _git("clone", "--quiet", "--depth", "1", "--branch", f"v{version}",
             pyfoot_repository, str(pyfoot)),
        None,
    )
    run([sys.executable, str(space / "tools" / "get_pyfoot.py"), "--local"], space)

    target = workdir / "package"
    run(
        [sys.executable, str(space / "tools" / "build_student_package.py"),
         "--folder", "--out", str(target)],
        space,
    )
    # Der Ordner heisst seit November 2026 SpaceProject, vorher Space.
    for name in ("SpaceProject", "Space"):
        package = target / name
        if package.is_dir():
            return package
    raise FetchFailed(tr(f"{tag}: Das Paket wurde nicht gebaut.", f"{tag}: The package was not built."))


# ----------------------------------------------------------------------
# Aufruf
# ----------------------------------------------------------------------


def _known_hashes(project: Path) -> tuple[dict[str, str], str]:
    """Liest das Manifest der Version, die gerade im Projekt liegt."""
    path = project / MANIFEST
    if not path.is_file():
        return {}, UNKNOWN
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}, UNREADABLE
    files_entry = content.get("dateien", {})
    return files_entry, str(content.get("version", UNKNOWN))


def main(arguments: list[str]) -> int:
    """Frischt das Projekt auf und meldet, was geschehen ist."""
    parser = argparse.ArgumentParser(
        description=tr("Frischt Space auf, ohne eigene Dateien zu ueberschreiben.",
                       "Updates Space without overwriting your own files.")
    )
    parser.add_argument(
        "source", nargs="?",
        help=tr("SpaceProject.zip oder ein Ordner; ohne Angabe die neueste Version von GitHub",
                "SpaceProject.zip or a folder; without it, the newest version from GitHub"),
    )
    parser.add_argument(
        "--dry-run", action="store_true",
        help=tr("nur zeigen, was geschehen wuerde", "only show what would happen"),
    )
    parser.add_argument(
        "--no-backup", action="store_true", help=tr("kein Backup anlegen", "do not create a backup")
    )
    options = parser.parse_args(arguments)

    known, old_version = _known_hashes(PROJECT_ROOT)

    if options.source:
        source = Path(options.source)
        if not source.exists():
            print(tr("Nicht gefunden: ", "Not found: ") + str(source), file=sys.stderr)
            return 1
        try:
            files = package_files(source)
        except ValueError as error:
            print(str(error), file=sys.stderr)
            return 1
        origin = str(source)
        new_version = _version_of(files)
    else:
        fetched = _from_github(old_version)
        if isinstance(fetched, Path):
            files = package_files(fetched)
            origin, new_version = str(fetched), _version_of(files)
        elif isinstance(fetched, int):
            return fetched
        else:
            origin, new_version, files = fetched

    changes = plan(PROJECT_ROOT, files, known)

    print(tr("Paket:   ", "Package: ") + origin)
    print(f"Version: {old_version}  ->  {new_version}")
    print("=" * 60)
    _report(changes)

    to_do = [c for c in changes if c.kind not in ("same", "dropped")]
    if not to_do:
        print(tr("\nAlles ist schon aktuell. Es gibt nichts zu tun.",
                 "\nEverything is up to date. Nothing to do."))
        return 0
    if options.dry_run:
        print(tr("\nDry run -- es wurde nichts geaendert.", "\nDry run -- nothing was changed."))
        return 0
    if (PROJECT_ROOT / "tests").is_dir():
        # Das Projekt der Lehrkraft ist die Quelle der Pakete, nicht ihr Ziel.
        print(tr(
            "\nHier liegt ein Ordner tests\\ -- das ist das Projekt der Lehrkraft.\n"
            "Es wird nicht aufgefrischt. Ein Dry run geht: --dry-run",
            "\nThere is a folder tests\\ here -- this is the teacher's project.\n"
            "It is not updated. A dry run works: --dry-run",
        ))
        return 1

    if not options.no_backup:
        print(f"\nBackup: {backup(PROJECT_ROOT)}")

    hints = apply(PROJECT_ROOT, files, changes)
    (PROJECT_ROOT / MANIFEST).write_text(
        manifest_of(files, new_version), encoding="utf-8"
    )

    print(tr("\nFertig.", "\nDone."))
    for hint in hints:
        print(f"  ! {hint}")
    return 0


def download_url(repository: str) -> str:
    """Der feste Link auf die `SpaceProject.zip` des neuesten Releases."""
    return f"{repository.rstrip('/')}/releases/latest/download/SpaceProject.zip"


def _ask(question: str) -> bool:
    """Fragt mit j/N nach. Ohne Tastatur (umgeleitet, Tests) gilt: nein."""
    if not sys.stdin or not sys.stdin.isatty():
        return False
    try:
        return input(question + tr(" [j/N] ", " [y/N] ")).strip().lower() in ("j", "ja", "y", "yes")
    except EOFError:
        return False


def _offer_local_package(repository: str, old_version: str) -> Path | None:
    """GitHub ging nicht: eine heruntergeladene ZIP anbieten, sonst den Weg zeigen.

    Gefunden wird die neueste `Space*.zip` in Downloads, auf dem Desktop oder
    im aktuellen Ordner. Mit "j" wird sie gleich verwendet (Wunsch der
    Lehrkraft, 20.11.2026). Sonst stehen der Download-Link und der Befehl da --
    mit dem echten Pfad zum Ordner Downloads statt eines Platzhalters.

    Returns:
        Die ZIP, die verwendet werden soll, oder `None`.
    """
    zip_file = find_package()
    if zip_file is not None:
        try:
            version = _version_of(package_files(zip_file))
        except ValueError:
            version = UNREADABLE
        saved_at = datetime.fromtimestamp(zip_file.stat().st_mtime)
        print(tr(f"\nGefunden: {zip_file}", f"\nFound:    {zip_file}"))
        print(tr(f"          Version {version}, gespeichert am {saved_at:%d.%m.%Y %H:%M}",
                 f"          version {version}, saved on {saved_at:%Y-%m-%d %H:%M}"))
        if version == old_version:
            print(tr("          Das ist die Version, die du schon hast.",
                     "          This is the version you already have."))
        elif version != UNREADABLE and _ask(tr("Diese Datei verwenden?", "Use this file?")):
            return zip_file

    target = Path.home() / "Downloads" / "SpaceProject.zip"
    print(tr(
        "\nSo geht es von Hand:\n"
        "  1. Diese Adresse im Browser oeffnen; die Datei SpaceProject.zip\n"
        "     speichern (in Downloads) und NICHT entpacken:",
        "\nThis is how to do it by hand:\n"
        "  1. Open this address in the browser; save the file SpaceProject.zip\n"
        "     (in Downloads) and do NOT unpack it:",
    ))
    print(f"     {download_url(repository)}")
    print(tr("  2. Dann hier eingeben:", "  2. Then enter here:"))
    print(f"     python tools\\update_space.py {zip_file or target}")
    return None


def _from_github(old_version: str) -> tuple[str, str, dict[str, bytes]] | Path | int:
    """Holt die neueste Version von GitHub.

    Returns:
        Herkunft, Version und Dateien des Pakets; eine heruntergeladene ZIP,
        wenn GitHub nicht ging und sie verwendet werden soll; oder gleich den
        Rueckgabewert fuer `main`: 0, wenn die neueste Version schon da ist,
        1 bei einem Fehler (der Grund ist dann schon gemeldet).
    """
    repository = repository_of(PROJECT_ROOT)
    print(tr(f"Frage {repository} nach der neuesten Version ...",
             f"Asking {repository} for the newest version ..."))
    try:
        tag = latest_tag(repository)
        if tag == old_version:
            print(tr(f"Du hast schon die neueste Version ({tag}). Es gibt nichts zu tun.",
                     f"You already have the newest version ({tag}). Nothing to do."))
            return 0
        print(tr(f"Hole {tag} ...", f"Fetching {tag} ..."))
        with tempfile.TemporaryDirectory(
            prefix="space_update_", ignore_cleanup_errors=True
        ) as temp_dir:
            files = package_files(fetch_package(repository, tag, Path(temp_dir)))
    except (FetchFailed, ValueError) as error:
        print(tr(f"Die neue Version liess sich nicht von GitHub holen: {error}",
                 f"The new version could not be fetched from GitHub: {error}"))
        print(tr("Stattdessen geht es mit einer heruntergeladenen SpaceProject.zip.",
                 "Instead, a downloaded SpaceProject.zip can be used."))
        chosen_package = _offer_local_package(repository, old_version)
        return chosen_package if chosen_package is not None else 1
    return f"{repository} ({tag})", tag, files


def _version_of(files: dict[str, bytes]) -> str:
    """Liest die Version aus dem Manifest des neuen Pakets."""
    if MANIFEST not in files:
        return tr("ohne Angabe", "not stated")
    try:
        return str(json.loads(files[MANIFEST].decode("utf-8")).get("version", "?"))
    except json.JSONDecodeError:  # pragma: no cover -- kaputtes Paket
        return UNREADABLE


def _report(changes: list[Change]) -> None:
    """Zeigt den Plan, nach Art gebuendelt."""
    for kind in KINDS:
        affected = [c for c in changes if c.kind == kind]
        if not affected:
            continue
        if kind == "same":
            print(tr(f"  {len(affected)} Datei(en) sind schon aktuell.",
                     f"  {len(affected)} file(s) are up to date."))
            continue
        for change in affected:
            print(f"  {change.line()}")


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
