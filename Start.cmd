@echo off
setlocal
pushd "%~dp0" || exit /b 1
if exist "runtime\python.exe" (
  runtime\python.exe -I -B -X utf8 server.py %*
) else (
  python -B -X utf8 server.py %*
)
if errorlevel 1 pause
popd
