@echo off
setlocal EnableExtensions DisableDelayedExpansion
echo Starting ShopPilot trained agents...
pushd "%~dp0" || goto missing
if not exist "Start-ShopPilot.cmd" goto missing
if not exist "compose.demo.yaml" goto missing
if not exist "compose.specialists.yaml" goto missing
if not exist "backend\Dockerfile" goto missing
if not exist "specialists\worker.py" goto missing
set "SHOPPILOT_WRAPPED=1"
"%ComSpec%" /d /v:off /c Start-ShopPilot.cmd trained
set "result=%errorlevel%"
popd
if not "%result%"=="0" echo Startup stopped with code %result%. Check the error above.
pause
exit /b %result%

:missing
echo Project files are missing. Right-click the downloaded ZIP and select Extract All.
echo Run Start-Trained-Agents.cmd from the extracted folder alongside Start-ShopPilot.cmd.
pause
exit /b 1
