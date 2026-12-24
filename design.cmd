@echo off
setlocal
pushd "%~dp0" || exit /b 2
python -B -m chippilot.design %*
set "code=%errorlevel%"
popd
if "%~1"=="" pause
exit /b %code%
