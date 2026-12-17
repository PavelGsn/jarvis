<#
.SYNOPSIS
    Installs (or updates) Jarvis on this PC.

.DESCRIPTION
    Safe to run again at any time: your settings, password and history (the data\ folder) are kept.
    Steps: Python 3.10+  ->  virtual environment + packages  ->  Claude Code  ->  password
           ->  start at Windows sign-in  ->  Tailscale (access from your phone).

.PARAMETER Yes
    Answer "yes" to every question (unattended install).

.PARAMETER NoAutostart
    Don't register Jarvis to start at Windows sign-in.

.PARAMETER NoTailscale
    Skip the Tailscale step.

.EXAMPLE
    .\install.ps1
    .\install.ps1 -Yes
#>
param([switch]$Yes, [switch]$NoAutostart, [switch]$NoTailscale)

$ErrorActionPreference = "Continue"
$root = $PSScriptRoot
Set-Location $root

function Write-Step($msg) { Write-Host ""; Write-Host "==> $msg" -ForegroundColor Cyan }
function Write-Ok($msg) { Write-Host "    [OK] $msg" -ForegroundColor Green }
function Write-Info($msg) { Write-Host "    $msg" }
function Write-Warn2($msg) { Write-Host "    [!] $msg" -ForegroundColor Yellow }
function Stop-Install($msg) {
    Write-Host ""
    Write-Host "[X] $msg" -ForegroundColor Red
    Write-Host "    Fix the problem above, then run the installer again." -ForegroundColor Red
    exit 1
}
function Confirm-Step($question) {
    if ($Yes) { return $true }
    $a = Read-Host "    $question [Y/n]"
    return ($a -eq "" -or $a -match '^(y|yes|o|oui)$')
}
function Update-PathFromRegistry {
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" +
                [Environment]::GetEnvironmentVariable("Path", "User")
}

Write-Host ""
Write-Host "   J.A.R.V.I.S.  -  remote control of this PC with Claude" -ForegroundColor Cyan
Write-Host "   Install folder: $root"

if ($env:OS -ne "Windows_NT") { Stop-Install "Jarvis only runs on Windows 10/11." }

# ------------------------------------------------------------------ Python ---
Write-Step "Python 3.10 or newer"

function Find-Python {
    foreach ($spec in @("py -3", "python", "python3")) {
        $parts = $spec -split " "
        if (-not (Get-Command $parts[0] -ErrorAction SilentlyContinue)) { continue }
        $rest = @($parts | Select-Object -Skip 1)
        $out = & $parts[0] @rest -c "import sys; print(sys.executable if sys.version_info >= (3, 10) else '')" 2>$null
        if ($LASTEXITCODE -eq 0 -and $out -and (Test-Path ($out | Select-Object -Last 1).Trim())) {
            return ($out | Select-Object -Last 1).Trim()
        }
    }
    foreach ($v in @("313", "312", "311", "310")) {
        $p = Join-Path $env:LOCALAPPDATA "Programs\Python\Python$v\python.exe"
        if (Test-Path $p) { return $p }
    }
    return $null
}

$python = Find-Python
if (-not $python) {
    Write-Warn2 "Python 3.10+ was not found."
    if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Confirm-Step "Install Python 3.12 now with winget?")) {
        winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
        Update-PathFromRegistry
        $python = Find-Python
    }
}
if (-not $python) { Stop-Install "Python 3.10+ is required. Get it from https://www.python.org/downloads/windows/" }
Write-Ok $python

# ----------------------------------------------------- venv + dependencies ---
Write-Step "Python packages (this can take a minute the first time)"
$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) {
    & $python -m venv (Join-Path $root ".venv")
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $venvPy)) { Stop-Install "Could not create the virtual environment." }
}
& $venvPy -m pip install --upgrade pip --disable-pip-version-check -q
& $venvPy -m pip install -r (Join-Path $root "requirements.txt") --disable-pip-version-check -q
if ($LASTEXITCODE -ne 0) { Stop-Install "Package installation failed (see the pip output above)." }
Write-Ok "Packages installed"

# ------------------------------------------------------------- Claude Code ---
Write-Step "Claude Code (the AI engine, uses your Claude subscription)"

function Find-Claude {
    $c = Get-Command claude -ErrorAction SilentlyContinue
    if ($c) { return $c.Source }
    foreach ($p in @("$HOME\.local\bin\claude.exe", "$env:APPDATA\npm\claude.cmd")) {
        if (Test-Path $p) { return $p }
    }
    return $null
}

$claude = Find-Claude
if (-not $claude) {
    Write-Warn2 "Claude Code was not found."
    if (Confirm-Step "Install Claude Code now with Anthropic's official installer (claude.ai/install.ps1)?") {
        Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
        Update-PathFromRegistry
        $claude = Find-Claude
    }
}
if ($claude) {
    Write-Ok $claude
    Write-Info "Claude Code must be signed in to your Claude account. If you have never done it:"
    Write-Info "open a terminal, run  claude  and follow the sign-in steps (then type /exit)."
    if (-not $Yes -and (Confirm-Step "Open a window to sign in to Claude Code now? (answer n if already signed in)")) {
        Start-Process powershell.exe -ArgumentList "-NoExit", "-Command", "& '$claude'"
        Read-Host "    Press Enter here once you are signed in"
    }
} else {
    Write-Warn2 "Without Claude Code, Jarvis can only use the Anthropic API engine (API key, pay per use)."
    Write-Warn2 "You can pick it later in the dashboard: Settings > Engine."
}

