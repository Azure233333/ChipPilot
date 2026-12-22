@echo off
setlocal
pushd "%~dp0" || exit /b 2
if not exist "examples\chat\index.html" (
  where python >nul 2>nul
  if errorlevel 1 (
    echo Chat demo not found. Restore examples\chat\index.html, or run with Python 3.10+.
    pause
    popd
    exit /b 2
  )
  python -B -m chippilot.chat
  if errorlevel 1 (
    echo Failed to rebuild the chat demo. See docs\BUILD.md.
    pause
    popd
    exit /b 2
  )
)
start "" "%~dp0examples\chat\index.html"
popd
endlocal
