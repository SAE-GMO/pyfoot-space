"""Prueft, was fuer PyFoot bereits vorhanden ist und was noch fehlt.

Das Skript meldet den Ist-Zustand und gibt anschliessend genau die Befehle
aus, die noch noetig sind -- passend dazu, ob Administratorrechte vorliegen
oder nicht. Fehlen Pflichtpakete, **bietet** es an, sie gleich zu
installieren; ohne ausdrueckliches "j" aendert es nichts. (An der Schule
installiert der IT-Support.)

Aufruf (im Projektordner):
    python tools\\check_environment.py

Ebenso aus dem Ordner `tools` heraus (`python check_environment.py`), in
VS Code ueber *Ausfuehren* -> *Ohne Debuggen ausfuehren* oder in PyCharm per
Rechtsklick auf die Datei -> *Run*.

Es kommt bewusst ohne fremde Pakete aus und laeuft auch mit aelteren
Python-Versionen, damit es eine zu alte Version melden kann, statt daran zu
scheitern.
"""

from __future__ import annotations

import importlib
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from typing import Callable

#: Der Projektordner, aus dem Ort dieser Datei bestimmt.
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

# Beim Aufruf eines Skripts legt Python nur dessen Ordner in den Suchpfad --
# hier also 'tools'. Die mitgelieferte Bibliothek liegt aber eine Ebene hoeher.
# Ohne diese Zeile meldet die Pruefung 'pyfoot' faelschlich als fehlend.
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

# pygame gibt beim Einbinden eine Begruessung aus, die den Bericht
# unuebersichtlich macht.
os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
# Kein Fenster oeffnen: Die Pruefung soll auch ohne Bildschirm laufen.
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")

# Die Sprache der Ausgaben liest ein Modul im selben Ordner.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tool_language import tr  # noqa: E402

MINIMUM_PYTHON = (3, 11)

#: Die neueste Python-Version, fuer die es pygame als fertiges Paket gibt
#: (pygame 2.6.1, Stand 11/2026). Bei neueren Versionen versucht pip, pygame
#: selbst zu uebersetzen, und scheitert. Gleicher Wert in `setup_python.bat`.
NEWEST_PYTHON_FOR_PYGAME = (3, 13)

#: Ohne diese Pakete laeuft das Projekt nicht.
#: PyFoot wird nicht installiert, sondern liegt als Ordner im Projekt.
#: Geprueft wird trotzdem, ob es sich einbinden laesst -- sonst fehlt oder
#: klemmt die mitgelieferte Kopie.
REQUIRED_PACKAGES = [
    ("pyfoot", "pyfoot", tr("mitgelieferte Lernbibliothek (Ordner pyfoot)",
                            "bundled learning library (folder pyfoot)")),
    ("pygame", "pygame", tr("Grafikausgabe -- muss installiert sein",
                            "graphics output -- must be installed")),
    ("mypy", "mypy", tr("Typpruefung auf der Konsole (tools\\check_code.py)",
                        "type checking on the console (tools\\check_code.py)")),
]

#: Diese Pakete braucht nur die Lehrkraft.
TEACHER_PACKAGES = [
    ("pytest", "pytest", tr("automatisierte Tests", "automated tests")),
    ("markdown", "markdown", tr("Arbeitsblaetter nach PDF umsetzen", "convert worksheets to PDF")),
    ("xhtml2pdf", "xhtml2pdf", tr("Arbeitsblaetter nach PDF umsetzen", "convert worksheets to PDF")),
]

OK = "[ OK   ]"
MISSING = tr("[FEHLT ]", "[ MISS ]")
WARN = "[ !    ]"


def line(status: str, label: str, detail: str = "") -> None:
    """Gibt eine Ergebniszeile aus."""
    text = "{0} {1}".format(status, label)
    if detail:
        text = "{0:<52} {1}".format(text, detail)
    print(text)


def heading(text: str) -> None:
    """Gibt eine Abschnittsueberschrift aus."""
    print("")
    print(text)
    print("-" * len(text))


