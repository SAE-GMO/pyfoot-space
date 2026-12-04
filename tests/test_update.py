"""Prueft das Auffrischen eines Schuelerprojekts.

Der Anlass: Wer eine neue Version bekommt, darf dabei nicht seine Arbeit
verlieren. `tools/update_space.py` entscheidet das anhand des Manifests, das
jedes Paket mitbringt -- hier wird nachgesehen, ob es richtig entscheidet.
"""

from __future__ import annotations

import sys
import zipfile
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

import update_space  # noqa: E402
from update_space import (  # noqa: E402
    REPOSITORY,
    Change,
    FetchFailed,
    apply,
    backup,
    data_hash,
    fetch_package,
    find_package,
    latest_tag,
    manifest_of,
    merge_init,
    newest_tag,
    package_files,
    plan,
    repository_of,
)

INIT = '''"""Eigene Raumschiffe."""

from __future__ import annotations

from .normal_spaceship import NormalSpaceship
from .sensor_spaceship import SensorSpaceship

__all__ = [
    "NormalSpaceship",
    "SensorSpaceship",
]
'''


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Legt ein kleines Projekt mit zwei Dateien an."""
    (tmp_path / "ships").mkdir()
    (tmp_path / "ships" / "normal_spaceship.py").write_text("alt\n", encoding="utf-8")
    (tmp_path / "main_space.py").write_text("start\n", encoding="utf-8")
    return tmp_path


# ----------------------------------------------------------------------
# Pruefsummen
# ----------------------------------------------------------------------


def test_line_endings_do_not_make_a_different_file() -> None:
    """Ein Editor, der `\\n` zu `\\r\\n` macht, darf keine Meldung ausloesen."""
    assert data_hash(b"a\r\nb\r\n", ".py") == data_hash(b"a\nb\n", ".py")


def test_every_byte_counts_for_image_files() -> None:
    """Dort waere das Ersetzen von Zeichen eine Beschaedigung."""
    assert data_hash(b"a\r\nb", ".png") != data_hash(b"a\nb", ".png")


# ----------------------------------------------------------------------
# Das Paket lesen
# ----------------------------------------------------------------------


def test_top_folder_of_archive_is_dropped(tmp_path: Path) -> None:
    target = tmp_path / "Space.zip"
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("Space/main_space.py", "start\n")
        archive.writestr("Space/ships/normal_spaceship.py", "neu\n")

    assert sorted(package_files(target)) == ["main_space.py", "ships/normal_spaceship.py"]


def test_archive_without_top_folder_stays_as_is(tmp_path: Path) -> None:
    """So sieht `Space.zip` ab 0.1.5 aus -- der Ordner `space` darf nicht wegfallen."""
    target = tmp_path / "Space.zip"
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("main_space.py", "start\n")
        archive.writestr("space/__init__.py", "\n")

    assert sorted(package_files(target)) == ["main_space.py", "space/__init__.py"]


def test_built_package_is_read_completely(tmp_path: Path) -> None:
    from build_student_package import build_folder, build_zip

    archive = package_files(build_zip(tmp_path / "Space.zip").target)
    folder = package_files(build_folder(tmp_path / "Space").target)

    assert archive == folder


def test_empty_package_is_reported(tmp_path: Path) -> None:
    target = tmp_path / "leer.zip"
    with zipfile.ZipFile(target, "w"):
        pass

    with pytest.raises(ValueError):
        package_files(target)


def test_newest_zip_is_found(tmp_path: Path) -> None:
    old_zip = tmp_path / "Space.zip"
    new = tmp_path / "Space_neu.zip"
    old_zip.write_bytes(b"1")
    new.write_bytes(b"2")
    import os

    os.utime(new, (old_zip.stat().st_mtime + 60, old_zip.stat().st_mtime + 60))

    assert find_package([tmp_path]) == new


# ----------------------------------------------------------------------
# Was mit welcher Datei geschieht
# ----------------------------------------------------------------------


def test_untouched_file_is_refreshed(project: Path) -> None:
    known = {"ships/normal_spaceship.py": data_hash(b"alt\n", ".py")}

    changes = plan(project, {"ships/normal_spaceship.py": b"neu\n"}, known)

    assert changes == [Change("ships/normal_spaceship.py", "aktualisiert")]


def test_self_edited_file_is_kept(project: Path) -> None:
    """Der Kern der Sache: Hier steckt die Arbeit der Schuelerin."""
    known = {"ships/normal_spaceship.py": data_hash(b"ausgeliefert\n", ".py")}

    changes = plan(project, {"ships/normal_spaceship.py": b"neu\n"}, known)

    assert changes == [Change("ships/normal_spaceship.py", "eigene")]


def test_without_manifest_own_folder_stays_untouched(project: Path) -> None:
    """Beim ersten Auffrischen eines alten Projekts gibt es keine Pruefsummen."""
    changes = plan(project, {"ships/normal_spaceship.py": b"neu\n"}, {})

    assert changes == [Change("ships/normal_spaceship.py", "eigene")]


def test_without_manifest_bundled_files_are_renewed(project: Path) -> None:
    """`main_space.py` und `pyfoot\\` schreibt niemand um -- sonst blieben sie
    fuer immer auf dem alten Stand.
    """
    changes = plan(project, {"main_space.py": b"neu\n"}, {})

    assert changes == [Change("main_space.py", "aktualisiert")]


def test_computer_pycharm_setting_is_kept(project: Path) -> None:
    """PyCharm schreibt `.idea/` beim Oeffnen um (gewaehltes Python) -- das
    Auffrischen darf das nicht zuruecksetzen, auch ohne Manifest nicht."""
    (project / ".idea").mkdir()
    (project / ".idea" / "pyfoot-space.iml").write_text("vom Rechner\n", encoding="utf-8")
    changes = plan(project, {".idea/pyfoot-space.iml": b"aus dem Paket\n"}, {})

    assert changes == [Change(".idea/pyfoot-space.iml", "eigene")]


def test_missing_file_is_added(project: Path) -> None:
    changes = plan(project, {"ships/delta_spaceship.py": b"neu\n"}, {})

    assert changes == [Change("ships/delta_spaceship.py", "neu")]


def test_identical_file_stays_untouched(project: Path) -> None:
    changes = plan(project, {"main_space.py": b"start\n"}, {})

    assert changes == [Change("main_space.py", "gleich")]


def test_dropped_file_is_only_reported(project: Path) -> None:
    """Geloescht wird nichts -- vielleicht steht dort eigene Arbeit."""
    known = {"main_space.py": data_hash(b"start\n", ".py")}

    changes = plan(project, {"ships/delta_spaceship.py": b"x\n"}, known)

    assert Change("main_space.py", "entfallen") in changes


def test_own_file_is_not_overwritten(project: Path) -> None:
    changes = [Change("ships/normal_spaceship.py", "eigene")]

    hints = apply(project, {"ships/normal_spaceship.py": b"neu\n"}, changes)

    assert (project / "ships" / "normal_spaceship.py").read_text(encoding="utf-8") == "alt\n"
    assert (project / "ships" / "normal_spaceship.py.neu").read_bytes() == b"neu\n"
    assert hints and "normal_spaceship.py.neu" in hints[0]


def test_new_version_has_no_py_suffix(project: Path) -> None:
    """Sonst stuende sie im Klassenbaum und mypy pruefte sie mit."""
    apply(project, {"ships/normal_spaceship.py": b"neu\n"}, [Change("ships/normal_spaceship.py", "eigene")])

    assert not list((project / "ships").glob("*.neu.py"))


# ----------------------------------------------------------------------
# Paketdateien zusammenfuehren
# ----------------------------------------------------------------------


def test_own_classes_survive_merging() -> None:
    own = INIT.replace(
        "from .sensor_spaceship import SensorSpaceship",
        "from .sensor_spaceship import SensorSpaceship\nfrom .alpha_ship import AlphaShip",
    ).replace('    "SensorSpaceship",\n]', '    "SensorSpaceship",\n    "AlphaShip",\n]')
    new = INIT.replace(
        "from .sensor_spaceship import SensorSpaceship",
        "from .sensor_spaceship import SensorSpaceship\nfrom .delta_spaceship import DeltaSpaceship",
    ).replace('    "SensorSpaceship",\n]', '    "SensorSpaceship",\n    "DeltaSpaceship",\n]')

    merged = merge_init(new, own)

    assert merged is not None
    assert "from .alpha_ship import AlphaShip" in merged
    assert "from .delta_spaceship import DeltaSpaceship" in merged
    assert '    "AlphaShip",' in merged


def test_own_class_comes_after_base_class() -> None:
    """Sonst bricht der Start ab: `partially initialized module`."""
    own = INIT.replace(
        "__all__", "from .alpha_ship import AlphaShip\n\n__all__"
    ).replace('    "SensorSpaceship",\n]', '    "SensorSpaceship",\n    "AlphaShip",\n]')

    merged = merge_init(INIT, own)

    assert merged is not None
    lines = merged.splitlines()
    assert lines.index("from .normal_spaceship import NormalSpaceship") < lines.index(
        "from .alpha_ship import AlphaShip"
    )


def test_without_own_classes_new_file_stays_as_is() -> None:
    assert merge_init(INIT, INIT) == INIT


def test_unknown_package_file_is_not_touched() -> None:
    """Wer dort von Hand aufgeraeumt hat, soll es so wiederfinden."""
    assert merge_init("# nichts drin\n", INIT) is None


def test_line_endings_do_not_double() -> None:
    """Auf Windows machte ein unachtsames Schreiben aus `\\r\\n` ein `\\r\\r\\n`."""
    own = INIT.replace("\n", "\r\n").replace(
        "from .sensor_spaceship import SensorSpaceship\r\n",
        "from .sensor_spaceship import SensorSpaceship\r\nfrom .alpha_ship import AlphaShip\r\n",
    ).replace('    "SensorSpaceship",\r\n]', '    "SensorSpaceship",\r\n    "AlphaShip",\r\n]')

    merged = merge_init(INIT.replace("\n", "\r\n"), own)

    assert merged is not None
    assert "\r\r" not in merged


# ----------------------------------------------------------------------
# Backup
# ----------------------------------------------------------------------


def test_backup_contains_project(project: Path) -> None:
    (project / "ships" / "__pycache__").mkdir()
    (project / "ships" / "__pycache__" / "x.pyc").write_bytes(b"0")

    target = backup(project, when="probe")

    with zipfile.ZipFile(target) as archive:
        names = archive.namelist()
    assert "ships/normal_spaceship.py" in names
    assert not [n for n in names if "__pycache__" in n]


# ----------------------------------------------------------------------
# Manifest
# ----------------------------------------------------------------------


def test_manifest_does_not_list_itself() -> None:
    """Seine eigene Pruefsumme koennte er nicht kennen."""
    text = manifest_of({"tools/paket.json": b"{}", "main_space.py": b"x\n"}, "2026-10-01")

    assert "tools/paket.json" not in text
    assert "main_space.py" in text


# ----------------------------------------------------------------------
# Neueste Version von GitHub
#
# Hier laeuft kein echtes git: Ein nachgebauter Ablauf legt an, was ein
# Klonen anlegen wuerde, und merkt sich die Befehle. So pruefen die Tests
# ohne Netz, was das Werkzeug verlangt.
# ----------------------------------------------------------------------

LS_REMOTE = """\
1111111111111111111111111111111111111111\trefs/tags/v0.9.0
2222222222222222222222222222222222222222\trefs/tags/v0.10.0
3333333333333333333333333333333333333333\trefs/tags/v0.2.5
4444444444444444444444444444444444444444\trefs/tags/probe
"""

SPACE_PYPROJECT = """\
[tool.sae-gmo.pyfoot]
version = "0.3.0"
repository = "https://example.org/pyfoot"

