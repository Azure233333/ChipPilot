@echo off
setlocal
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
pushd "%~dp0"
set "IMAGE=%~dp0firmware\standalone\prebuilt\chippilot-v0.3-pb1.hex"
python -c "import pyocd" >nul 2>nul
if errorlevel 1 if exist "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" (
  "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" -B tools\flash_bench.py --image "%IMAGE%"
  goto :done
)
python -B tools\flash_bench.py --image "%IMAGE%"
:done
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
