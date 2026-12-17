# Runs Jarvis in this console (to test it or see errors). Ctrl+C to stop.
# If Jarvis already runs in the background, stop it first: .\scripts\autostart.ps1 -Remove
Set-Location $PSScriptRoot
if (-not (Test-Path .\.venv\Scripts\python.exe)) { Write-Host "Run install.ps1 first." -ForegroundColor Yellow; exit 1 }
.\.venv\Scripts\python.exe run.py
