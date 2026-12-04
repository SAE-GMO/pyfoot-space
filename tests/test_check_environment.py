"""Tests fuer die Pruefung der Arbeitsumgebung."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import check_environment as env  # noqa: E402


def test_existing_package_is_detected() -> None:
    assert env.check_package("json", "Standardbibliothek") is True


def test_missing_package_is_detected() -> None:
    assert env.check_package("gibt_es_nicht_12345", "Testfall") is False


def test_pip_command_without_admin_rights_uses_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(env, "in_virtual_environment", lambda: False)
    monkeypatch.setattr(env, "site_packages_writable", lambda: False)

    assert env.pip_command(["pygame"]) == "python -m pip install --user pygame"


def test_pip_command_with_write_access_without_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(env, "in_virtual_environment", lambda: False)
    monkeypatch.setattr(env, "site_packages_writable", lambda: True)

    assert env.pip_command(["pygame"]) == "python -m pip install pygame"


def test_pip_command_in_venv_without_user(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(env, "in_virtual_environment", lambda: True)
    monkeypatch.setattr(env, "site_packages_writable", lambda: False)

    assert env.pip_command(["a", "b"]) == "python -m pip install a b"


class _Terminal:
    """Ein Terminal, in dem jemand antworten kann."""

    @staticmethod
    def isatty() -> bool:
        return True


def test_installs_only_after_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(sys, "stdin", _Terminal())
    monkeypatch.setattr(subprocess, "run", lambda args: calls.append(args))

    assert env.offer_install(["pygame"], ask=lambda _question: "n") is False
    assert calls == []


def test_after_yes_same_python_installs(monkeypatch: pytest.MonkeyPatch) -> None:
    """Mit dem Python, das die Pruefung ausfuehrt -- nicht mit irgendeinem."""
    calls: list[list[str]] = []

    class Result:
        returncode = 0

    def run(args: list[str]) -> Result:
        calls.append(args)
        return Result()

    monkeypatch.setattr(sys, "stdin", _Terminal())
    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr(env, "in_virtual_environment", lambda: False)
    monkeypatch.setattr(env, "site_packages_writable", lambda: False)

    assert env.offer_install(["pygame", "mypy"], ask=lambda _question: "j") is True
    assert calls == [[sys.executable, "-m", "pip", "install", "--user", "pygame", "mypy"]]


def test_without_terminal_no_question(monkeypatch: pytest.MonkeyPatch) -> None:
    """Etwa unter pytest oder in einer Ausgabe ohne Eingabe: kein Warten."""

    def ask(_question: str) -> str:
        raise AssertionError("haette nicht fragen duerfen")

    monkeypatch.setattr(sys, "stdin", None)

    assert env.offer_install(["pygame"], ask=ask) is False


def test_pyfoot_is_fetched_only_after_yes(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(sys, "stdin", _Terminal())
    monkeypatch.setattr(subprocess, "run", lambda args: calls.append(args))

    assert env.offer_fetch_pyfoot("get_pyfoot.py", ask=lambda _question: "n") is False
    assert calls == []


def test_after_yes_pyfoot_is_fetched_with_same_python(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls: list[list[str]] = []

    class Result:
        returncode = 0

    def run(args: list[str]) -> Result:
        calls.append(args)
        return Result()

    monkeypatch.setattr(sys, "stdin", _Terminal())
    monkeypatch.setattr(subprocess, "run", run)

    assert env.offer_fetch_pyfoot("get_pyfoot.py", ask=lambda _question: "j") is True
    assert calls == [[sys.executable, "get_pyfoot.py"]]


def test_fetching_pyfoot_does_not_ask_without_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    def ask(_question: str) -> str:
        raise AssertionError("haette nicht fragen duerfen")

    monkeypatch.setattr(sys, "stdin", None)

    assert env.offer_fetch_pyfoot("get_pyfoot.py", ask=ask) is False


def test_tools_folder_counts_as_project_folder(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rechtsklick auf `tools` -> 'In integriertem Terminal oeffnen' (AB01d)."""
    monkeypatch.chdir(Path(env.PROJECT_ROOT) / "tools")

    assert env.check_project_folder() is True
    assert "cd .." in capsys.readouterr().out


def test_minimum_version_matches_project() -> None:
    """Die geforderte Version muss zu pyproject.toml passen."""
    pyproject = (
        Path(__file__).resolve().parent.parent / "pyproject.toml"
    ).read_text(encoding="utf-8")
    assert 'requires-python = ">=3.11"' in pyproject
    assert env.MINIMUM_PYTHON == (3, 11)


