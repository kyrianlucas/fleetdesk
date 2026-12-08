<#
.SYNOPSIS
  End-to-end test of install-agent.ps1 / uninstall-agent.ps1 on a real Windows machine.
  Used by CI (a fresh GitHub Windows VM); safe to run in a throw-away test VM.
  DON'T run it on a PC you care about: it installs and then removes the agent.

    .\packaging\windows\test-install.ps1 -ExePath dist\fleetdesk-agent.exe

  The "server" is 127.0.0.1:9, where nothing listens, so the agent just keeps
  logging "Cannot reach server" while we check that everything is in place.
#>
param([Parameter(Mandatory = $true)][string] $ExePath)

$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$task = 'FleetDesk Agent'
$data = Join-Path $env:ProgramData 'FleetDesk'
$program = Join-Path $env:ProgramFiles 'FleetDesk'
$server = 'http://127.0.0.1:9'

function Check([string] $what, [scriptblock] $test) {
    if (-not (& $test)) { throw "FAILED: $what" }
    Write-Host "  ok  $what"
}
function Wait-For([string] $what, [scriptblock] $test, [int] $seconds = 60) {
    for ($i = 0; $i -lt $seconds; $i++) { if (& $test) { Write-Host "  ok  $what"; return }; Start-Sleep 1 }
    throw "FAILED (after ${seconds}s): $what"
}
$script:lastInstallOutput = @()
function Install([string[]] $extra) {
    # Keep the installer's output (for the failure report), show it, and return only
    # the exit code (PowerShell returns EVERYTHING a function outputs otherwise).
    $out = & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'install-agent.ps1') `
        -Server $server -ExePath $ExePath @extra 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $script:lastInstallOutput = $out
    $out | Out-Host
    return $code
}

function Report-Failure([string] $message) {
    # On GitHub Actions, "::error::" lines become annotations, which anyone can read
    # (also without signing in), so a failure explains itself.
    $lines = @("$message", '', 'Last installer output:') + @($script:lastInstallOutput | Select-Object -Last 15)
    $taskInfo = Get-ScheduledTaskInfo -TaskName $task -ErrorAction SilentlyContinue
    if ($taskInfo) {
        $state = (Get-ScheduledTask -TaskName $task).State
        $lines += '', "Task state: $state, last result: $($taskInfo.LastTaskResult)"
    }
    $log = Join-Path $data 'agent.log'
    if (Test-Path $log) { $lines += @('', 'Agent log (last 15 lines):') + @(Get-Content $log -Tail 15) }
    $text = ($lines -join "`n") -replace '%', '%25' -replace "`r", '' -replace "`n", '%0A'
    Write-Host "::error title=Windows install test failed::$text"
}

try {
    Write-Host '== Install =='
    Check 'install exits with 0' { (Install @('-Token', 'fde_ci_test_token')) -eq 0 }
    Check 'exe installed in Program Files' { Test-Path (Join-Path $program 'fleetdesk-agent.exe') }
    $t = Get-ScheduledTask -TaskName $task
    Check 'task runs as SYSTEM' { $t.Principal.UserId -in @('SYSTEM', 'S-1-5-18', 'NT AUTHORITY\SYSTEM') }
    Check 'task starts at boot' { $t.Triggers[0].CimClass.CimClassName -eq 'MSFT_TaskBootTrigger' }
    Check 'task is restarted after a crash' { $t.Settings.RestartCount -ge 1 }
    Check 'task has no time limit' { $t.Settings.ExecutionTimeLimit -eq 'PT0S' }
    Wait-For 'task is running' { (Get-ScheduledTask -TaskName $task).State -eq 'Running' } 30

    $acl = Get-Acl $data
    $who = $acl.Access | ForEach-Object { $_.IdentityReference.Translate([Security.Principal.SecurityIdentifier]).Value } | Sort-Object -Unique
    Check 'data folder does not inherit permissions' { $acl.AreAccessRulesProtected }
    Check 'data folder: only SYSTEM and Administrators' { ($who -join ',') -eq 'S-1-5-18,S-1-5-32-544' }
    Check 'config holds the server and token (not enrolled yet)' {
        $c = Get-Content (Join-Path $data 'agent.json') -Raw | ConvertFrom-Json
        $c.server_url -eq $server -and $c.enrollment_token -eq 'fde_ci_test_token'
    }
    Wait-For 'agent is running and logging' {
        $log = Join-Path $data 'agent.log'
        (Test-Path $log) -and ((Get-Content $log -Raw) -match 'Cannot reach server')
    }

    Write-Host '== Install again without a token on an un-enrolled PC (must refuse) =='
    Check 'refused with exit code 1' { (Install @()) -eq 1 }

    Write-Host '== Update (install again with a token) =='
    Check 'second install exits with 0' { (Install @('-Token', 'fde_ci_test_token')) -eq 0 }
    Check 'still exactly one task' { @(Get-ScheduledTask -TaskName $task).Count -eq 1 }
    Wait-For 'running again after the update' { (Get-ScheduledTask -TaskName $task).State -eq 'Running' } 30

    Write-Host '== Uninstall =='
    & powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $here 'uninstall-agent.ps1') -RemoveData | Out-Host
    $uninstallCode = $LASTEXITCODE
    Check 'uninstall exits with 0' { $uninstallCode -eq 0 }
    Check 'task removed' { -not (Get-ScheduledTask -TaskName $task -ErrorAction SilentlyContinue) }
    # Found by this test: the one-file exe runs as TWO processes; both must be gone.
    Check 'no agent process left running' { -not (Get-Process -Name 'fleetdesk-agent' -ErrorAction SilentlyContinue) }
    Check 'program folder removed' { -not (Test-Path $program) }
    Check 'data folder removed' { -not (Test-Path $data) }
    Write-Host 'All install checks passed.'
}
catch {
    Report-Failure $_.Exception.Message
    exit 1
}