def check_python() -> bool:
    """Prueft die Python-Version."""
    version = sys.version_info
    found = "{0}.{1}.{2}".format(version[0], version[1], version[2])
    needed = "{0}.{1}".format(MINIMUM_PYTHON[0], MINIMUM_PYTHON[1])

    if version[:2] > NEWEST_PYTHON_FOR_PYGAME and not pygame_installed():
        newest = "{0}.{1}".format(*NEWEST_PYTHON_FOR_PYGAME)
        line(WARN, "Python " + found, tr(
            "zu neu fuer pygame, passend: " + needed + " bis " + newest,
            "too new for pygame, suitable: " + needed + " to " + newest,
        ))
        print(tr(
            "         pygame gibt es bisher nur bis Python " + newest + ". Installiere\n"
            "         zusaetzlich Python " + newest + " (die neue Version darf bleiben),\n"
            "         am einfachsten mit:  tools\\setup_python.bat",
            "         pygame is only available up to Python " + newest + " so far. Also\n"
            "         install Python " + newest + " (the new version may stay),\n"
            "         easiest with:  tools\\setup_python.bat",
        ))
        return True

    if version[:2] >= MINIMUM_PYTHON:
        line(OK, "Python " + found, tr("benoetigt: ", "required: ") + needed + tr(" oder neuer", " or newer"))
        return True

    line(MISSING, "Python " + found,
         tr("zu alt, benoetigt: ", "too old, required: ") + needed + tr(" oder neuer", " or newer"))
    return False


def pygame_installed() -> bool:
    """Ob sich pygame einbinden laesst."""
    try:
        importlib.import_module("pygame")
    except Exception:
        return False
    return True


def other_python_installations() -> list[str]:
    """Sucht weitere Python-Installationen auf dem Rechner.

    Sind mehrere vorhanden, ist die haeufigste Fehlerursache, dass der Editor
    eine andere auswaehlt als die Konsole -- dann fehlen dort die Pakete,
    obwohl sie installiert sind.
    """
    found: list[str] = []
    launcher = shutil.which("py")
    if launcher is None:
        return found

    try:
        result = subprocess.run(
            [launcher, "-0p"], capture_output=True, text=True, timeout=30, shell=True
        )
    except Exception:
        return found

    current = os.path.normcase(os.path.abspath(sys.executable))
    for row in result.stdout.splitlines():
        parts = row.split()
        for part in parts:
            if part.lower().endswith("python.exe"):
                path = part.strip('"')
                if os.path.normcase(os.path.abspath(path)) != current:
                    found.append(path)
    return found


def check_pip() -> bool:
    """Prueft, ob pip verfuegbar ist."""
    try:
        import pip  # noqa: F401
    except ImportError:
        line(MISSING, "pip", tr("Paketverwaltung fehlt", "package manager missing"))
        return False

    line(OK, "pip", tr("Paketverwaltung vorhanden", "package manager present"))
    return True


def check_package(module_name: str, purpose: str) -> bool:
    """Prueft, ob ein Paket eingebunden werden kann."""
    try:
        importlib.import_module(module_name)
    except Exception:
        line(MISSING, module_name, purpose)
        return False

    line(OK, module_name, purpose)
    return True


def site_packages_writable() -> bool:
    """Prueft, ob ohne Adminrechte in die Paketablage geschrieben werden kann."""
    target = sysconfig.get_paths().get("purelib", "")
    return bool(target) and os.access(target, os.W_OK)


def in_virtual_environment() -> bool:
    """Prueft, ob gerade eine virtuelle Umgebung aktiv ist."""
    return sys.base_prefix != sys.prefix


def check_project_folder() -> bool:
    """Prueft, ob das Skript aus dem Projektordner heraus laeuft."""
    current = os.getcwd()
    expected = ["space", "tools"]
    missing = [name for name in expected if not os.path.isdir(os.path.join(current, name))]

    label = tr("Projektordner", "project folder")
    if not missing:
        line(OK, label, current)
        return True

    # Rechtsklick auf `tools` -> "In integriertem Terminal oeffnen" landet hier.
    # Fuer diese Pruefung genuegt das; die Programme starten aber eine Ebene hoeher.
    tools = os.path.join(PROJECT_ROOT, "tools")
    if os.path.normcase(os.path.abspath(current)) == os.path.normcase(tools):
        line(OK, label, PROJECT_ROOT)
        print(tr(
            "         Das Terminal steht im Ordner tools. Vor 'python main_editor.py'\n"
            "         eine Ebene hoeher wechseln:  cd ..",
            "         The terminal is in the folder tools. Before 'python main_editor.py'\n"
            "         go one level up:  cd ..",
        ))
        return True

    line(WARN, label, tr("fehlende Unterordner: ", "missing subfolders: ") + ", ".join(missing))
    print(tr("         Das Terminal steht vermutlich im falschen Ordner.",
             "         The terminal is probably in the wrong folder."))
    return False


