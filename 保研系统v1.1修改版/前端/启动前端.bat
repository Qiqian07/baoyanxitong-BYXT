@echo off
title 保研系统 - 前端页面
cd /d %~dp0

set PY=python
py -3.11 --version >nul 2>&1
if not errorlevel 1 set PY=py -3.11

echo ============================================================
echo   保研系统 - 前端页面服务
echo   页面地址: http://127.0.0.1:8080/login.html
echo   请先在另一个窗口运行后端 run.bat
echo   本窗口不要关, 关掉后页面就打不开了
echo ============================================================
echo.

REM 8080 已被占用说明页面服务已经在跑, 直接打开浏览器即可
netstat -ano | findstr ":8080 " | findstr "LISTENING" >nul 2>&1
if not errorlevel 1 (
    echo 检测到页面服务已在运行, 直接打开浏览器...
    start http://127.0.0.1:8080/login.html
    echo 如浏览器没弹出, 请手动访问 http://127.0.0.1:8080/login.html
    echo.
    pause
    exit /b 0
)

start "" cmd /c "timeout /t 2 >nul & start http://127.0.0.1:8080/login.html"

%PY% -m http.server 8080 --bind 127.0.0.1

echo.
echo 页面服务已停止。如提示端口被占用, 请关掉重复的窗口再试。
pause
