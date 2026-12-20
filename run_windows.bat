@echo off
setlocal
REM RoomReady: one-click local run on Windows. Double-click it, or run it from Command Prompt or PowerShell.
REM From Git Bash use ./run.sh instead: Git Bash cannot start a .bat whose folder path contains "&".
REM The first run creates a private Python environment in .venv - nothing is installed globally.
REM It needs internet and takes 1-2 min. All paths below are relative to this folder, so the folder
REM can have any name; if it is renamed or moved, the old .venv is detected and rebuilt.
cd /d "%~dp0"
REM Use Windows' own timeout and find, even when started from Git Bash (which puts its own versions first).
set "PATH=%SystemRoot%\System32;%SystemRoot%;%PATH%"
set "VPY=.venv\Scripts\python.exe"

echo "%CD%" | find "&" >nul
if not errorlevel 1 echo Note: this folder's path contains "&". RoomReady copes, but other tools may not. A short path without spaces or "&" is safer.

if not exist "%VPY%" goto create
"%VPY%" scripts\venv_check.py
if errorlevel 4 goto rebuild
if errorlevel 3 goto install
if errorlevel 1 goto rebuild
goto start

:rebuild
echo The .venv was made for another folder path, because the project was renamed or moved. Rebuilding it...
rmdir /s /q .venv
if exist .venv (
    echo Could not delete .venv because a program is still using it - usually VS Code's Python extension or a RoomReady window.
    echo Close VS Code and RoomReady, or end python.exe in Task Manager, then run this again.
    pause
    exit /b 1
)

:create
echo Creating a private Python environment in .venv - nothing is installed globally...
where py >nul 2>nul
if not errorlevel 1 (py -3 -m venv .venv) else (python -m venv .venv)
if not exist "%VPY%" (
    echo Python 3.10 or newer is needed. Install it from https://www.python.org/downloads/ and tick "Add python.exe to PATH".
    pause
    exit /b 1
)

:install
"%VPY%" -m pip install --upgrade pip
"%VPY%" -m pip install -r requirements.txt
if errorlevel 1 (
    echo Installing packages failed. Check the internet connection - campus Wi-Fi proxies often block pip, a phone hotspot works.
    pause
    exit /b 1
)

:start
echo Starting RoomReady at http://localhost:8501 - close this window to stop it.
start "" /b cmd /c "timeout /t 5 /nobreak >nul & start http://localhost:8501"
"%VPY%" -m streamlit run app.py
pause
