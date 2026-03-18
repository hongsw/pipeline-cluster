@echo off
:: ══════════════════════════════════════════════════════════════════════════════
:: join.bat — Windows용 파이프라인 클러스터 참여
:: ══════════════════════════════════════════════════════════════════════════════
::
:: 사용법:
::   join.bat http://192.168.1.100:4001
::   join.bat http://192.168.1.100:4001 planner,implementer
::   set ANTHROPIC_API_KEY=sk-... && join.bat http://192.168.1.100:4001
::
:: Python 3.9+ 필요: https://www.python.org/downloads/
:: ══════════════════════════════════════════════════════════════════════════════

:: Python 확인
where python >nul 2>&1
if errorlevel 1 (
    echo.
    echo [오류] Python 을 찾을 수 없습니다.
    echo Python 3.9 이상을 설치하세요: https://www.python.org/downloads/
    echo 설치 시 "Add Python to PATH" 옵션을 선택하세요.
    echo.
    pause
    exit /b 1
)

:: 프로젝트 루트 (이 스크립트의 상위 디렉토리)
set SCRIPT_DIR=%~dp0
set PROJECT_ROOT=%SCRIPT_DIR%..\..

:: Python join.py 실행
python "%PROJECT_ROOT%\scripts\join.py" %*

if errorlevel 1 (
    echo.
    echo [오류] 클러스터 참여 중 오류가 발생했습니다.
    pause
    exit /b 1
)