#: Erweiterungen, die VS Code fuer den Kurs braucht.
#: Pylance liefert die Typwarnungen, die Schueler:innen waehrend des Schreibens
#: im Editor sehen. Ohne Pylance bleiben Typfehler unbemerkt -- deshalb wird es
#: hier eigens geprueft und nicht als selbstverstaendlich vorausgesetzt.
VSCODE_EXTENSIONS = [
    ("ms-python.python", tr("Python-Unterstuetzung", "Python support")),
    ("ms-python.vscode-pylance", tr("Typwarnungen im Editor", "type warnings in the editor")),
]


def check_vscode() -> bool:
    """Prueft, ob VS Code samt der benoetigten Erweiterungen eingerichtet ist."""
    executable = shutil.which("code")
    if executable is None:
        line(WARN, "VS Code", tr("nicht im Suchpfad gefunden", "not found on the search path"))
        return False

    line(OK, "VS Code", executable)

    try:
        result = subprocess.run(
            [executable, "--list-extensions"],
            capture_output=True,
            text=True,
            timeout=60,
            shell=True,
        )
    except Exception:
        line(WARN, tr("Erweiterungen", "extensions"), tr("liessen sich nicht pruefen", "could not be checked"))
        return False

    installed = result.stdout.lower()
    complete = True
    for extension, purpose in VSCODE_EXTENSIONS:
        if extension in installed:
            line(OK, extension, purpose)
        else:
            line(MISSING, extension, purpose)
            complete = False

    return complete


#: Von PyCharm gesetzt: beim Start ueber eine Startkonfiguration bzw. in
#: seinem eigenen Terminal. Wert: erwarteter Anfang.
PYCHARM_HINTS = [("PYCHARM_HOSTED", ""), ("TERMINAL_EMULATOR", "JetBrains")]


def running_in_pycharm() -> bool:
    """Gibt an, ob dieses Skript aus PyCharm heraus gestartet wurde."""
    for variable, start in PYCHARM_HINTS:
        value = os.environ.get(variable)
        if value and value.startswith(start):
            return True
    return False


def find_pycharm() -> str | None:
    """Sucht ein installiertes PyCharm an den ueblichen Orten unter Windows.

    Dieselbe Suche wie in `pyfoot.editor.source`, hier ohne PyFoot, damit das
    Skript auch ohne pygame laeuft.
    """
    for name in ("pycharm64", "pycharm"):
        found = shutil.which(name)
        if found:
            return found
    found_programs = []
    for variable, rest in [("PROGRAMFILES", "JetBrains"), ("LOCALAPPDATA", "Programs")]:
        folder = os.environ.get(variable)
        if not folder or not os.path.isdir(os.path.join(folder, rest)):
            continue
        for entry in os.listdir(os.path.join(folder, rest)):
            program = os.path.join(folder, rest, entry, "bin", "pycharm64.exe")
            if entry.startswith("PyCharm") and os.path.isfile(program):
                numbers = re.findall(r"\d+", entry)
                found_programs.append((tuple(int(n) for n in numbers), program))
    if not found_programs:
        return None
    # Bei mehreren Versionen die neueste, nach der Nummer im Ordnernamen.
    return max(found_programs)[1]


def check_editor() -> bool:
    """Prueft, ob ein Editor fuer den Kurs bereitsteht: PyCharm oder VS Code.

    PyCharm bringt seine Pruefungen selbst mit. VS Code braucht dafuer die
    Erweiterungen (`check_vscode`).
    """
    if running_in_pycharm():
        line(OK, "PyCharm", tr("dieses Skript laeuft darin", "this script runs in it"))
        return True
    if shutil.which("code") is not None:
        return check_vscode()
    pycharm = find_pycharm()
    if pycharm is not None:
        line(OK, "PyCharm", pycharm)
        return True
    line(WARN, "Editor", tr("weder VS Code noch PyCharm gefunden", "neither VS Code nor PyCharm found"))
    return False


def pip_arguments(packages: list[str]) -> list[str]:
    """Die pip-Aufrufargumente fuer die vorliegende Umgebung (ohne `python`)."""
    user = [] if in_virtual_environment() or site_packages_writable() else ["--user"]
    return ["-m", "pip", "install", *user, *packages]


def pip_command(packages: list[str]) -> str:
    """Baut den passenden pip-Befehl zum Abtippen."""
    return " ".join(["python", *pip_arguments(packages)])


