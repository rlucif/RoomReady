@echo off
setlocal
REM Run RoomReady on Windows. Uses a local .venv (rebuilt if the folder moves). From Git Bash use ./run.sh.
cd /d "%~dp0"
REM Windows' timeout/find before Git Bash's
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