[tool.sae-gmo.neighbours]
pyfoot = "../pyfoot"
"""


class FakeRunner:
    """Merkt sich die Befehle und legt an, was sie anlegen wuerden."""

    def __init__(self, ls_remote: str = LS_REMOTE, build: bool = True) -> None:
        self.ls_remote = ls_remote
        self.build = build
        self.commands: list[list[str]] = []

    def __call__(self, command: list[str], cwd: Path | None) -> str:
        self.commands.append(command)
        if "ls-remote" in command:
            return self.ls_remote
        if "clone" in command:
            target = Path(command[-1])
            target.mkdir(parents=True)
            if "pyfoot-space" in target.name:
                (target / "pyproject.toml").write_text(SPACE_PYPROJECT, encoding="utf-8")
        elif command[-3:-1] == ["--folder", "--out"] and self.build:
            package = Path(command[-1]) / "Space"
            package.mkdir(parents=True)
            (package / "main_space.py").write_text("neu\n", encoding="utf-8")
        return ""


def test_newest_tag_is_determined_numerically() -> None:
    """`v0.10.0` ist neuer als `v0.9.0`, auch wenn es als Text kleiner ist."""
    assert newest_tag(LS_REMOTE) == "v0.10.0"


def test_without_version_tag_there_is_no_newest() -> None:
    """Andere Tags zaehlen nicht."""
    assert newest_tag("abc\trefs/tags/probe\n") is None
    assert newest_tag("") is None


def test_url_is_in_pyproject(tmp_path: Path) -> None:
    """Die Adresse kommt aus `[project.urls]`, sonst gilt die Vorgabe."""
    assert repository_of(tmp_path) == REPOSITORY

    (tmp_path / "pyproject.toml").write_text(
        '[project.urls]\nRepository = "https://example.org/space"\n', encoding="utf-8"
    )
    assert repository_of(tmp_path) == "https://example.org/space"


def test_own_pyproject_names_repository() -> None:
    """Das ausgelieferte Projekt fragt am richtigen Ort nach."""
    assert repository_of(PROJECT_ROOT) == REPOSITORY


def test_git_never_asks_for_login() -> None:
    """Gespeicherte Anmeldungen bleiben aus -- das Repository ist oeffentlich."""
    runner = FakeRunner()
    latest_tag("https://example.org/space", run=runner)

    command = runner.commands[0]
    assert command[1:3] == ["-c", "credential.helper="]
    assert command[-4:] == ["ls-remote", "--tags", "--refs", "https://example.org/space"]


def test_git_does_not_convert_line_endings(tmp_path: Path) -> None:
    """Mit `core.autocrlf=true` gingen sonst die PDFs beim Klonen kaputt."""
    runner = FakeRunner()
    fetch_package("https://example.org/space", "v0.10.0", tmp_path, run=runner)

    for command in (c for c in runner.commands if "clone" in c):
        index = command.index("core.autocrlf=false")
        assert command[index - 1] == "-c"


def test_without_tag_this_is_reported() -> None:
    """Ein Repository ohne Version ist ein Fehler, kein leeres Paket."""
    with pytest.raises(FetchFailed, match="keine Version"):
        latest_tag("https://example.org/space", run=FakeRunner(ls_remote=""))


def test_without_git_this_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    """Fehlt git, sagt die Meldung genau das."""
    monkeypatch.setattr("update_space.shutil.which", lambda name: None)

    with pytest.raises(FetchFailed, match="git ist auf diesem Rechner nicht"):
        latest_tag("https://example.org/space", run=FakeRunner())


def test_package_is_built_from_tagged_state(tmp_path: Path) -> None:
    """Geholt wird der Tag, dazu PyFoot in der Version, die er festlegt."""
    runner = FakeRunner()

    package = fetch_package("https://example.org/space", "v0.10.0", tmp_path, run=runner)

    assert (package / "main_space.py").read_text(encoding="utf-8") == "neu\n"
    clones = [c for c in runner.commands if "clone" in c]
    assert clones[0][-4:] == ["--branch", "v0.10.0", "https://example.org/space",
                             str(tmp_path / "pyfoot-space")]
    assert clones[1][-4:] == ["--branch", "v0.3.0", "https://example.org/pyfoot",
                             str((tmp_path / "pyfoot").resolve())]


def test_build_uses_tools_of_new_state(tmp_path: Path) -> None:
    """Was ins Paket gehoert, bestimmt die neue Version, nicht die alte."""
    runner = FakeRunner()

    fetch_package("https://example.org/space", "v0.10.0", tmp_path, run=runner)

    tools = [Path(c[1]) for c in runner.commands if c[0] == sys.executable]
    new = tmp_path / "pyfoot-space" / "tools"
    assert tools == [new / "get_pyfoot.py", new / "build_student_package.py"]


def test_missing_package_is_reported(tmp_path: Path) -> None:
    """Baut das Werkzeug nichts, endet es mit einer Meldung."""
    with pytest.raises(FetchFailed, match="nicht gebaut"):
        fetch_package(
            "https://example.org/space", "v0.10.0", tmp_path, run=FakeRunner(build=False)
        )


def test_nothing_to_do_with_newest_version(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Steht der neueste Tag schon im Manifest, wird nichts geholt."""
    monkeypatch.setattr(update_space, "_known_hashes", lambda project: ({}, "v0.10.0"))
    monkeypatch.setattr(update_space, "latest_tag", lambda repository: "v0.10.0")

    def do_not_fetch(*args: object) -> Path:
        raise AssertionError("darf nicht geholt werden")

    monkeypatch.setattr(update_space, "fetch_package", do_not_fetch)

    assert update_space.main(["--dry-run"]) == 0
    assert "schon die neueste Version (v0.10.0)" in capsys.readouterr().out


