<#
.SYNOPSIS
  Removes the FleetDesk agent from a Windows PC. Run as administrator:

    .\uninstall-agent.ps1                # keep the device key (reinstalling re-uses it)
    .\uninstall-agent.ps1 -RemoveData    # also delete the key, config and logs

  Also remember to REVOKE the device in FleetDesk if the computer is being
  retired: removing the agent stops reports, but the key would still work.
  Exit codes: 0 = removed (or was not installed), 1 = error.
#>
[CmdletBinding()]
param([switch] $RemoveData)

$ErrorActionPreference = 'Stop'
$TaskName = 'FleetDesk Agent'
$InstallDir = Join-Path $env:ProgramFiles 'FleetDesk'
$DataDir = Join-Path $env:ProgramData 'FleetDesk'
$InstalledExe = Join-Path $InstallDir 'fleetdesk-agent.exe'

function Stop-Agent {
    # Stopping the task is not enough: the one-file exe starts a SECOND copy of itself
    # that does the real work, and that copy keeps running (and keeps the file locked).
    Stop-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue
    for ($i = 0; $i -lt 20; $i++) {
        $running = @(Get-Process -Name 'fleetdesk-agent' -ErrorAction SilentlyContinue |
            Where-Object { $_.Path -eq $InstalledExe })
        if ($running.Count -eq 0) { return }
        $running | Stop-Process -Force -ErrorAction SilentlyContinue
        Start-Sleep -Milliseconds 500
    }
    throw "Could not stop the running agent ($InstalledExe)."
}

try {
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal] $identity).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) { throw 'Run this script as administrator.' }

    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Stop-Agent
        Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false
        Write-Host "[FleetDesk] Removed the scheduled task '$TaskName'"
    } else {
        Stop-Agent  # a copy may still be running even without the task
    }
    # The exe can stay locked for a moment after the task stops.
    for ($try = 1; $try -le 10 -and (Test-Path $InstallDir); $try++) {
        try { Remove-Item -Recurse -Force $InstallDir } catch { Start-Sleep -Seconds 1 }
    }
    if (Test-Path $InstallDir) { throw "Could not remove $InstallDir (still in use?)" }
    Write-Host "[FleetDesk] Removed $InstallDir"

    if ($RemoveData -and (Test-Path $DataDir)) {
        Remove-Item -Recurse -Force $DataDir
        Write-Host "[FleetDesk] Removed $DataDir (device key, config, logs)"
    }
    exit 0
}
catch {
    Write-Error "[FleetDesk] Uninstall failed: $($_.Exception.Message)" -ErrorAction Continue
    exit 1
}
