# Aktif/nonaktifkan autostart (HKCU\...\Run, tanpa admin).
#   scripts\autostart.ps1            -> aktifkan (mode Python/venv)
#   scripts\autostart.ps1 -Exe       -> aktifkan untuk hasil build exe
#   scripts\autostart.ps1 -Disable   -> matikan
param([switch]$Exe, [switch]$Disable)
$root = Split-Path -Parent $PSScriptRoot
$key = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
if ($Disable) { Remove-ItemProperty -Path $key -Name "RadialDrop" -ErrorAction SilentlyContinue; Write-Host "Autostart dimatikan."; exit 0 }
if ($Exe) { $cmd = "`"$(Join-Path $root 'dist\RadialDrop\RadialDrop.exe')`"" }
else      { $cmd = "`"$(Join-Path $root '.venv\Scripts\pythonw.exe')`" `"$(Join-Path $root 'main.py')`"" }
Set-ItemProperty -Path $key -Name "RadialDrop" -Value $cmd
Write-Host "Autostart aktif: $cmd"
