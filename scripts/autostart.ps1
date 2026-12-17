<#
.SYNOPSIS
    Starts Jarvis automatically at Windows sign-in (no window) and restarts it if it crashes.
    -Remove turns this off and stops Jarvis.
#>
param([switch]$Remove)

$ErrorActionPreference = "Stop"
$root = Split-Path $PSScriptRoot -Parent
$taskName = "Jarvis"
$sup = Join-Path $root "supervisor.pyw"
$lnk = Join-Path ([Environment]::GetFolderPath("Startup")) "Jarvis.lnk"

function Stop-Jarvis {
    try { Stop-ScheduledTask -TaskName $taskName -ErrorAction Stop } catch {}
    Get-CimInstance Win32_Process -Filter "Name='pythonw.exe' OR Name='python.exe'" |
        Where-Object { $_.CommandLine -and $_.CommandLine.Contains($root) -and
                       ($_.CommandLine -like "*supervisor.pyw*" -or $_.CommandLine -like "*run.py*") } |
        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
}

if ($Remove) {
    try { Unregister-ScheduledTask -TaskName $taskName -Confirm:$false -ErrorAction Stop; Write-Host "    Scheduled task removed." } catch {}
    if (Test-Path $lnk) { Remove-Item $lnk -Force; Write-Host "    Startup shortcut removed." }
    Stop-Jarvis
    Write-Host "    Jarvis stopped. It will no longer start at sign-in." -ForegroundColor Cyan
    return
}

$venvPy = Join-Path $root ".venv\Scripts\python.exe"
if (-not (Test-Path $venvPy)) { throw "Run install.ps1 first." }

# The supervisor only uses the standard library: run it with the base pythonw
# (avoids keeping the venv launcher process in memory).
$pyw = Join-Path $root ".venv\Scripts\pythonw.exe"
$base = & $venvPy -c "import sys; print(sys._base_executable)"
$basew = Join-Path (Split-Path $base) "pythonw.exe"
if (Test-Path $basew) { $pyw = $basew }

# Restart cleanly so updated code is loaded
Stop-Jarvis
Start-Sleep -Milliseconds 500

$ok = $false
try {
    $action = New-ScheduledTaskAction -Execute $pyw -Argument "`"$sup`"" -WorkingDirectory $root
    $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERDOMAIN\$env:USERNAME"
    $settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
        -MultipleInstances IgnoreNew -StartWhenAvailable
    $principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited
    Register-ScheduledTask -TaskName $taskName -Action $action -Trigger $trigger -Settings $settings `
        -Principal $principal -Description "Jarvis - remote PC control" -Force | Out-Null
    Start-ScheduledTask -TaskName $taskName
    if (Test-Path $lnk) { Remove-Item $lnk -Force }
    $ok = $true
    Write-Host "    [OK] Scheduled task 'Jarvis' created and started." -ForegroundColor Green
} catch {
    Write-Host "    Scheduled task not possible ($($_.Exception.Message)) -> using a Startup-folder shortcut." -ForegroundColor Yellow
}

if (-not $ok) {
    $sh = New-Object -ComObject WScript.Shell
    $s = $sh.CreateShortcut($lnk)
    $s.TargetPath = $pyw
    $s.Arguments = "`"$sup`""
    $s.WorkingDirectory = $root
    $s.Save()
    Start-Process $pyw -ArgumentList "`"$sup`"" -WorkingDirectory $root
    Write-Host "    [OK] Startup shortcut created: $lnk (Jarvis started)." -ForegroundColor Green
}
Write-Host "    Logs: $root\data\jarvis.log"
