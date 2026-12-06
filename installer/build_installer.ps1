# Builds dist\AmazingBox-Setup.exe on Windows. Needs: Python 3.9+, Inno Setup 6 (winget install JRSoftware.InnoSetup).
$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

py -m pip install --upgrade pyinstaller pyusb libusb-package
py -m PyInstaller --onefile --windowed --noconfirm --name AmazingBox `
    --collect-all libusb_package --hidden-import usb.backend.libusb1 abox_gui.py
if (-not (Test-Path "dist\AmazingBox.exe")) { throw "PyInstaller did not produce dist\AmazingBox.exe" }

$zadig = Join-Path $PSScriptRoot "zadig.exe"
if (-not (Test-Path $zadig)) {
    Write-Host "Downloading Zadig..."
    $rel = Invoke-RestMethod "https://api.github.com/repos/pbatard/libwdi/releases/latest" -Headers @{ "User-Agent" = "abox-build" }
    $asset = $rel.assets | Where-Object { $_.name -match '^zadig-.*\.exe$' } | Select-Object -First 1
    if (-not $asset) { throw "Could not find Zadig on GitHub. Download it from https://zadig.akeo.ie/ and save it as installer\zadig.exe" }
    Invoke-WebRequest $asset.browser_download_url -OutFile $zadig
}

$iscc = @("$env:ProgramFiles\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe") |
        Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { $iscc = (Get-Command iscc -ErrorAction SilentlyContinue).Source }
if (-not $iscc) { throw "Inno Setup 6 not found. Install it: winget install JRSoftware.InnoSetup" }
& $iscc (Join-Path $PSScriptRoot "AmazingBox.iss")
Write-Host "Done: dist\AmazingBox-Setup.exe"