def test_without_network_zip_route_is_shown(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Geht GitHub nicht, nennt das Werkzeug den Grund und den anderen Weg."""

    def no_network(repository: str) -> str:
        raise FetchFailed("Could not resolve host: github.com")

    monkeypatch.setattr(update_space, "latest_tag", no_network)
    monkeypatch.setattr(update_space, "find_package", lambda: None)

    assert update_space.main(["--dry-run"]) == 1
    output = capsys.readouterr().out
    assert "Could not resolve host" in output
    assert "update_space.py C:" in output


def _package_zip(target: Path, version: str) -> Path:
    """Eine kleine SpaceProject.zip mit Manifest."""
    with zipfile.ZipFile(target, "w") as archive:
        archive.writestr("main_space.py", "start\n")
        archive.writestr(update_space.MANIFEST, f'{{"version": "{version}", "dateien": {{}}}}')
    return target


def _github_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    def no_network(repository: str) -> str:
        raise FetchFailed("Das Paket wurde nicht gebaut.")

    monkeypatch.setattr(update_space, "latest_tag", no_network)
    monkeypatch.setattr(update_space, "_known_hashes", lambda project: ({}, "v0.1.3"))


def test_without_github_download_link_is_named(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Statt eines Platzhalters: der feste Link und der echte Ordner Downloads."""
    _github_unavailable(monkeypatch)
    monkeypatch.setattr(update_space, "find_package", lambda: None)

    assert update_space.main(["--dry-run"]) == 1
    output = capsys.readouterr().out
    assert "releases/latest/download/SpaceProject.zip" in output
    assert str(Path.home() / "Downloads" / "SpaceProject.zip") in output
    assert "Pfad" not in output, r"kein Platzhalter C:\Pfad mehr"


def test_found_zip_is_used_with_j(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Wunsch der Lehrkraft (20.11.2026): die ZIP aus Downloads mit j uebernehmen."""
    _github_unavailable(monkeypatch)
    zip_file = _package_zip(tmp_path / "SpaceProject.zip", "v0.1.8")
    monkeypatch.setattr(update_space, "find_package", lambda: zip_file)
    monkeypatch.setattr(update_space, "_ask", lambda question: True)

    assert update_space.main(["--dry-run"]) == 0
    output = capsys.readouterr().out
    assert "Version v0.1.8" in output
    assert "v0.1.3  ->  v0.1.8" in output


def test_without_j_only_hint_is_given(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    _github_unavailable(monkeypatch)
    zip_file = _package_zip(tmp_path / "SpaceProject.zip", "v0.1.8")
    monkeypatch.setattr(update_space, "find_package", lambda: zip_file)
    monkeypatch.setattr(update_space, "_ask", lambda question: False)

    assert update_space.main(["--dry-run"]) == 1
    assert f"update_space.py {zip_file}" in capsys.readouterr().out


def test_own_version_is_not_offered(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], tmp_path: Path
) -> None:
    """Eine alte ZIP in Downloads mit derselben Version bringt nichts."""
    _github_unavailable(monkeypatch)
    zip_file = _package_zip(tmp_path / "SpaceProject.zip", "v0.1.3")
    monkeypatch.setattr(update_space, "find_package", lambda: zip_file)

    def do_not_ask(question: str) -> bool:
        raise AssertionError("darf nicht fragen")

    monkeypatch.setattr(update_space, "_ask", do_not_ask)

    assert update_space.main(["--dry-run"]) == 1
    assert "schon hast" in capsys.readouterr().out


def test_without_keyboard_no_question(monkeypatch: pytest.MonkeyPatch) -> None:
    """Umgeleitet oder im Test: nie auf eine Eingabe warten."""
    monkeypatch.setattr("sys.stdin", None)

    assert update_space._ask("Frage?") is False