def offer_install(
    packages: list[str], ask: Callable[[str], str] = input
) -> bool:
    """Bietet an, fehlende Pakete gleich zu installieren.

    Gefragt wird nur, wenn jemand antworten kann -- also im Terminal, auch
    ueber *Ohne Debuggen ausfuehren* in VS Code. Installiert wird mit genau
    dem Python, das diese Pruefung ausfuehrt; so landen die Pakete dort, wo
    sie gebraucht werden, auch wenn mehrere Python-Versionen da sind.

    Returns:
        Ob installiert wurde und pip Erfolg gemeldet hat.
    """
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    print(tr("Nur auf dem eigenen Rechner -- an der Schule installiert der IT-Support.",
             "Only on your own computer -- at school, IT support installs packages."))
    try:
        answer = ask(tr("Soll ich sie jetzt installieren? [j/n] ",
                        "Shall I install them now? [y/n] ")).strip().lower()
    except EOFError:
        return False
    if answer not in ("j", "ja", "y", "yes"):
        return False
    print("")
    result = subprocess.run([sys.executable, *pip_arguments(packages)])
    return result.returncode == 0


def offer_fetch_pyfoot(
    getter: str, ask: Callable[[str], str] = input
) -> bool:
    """Bietet an, PyFoot gleich zu holen (nur im Git-Repository noetig).

    Gefragt wird wie bei `offer_install` nur, wenn jemand antworten kann.

    Returns:
        Ob geholt wurde und das Werkzeug Erfolg gemeldet hat.
    """
    if sys.stdin is None or not sys.stdin.isatty():
        return False
    try:
        answer = ask(tr("Soll ich PyFoot jetzt holen? [j/n] ",
                        "Shall I fetch PyFoot now? [y/n] ")).strip().lower()
    except EOFError:
        return False
    if answer not in ("j", "ja", "y", "yes"):
        return False
    print("")
    result = subprocess.run([sys.executable, getter])
    return result.returncode == 0


