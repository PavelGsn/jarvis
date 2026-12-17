<#
.SYNOPSIS
    Publishes Jarvis over HTTPS on your private Tailscale network (reachable ONLY by your Tailscale devices).
    No port is opened on your router or firewall. Prints the URL to open on your phone.
#>
param([int]$Port = 0, [switch]$Quiet)

$root = Split-Path $PSScriptRoot -Parent
$ts = "C:\Program Files\Tailscale\tailscale.exe"
if (-not (Test-Path $ts)) { $c = Get-Command tailscale -ErrorAction SilentlyContinue; $ts = if ($c) { $c.Source } else { $null } }
if (-not $ts) {
    Write-Host "    Tailscale is not installed. Install it (https://tailscale.com/download/windows), sign in, then run this script again." -ForegroundColor Yellow
    return
}
if (-not $Port) {
    $Port = 8765
    $cfg = Join-Path $root "data\config.json"
    if (Test-Path $cfg) { $Port = (Get-Content $cfg -Raw | ConvertFrom-Json).port }
}

$status = & $ts status --json 2>$null | ConvertFrom-Json
if (-not $status -or $status.BackendState -ne "Running") {
    Write-Host "    Tailscale is installed but not connected. Open Tailscale, sign in, then run .\scripts\tailscale.ps1" -ForegroundColor Yellow
    return
}

& $ts serve --bg $Port | Out-Host
if ($LASTEXITCODE -ne 0) {
    Write-Host "    If Tailscale asked you to enable HTTPS / Serve, open the link shown above, enable it," -ForegroundColor Yellow
    Write-Host "    then run .\scripts\tailscale.ps1 again." -ForegroundColor Yellow
    return
}
$dns = $status.Self.DNSName.TrimEnd(".")
$url = "https://$dns"
Write-Host "    [OK] Jarvis is reachable from your devices (Tailscale on): $url" -ForegroundColor Green
if ($Quiet) { return $url }
