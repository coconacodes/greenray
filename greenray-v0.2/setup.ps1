# GreenRay environment setup for Windows 11 (PowerShell 5.1 or 7).
# Run from the project folder:
#     powershell -ExecutionPolicy Bypass -File setup.ps1
# Needs internet ONCE (PyPI + EUR-Lex). The app itself never goes online.
#
# Steps:
#   1. Create venv with Python 3.11 (py launcher, else python on PATH).
#   2. pip install -r requirements.txt (pinned).
#   3. python -m greenray.setup_models:
#        - copies the RapidOCR models into greenray/models_cache/
#        - downloads Directive (EU) 2024/825 (HTML + PDF) into rulebook/sources/
#        - checks every Annex I quote in rulebook/quotes.json against the HTML
#        - writes requirements.lock.txt (pip freeze)
#        - loads the models and runs an OCR smoke test
#        - prints "Environment ready. Python X.Y.Z, all pinned versions match."

$ErrorActionPreference = "Stop"
Set-Location -Path $PSScriptRoot

function Find-Python311 {
    # Returns @{exe=...; args=@(...)} for a Python 3.11, or $null.
    $ErrorActionPreference = "Continue"   # a missing 3.11 writes to stderr; that is not fatal here
    $candidates = @(@{exe = "py"; args = @("-3.11")}, @{exe = "python"; args = @()})
    foreach ($c in $candidates) {
        try {
            $v = & $c.exe $c.args -c "import sys; print(sys.version.split()[0])" 2>$null
            if ($LASTEXITCODE -eq 0 -and "$v" -like "3.11*") { return $c }
        } catch {}
    }
    return $null
}

$py = Find-Python311
if ($null -eq $py) {
    Write-Host "Python 3.11 not found. Install Python 3.11 (64-bit) from python.org, tick 'py launcher', then re-run." -ForegroundColor Red
    exit 1
}

if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Host "Creating venv with $($py.exe) $($py.args -join ' ') ..."
    & $py.exe $py.args -m venv venv
    if ($LASTEXITCODE -ne 0) { Write-Host "venv creation failed." -ForegroundColor Red; exit 1 }
}

$vpy = Join-Path $PSScriptRoot "venv\Scripts\python.exe"
& $vpy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { Write-Host "pip upgrade failed." -ForegroundColor Red; exit 1 }
& $vpy -m pip install -r requirements.txt
if ($LASTEXITCODE -ne 0) { Write-Host "pip install failed. See the error above." -ForegroundColor Red; exit 1 }

& $vpy -m greenray.setup_models --write-lock
exit $LASTEXITCODE
