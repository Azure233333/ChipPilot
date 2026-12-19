@echo off
setlocal
pushd "%~dp0" || exit /b 2
set "DEST=build\demo-%RANDOM%-%RANDOM%"
python -B -m chippilot demo --out "%DEST%"
if errorlevel 1 (
  echo Demo failed. Check Python 3.10+ or open examples\demo\report.html
  pause
  popd
  exit /b 2
)
start "" "%DEST%\report.html"
popd
endlocal
