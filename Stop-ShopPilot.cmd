@echo off
cd /d "%~dp0"
docker compose -p shoppilot-demo --env-file .env.demo -f compose.demo.yaml down --remove-orphans
if errorlevel 1 pause
