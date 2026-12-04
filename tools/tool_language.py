"""Sprache der Ausgaben fuer die Werkzeuge, die Schueler:innen aufrufen.

Die Werkzeuge laufen ohne PyFoot -- etwa `check_environment.py`, das gerade
pruefen soll, ob alles da ist. Sie lesen deshalb selbst dieselbe Einstellung,
die der Editor ueber seine Schaltflaeche `Sprache` schreibt::

    [tool.pyfoot]
    language = "en"

in `pyproject.toml` des Projekts. Ohne Angabe gilt Deutsch.

Bewusst ohne `tomllib` und ohne neuere Sprachmittel: `check_environment.py`
soll auch unter einer zu alten Python-Version laufen und das melden koennen.
"""

from __future__ import annotations

import os
import re

#: Der Projektordner, aus dem Ort dieser Datei bestimmt.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

_SECTION = re.compile(r"^\[tool\.pyfoot\][ \t]*$(.*?)(?=^\[|\Z)", re.MULTILINE | re.DOTALL)
_LANGUAGE = re.compile(r"""^language[ \t]*=[ \t]*["']([A-Za-z_-]+)["']""", re.MULTILINE)

_language = None


def language(root: str = PROJECT_ROOT) -> str:
    """Die eingestellte Sprache, z. B. "en"; ohne Angabe "de"."""
    global _language
    if _language is None:
        _language = "de"
        try:
            with open(os.path.join(root, "pyproject.toml"), encoding="utf-8") as file:
                content = file.read()
        except (OSError, UnicodeDecodeError):
            content = ""
        section = _SECTION.search(content)
        found = _LANGUAGE.search(section.group(1)) if section else None
        if found and found.group(1) == "en":
            _language = "en"
    return _language


def tr(german: str, english: str) -> str:
    """Der Text in der eingestellten Sprache."""
    return english if language() == "en" else german


def set_language(code: str) -> None:
    """Legt die Sprache fest, ohne die Einstellung zu lesen (fuer Tests)."""
    global _language
    _language = code