def test_too_new_python_without_pygame_is_explained(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Befund vom 06.11.2026: Python 3.15, pip scheitert beim Uebersetzen von pygame."""
    monkeypatch.setattr(sys, "version_info", (3, 15, 2, "final", 0))
    monkeypatch.setattr(env, "pygame_installed", lambda: False)

    assert env.check_python()

    output = capsys.readouterr().out
    assert "zu neu fuer pygame" in output
    assert "setup_python.bat" in output


def test_too_new_python_with_pygame_is_fine(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Gibt es pygame spaeter auch fuer neuere Versionen, stoert nichts."""
    monkeypatch.setattr(sys, "version_info", (3, 15, 2, "final", 0))
    monkeypatch.setattr(env, "pygame_installed", lambda: True)

    assert env.check_python()

    assert "zu neu" not in capsys.readouterr().out


def test_required_packages_are_complete() -> None:
    """PyFoot als Bibliothek, pygame fuer die Anzeige, mypy fuer die Typpruefung."""
    names = sorted(package for package, _module, _purpose in env.REQUIRED_PACKAGES)
    assert names == ["mypy", "pyfoot", "pygame"]


def test_pyfoot_is_required() -> None:
    """Space importiert PyFoot als Bibliothek -- ohne sie laeuft nichts."""
    names = [package for package, _module, _purpose in env.REQUIRED_PACKAGES]
    assert "pyfoot" in names


def test_teacher_packages_are_complete() -> None:
    names = sorted(package for package, _module, _purpose in env.TEACHER_PACKAGES)
    assert names == ["markdown", "pytest", "xhtml2pdf"]


def test_pylance_is_checked() -> None:
    """Pylance liefert die Warnungen im Editor und darf nicht fehlen."""
    names = [extension for extension, _purpose in env.VSCODE_EXTENSIONS]
    assert "ms-python.vscode-pylance" in names
    assert "ms-python.python" in names


def test_project_folder_is_on_search_path() -> None:
    """Sonst faende die Pruefung die mitgelieferte Bibliothek nicht.

    Beim Aufruf eines Skripts legt Python nur dessen Ordner in den Suchpfad --
    hier 'tools'. Die Bibliothek liegt aber eine Ebene hoeher.
    """
    assert env.PROJECT_ROOT in sys.path


def test_bundled_library_is_found() -> None:
    """Der Aufruf aus `tools` heraus muss pyfoot finden koennen."""
    assert env.check_package("pyfoot", "Testfall") is True


def test_other_python_installations_are_detected() -> None:
    """Mehrere Python-Versionen sind die haeufigste Ursache dafuer, dass es
    in der Konsole laeuft, ueber den Play-Knopf aber nicht."""
    others = env.other_python_installations()
    assert isinstance(others, list)
    assert sys.executable not in others


def test_no_syntax_warnings_in_script() -> None:
    """Escape-Fehler in Pfadangaben faellen sonst erst beim Aufruf auf."""
    import warnings

    source = Path(env.__file__).read_text(encoding="utf-8")
    with warnings.catch_warnings():
        warnings.simplefilter("error", SyntaxWarning)
        compile(source, env.__file__, "exec")


# ----------------------------------------------------------------------
# Editor: PyCharm oder VS Code
# ----------------------------------------------------------------------


@pytest.fixture
def empty_environment(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """Kein Editor im Suchpfad, PyCharm-Suche in einem leeren Testordner."""
    for variable in ("PYCHARM_HOSTED", "TERMINAL_EMULATOR", "LOCALAPPDATA"):
        monkeypatch.delenv(variable, raising=False)
    monkeypatch.setenv("PROGRAMFILES", str(tmp_path))
    monkeypatch.setattr("check_environment.shutil.which", lambda _name: None)
    return tmp_path


def _pycharm(folder: Path, name: str) -> Path:
    program = folder / "JetBrains" / name / "bin" / "pycharm64.exe"
    program.parent.mkdir(parents=True)
    program.write_text("", encoding="utf-8")
    return program


def test_started_from_pycharm_editor_is_there(
    empty_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PYCHARM_HOSTED", "1")

    assert env.check_editor() is True


def test_in_pycharm_terminal_editor_is_there(
    empty_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TERMINAL_EMULATOR", "JetBrains-JediTerm")

    assert env.check_editor() is True


def test_installed_pycharm_is_enough(empty_environment: Path) -> None:
    """Der Fall an der Schule: nur PyCharm, kein VS Code."""
    _pycharm(empty_environment, "PyCharm Community Edition 2022.3.3")

    assert env.check_editor() is True


def test_newest_pycharm_is_named(empty_environment: Path) -> None:
    """Der Name allein sortiert falsch: 'Community' kaeme nach '2025'."""
    _pycharm(empty_environment, "PyCharm Community Edition 2022.3.3")
    new = _pycharm(empty_environment, "PyCharm 2025.2.4")

    assert env.find_pycharm() == str(new)


def test_without_editor_there_is_a_warning(empty_environment: Path) -> None:
    assert env.check_editor() is False


def test_with_vs_code_extensions_are_checked(
    empty_environment: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("check_environment.shutil.which", lambda name: "code" if name == "code" else None)
    monkeypatch.setattr(env, "check_vscode", lambda: False)

    assert env.check_editor() is False
