$processes = Get-Process -Name 'LearnMate' -ErrorAction SilentlyContinue
if ($processes) { $processes | Stop-Process -Force }
