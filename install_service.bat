@echo off
REM ============================================================
REM IMPORTANT: do NOT run this on this machine. This is prepared
REM for the real company server, once the app has moved there and
REM you have admin access (planned for Tuesday).
REM
REM This registers the app as a real Windows Service via NSSM:
REM   1) Starts automatically when the server boots (no login needed).
REM   2) If the app crashes for any reason, Windows restarts it.
REM
REM Steps before running this on the target server:
REM   1) Download NSSM from https://nssm.cc/download and unzip it.
REM   2) Add the NSSM folder to PATH, or change NSSM_EXE below to
REM      the full path (e.g. C:\nssm\win64\nssm.exe).
REM   3) Run this file as Administrator (right-click, "Run as
REM      administrator").
REM ============================================================

set SERVICE_NAME=PZoneCostControl
set APP_DIR=%~dp0
set NSSM_EXE=nssm.exe
set PYTHON_EXE=python.exe

"%NSSM_EXE%" install %SERVICE_NAME% "%PYTHON_EXE%" "%APP_DIR%serve.py"
"%NSSM_EXE%" set %SERVICE_NAME% AppDirectory "%APP_DIR%"
"%NSSM_EXE%" set %SERVICE_NAME% DisplayName "P-Zone Cost Control Server"
"%NSSM_EXE%" set %SERVICE_NAME% Description "Flask app - P-Zone Cost Control Web"
"%NSSM_EXE%" set %SERVICE_NAME% Start SERVICE_AUTO_START
"%NSSM_EXE%" set %SERVICE_NAME% AppExit Default Restart
"%NSSM_EXE%" set %SERVICE_NAME% AppRestartDelay 3000

echo.
echo ====================================================
echo Service registered as: %SERVICE_NAME%
echo Start it now with:   nssm start %SERVICE_NAME%
echo Stop it with:         nssm stop %SERVICE_NAME%
echo Remove it if needed:  nssm remove %SERVICE_NAME% confirm
echo ====================================================
pause
