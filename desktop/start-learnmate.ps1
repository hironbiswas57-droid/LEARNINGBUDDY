$ErrorActionPreference = 'Stop'
$appDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$exe = Join-Path $appDir 'LearnMate.exe'
$dataDir = Join-Path $env:LOCALAPPDATA 'LearnMate'
$databaseDir = Join-Path $dataDir 'data'
$secretFile = Join-Path $dataDir 'jwt-secret.txt'

if (-not (Test-Path -LiteralPath $exe)) { throw "LearnMate could not be found at $exe" }
New-Item -ItemType Directory -Force -Path $databaseDir | Out-Null
if (-not (Test-Path -LiteralPath $secretFile)) {
  $bytes = New-Object byte[] 48
  $generator = [Security.Cryptography.RandomNumberGenerator]::Create()
  try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
  [Convert]::ToBase64String($bytes) | Set-Content -LiteralPath $secretFile -NoNewline
}

$health = 'http://127.0.0.1:8000/api/v1/health'
try { Invoke-WebRequest -Uri $health -TimeoutSec 2 | Out-Null }
catch {
  $env:HOST = '127.0.0.1'
  $env:PORT = '8000'
  $env:LEARNMATE_ENV = 'production'
  $env:DATABASE_PATH = Join-Path $databaseDir 'learnmate.db'
  $env:JWT_SECRET = (Get-Content -Raw -LiteralPath $secretFile).Trim()
  Start-Process -FilePath $exe -WorkingDirectory $appDir -WindowStyle Hidden
  $ready = $false
  for ($attempt = 0; $attempt -lt 40; $attempt++) {
    Start-Sleep -Milliseconds 500
    try { Invoke-WebRequest -Uri $health -TimeoutSec 2 | Out-Null; $ready = $true; break }
    catch { }
  }
  if (-not $ready) { throw 'LearnMate could not start. Try again or review the installation.' }
}
Start-Process 'http://127.0.0.1:8000/workspace'
