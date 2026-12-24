param([switch]$SkipInstaller)
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Push-Location $repo
try {
  python -m pip install --upgrade pip
  python -m pip install -r requirements-build.txt
  npm ci --prefix frontend
  if ($LASTEXITCODE -ne 0) { throw 'Installing the frontend packages failed. Node.js 22 or newer is needed.' }
  npm run build --prefix frontend
  if ($LASTEXITCODE -ne 0) { throw 'The frontend build failed.' }
  python -m PyInstaller --noconfirm --clean --onedir --name LearnMate --distpath build\windows --workpath build\pyinstaller --paths . --add-data "static;static" --add-data "assets;assets" --add-data "index.html;." --add-data "learnmate\migrations;learnmate\migrations" --add-data "data;data" --add-data "docs;docs" --collect-all pypdf --collect-all cryptography --collect-submodules uvicorn --collect-submodules learnmate desktop\launcher.py
  if ($SkipInstaller) { Write-Host 'Portable app folder: build\windows\LearnMate'; return }
  $iscc = Get-Command ISCC.exe -ErrorAction SilentlyContinue
  if (-not $iscc) { throw 'Inno Setup is required to create the Windows installer. Install Inno Setup 6, then rerun this script with ISCC.exe on PATH.' }
  & $iscc.Source desktop\LearnMate.iss
  if ($LASTEXITCODE -ne 0) { throw 'Inno Setup could not create the installer.' }
  Write-Host 'Windows installer: dist\windows\LearnMate-Setup-1.0.0.exe'
} finally { Pop-Location }
