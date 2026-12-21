$ErrorActionPreference = 'Stop'
Set-Location (Split-Path -Parent $PSScriptRoot)
$python = '.launcher-venv\Scripts\python.exe'
if (!(Test-Path $python)) { throw 'Install launcher dependencies first.' }
& $python -m pip install 'pyinstaller>=6,<7'
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller installation failed.' }
& $python -m PyInstaller --noconfirm --clean --onefile --windowed --name '2D Studio' --icon 'launcher/assets/icon.ico' --add-data 'launcher/assets;assets' --paths backend --distpath launcher --workpath .launcher-venv/build --specpath .launcher-venv launcher/main.py
if ($LASTEXITCODE -ne 0) { throw 'Launcher build failed.' }
Write-Host 'Built launcher/2D Studio.exe'
