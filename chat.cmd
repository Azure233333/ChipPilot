@echo off
setlocal
pushd "%~dp0" || exit /b 2

rem ChipPilot v0.5: start the local reconciliation / hardware bridge and open the chat workspace.
rem The live bridge only listens on 127.0.0.1. It never flashes firmware.
where python >nul 2>nul
if errorlevel 1 (
  echo Python 3.10+ was not found. Opening the offline chat instead.
  echo Install Python to enable serial hardware detection: python -B -m chippilot.live
  start "" "%~dp0examples\chat\index.html"
  popd
  exit /b 0
)

echo.
echo  ChipPilot v0.5 - schematic design + routing + reconciliation
echo  - Listens on 127.0.0.1 only; press Ctrl+C to stop.
echo  - Design uses the local JLCEDA Pro CLI. No hardware is required.
echo  - Only optional serial tests need the v0.3 firmware and USB-TTL wiring.
echo.
python -B -m chippilot.live %*
if errorlevel 1 (
  echo.
  echo The live bridge did not start. You can still open examples\chat\index.html for offline simulation.
  echo Diagnose with: python -B -m chippilot.live --no-open
  pause
)
popd
endlocal
