"""Gemeinsame Testvorbereitung.

Die Tests laufen ohne sichtbares Fenster. Dazu wird der pygame-Grafiktreiber
auf 'dummy' gesetzt, bevor pygame das erste Mal importiert wird.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402

from pyfoot.engine import Engine  # noqa: E402


@pytest.fixture(autouse=True)
def fresh_engine() -> None:
    """Sorgt dafuer, dass jeder Test mit einer frischen Engine startet."""
    Engine._reset_for_tests()


@pytest.fixture(autouse=True)
def german_texts(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Jeder Test beginnt auf Deutsch, unabhaengig von `pyproject.toml`.

    Gilt fuer PyFoot und Space wie fuer die Werkzeuge in `tools/`. Wer die
    Sprache umstellt, schreibt in eine Datei im Testordner.
    """
    from pyfoot import texts

    monkeypatch.setattr(texts, "_config", tmp_path / "pyproject.toml")
    monkeypatch.setattr(texts, "_language", None)
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))
    import tool_language

    monkeypatch.setattr(tool_language, "_language", "de")
