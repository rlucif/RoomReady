"""Check that the project's .venv still belongs to this folder and has the packages.

A Python virtual environment is not relocatable: its activate scripts and its .exe
launchers (streamlit.exe, pip.exe, ...) store the absolute folder path from the day it
was created. After the project folder is renamed or moved, `.venv\\Scripts\\python.exe`
still runs, but `activate` and `streamlit run ...` point at the old path and fail.

The run scripts call this with the venv's own python:
    .venv\\Scripts\\python.exe scripts\\venv_check.py      (Windows)
    .venv/bin/python scripts/venv_check.py                (Mac / Linux)

Exit codes: 0 = fine, 2 = the venv was made in another folder (rebuild it),
3 = packages missing (install requirements.txt into the venv).
Standard library only, so it works before anything is installed.
"""

from __future__ import annotations

import importlib.util
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REQUIRED = ["streamlit", "pandas", "numpy", "sklearn", "scipy", "plotly"]
MOVED, MISSING = 2, 3


def _norm(p: str | Path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(p))))


def recorded_paths(venv: Path) -> list[str]:
    """Absolute paths the venv recorded when it was created (activate scripts and launcher shebangs)."""
    found = []
    bat = venv / "Scripts" / "activate.bat"
    if bat.exists():
        found += re.findall(r'set "VIRTUAL_ENV=([^"]+)"', bat.read_text(encoding="utf-8", errors="ignore"))
    sh = venv / "bin" / "activate"
    if sh.exists():
        text = sh.read_text(encoding="utf-8", errors="ignore")
        for q1, q2, bare in re.findall(r"""^\s*(?:export\s+)?VIRTUAL_ENV=(?:'([^']+)'|"([^"]+)"|(/[^\s'"]+))""", text, re.M):
            found.append(q1 or q2 or bare)
    for launcher in (venv / "Scripts" / "streamlit.exe", venv / "bin" / "streamlit"):
        if launcher.exists():
            data = launcher.read_bytes()
            hits = re.findall(rb"#!\"?([^\r\n\"]+?python[^\r\n\"]*)\"?\s*[\r\n]", data)
            if hits:   # the shebang is appended near the end of the launcher, so take the last one
                exe = Path(hits[-1].decode("utf-8", errors="ignore").strip())
                found.append(str(exe.parent.parent))   # ...\.venv\Scripts\python.exe -> ...\.venv
    return found


def venv_moved(venv: Path) -> bool:
    here = _norm(venv)
    return any(_norm(p) != here for p in recorded_paths(venv) if os.path.isabs(p) or re.match(r"^[A-Za-z]:\\", p))


def missing_packages() -> list[str]:
    return [m for m in REQUIRED if importlib.util.find_spec(m) is None]


def main() -> int:
    venv = ROOT / ".venv"
    if venv_moved(venv):
        print("The .venv folder was created in a different folder (the project was renamed or moved).")
        return MOVED
    missing = missing_packages()
    if missing:
        print("Packages missing from .venv: " + ", ".join(missing))
        return MISSING
    return 0


if __name__ == "__main__":
    sys.exit(main())
