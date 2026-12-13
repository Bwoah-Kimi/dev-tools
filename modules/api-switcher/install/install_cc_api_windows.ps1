#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$ModuleRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$BinDir = "$env:USERPROFILE\.local\bin"
$ClaudeDir = "$env:USERPROFILE\.claude"
$TargetScript = "$BinDir\cc_api"
$TargetBat = "$BinDir\cc_api.bat"
$TargetProviderList = "$ClaudeDir\provider_list.json"

function Backup-IfExists($path) {
    if (Test-Path $path) {
        $ts = Get-Date -Format "yyyyMMddHHmmss"
        Copy-Item $path "$path.bak.$ts" -Force
    }
}

function Find-Python {
    $candidates = @()
    if ($env:PYTHON) { $candidates += ,@($env:PYTHON) }
    $candidates += ,@("python")
    $candidates += ,@("py", "-3")
    $candidates += ,@("$env:USERPROFILE\miniconda3\python.exe")
    $candidates += ,@("$env:USERPROFILE\anaconda3\python.exe")
    if ($env:LOCALAPPDATA) {
        Get-ChildItem "$env:LOCALAPPDATA\Programs\Python\Python3*\python.exe" -ErrorAction SilentlyContinue |
            ForEach-Object { $candidates += ,@($_.FullName) }
    }

    foreach ($candidate in $candidates) {
        $exe = $candidate[0]
        $prefix = @($candidate | Select-Object -Skip 1)
        $command = Get-Command $exe -ErrorAction SilentlyContinue
        if (-not $command -and -not (Test-Path $exe)) { continue }
        # Skip the Microsoft Store app-execution alias: it is a 0-byte stub
        # that cannot run scripts and returns 9009.
        if ($command -and $command.Source -like "*\WindowsApps\*") { continue }
        & $exe @prefix -c "import sys" *> $null
        if ($LASTEXITCODE -eq 0) { return @($exe) + $prefix }
    }

    Write-Error "No working Python 3 interpreter found. Install Python 3 or set the PYTHON environment variable."
    exit 1
}

Write-Host "==> Installing cc_api (Windows)"

if (-not (Test-Path $ClaudeDir)) {
    Write-Error "Missing directory: $ClaudeDir - install Claude Code first."
    exit 1
}

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

$Python = @(Find-Python)
$PythonExe = $Python[0]
$PythonPrefix = @($Python | Select-Object -Skip 1)
Write-Host "Using Python: $PythonExe $($PythonPrefix -join ' ')"

Backup-IfExists $TargetScript
Backup-IfExists $TargetBat
Backup-IfExists $TargetProviderList

Copy-Item "$ModuleRoot\bin\cc_api" $TargetScript -Force
Copy-Item "$ModuleRoot\bin\cc_api.bat" $TargetBat -Force
& $PythonExe @PythonPrefix "$ModuleRoot\lib\merge_json_template.py" $TargetProviderList "$ModuleRoot\templates\claude\provider_list.json"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to merge provider template into $TargetProviderList"
    exit 1
}

Write-Host "Installed: $TargetScript"
Write-Host "Installed: $TargetBat"
Write-Host "Merged providers into: $TargetProviderList"
Write-Host "Note: existing provider tokens were preserved; new entries use placeholder values"
Write-Host "Preserved existing Claude settings in $ClaudeDir\settings.json"

if ($env:PATH -notlike "*$BinDir*") {
    Write-Warning "$BinDir is not in PATH. Add it to your user PATH to use cc_api from any directory."
}
