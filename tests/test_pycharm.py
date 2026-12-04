"""Die Startkonfigurationen fuer PyCharm (`.run/`).

PyCharm liest sie beim Oeffnen des Projektordners und bietet sie oben rechts
zur Wahl an. Getestet werden kann hier nur ihr Inhalt, nicht PyCharm selbst.
"""

from __future__ import annotations

import sys
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

from build_student_package import PACKAGE_NAME  # noqa: E402

CONFIGURATIONS = sorted((PROJECT_ROOT / ".run").glob("*.run.xml"))


def _options(file: Path) -> tuple[ET.Element, dict[str, str]]:
    configuration = ET.parse(file).getroot().find("configuration")
    assert configuration is not None
    options = {
        o.get("name", ""): o.get("value", "") for o in configuration.findall("option")
    }
    return configuration, options


def test_both_run_configurations_exist() -> None:
    assert [d.name for d in CONFIGURATIONS] == ["Editor.run.xml", "Raumschiff.run.xml"]


@pytest.mark.parametrize("file", CONFIGURATIONS, ids=lambda d: d.stem)
def test_start_script_exists(file: Path) -> None:
    _, options = _options(file)
    script = options["SCRIPT_NAME"].replace("$PROJECT_DIR$", str(PROJECT_ROOT))

    assert Path(script).is_file()


@pytest.mark.parametrize("file", CONFIGURATIONS, ids=lambda d: d.stem)
def test_started_in_project_folder(file: Path) -> None:
    """Sonst stimmen die relativen Pfade nicht -- wie `cwd` in VS Code."""
    _, options = _options(file)

    assert options["WORKING_DIRECTORY"] == "$PROJECT_DIR$"


@pytest.mark.parametrize("file", CONFIGURATIONS, ids=lambda d: d.stem)
def test_module_is_named_like_package_folder(file: Path) -> None:
    """PyCharm benennt das Modul nach dem geoeffneten Ordner.

    Die Schueler:innen oeffnen `SpaceProject`; heisst das Modul anders, meldet
    PyCharm die Konfiguration als fehlerhaft.
    """
    configuration, _ = _options(file)
    module = configuration.find("module")

    assert module is not None and module.get("name") == PACKAGE_NAME


@pytest.mark.parametrize("file", CONFIGURATIONS, ids=lambda d: d.stem)
def test_no_hard_coded_python(file: Path) -> None:
    """Das Python waehlt jeder Rechner selbst; ein Pfad hier passte nur auf einen."""
    _, options = _options(file)

    assert options["SDK_HOME"] == ""
    assert options["IS_MODULE_SDK"] == "true"
