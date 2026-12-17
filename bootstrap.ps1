<#
.SYNOPSIS
    One-line install / update of Jarvis, from PowerShell:

        irm https://raw.githubusercontent.com/PavelGsn/jarvis/main/bootstrap.ps1 | iex

    Downloads the latest version into %USERPROFILE%\Jarvis (or $env:JARVIS_HOME) and runs install.ps1.
    Running it again updates Jarvis and keeps your settings, password and history (data\ folder).
#>
$ErrorActionPreference = "Stop"
$Repo = "PavelGsn/jarvis"
$Branch = "main"
$Dest = if ($env:JARVIS_HOME) { $env:JARVIS_HOME } else { Join-Path $HOME "Jarvis" }

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$tmp = Join-Path ([IO.Path]::GetTempPath()) ("jarvis-" + [guid]::NewGuid().ToString("N"))
New-Item -ItemType Directory -Path $tmp | Out-Null
try {
    Write-Host "Downloading Jarvis ($Repo, $Branch)..." -ForegroundColor Cyan
    $zip = Join-Path $tmp "jarvis.zip"
    Invoke-WebRequest "https://github.com/$Repo/archive/refs/heads/$Branch.zip" -OutFile $zip -UseBasicParsing
    Expand-Archive $zip -DestinationPath $tmp
    $src = Get-ChildItem $tmp -Directory | Select-Object -First 1
    New-Item -ItemType Directory -Force -Path $Dest | Out-Null
    # data\ and .venv\ are not in the archive, so existing settings and history are left untouched
    Copy-Item -Path (Join-Path $src.FullName "*") -Destination $Dest -Recurse -Force
    Get-ChildItem $Dest -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
    Write-Host "Files copied to $Dest" -ForegroundColor Cyan
} finally {
    Remove-Item $tmp -Recurse -Force -ErrorAction SilentlyContinue
}

powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $Dest "install.ps1")
