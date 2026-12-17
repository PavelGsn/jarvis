<#
.SYNOPSIS
    Stops Jarvis and removes its automatic start. Your files stay in this folder:
    delete the folder afterwards to remove everything (data\ holds your settings, history and screenshots).
#>
$root = $PSScriptRoot
& (Join-Path $root "scripts\autostart.ps1") -Remove

$ts = "C:\Program Files\Tailscale\tailscale.exe"
if (-not (Test-Path $ts)) { $c = Get-Command tailscale -ErrorAction SilentlyContinue; $ts = if ($c) { $c.Source } else { $null } }
if ($ts) {
    $a = Read-Host "    Also stop publishing on Tailscale? This resets ALL 'tailscale serve' settings on this PC [y/N]"
    if ($a -match '^(y|yes|o|oui)$') { & $ts serve reset; Write-Host "    Tailscale serve reset." }
}
Write-Host ""
Write-Host "    Jarvis is uninstalled. You can now delete this folder: $root" -ForegroundColor Cyan
