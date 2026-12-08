# ResearchOS environment setup (Windows PowerShell).
# Creates a venv, installs deps, and runs a quick smoke test.
param(
    [switch]$SkipInstall
)
Set-StrictMode -Version 3
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

if (-not $SkipInstall) {
    Write-Host "Creating virtualenv..."
    python -m venv "$root\.venv"
    Write-Host "Installing dev dependencies..."
    Push-Location $root
    try {
        & "$root\.venv\Scripts\python.exe" -m pip install --upgrade pip
        & "$root\.venv\Scripts\python.exe" -m pip install -e ".[dev]"
    } finally {
        Pop-Location
    }
}

Write-Host "Smoke test: research init / doctor"
Push-Location $root
try {
    & "$root\.venv\Scripts\python.exe" -m harness.cli init
    & "$root\.venv\Scripts\python.exe" -m harness.cli doctor
} finally {
    Pop-Location
}
Write-Host "Smoke test: pytest"
Push-Location $root
try {
    & "$root\.venv\Scripts\python.exe" -m pytest -q
} finally {
    Pop-Location
}