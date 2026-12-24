# Creates a "Nooksworth" shortcut on the Desktop. Nothing else is changed.
$ErrorActionPreference = "Stop"
$python = (Get-Command python -ErrorAction SilentlyContinue).Source
if ($python) { $python = & $python -c "import sys, tkinter; print(sys.executable if sys.version_info >= (3, 10) else '')" }
if (-not $python) {
    Write-Host "Python 3.10 or newer is needed. Get it at https://www.python.org/downloads/ and run this again."
    exit 1
}
$windowless = Join-Path (Split-Path $python) "pythonw.exe"
if (-not (Test-Path $windowless)) { $windowless = $python }
$shortcutPath = Join-Path ([Environment]::GetFolderPath("Desktop")) "Nooksworth.lnk"
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($shortcutPath)
$shortcut.TargetPath = $windowless
$shortcut.Arguments = "-m nooksworth"
$shortcut.WorkingDirectory = $PSScriptRoot
$shortcut.Description = "Tidies the loose files in Downloads"
$shortcut.Save()
Write-Host "Done. Open 'Nooksworth' on your Desktop and click the A button."
