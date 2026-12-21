@echo off
setlocal
cd /d "%~dp0.."
set "PATH=%PATH%;%LOCALAPPDATA%\Microsoft\WinGet\Links"
where ffmpeg >nul 2>nul && where ffprobe >nul 2>nul && goto media_ready
where winget >nul 2>nul || (echo FFmpeg and ffprobe are required. Install them and run setup again. & exit /b 1)
winget install --id Gyan.FFmpeg --exact --accept-package-agreements --accept-source-agreements || exit /b 1
where ffmpeg >nul 2>nul && where ffprobe >nul 2>nul || (echo FFmpeg was not found. Open a new terminal and run setup again. & exit /b 1)
:media_ready
if not exist ".launcher-venv\Scripts\python.exe" (
  python -m venv .launcher-venv || exit /b 1
)
".launcher-venv\Scripts\python.exe" -m pip install -r launcher\requirements.txt || exit /b 1
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "launcher\create-shortcut.ps1" || exit /b 1
echo Launcher installed. Run launcher\start-windows.vbs.
