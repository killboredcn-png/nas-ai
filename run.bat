@echo off
chcp 65001 > nul
REM NAS AI 项目管理脚本 (Windows 版本)
REM 用于启动、停止、重启服务

REM 颜色定义
set GREEN=[92m
set YELLOW=[93m
set RED=[91m
set BLUE=[94m
set NC=[0m

REM 项目根目录
set PROJECT_ROOT=%~dp0

REM PID 文件路径
set SERVER_PID_FILE=%PROJECT_ROOT%server.pid
set SERVER_LOG=%PROJECT_ROOT%server.log

REM 服务端口
set SERVER_PORT=18123

REM 检查是否以管理员权限运行
net session >nul 2>&1
if %errorLevel% neq 0 (
    echo 警告：未以管理员权限运行，部分功能可能受限
)

REM 转到项目根目录
cd /d "%PROJECT_ROOT%"

:menu
cls
echo.
echo =========================================
echo         NAS AI 项目管理工具 (Windows)
echo =========================================
echo  1. 启动服务
echo  2. 停止服务
echo  3. 重启服务
echo  4. 查看状态
echo  5. 查看日志
echo  6. 构建前端
echo  7. 系统更新
echo  8. 退出
echo =========================================
echo.
set /p choice=请选择操作 (1-8):

if "%choice%"=="1" goto start
if "%choice%"=="2" goto stop
if "%choice%"=="3" goto restart
if "%choice%"=="4" goto status
if "%choice%"=="5" goto logs
if "%choice%"=="6" goto build
if "%choice%"=="7" goto update
if "%choice%"=="8" goto end
echo 无效选择，请输入 1-8 之间的数字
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
echo 退出项目管理工具
exit /b 0

REM ========== 函数定义 ==========

:start_server
echo %GREEN%=== 启动 NAS AI 服务 ===%NC%

REM 检查服务是否已在运行
if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq %SERVER_PID%" /NH >nul 2>&1
    if not errorlevel 1 (
        echo %GREEN%NAS AI 服务正在运行，PID: %SERVER_PID%%NC%
        echo %BLUE%访问地址：http://localhost:%SERVER_PORT%%NC%
        goto :eof
    ) else (
        echo %YELLOW%PID 文件存在但进程不存在，正在清理...%NC%
        del /f "%SERVER_PID_FILE%"
    )
)

cd /d "%PROJECT_ROOT%backend"

REM 检查虚拟环境
if not exist ".venv\Scripts\python.exe" (
    echo %YELLOW%创建 Python 虚拟环境...%NC%
    python -m venv .venv
)

echo %YELLOW%激活虚拟环境并安装依赖...%NC%
call .venv\Scripts\activate.bat
pip install -r requirements.txt -q

echo %YELLOW%启动服务 (端口：%SERVER_PORT%)...%NC%
echo %BLUE%访问地址：http://localhost:%SERVER_PORT%%NC%

REM 后台启动 Python 服务
start /B python run.py > "%SERVER_LOG%" 2>&1
set SERVER_PID=!ERRORLEVEL!
timeout /t 2 /nobreak > nul

REM 获取实际 PID
for /f "tokens=2" %%i in ('tasklist /FI "WINDOWTITLE eq python*" /NH ^| find "python"') do set SERVER_PID=%%i

if defined SERVER_PID (
    echo %SERVER_PID% > "%SERVER_PID_FILE%"
    echo %GREEN%NAS AI 服务已启动，PID: %SERVER_PID%%NC%
    echo %YELLOW%日志文件：%SERVER_LOG%%NC%
) else (
    echo %RED%服务启动失败%NC%
)

cd /d "%PROJECT_ROOT%"
goto :eof

:stop_server
echo %RED%=== 停止 NAS AI 服务 ===%NC%

if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq %SERVER_PID%" /NH >nul 2>&1
    if not errorlevel 1 (
        echo %YELLOW%正在停止服务 (PID: %SERVER_PID%)...%NC%
        taskkill /PID %SERVER_PID% /F >nul 2>&1
        timeout /t 2 /nobreak > nul
        echo %GREEN%NAS AI 服务已停止%NC%
    ) else (
        echo %YELLOW%服务进程不存在%NC%
    )
    del /f "%SERVER_PID_FILE%"
) else (
    echo %YELLOW%NAS AI 服务未运行%NC%
)
goto :eof

:restart_server
echo %BLUE%=== 重启 NAS AI 服务 ===%NC%
call :stop_server
timeout /t 2 /nobreak > nul
call :start_server
goto :eof

:status_server
echo %BLUE%=== NAS AI 服务状态 ===%NC%

if exist "%SERVER_PID_FILE%" (
    set /p SERVER_PID=<"%SERVER_PID_FILE%"
    tasklist /FI "PID eq %SERVER_PID%" /NH >nul 2>&1
    if not errorlevel 1 (
        echo %GREEN%NAS AI 服务正在运行，PID: %SERVER_PID%%NC%
        echo %BLUE%服务地址：http://localhost:%SERVER_PORT%%NC%
        goto :eof
    )
)
echo %RED%NAS AI 服务未运行%NC%
goto :eof

:view_logs
echo %BLUE%=== NAS AI 服务日志 ===%NC%

if exist "%SERVER_LOG%" (
    type "%SERVER_LOG%" | more +0
) else (
    echo %YELLOW%日志文件不存在%NC%
)
goto :eof

:build_frontend
echo %BLUE%=== 构建前端 ===%NC%
cd /d "%PROJECT_ROOT%frontend"

echo %YELLOW%安装依赖...%NC%
call npm install --silent

echo %YELLOW%构建生产版本...%NC%
call npm run build

if %ERRORLEVEL% equ 0 (
    echo %GREEN%前端构建完成%NC%
    echo %BLUE%构建目录：%PROJECT_ROOT%frontend\dist%NC%
) else (
    echo %RED%前端构建失败%NC%
)

cd /d "%PROJECT_ROOT%"
goto :eof

:update_system
echo %BLUE%=== 系统更新 ===%NC%

REM 1. 停止服务
echo %YELLOW%1. 停止服务...%NC%
call :stop_server

REM 2. Git pull
echo %YELLOW%2. 拉取最新代码 (git pull)...%NC%
cd /d "%PROJECT_ROOT%"
git pull

if errorlevel 1 (
    echo %RED%Git pull 失败，请检查网络连接或权限设置%NC%
    goto :eof
)

REM 3. 更新后端依赖
echo %YELLOW%3. 更新后端依赖...%NC%
cd /d "%PROJECT_ROOT%backend"
call .venv\Scripts\activate.bat
pip install -r requirements.txt -q

REM 4. 更新前端依赖并构建
echo %YELLOW%4. 更新前端依赖并构建...%NC%
cd /d "%PROJECT_ROOT%frontend"
call npm install --silent
call npm run build --silent

REM 5. 启动服务
echo %YELLOW%5. 启动服务...%NC%
cd /d "%PROJECT_ROOT%"
call :start_server

echo %GREEN%=== 系统更新完成 ===%NC%
goto :eof
