@echo off
setlocal enabledelayedexpansion
REM NAS AI Project Script (Windows)

REM Project root
set PROJECT_ROOT=%~dp0

REM PID file
set SERVER_PID_FILE=%PROJECT_ROOT%server.pid
REM Unique log file per start to avoid lock on restart
set SERVER_LOG=%PROJECT_ROOT%server.log
set SERVER_LOG_CURRENT=%PROJECT_ROOT%server_%RANDOM%_%RANDOM%.log

REM Port
set SERVER_PORT=18123

REM Check admin
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo [WARN] Not running as admin
)

cd /d "%PROJECT_ROOT%"

REM CLI args
if "%~1"=="start" (
    call :start_server
    exit /b 0
)
if "%~1"=="stop" (
    call :stop_server
    exit /b 0
)
if "%~1"=="restart" (
    call :restart_server
    exit /b 0
)
if "%~1"=="status" (
    call :status_server
    exit /b 0
)
if "%~1"=="logs" (
    call :view_logs
    exit /b 0
)
if "%~1"=="build" (
    call :build_frontend
    exit /b 0
)
if "%~1"=="update" (
    call :update_system
    exit /b 0
)

:menu
cls
echo.
echo =========================================
echo         NAS AI Manager (Windows)
echo =========================================
echo  1^) Start
echo  2^) Stop
echo  3^) Restart
echo  4^) Status
echo  5^) Logs
echo  6^) Build
echo  7^) Update
echo  8^) Exit
echo =========================================
echo.
set /p choice=Choice (1-8):

if "%choice%"=="1" goto start
if "%choice%"=="2" goto stop
if "%choice%"=="3" goto restart
if "%choice%"=="4" goto status
if "%choice%"=="5" goto logs
if "%choice%"=="6" goto build
if "%choice%"=="7" goto update
if "%choice%"=="8" goto end
echo Invalid choice
pause
goto menu

:start
call :start_server
pause
goto menu

:stop
call :stop_server
pause
goto menu

:restart
call :restart_server
pause
goto menu

:status
call :status_server
pause
goto menu

:logs
call :view_logs
pause
goto menu

:build
call :build_frontend
pause
goto menu

:update
call :update_system
pause
goto menu

:end
exit /b 0

:start_server
echo === Start NAS AI ===
REM Check if running
if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq %SERVER_PID%" /NH >nul 2>&1
    if not errorlevel 1 (
        echo NAS AI running, PID: %SERVER_PID%
        echo http://localhost:%SERVER_PORT%
        goto :eof
    ) else (
        echo Cleaning stale PID...
        del /f "%SERVER_PID_FILE%"
    )
)

cd /d "%PROJECT_ROOT%backend"

REM Check venv
set VENV_ACTIVATE=
if exist ".venv\Scripts\activate.bat" (
    set VENV_ACTIVATE=.venv\Scripts\activate.bat
) else if exist "venv\Scripts\activate.bat" (
    set VENV_ACTIVATE=venv\Scripts\activate.bat
) else (
    echo Creating venv...
    python -m venv .venv
    set VENV_ACTIVATE=.venv\Scripts\activate.bat
)

echo Activate venv...
call %VENV_ACTIVATE%
pip install -r requirements.txt -q

REM Kill port if in use
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%SERVER_PORT%" ^| findstr "LISTENING"') do (
    echo Killing PID %%a on port...
    taskkill /PID %%a /F >nul 2>&1
    timeout /t 2 /nobreak > nul
)

call :build_frontend
cd /d "%PROJECT_ROOT%backend"
call %VENV_ACTIVATE%

echo Starting on port %SERVER_PORT%...
echo http://localhost:%SERVER_PORT%
start /B python nas_ai.py <nul > "%SERVER_LOG_CURRENT%" 2>&1

REM Wait for startup
set SERVER_PID=
for /L %%i in (1,1,10) do (
    timeout /t 1 /nobreak > nul
    for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%SERVER_PORT%" ^| findstr "LISTENING"') do (
        set SERVER_PID=%%a
        goto :pid_done
    )
)
:pid_done

if defined SERVER_PID (
    echo %SERVER_PID% > "%SERVER_PID_FILE%"
    echo %SERVER_LOG_CURRENT% > "%PROJECT_ROOT%server.log.latest"
    echo Started, PID: %SERVER_PID%
    echo Log: %SERVER_LOG_CURRENT%
) else (
    echo Start failed
)

cd /d "%PROJECT_ROOT%"
goto :eof

:stop_server
echo === Stop NAS AI ===
set killed=0

REM 1. Stop by PID
if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq !SERVER_PID!" /NH >nul 2>&1
    if not errorlevel 1 (
        echo Stopping PID !SERVER_PID!...
        taskkill /PID !SERVER_PID! /F /T >nul 2>&1
        timeout /t 3 /nobreak > nul
        echo Stopped
        set killed=1
    ) else (
        echo PID not found
    )
    del /f "%SERVER_PID_FILE%" 2>nul
)

REM 2. Kill by port
for /f "tokens=5" %%a in ('netstat -ano ^| findstr ":%SERVER_PORT%" ^| findstr "LISTENING"') do (
    echo Killing PID %%a...
    taskkill /PID %%a /F /T >nul 2>&1
    timeout /t 3 /nobreak > nul
    echo Stopped
    set killed=1
)

if "!killed!"=="0" (
    echo NAS AI not running
)
goto :eof

:restart_server
echo === Restart NAS AI ===
call :stop_server
timeout /t 3 /nobreak > nul
call :start_server
goto :eof

:status_server
echo === NAS AI Status ===
if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq %SERVER_PID%" /NH >nul 2>&1
    if not errorlevel 1 (
        echo Running, PID: %SERVER_PID%
        echo http://localhost:%SERVER_PORT%
        goto :eof
    )
)
echo Not running
goto :eof

:view_logs
echo === NAS AI Logs ===
set LOG_TO_SHOW=
if exist "%PROJECT_ROOT%server.log.latest" (
    set /p LOG_TO_SHOW=<"%PROJECT_ROOT%server.log.latest"
)
if not defined LOG_TO_SHOW set LOG_TO_SHOW=%SERVER_LOG%
if exist "!LOG_TO_SHOW!" (
    type "!LOG_TO_SHOW!" | more +0
) else if exist "%SERVER_LOG%" (
    type "%SERVER_LOG%" | more +0
) else (
    echo No log file
)
goto :eof

:build_frontend
echo === Build Frontend ===
cd /d "%PROJECT_ROOT%frontend"

echo npm install...
call npm install --silent

echo npm run build...
call npm run build

if %ERRORLEVEL% equ 0 (
    echo Build done
) else (
    echo Build failed
)

cd /d "%PROJECT_ROOT%"
goto :eof

:update_system
echo === System Update ===
echo 1. Stop...
call :stop_server

echo 2. Git pull...
cd /d "%PROJECT_ROOT%"
git pull

if errorlevel 1 (
    echo Git pull failed
    goto :eof
)

echo 3. Backend deps...
cd /d "%PROJECT_ROOT%backend"
call .venv\Scripts\activate.bat
pip install -r requirements.txt -q

echo 4. Frontend build...
cd /d "%PROJECT_ROOT%frontend"
call npm install --silent
call npm run build

echo 5. Start...
cd /d "%PROJECT_ROOT%"
call :start_server

echo === Update done ===
goto :eof
