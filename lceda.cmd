@echo off
setlocal
pushd "%~dp0" || exit /b 2
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10+ was not found. Install Python to use the embedded LCEDA CLI driver.
  popd
  exit /b 2
)
python -B -m chippilot.lceda %*
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
