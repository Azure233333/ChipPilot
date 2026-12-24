@echo off
setlocal
pushd "%~dp0" || exit /b 2
if not exist "examples\chat\index.html" (
  echo Chat demo not found. Rebuild it with: python -B -m chippilot.chat
  pause
  popd
  exit /b 2
)
start "" "%~dp0examples\chat\index.html"
popd
endlocal
