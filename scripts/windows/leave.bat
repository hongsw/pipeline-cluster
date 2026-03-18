@echo off
:: ══════════════════════════════════════════════════════════════════════════════
:: leave.bat — Windows용 파이프라인 클러스터 이탈
:: ══════════════════════════════════════════════════════════════════════════════

set SCRIPT_DIR=%~dp0
set PROJECT_ROOT=%SCRIPT_DIR%..\..

python "%PROJECT_ROOT%\scripts\leave.py"

if errorlevel 1 (
    echo.
    echo [오류] 워커 종료 중 오류가 발생했습니다.
    pause
    exit /b 1
)
