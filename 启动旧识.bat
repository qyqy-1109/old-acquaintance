@echo off
setlocal
title Old Acquaintance V2
cd /d "%~dp0"
set "PYTHONUTF8=1"
set "ROOT=%~dp0"
if "%ROOT:~-1%"=="\" set "ROOT=%ROOT:~0,-1%"

if not exist "%ROOT%\.venv\Scripts\python.exe" goto :try_venv_site
"%ROOT%\.venv\Scripts\python.exe" -c "import ssl, fastapi, uvicorn, openai" >nul 2>&1
if errorlevel 1 goto :try_venv_site
set "PY_CMD=%ROOT%\.venv\Scripts\python.exe"
goto :launch

:try_venv_site
if not exist "%ROOT%\.venv\Lib\site-packages" goto :try_global
set "OLD_PYPATH=%PYTHONPATH%"
if defined OLD_PYPATH (set "PYTHONPATH=%ROOT%\.venv\Lib\site-packages;%OLD_PYPATH%") else (set "PYTHONPATH=%ROOT%\.venv\Lib\site-packages")
python -c "import ssl, fastapi, uvicorn, openai" >nul 2>&1
if errorlevel 1 goto :try_global
set "PY_CMD=python"
goto :launch

:try_global
set "PYTHONPATH=%OLD_PYPATH%"
python -c "import ssl, fastapi, uvicorn, openai" >nul 2>&1
if errorlevel 1 goto :no_python
set "PY_CMD=python"
goto :launch

:no_python
echo [ERROR] Python 3.13+ or required packages not found.
echo Please run: pip install -r requirements.txt
echo.
pause
exit /b 1

:launch
"%PY_CMD%" "%ROOT%\web.py" --open %*
if errorlevel 1 (
    echo.
    echo [ERROR] Server exited with an error.
    pause
    exit /b 1
)
endlocal
