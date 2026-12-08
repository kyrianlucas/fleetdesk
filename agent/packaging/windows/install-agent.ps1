<#
.SYNOPSIS
  Installs the FleetDesk agent on a Windows PC as a background task that runs as
  SYSTEM at every start-up (and is restarted automatically if it crashes).

.DESCRIPTION
  Made for mass deployment with Group Policy, Intune or by hand. Run as administrator:

    .\install-agent.ps1 -Server https://fleetdesk.school.org -Token fde_...

  What it does:
    1. Copies fleetdesk-agent.exe to  C:\Program Files\FleetDesk\
    2. Creates C:\ProgramData\FleetDesk\ for the config, device key and log, and
       locks it down: only SYSTEM and Administrators can read it (the key is secret).
    3. Writes agent.json with the server address and the enrollment token.
       The agent deletes the token from that file as soon as it has enrolled.
    4. Registers the scheduled task "FleetDesk Agent": runs as SYSTEM, at start-up,
       restarted every minute if it crashes, never stopped for running too long.
    5. Starts it.

  Safe to run again (e.g. to update the exe): the device keeps its key and does
  not enroll twice. Exit codes: 0 = installed, 1 = error (details printed).

.PARAMETER Server
  The FleetDesk server address, e.g. https://fleetdesk.school.org

.PARAMETER Token
  An enrollment token (fde_...). Needed the first time only; leave it out when
  updating a PC that is already enrolled.

.PARAMETER ExePath
  Where fleetdesk-agent.exe is. Default: next to this script.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)][string] $Server,
    [string] $Token,
    [string] $ExePath = (Join-Path $PSScriptRoot 'fleetdesk-agent.exe')
)

$ErrorActionPreference = 'Stop'
$TaskName = 'FleetDesk Agent'
$InstallDir = Join-Path $env:ProgramFiles 'FleetDesk'
$DataDir = Join-Path $env:ProgramData 'FleetDesk'
$InstalledExe = Join-Path $InstallDir 'fleetdesk-agent.exe'
$ConfigFile = Join-Path $DataDir 'agent.json'
$StateFile = Join-Path $DataDir 'agent-state.json'

function Write-Step([string] $text) { Write-Host "[FleetDesk] $text" }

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
    # --- Checks before changing anything ---------------------------------------
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $isAdmin = ([Security.Principal.WindowsPrincipal] $identity).IsInRole(
        [Security.Principal.WindowsBuiltInRole]::Administrator)
    if (-not $isAdmin) { throw 'Run this script as administrator.' }
    if ($Server -notmatch '^https?://') { throw "-Server must start with https:// (got '$Server')." }
    if ($Server -like 'http://*') {
        Write-Warning 'Plain http:// sends the device key unencrypted. Use https:// in production.'
    }
    if (-not (Test-Path $ExePath)) { throw "fleetdesk-agent.exe not found at '$ExePath'." }
    $alreadyEnrolled = Test-Path $StateFile
    if (-not $Token -and -not $alreadyEnrolled) {
        throw 'This PC is not enrolled yet: pass -Token with an enrollment token.'
    }

    # --- 1. Stop an older copy, then install the exe ------------------------------
    if (Get-ScheduledTask -TaskName $TaskName -ErrorAction SilentlyContinue) {
        Write-Step 'Stopping the running agent (update)...'
        Stop-Agent
    }
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Copy-Item -Path $ExePath -Destination $InstalledExe -Force
    Write-Step "Installed $InstalledExe"

    # --- 2. Private data folder ----------------------------------------------------
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    # Remove inherited permissions (normally "Users" can read ProgramData) and allow
    # only SYSTEM and Administrators. SIDs work on every language of Windows.
    $acl = New-Object System.Security.AccessControl.DirectorySecurity
    $acl.SetAccessRuleProtection($true, $false)
    foreach ($sid in 'S-1-5-18', 'S-1-5-32-544') {  # SYSTEM, BUILTIN\Administrators
        $account = New-Object System.Security.Principal.SecurityIdentifier($sid)
        $rule = New-Object System.Security.AccessControl.FileSystemAccessRule(
            $account, 'FullControl', 'ContainerInherit, ObjectInherit', 'None', 'Allow')
        $acl.AddAccessRule($rule)
    }
    Set-Acl -Path $DataDir -AclObject $acl
    Write-Step "Locked down $DataDir (SYSTEM and Administrators only)"

    # --- 3. Config file (UTF-8 without BOM; never printed: it may hold the token) ----
    $config = [ordered]@{ server_url = $Server }
    if ($Token) { $config.enrollment_token = $Token }
    $json = $config | ConvertTo-Json
    [IO.File]::WriteAllText($ConfigFile, $json, (New-Object System.Text.UTF8Encoding($false)))
    Write-Step "Wrote $ConfigFile"

    # --- 4. Scheduled task -----------------------------------------------------------
    $arguments = "--service --config `"$ConfigFile`" --state-dir `"$DataDir`" " +
                 "--log-file `"$(Join-Path $DataDir 'agent.log')`""
    $action = New-ScheduledTaskAction -Execute $InstalledExe -Argument $arguments
    $trigger = New-ScheduledTaskTrigger -AtStartup
    # The account NAME 'SYSTEM' (Task Scheduler resolves it on every language of Windows).
    $principal = New-ScheduledTaskPrincipal -UserId 'SYSTEM' -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) `
        -ExecutionTimeLimit (New-TimeSpan -Seconds 0) `
        -MultipleInstances IgnoreNew
    Register-ScheduledTask -TaskName $TaskName -Action $action -Trigger $trigger `
        -Principal $principal -Settings $settings `
        -Description 'Reports this computer''s health to FleetDesk (https://github.com/kyrianlucas/fleetdesk).' `
        -Force | Out-Null
    Write-Step "Registered the scheduled task '$TaskName' (SYSTEM, at start-up)"

    # --- 5. Start it now ------------------------------------------------------------------
    Start-ScheduledTask -TaskName $TaskName
    Write-Step "Started. Log: $(Join-Path $DataDir 'agent.log')"
    exit 0
}
catch {
    Write-Error "[FleetDesk] Install failed: $($_.Exception.Message)" -ErrorAction Continue
    exit 1
}
