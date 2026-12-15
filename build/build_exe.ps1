# Build dist\SlideX.exe on Windows (PyInstaller), then the Inno Setup installer
# when ISCC.exe is available.
#
#   powershell -ExecutionPolicy Bypass -File build\build_exe.ps1
#
# Requires Python 3.11+ on PATH. Everything else is installed in a local venv.
$ErrorActionPreference = "Stop"
Set-Location (Split-Path -Parent $PSScriptRoot)

$version = (python -c "import re,pathlib;print(re.search(r'__version__ = \"([^\"]+)\"', pathlib.Path('desktop/slidex/__init__.py').read_text()).group(1))").Trim()
Write-Host "SlideX $version" -ForegroundColor Cyan

if (-not (Test-Path ".venv-build\Scripts\python.exe")) {
    python -m venv .venv-build
}
$py = ".venv-build\Scripts\python.exe"
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet -r desktop\requirements.txt -r desktop\requirements-dev.txt "pyinstaller>=6.10,<7"

& $py build\make_icon.py

Write-Host "Running tests..." -ForegroundColor Cyan
Push-Location desktop
& "..\$py" -m pytest -q
if ($LASTEXITCODE -ne 0) { throw "tests failed" }
Pop-Location

Write-Host "PyInstaller..." -ForegroundColor Cyan
& $py -m PyInstaller --clean --noconfirm --distpath dist --workpath build\pyinstaller build\slidex.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed" }

$exe = "dist\SlideX.exe"
if (-not (Test-Path $exe)) { throw "missing $exe" }
Write-Host "Smoke test..." -ForegroundColor Cyan
# GUI-subsystem exe: call operator does not wait, so use Start-Process -Wait.
$pyOut = Join-Path $env:TEMP "slidex-selftest.json"
$p = Start-Process -FilePath (Resolve-Path $exe) -ArgumentList "--headless-selftest" `
     -Wait -PassThru -RedirectStandardOutput $pyOut
if ($p.ExitCode -ne 0) { throw "packaged self-test failed (exit $($p.ExitCode))" }
Write-Host "  $exe OK" -ForegroundColor Green

$iscc = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
) | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($iscc) {
    Write-Host "Inno Setup..." -ForegroundColor Cyan
    & $iscc "build\windows\slidex.iss" "/DVersion=$version"
    Write-Host "Installer written to dist\" -ForegroundColor Green
} else {
    Write-Host "Inno Setup not found - skipping installer (install 'Inno Setup 6' to build it)." -ForegroundColor Yellow
}
