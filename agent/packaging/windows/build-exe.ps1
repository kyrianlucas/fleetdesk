<#
.SYNOPSIS
  Builds dist\fleetdesk-agent.exe: the agent as ONE file that needs no Python
  on the school computers. Run it from the agent folder:

    cd agent
    pip install -e ".[build]"
    .\packaging\windows\build-exe.ps1
#>
$ErrorActionPreference = 'Stop'
$agentDir = Resolve-Path (Join-Path $PSScriptRoot '..\..')
Push-Location $agentDir
try {
    # PyInstaller prints its progress on stderr. Windows PowerShell 5.1 would treat
    # that as an error under 'Stop', so relax it for this call and check the exit code.
    $ErrorActionPreference = 'Continue'
    python -m PyInstaller `
        --onefile `
        --name fleetdesk-agent `
        --distpath dist `
        --workpath build\pyinstaller `
        --specpath build `
        --clean --noconfirm --log-level WARN `
        packaging\windows\entry.py 2>&1 | ForEach-Object { "$_" }
    $code = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($code -ne 0) { throw "PyInstaller failed (exit code $code)" }

    $exe = Join-Path $agentDir 'dist\fleetdesk-agent.exe'
    $version = & $exe --version
    if ($LASTEXITCODE -ne 0) { throw 'The built exe does not run.' }
    Write-Host "Built $exe ($version, $([math]::Round((Get-Item $exe).Length / 1MB, 1)) MB)"
}
finally {
    Pop-Location
}
