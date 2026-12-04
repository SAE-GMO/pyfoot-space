"""Fehler im Kurs: Fehlerfenster statt Absturz (Editor-Anforderungen H1 bis H8).

Die Bibliothek prueft das Verhalten allgemein. Hier geht es um die Fehler,
die im Kurs tatsaechlich vorkommen -- und um den Weg, auf dem Schueler:innen
danach weiterarbeiten:

    Fehler ansehen -> Zeile korrigieren -> speichern -> R -> Start

Die beiden letzten Tests laufen in einem eigenen Prozess mit einer Kopie
des Schuelerpakets. Nur so laesst sich eine Datei in `ships/` aendern, ohne
das Projekt selbst anzufassen.
"""

from __future__ import annotations

import ast
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path
from typing import Callable, Iterator

import pytest

from pyfoot import get_engine
from pyfoot.editor import codegen
from pyfoot.editor.errors import ErrorPanel
from pyfoot.engine import Engine
from space import PopupMessage, PowerUp, Spaceship, SpaceshipError, StartWorld
from space import Asteroid

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

from build_student_package import build_folder  # noqa: E402


# ----------------------------------------------------------------------
# Level0 bindet sein Raumschiff oben ein
# ----------------------------------------------------------------------


def test_level0_imports_spaceship_with_other_imports() -> None:
    """Wunsch des Auftraggebers: Imports stehen oben -- das sollen die
    Schueler:innen so lernen. Eine spaete Einfuhr mitten im Code faellt hier auf.
    """
    tree = ast.parse((PROJECT_ROOT / "levels" / "level0.py").read_text(encoding="utf-8"))

    top_level = [
        node
        for node in tree.body
        if isinstance(node, ast.ImportFrom) and node.module == "ships"
    ]
    assert [alias.name for node in top_level for alias in node.names] == ["NormalSpaceship"]

    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            embedded = [n for n in ast.walk(node) if isinstance(n, (ast.Import, ast.ImportFrom))]
            assert not embedded, f"Import innerhalb von {node.name}()"


