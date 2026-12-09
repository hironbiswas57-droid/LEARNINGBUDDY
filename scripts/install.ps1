$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Push-Location $repo
try {
  $python = Get-Command py,python -ErrorAction SilentlyContinue | Select-Object -First 1
  if (-not $python) { throw 'Install Python 3.11 or newer, then run this installer again.' }
  & $python.Source --version
  if ($LASTEXITCODE -ne 0) { throw 'Python did not start successfully.' }
  & $python.Source -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)"
  if ($LASTEXITCODE -ne 0) { throw 'Python 3.11 or newer is required.' }
  & $python.Source -m venv .venv
  & .\.venv\Scripts\python.exe -m pip install --upgrade pip
  & .\.venv\Scripts\python.exe -m pip install -r requirements.txt
  if (Test-Path frontend\package-lock.json) {
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { throw 'Node.js 20 or newer is required to rebuild the frontend bundle.' }
    node -e "process.exit(Number(process.versions.node.split('.')[0]) >= 20 ? 0 : 1)"
    if ($LASTEXITCODE -ne 0) { throw 'Node.js 20 or newer is required to rebuild the frontend bundle.' }
    npm ci --prefix frontend
    npm run build --prefix frontend
  }
  $env:HOST = '127.0.0.1'
  & .\.venv\Scripts\python.exe -m learnmate
} finally { Pop-Location }
