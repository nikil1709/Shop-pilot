@echo off
setlocal
cd /d "%~dp0"
set "dc=docker compose -p shoppilot-demo --env-file .env.demo -f compose.demo.yaml"
%dc% exec -T backend python -c "import json, urllib.request; roles = json.load(urllib.request.urlopen('http://specialists:8080/health', timeout=10))['loaded']; print('Loaded models:', ', '.join(sorted(roles))); raise SystemExit(set(roles) != {'customer','finance','inventory'})"
if errorlevel 1 (
  echo Could not confirm all three models. Check Docker Desktop and Start-Trained-Agents.cmd.
  pause
  exit /b 1
)
echo Recent reviews, oldest first. Check the latest line after asking Copilot.
%dc% logs --tail 150 backend | findstr /c:"Reviews included for summary:"
if errorlevel 1 echo No recent reviews found. Ask Copilot and run this check again.
echo Confirm provider: adaption on the corresponding Copilot answer.
pause
