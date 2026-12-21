$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$target = Join-Path $PSScriptRoot 'start-windows.vbs'
$exe = Join-Path $PSScriptRoot '2D Studio.exe'
$icon = Join-Path $PSScriptRoot 'assets\studio-emblem.ico'
if (!(Test-Path $target) -or !(Test-Path $icon)) {
    throw 'Launcher files are missing.'
}
$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('DesktopDirectory')
$shortcut = $shell.CreateShortcut((Join-Path $desktop '2D Studio.lnk'))
if (Test-Path -LiteralPath $exe) {
    $shortcut.TargetPath = $exe
    $shortcut.Arguments = ''
} else {
    $shortcut.TargetPath = Join-Path $env:SystemRoot 'System32\wscript.exe'
    $shortcut.Arguments = '"' + $target + '"'
}
$shortcut.WorkingDirectory = $root
$shortcut.IconLocation = "$icon,0"
$shortcut.Description = '2D Studio Control Center'
$shortcut.Save()
