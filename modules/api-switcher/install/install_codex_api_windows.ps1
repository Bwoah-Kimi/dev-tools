#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$ModuleRoot = Split-Path -Parent (Split-Path -Parent $PSCommandPath)
$BinDir = "$env:USERPROFILE\.local\bin"
$CodexDir = "$env:USERPROFILE\.codex"
$TargetScript = "$BinDir\codex_api"
$TargetBat = "$BinDir\codex_api.bat"
$TargetAuthList = "$CodexDir\auth_list.json"
$TargetProviderModels = "$CodexDir\provider_models.json"
$TargetModelCatalogs = "$CodexDir\model-catalogs"
$TargetConfig = "$CodexDir\config.toml"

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

Write-Host "==> Installing codex_api (Windows)"

if (-not (Test-Path $CodexDir)) {
    Write-Error "Missing directory: $CodexDir - install Codex first."
    exit 1
}

New-Item -ItemType Directory -Force -Path $BinDir | Out-Null

$Python = @(Find-Python)
$PythonExe = $Python[0]
$PythonPrefix = @($Python | Select-Object -Skip 1)
Write-Host "Using Python: $PythonExe $($PythonPrefix -join ' ')"

Backup-IfExists $TargetScript
Backup-IfExists $TargetBat
Backup-IfExists $TargetAuthList
Backup-IfExists $TargetProviderModels
Backup-IfExists $TargetConfig

Copy-Item "$ModuleRoot\bin\codex_api" $TargetScript -Force
Copy-Item "$ModuleRoot\bin\codex_api.bat" $TargetBat -Force
& $PythonExe @PythonPrefix "$ModuleRoot\lib\merge_json_template.py" $TargetAuthList "$ModuleRoot\templates\codex\auth_list.json"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to merge auth template into $TargetAuthList"
    exit 1
}

& $PythonExe @PythonPrefix "$ModuleRoot\lib\merge_json_template.py" --deep $TargetProviderModels "$ModuleRoot\templates\codex\provider_models.json"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to merge provider model template into $TargetProviderModels"
    exit 1
}

New-Item -ItemType Directory -Force -Path $TargetModelCatalogs | Out-Null
Copy-Item "$ModuleRoot\templates\codex\model-catalogs\*" $TargetModelCatalogs -Force


& $PythonExe @PythonPrefix "$ModuleRoot\lib\merge_codex_config.py" $TargetConfig "$ModuleRoot\templates\codex\config.providers.toml"
if ($LASTEXITCODE -ne 0) {
    Write-Error "Failed to merge provider template into $TargetConfig"
    exit 1
}

Write-Host "Installed: $TargetScript"
Write-Host "Installed: $TargetBat"
Write-Host "Merged auth keys into: $TargetAuthList"
Write-Host "Merged provider models into: $TargetProviderModels"
Write-Host "Installed model catalogs into: $TargetModelCatalogs"
Write-Host "Note: existing API keys were preserved; new entries use placeholder values"
Write-Host "Merged helper-managed providers into: $TargetConfig"

if ($env:PATH -notlike "*$BinDir*") {
    Write-Warning "$BinDir is not in PATH. Add it to your user PATH to use codex_api from any directory."
}
