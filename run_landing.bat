@echo off
chcp 65001 >nul
setlocal EnableExtensions

rem ============================================================
rem  Analitik Importa — публичная витрина (статика + API)
rem  http://localhost:8501
rem  Кабинет отдельно: run_dashboard.bat → :8502
rem ============================================================

cd /d "%~dp0"

set "VENV_PY=%~dp0.venv\Scripts\python.exe"

if not exist "%VENV_PY%" (
  echo [ОШИБКА] Нет .venv — сначала запустите run_dashboard.bat или создайте venv.
  pause
  exit /b 1
)

if not exist "%~dp0.env" if exist "%~dp0.env.example" copy /Y "%~dp0.env.example" "%~dp0.env" >nul

echo Запускаю витрину: http://localhost:8501
echo Кабинет: http://localhost:8502 ^(run_dashboard.bat^)
echo.
"%VENV_PY%" "%~dp0scripts\landing_server.py" --port 8501

pause
endlocal
