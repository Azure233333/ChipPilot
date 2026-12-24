@echo off
setlocal
pushd "%~dp0"
python -B tools\run_cases.py
set "result=%errorlevel%"
popd
pause
exit /b %result%
