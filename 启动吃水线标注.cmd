@echo off
setlocal
set PYTHONUTF8=1
pushd "%~dp0"
py -3.11 -m tank_workshop.waterline_marker %*
if errorlevel 1 pause
popd