# ------------------------------------------------------------------ config ---
Write-Step "Configuration"
$cfgOut = & $venvPy -c "import sys; sys.path.insert(0, sys.argv[1]); from jarvis.config import load_config; c = load_config(); print(c['port']); print(c['password'])" $root
if ($LASTEXITCODE -ne 0) { Stop-Install "Could not create data\config.json." }
$port = [int]$cfgOut[0]
$password = $cfgOut[1]
Write-Ok "Settings saved in data\config.json (port $port)"

# --------------------------------------------------------------- autostart ---
Write-Step "Start Jarvis automatically"
$started = $false
if (-not $NoAutostart -and (Confirm-Step "Start Jarvis in the background at every Windows sign-in (recommended)?")) {
    & (Join-Path $root "scripts\autostart.ps1")
    $started = $true
} else {
    Write-Info "Skipped. Start it by hand with  .\start.ps1  (or later: .\scripts\autostart.ps1)"
}

if ($started) {
    $ok = $false
    for ($i = 0; $i -lt 30; $i++) {
        Start-Sleep -Seconds 1
        try {
            Invoke-WebRequest "http://127.0.0.1:$port/" -UseBasicParsing -TimeoutSec 3 | Out-Null
            $ok = $true; break
        } catch {}
    }
    if ($ok) { Write-Ok "Jarvis is running" } else { Write-Warn2 "Jarvis did not answer yet. Check data\jarvis.log if it stays down." }
}

# --------------------------------------------------------------- Tailscale ---
Write-Step "Access from your phone (Tailscale)"
$phoneUrl = $null
$ts = "C:\Program Files\Tailscale\tailscale.exe"
if (-not (Test-Path $ts)) { $c = Get-Command tailscale -ErrorAction SilentlyContinue; $ts = if ($c) { $c.Source } else { $null } }
if ($NoTailscale) {
    Write-Info "Skipped."
} else {
    if (-not $ts) {
        Write-Info "Tailscale gives your phone a private, encrypted link to this PC, from anywhere,"
        Write-Info "without opening any port on your router (free for personal use)."
        if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Confirm-Step "Install Tailscale on this PC now with winget?")) {
            winget install -e --id Tailscale.Tailscale --accept-package-agreements --accept-source-agreements
            Update-PathFromRegistry
            $ts = "C:\Program Files\Tailscale\tailscale.exe"
            if (-not (Test-Path $ts)) { $c = Get-Command tailscale -ErrorAction SilentlyContinue; $ts = if ($c) { $c.Source } else { $null } }
        }
    }
    if ($ts) {
        # Not signed in yet: "tailscale up" prints a sign-in link and waits until it is done
        $st = & $ts status --json 2>$null | ConvertFrom-Json
        if (-not $st -or $st.BackendState -ne "Running") {
            Write-Info "Sign in to Tailscale: open the link shown below, or use the Tailscale window"
            Write-Info "(create a free account if needed). Waiting up to 5 minutes..."
            & $ts up --timeout 300s | Out-Host
        }
        if (Confirm-Step "Publish Jarvis on your private Tailscale network (HTTPS, only your devices)?") {
            $phoneUrl = & (Join-Path $root "scripts\tailscale.ps1") -Port $port -Quiet
        }
        Write-Info "On your phone: install the Tailscale app and sign in with the SAME account."
    } else {
        Write-Info "To set it up later:"
        Write-Info "  1. Install Tailscale on this PC and on your phone (same account): https://tailscale.com/download"
        Write-Info "  2. Run  .\scripts\tailscale.ps1"
    }
}

# ----------------------------------------------------------------- summary ---
Write-Host ""
Write-Host "  ========================================================" -ForegroundColor Cyan
Write-Host "   Jarvis is installed." -ForegroundColor Cyan
Write-Host "  ========================================================" -ForegroundColor Cyan
Write-Host "   On this PC     : http://127.0.0.1:$port"
if ($phoneUrl) { Write-Host "   On your phone  : $phoneUrl   (Tailscale on)" -ForegroundColor Green }
Write-Host "   Password       : $password" -ForegroundColor Yellow
Write-Host "                    (stored in data\config.json, change it in Settings)"
Write-Host ""
Write-Host "   Tip: on your phone, use 'Add to Home Screen' to get Jarvis as an app."
Write-Host "   For 24/7 use, see 'Keep the PC available' in README.md."
Write-Host ""
if ($started -and -not $Yes -and (Confirm-Step "Open the dashboard on this PC now?")) {
    Start-Process "http://127.0.0.1:$port"
}
