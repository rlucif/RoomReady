"""Portability: RoomReady must run from any folder name, including spaces and "&", and survive a rename."""

import re
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import venv_check  # noqa: E402

CODE = [ROOT / "app.py", *(ROOT / "roomready").glob("*.py"), *(ROOT / "scripts").glob("*.py"),
        ROOT / "run_windows.bat", ROOT / "run.sh", ROOT / "run_mac.sh", ROOT / "requirements.txt",
        *(ROOT / ".streamlit").glob("*.toml")]
ABSOLUTE = re.compile(r"\b[A-Za-z]:\\\\?[A-Za-z]|(?<![\w.$])/(home|Users|mnt|tmp|root)/")


def test_no_absolute_paths_in_code_or_scripts():
    hits = [f"{p.relative_to(ROOT)}:{i}" for p in CODE
            for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1) if ABSOLUTE.search(line)]
    assert not hits, f"Hard-coded absolute paths break when the folder is renamed: {hits}"


def test_windows_launcher_quotes_every_path_and_uses_crlf():
    raw = (ROOT / "run_windows.bat").read_bytes()
    assert b"\r\n" in raw and b"\n" not in raw.replace(b"\r\n", b""), "run_windows.bat needs CRLF line endings"
    text = raw.decode("utf-8")
    assert 'set "PATH=%SystemRoot%\\System32;' in text, "Git Bash's timeout/find must not shadow Windows' own"
    for var in ("%~dp0", "%CD%", "%VPY%"):
        for m in re.finditer(re.escape(var), text):
            assert text[m.start() - 1] == '"', f"{var} must be inside double quotes (paths may contain spaces or &)"


def test_launchers_install_only_into_the_venv():
    for name in ("run_windows.bat", "run.sh"):
        for line in (ROOT / name).read_text(encoding="utf-8").splitlines():
            if "pip install" in line and not line.lstrip().startswith(("REM", "#")):
                assert "VPY" in line and "-m pip" in line, f"{name}: pip must run through the venv's python: {line}"


def _fake_venv(tmp: Path, recorded: str, windows: bool) -> Path:
    venv = tmp / ".venv"
    if windows:
        (venv / "Scripts").mkdir(parents=True)
        (venv / "Scripts" / "activate.bat").write_text(f'@echo off\nset "VIRTUAL_ENV={recorded}"\n')
    else:
        (venv / "bin").mkdir(parents=True)
        (venv / "bin" / "activate").write_text(f"    export VIRTUAL_ENV='{recorded}'\n")
    return venv


def test_venv_check_spots_a_renamed_folder(tmp_path):
    venv = _fake_venv(tmp_path, r"E:\iim\T5\Digital Transformation & Emerging Technology\RoomReady\.venv", True)
    assert venv_check.venv_moved(venv)


def test_venv_check_accepts_a_venv_made_here_even_with_spaces_and_ampersand(tmp_path):
    here = tmp_path / "Digital Transformation & Emerging Technology"
    here.mkdir()
    venv = _fake_venv(here, str(here / ".venv"), False)
    assert not venv_check.venv_moved(venv)


def test_venv_check_reads_launcher_shebang(tmp_path):
    venv = tmp_path / ".venv"
    (venv / "bin").mkdir(parents=True)
    (venv / "bin" / "streamlit").write_text("#!/old/place/.venv/bin/python3\nimport sys\n")
    assert venv_check.venv_moved(venv)


def test_project_runs_from_a_path_with_spaces_and_ampersand(tmp_path):
    dest = tmp_path / "Digital Transformation & Emerging Technology" / "Room Ready"
    (dest / "data").mkdir(parents=True)
    shutil.copytree(ROOT / "roomready", dest / "roomready", ignore=shutil.ignore_patterns("__pycache__"))
    shutil.copy(ROOT / "data" / "hotel_bookings.csv.gz", dest / "data")
    code = ("from pathlib import Path; from roomready import forecast, integration, scenario; "
            "assert forecast.DATA.exists(); "
            "log = integration.EventLog(Path('data') / 'event_log.sqlite', 'test'); "
            "assert len(scenario.generate_day(1).arrivals) > 0; print('ok')")
    out = subprocess.run([sys.executable, "-c", code], cwd=dest, capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "ok" in out.stdout, out.stderr
