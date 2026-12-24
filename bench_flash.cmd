@echo off
setlocal
chcp 65001 >nul
set "PYTHONIOENCODING=utf-8"
pushd "%~dp0"
set "VARIANT=%~1"
if "%VARIANT%"=="" set "VARIANT=ssd1306"
if /I not "%VARIANT%"=="ssd1306" if /I not "%VARIANT%"=="sh1106" (
  echo Usage: bench_flash.cmd [ssd1306^|sh1106]
  popd
  exit /b 2
)
python -c "import pyocd" >nul 2>nul
if errorlevel 1 if exist "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" (
  "%USERPROFILE%\.dsh\dsh-runtimes\dsh-primary-runtime\dependencies\python\python.exe" -B tools\flash_bench.py --variant %VARIANT%
  goto :done
)
python -B tools\flash_bench.py --variant %VARIANT%
:done
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
