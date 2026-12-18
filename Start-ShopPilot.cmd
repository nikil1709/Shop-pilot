@echo off
setlocal EnableExtensions DisableDelayedExpansion
cd /d "%~dp0"
if not exist ".env.demo" copy /y ".env.demo.example" ".env.demo" >nul
if not exist ".env.demo" (
  echo Could not create .env.demo from .env.demo.example.
  if not defined SHOPPILOT_WRAPPED pause
  exit /b 1
)
if /i "%~1"=="trained" (
  set "SHOPPILOT_TRAINED_REVIEWS=true"
  call :configure_key
  if errorlevel 1 (
    echo Could not configure the key. Check the private .env.demo file and try again.
    if not defined SHOPPILOT_WRAPPED pause
    exit /b 1
  )
)
echo Checking Docker Desktop...
where docker >nul 2>&1
if errorlevel 1 (
  echo Docker Desktop is required. Windows may ask for administrator approval.
  where winget >nul 2>&1
  if errorlevel 1 (
    start "" "https://www.docker.com/products/docker-desktop/"
    goto install
  )
  winget install --exact --id Docker.DockerDesktop --source winget
  if errorlevel 1 start "" "https://www.docker.com/products/docker-desktop/"
  goto install
)
docker info >nul 2>&1
if errorlevel 1 (
  if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" start "" "%ProgramFiles%\Docker\Docker\Docker Desktop.exe"
  echo Waiting for Docker Desktop. Complete any first-run prompts.
  for /l %%i in (1,1,60) do (
    timeout /t 3 /nobreak >nul
    docker info >nul 2>&1 && goto ready
  )
  goto install
)
:ready
set "dc=docker compose -p shoppilot-demo --env-file .env.demo -f compose.demo.yaml"
if /i "%~1"=="trained" set "dc=%dc% -f compose.specialists.yaml"
echo Building ShopPilot. The first run may take several minutes.
%dc% up --build -d --wait --wait-timeout 2100
if errorlevel 1 goto failed
%dc% exec -T backend python -m scripts.seed_demo
if errorlevel 1 goto failed
start "" "http://127.0.0.1:3000/copilot"
echo ShopPilot is running. Use Stop-ShopPilot.cmd when finished.
if not defined SHOPPILOT_WRAPPED pause
exit /b 0

:install
if exist "%ProgramFiles%\Docker\Docker\Docker Desktop.exe" docker info
echo Finish installing or starting Docker Desktop, restart Windows if requested, then run this file again.
if not defined SHOPPILOT_WRAPPED pause
exit /b 1

:failed
echo Check Docker Desktop, free disk space and ports 3000 and 8000.
%dc% ps
if not defined SHOPPILOT_WRAPPED pause
exit /b 1

:configure_key
if defined ADAPTION_API_KEY exit /b 0
powershell.exe -NoLogo -NoProfile -Command ^
  "$ErrorActionPreference = 'Stop'; try {" ^
  "$file = Get-Item -Force -LiteralPath '.env.demo';" ^
  "if ($file.Attributes -band [IO.FileAttributes]::ReparsePoint) { exit 1 };" ^
  "$lines = [IO.File]::ReadAllLines($file.FullName);" ^
  "$slots = @(for ($i=0; $i -lt $lines.Length; $i++) { if ($lines[$i] -cmatch '^\s*ADAPTION_API_KEY\s*=') { $i } });" ^
  "if ($slots.Count -ne 1) { exit 1 }; $index = $slots[0];" ^
  "if ($lines[$index] -cnotmatch '^\s*ADAPTION_API_KEY\s*=\s*$') { exit 0 };" ^
  "Write-Host 'The key will be saved in plain text in your local .env.demo. Press Ctrl+C to cancel.';" ^
  "$secret = Read-Host 'Paste your Adaption API key and press Enter' -AsSecureString;" ^
  "$value = [Net.NetworkCredential]::new('', $secret).Password.Trim();" ^
  "if ($value -notmatch '^[A-Za-z0-9._~+/=-]+$') { exit 1 };" ^
  "$lines[$index] = 'ADAPTION_API_KEY=' + $value;" ^
  "[IO.File]::WriteAllLines($file.FullName, $lines, [Text.UTF8Encoding]::new($false));" ^
  "exit 0 } catch { exit 1 }"
exit /b %errorlevel%
