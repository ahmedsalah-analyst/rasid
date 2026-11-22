@echo off
REM ============================================================
REM Runs the test suite first. If tests pass, stops whatever is
REM listening on port 5000 and starts a fresh server process.
REM If tests fail, the old (working) server is left untouched.
REM ============================================================
cd /d "%~dp0"

echo.
echo === Running tests before restart ===
python -m pytest tests -q
if %ERRORLEVEL% NEQ 0 (
    echo.
    echo ====================================================
    echo   TESTS FAILED - the old server was left running.
    echo   Fix the failing tests before restarting.
    echo ====================================================
    pause
    exit /b 1
)

echo.
echo === Tests passed. Looking for a server on port 5000 ===
for /f "tokens=5" %%p in ('netstat -ano ^| findstr ":5000" ^| findstr "LISTENING"') do (
    echo   Stopping process %%p
    taskkill /F /PID %%p >nul 2>&1
)

echo.
echo === Starting the server (production WSGI: waitress) ===
start "P-Zone Cost Control Server" python serve.py
echo Done. The server is running the latest code.
pause
