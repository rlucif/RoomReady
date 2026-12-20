"""Check .venv belongs to this folder and has the packages (stdlib only).

Exit codes: 0 ok, 2 made in another folder (rebuild), 3 packages missing.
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
    return os.path.normcase(os.path.realpath(str(p)))


def recorded_paths(venv: Path) -> list[str]:
    """Absolute paths stored in the activate scripts and launchers."""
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
            if hits:  # shebang is near the end
                exe = Path(hits[-1].decode("utf-8", errors="ignore").strip())
                found.append(str(exe.parent.parent))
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