def test_vscode_saves_on_window_switch() -> None:
    """Ohne Speichern gibt es nichts neu einzulesen (H7)."""
    settings = json.loads(
        (PROJECT_ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8")
    )
    assert settings["files.autoSave"] == "onFocusChange"


def test_vscode_defaults_for_class() -> None:
    """Strg + Mausrad vergroessert die Schrift; helles Farbschema.

    Im Projektordner statt im Benutzerprofil, weil die Schule die Profile bei
    jedem Neustart zuruecksetzt (Wunsch der Lehrkraft, 13.11.2026).
    "Default Light Modern" ist die alte Kennung; neuere Versionen von VS Code
    setzen sie selbst in "Light Modern" um, aeltere (MNS+ 1.105) kennen nur sie.
    """
    settings = json.loads(
        (PROJECT_ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8")
    )
    assert settings["editor.mouseWheelZoom"] is True
    assert settings["workbench.colorTheme"] == "Default Light Modern"


def test_vscode_ai_features_are_off() -> None:
    """Copilot und Chat sind im Projekt abgeschaltet (Wunsch der Lehrkraft, 19.11.2026).

    Gilt fuer jedes Projekt, das Schueler:innen bekommen -- auch fuer die
    Projekte zu HUEs und Klassenarbeiten (Leistungsueberpruefungen, Regel zu
    KI-Funktionen in der Entwicklungsumgebung).
    """
    settings = json.loads(
        (PROJECT_ROOT / ".vscode" / "settings.json").read_text(encoding="utf-8")
    )
    assert settings["chat.disableAIFeatures"] is True


# ----------------------------------------------------------------------
# Die Raumschiff-Fehler im laufenden Editor
# ----------------------------------------------------------------------


class Arena(StartWorld):
    """Kleine Welt: ein PowerUp-freies Startfeld, rechts ein Asteroid."""

    __slots__ = ()

    START = (0, 1)

    def __init__(self) -> None:
        super().__init__(4, 3)

    def prepare(self) -> None:
        self.add_object(Asteroid(), 2, 1)


class LeavesTheWorld(Spaceship):
    __slots__ = ()

    def init(self) -> None:
        self.turn_left()
        self.move(5)


class HitsTheAsteroid(Spaceship):
    __slots__ = ()

    def init(self) -> None:
        self.move()
        self.move()


class CollectsNothing(Spaceship):
    __slots__ = ()

    def init(self) -> None:
        self.collect_power_up()


class DropsWithoutPowerUps(Spaceship):
    __slots__ = ()

    def __init__(self) -> None:
        super().__init__(0)

    def init(self) -> None:
        self.drop_power_up()


class TypoInName(Spaceship):
    __slots__ = ()

    def init(self) -> None:
        self.mvoe()  # type: ignore[attr-defined]


def run_in_editor(
    monkeypatch: pytest.MonkeyPatch, ship_class: type[Spaceship]
) -> tuple[Engine, Spaceship]:
    """Setzt das Raumschiff in die Arena und drueckt einmal Start.

    Die Ereignisschleife liefert statt echter Fensterereignisse genau einen
    Druck auf Start. Danach wird das Fenster geschlossen, sobald nichts mehr
    laeuft.
    """
    engine = get_engine()
    engine.enable_ui()
    engine.step_duration = 0.0
    world = Arena()
    ship = ship_class()
    world.add_object(ship, *Arena.START)
    engine.set_world(world)

    steps: Iterator[Callable[[Engine], None]] = iter([Engine.resume])

    def fake_pump(self: Engine) -> None:
        try:
            next(steps)(self)
        except StopIteration:
            if self._paused or not self._in_act_cycle:
                self._running = False

    monkeypatch.setattr(Engine, "_pump_events", fake_pump)
    engine.run()
    return engine, ship


def panel_of(engine: Engine) -> ErrorPanel:
    panel = engine.error_panel
    assert panel is not None, "Das Fehlerfenster haette offen sein muessen."
    return panel


@pytest.mark.parametrize(
    ("ship_class", "hint", "cell"),
    [
        (LeavesTheWorld, "Hilfe, ich verlasse die Welt!", (0, 0)),
        (HitsTheAsteroid, "Autsch, ein Asteroid!", (1, 1)),
        (CollectsNothing, "Hier ist kein PowerUp!", (0, 1)),
        (DropsWithoutPowerUps, "Keine PowerUps mehr an Bord!", (0, 1)),
    ],
)
def test_every_spaceship_error_opens_error_window(
    monkeypatch: pytest.MonkeyPatch,
    ship_class: type[Spaceship],
    hint: str,
    cell: tuple[int, int],
) -> None:
    """H2: alle vier Fehler gleich -- das Programm laeuft weiter."""
    engine, ship = run_in_editor(monkeypatch, ship_class)

    report = panel_of(engine).report
    assert report.name == SpaceshipError.__name__
    assert report.title == "Fehler mitten im Lauf"
    assert engine.is_paused()
    # Der Hinweis in der Welt bleibt wie bisher.
    assert engine.world.objects(PopupMessage), f"'{hint}' fehlt in der Welt."
    # Das Raumschiff steht auf dem letzten gueltigen Feld.
    assert (ship.x, ship.y) == cell


def test_python_error_in_spaceship_with_german_hint(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    engine, _ = run_in_editor(monkeypatch, TypoInName)

    report = panel_of(engine).report
    assert report.name == "AttributeError"
    assert "noch nicht geschrieben" in report.hint


def test_shows_line_in_own_code(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """H3: nicht `spaceship.py`, wo der Fehler ausgeloest wird.

    Die Schuelerklassen liegen in `ships/`. Hier stehen sie in dieser
    Testdatei -- deshalb wird fuer den Test dieser Ordner angemeldet.
    """
    monkeypatch.setattr(codegen, "_actor_folder", Path(__file__).resolve().parent)
    engine, _ = run_in_editor(monkeypatch, HitsTheAsteroid)

    report = panel_of(engine).report
    assert report.file == Path(__file__).resolve()
    assert report.code == "self.move()"


def test_without_registration_library_would_be_there(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Gegenprobe zu H3: Ohne angemeldeten Ordner fuehrt die Spur in `space/`."""
    monkeypatch.setattr(codegen, "_actor_folder", PROJECT_ROOT / "ships")
    monkeypatch.setattr(codegen, "_world_folder", PROJECT_ROOT / "levels")
    engine, _ = run_in_editor(monkeypatch, HitsTheAsteroid)

    report = panel_of(engine).report
    assert report.file is not None
    assert report.file.name == "spaceship.py"


def test_power_up_outside_world_is_reported() -> None:
    """H8: Vorher stand es still und unsichtbar neben der Welt."""
    world = Arena()
    with pytest.raises(ValueError, match="ausserhalb der Welt"):
        world.add_object(PowerUp(), 4, 0)


# ----------------------------------------------------------------------
# Der ganze Weg in einer Kopie des Schuelerpakets
# ----------------------------------------------------------------------


@pytest.fixture
def package(tmp_path: Path) -> Path:
    """Ein frisch gebautes Schuelerpaket in einem Testordner."""
    return build_folder(tmp_path / "Space").target


def run_script(folder: Path, script: str, *arguments: str) -> subprocess.CompletedProcess[str]:
    """Fuehrt ein Programm im Paketordner aus -- ohne sichtbares Fenster."""
    environment = dict(os.environ)
    environment.update(
        SDL_VIDEODRIVER="dummy",
        SDL_AUDIODRIVER="dummy",
        PYTHONIOENCODING="utf-8",
        PYTHONDONTWRITEBYTECODE="1",
    )
    environment.pop("PYFOOT_UI", None)
    return subprocess.run(
        [sys.executable, script, *arguments],
        cwd=folder,
        env=environment,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )


CONTINUE_WORK = textwrap.dedent(
    """
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path.cwd()))

    from pyfoot import enable_ui, get_engine, set_world
    from levels import Level0

    enable_ui()
    set_world(Level0())
    engine = get_engine()

    def schiff():
        return [a for a in engine.world.objects() if type(a).__name__ == "NormalSpaceship"][0]

    datei = Path("ships/normal_spaceship.py")
    original = datei.read_text(encoding="utf-8")

    # 1. Die Schuelerin aendert ihre Datei -- das Schiff soll 20 Felder fliegen.
    alt = schiff()
    datei.write_text(original.replace("self.move()", "self.move(20)", 1), encoding="utf-8")
    engine._perform_reset()
    neu = schiff()
    print("NEUE_KLASSE", type(neu) is not type(alt))
    print("NEUER_CODE", 20 in type(neu).draw_letter.__code__.co_consts)
    print("STATUS", engine.status)

    # 2. Ein Tippfehler macht die Datei unlesbar.
    welt = engine.world
    datei.write_text(original.replace("def init(self)", "def init(self", 1), encoding="utf-8")
    engine._perform_reset()
    panel = engine.error_panel
    print("FEHLER", panel.report.name if panel else None)
    print("STELLE", panel.report.location() if panel else None)
    print("WELT_BLEIBT", engine.world is welt)

    # 3. Repariert -- es geht weiter.
    datei.write_text(original, encoding="utf-8")
    engine._perform_reset()
    print("REPARIERT", engine.error_panel is None)
    """
)


def test_change_file_and_reset(package: Path) -> None:
    """H7 mit dem echten Projekt: `levels` bindet `ships` oben ein."""
    (package / "probe_weiterarbeiten.py").write_text(CONTINUE_WORK, encoding="utf-8")

    result = run_script(package, "probe_weiterarbeiten.py")
    lines = dict(
        line.split(" ", 1) for line in result.stdout.splitlines() if " " in line
    )

    assert result.returncode == 0, result.stderr
    assert lines["NEUE_KLASSE"] == "True"
    assert lines["NEUER_CODE"] == "True"
    assert lines["STATUS"].startswith("Neu eingebunden: normal_spaceship.py")
    assert lines["FEHLER"] == "SyntaxError"
    assert lines["STELLE"].startswith("ships/normal_spaceship.py, Zeile")
    assert lines["WELT_BLEIBT"] == "True"
    assert lines["REPARIERT"] == "True"


def test_error_at_start_with_summary(package: Path) -> None:
    """H6: Vor dem Fenster gibt es nur die Konsole -- dort steht, wo es klemmt."""
    file = package / "ships" / "normal_spaceship.py"
    text = file.read_text(encoding="utf-8")
    file.write_text(text.replace("def init(self)", "def init(self", 1), encoding="utf-8")

    result = run_script(package, "main_editor.py")

    assert result.returncode != 0
    output = result.stderr
    assert "Traceback" in output
    assert "Fehler vor dem Start: SyntaxError" in output
    assert "Stelle: ships/normal_spaceship.py:" in output