def main() -> int:
    """Fuehrt alle Pruefungen aus und meldet, was noch zu tun ist."""
    print(tr("PyFoot -- Pruefung der Arbeitsumgebung", "PyFoot -- checking the working environment"))
    print("=" * 52)

    heading(tr("Grundlagen", "Basics"))
    python_ok = check_python()
    line(OK, tr("verwendet wird", "in use"), sys.executable)
    pip_ok = check_pip()
    check_project_folder()

    others = other_python_installations()
    if others:
        line(WARN, tr("weitere Python-Installationen", "other Python installations"), str(len(others)))
        for path in others:
            print(f"         {path}")
        print(tr("         Achte darauf, dass VS Code dieselbe auswaehlt wie oben.",
                 "         Make sure VS Code selects the same one as above."))

    if in_virtual_environment():
        line(OK, tr("virtuelle Umgebung", "virtual environment"), sys.prefix)
    else:
        if site_packages_writable():
            writable = tr("schreibbar", "writable")
        else:
            writable = tr("nicht schreibbar", "not writable")
        line(OK, tr("Paketablage", "package folder"), writable)

    heading(tr("Pflichtpakete (Lehrkraft und Schueler:innen)", "Required packages (teacher and students)"))
    missing_required = []
    for package, module, purpose in REQUIRED_PACKAGES:
        if not check_package(module, purpose):
            missing_required.append(package)

    heading(tr("Zusatzpakete (nur Lehrkraft)", "Additional packages (teacher only)"))
    missing_teacher = []
    for package, module, purpose in TEACHER_PACKAGES:
        if not check_package(module, purpose):
            missing_teacher.append(package)

    heading("Editor")
    editor_ok = check_editor()

    heading(tr("Ergebnis", "Result"))

    if not editor_ok:
        print(tr(
            "Hinweis: Gearbeitet wird mit PyCharm oder mit VS Code. In VS Code\n"
            "zeigt der Editor ohne die Erweiterung ms-python.vscode-pylance\n"
            "keine Typwarnungen an. Siehe docs\\SUPPORT_VSCODE.md\n"
            "(Installationsanleitung fuer den IT-Support), Abschnitt 3.",
            "Note: The course uses PyCharm or VS Code. Without the extension\n"
            "ms-python.vscode-pylance, VS Code shows no type warnings.\n"
            "See docs\\SUPPORT_VSCODE.md (installation guide for IT support),\n"
            "section 3.",
        ))
        print("")

    if not python_ok:
        print(tr("Python muss zuerst aktualisiert werden. Siehe\ndocs\\SUPPORT_PYTHON.md, Abschnitt 3.",
                 "Python must be updated first. See\ndocs\\SUPPORT_PYTHON.md, section 3."))
        return 1

    if not pip_ok:
        print(tr("pip fehlt. Nachinstallieren mit:", "pip is missing. Install it with:"))
        print("")
        print("    python -m ensurepip --upgrade")
        return 1

    if not missing_required and not missing_teacher:
        print(tr("Alles vorhanden. Es ist nichts zu tun.", "Everything is there. Nothing to do."))
        return 0

    if "pyfoot" in missing_required:
        print(tr("Die Bibliothek PyFoot fehlt oder ist unvollstaendig.\n"
                 "Sie gehoert als Ordner 'pyfoot' in diesen Projektordner.",
                 "The library PyFoot is missing or incomplete.\n"
                 "It belongs in this project folder as the folder 'pyfoot'."))
        getter = os.path.join(PROJECT_ROOT, "tools", "get_pyfoot.py")
        if os.path.isfile(getter):
            # Aus dem Git-Repository: Dort liegt PyFoot nicht bei, sondern
            # wird in der festgelegten Version geholt.
            print(tr("Holen laesst sie sich mit:", "Fetch it with:"))
            print(r"    python tools\get_pyfoot.py")
            print("")
            if offer_fetch_pyfoot(getter):
                print("")
                print(tr("Geholt. Die Pruefung laeuft noch einmal:", "Fetched. Running the check again:"))
                return subprocess.call([sys.executable, os.path.abspath(__file__)])
        else:
            # Im Schuelerpaket ist sie immer dabei; fehlt sie, ist das Paket
            # unvollstaendig entpackt.
            print(tr("Das Paket ist vermutlich unvollstaendig entpackt. Bitte die\n"
                     "ZIP-Datei noch einmal vollstaendig entpacken.",
                     "The package was probably not unpacked completely. Please\n"
                     "unpack the ZIP file again completely."))
        print("")
        missing_required = [p for p in missing_required if p != "pyfoot"]
        if not missing_required:
            return 1

    if missing_required and in_virtual_environment():
        print(tr("Du arbeitest in einer virtuellen Umgebung:", "You are working in a virtual environment:"))
        print(f"    {sys.prefix}")
        print(tr(
            "Dort fehlen Pakete, die es ausserhalb vielleicht schon gibt.\n"
            "Entweder hier nachinstallieren (siehe unten) -- oder in VS Code\n"
            "eine andere Python-Version waehlen:\n"
            "    Strg + Umschalt + P  ->  'Python: Interpreter auswaehlen'",
            "Packages are missing there that may already exist outside it.\n"
            "Either install them here (see below) -- or choose another\n"
            "Python version in VS Code:\n"
            "    Ctrl + Shift + P  ->  'Python: Select Interpreter'",
        ))
        print("")

    if missing_required:
        if other_python_installations():
            print(tr(
                "Achtung: Auf diesem Rechner gibt es mehrere Python-Versionen.\n"
                "Fehlt ein Paket nur im Editor, aber nicht in der Konsole, hat\n"
                "VS Code die falsche ausgewaehlt. Umstellen mit:\n"
                "    Strg + Umschalt + P  ->  'Python: Interpreter auswaehlen'\n"
                f"    und diese hier waehlen: {sys.executable}",
                "Caution: There are several Python versions on this computer.\n"
                "If a package is missing only in the editor but not on the console,\n"
                "VS Code has selected the wrong one. Change it with:\n"
                "    Ctrl + Shift + P  ->  'Python: Select Interpreter'\n"
                f"    and choose this one: {sys.executable}",
            ))
            print("")

        print(tr("Fehlende Pflichtpakete:", "Missing required packages:"))
        print("")
        print("    " + pip_command(missing_required))
        print("")
        if offer_install(missing_required):
            # Frisch installierte Pakete findet dieser Lauf nicht zuverlaessig
            # (der Ordner fuer --user kann eben erst entstanden sein). Deshalb
            # prueft ein neuer Lauf.
            print("")
            print(tr("Installiert. Die Pruefung laeuft noch einmal:", "Installed. Running the check again:"))
            return subprocess.call([sys.executable, os.path.abspath(__file__)])

    if missing_teacher:
        print(tr("Fehlende Zusatzpakete (nur fuer die Lehrkraft noetig):",
                 "Missing additional packages (needed by the teacher only):"))
        print("")
        print("    " + pip_command(missing_teacher))
        print("")

    print(tr("Danach diese Pruefung erneut ausfuehren.", "Then run this check again."))
    return 1 if missing_required else 0


if __name__ == "__main__":
    raise SystemExit(main())
