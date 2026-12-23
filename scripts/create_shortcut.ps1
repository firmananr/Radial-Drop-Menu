# Membuat shortcut di Desktop dan Start Menu.
#   powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\create_shortcut.ps1 -Exe   (untuk hasil build_exe.bat)
param([switch]$Exe)
$root = Split-Path -Parent $PSScriptRoot
$ws = New-Object -ComObject WScript.Shell
if ($Exe) { $target = Join-Path $root "dist\RadialDrop\RadialDrop.exe"; $args = "" }
else      { $target = Join-Path $root ".venv\Scripts\pythonw.exe";      $args = "`"$(Join-Path $root 'main.py')`"" }
if (-not (Test-Path $target)) { Write-Error "Target tidak ditemukan: $target"; exit 1 }
foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
  $lnk = $ws.CreateShortcut((Join-Path $dir "RadialDrop.lnk"))
  $lnk.TargetPath = $target; $lnk.Arguments = $args; $lnk.WorkingDirectory = $root
  $lnk.Description = "RadialDrop - radial drop menu"; $lnk.Save()
  Write-Host "Dibuat: $dir\RadialDrop.lnk"
}
