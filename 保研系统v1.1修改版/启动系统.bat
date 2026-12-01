@echo off
chcp 65001 >nul
title 保研评估系统 V1.2 - 一键启动
cd /d "%~dp0"

set PY=python
py -3.11 --version >nul 2>&1
if not errorlevel 1 set PY=py -3.11

%PY% launcher.py

echo.
echo 服务已结束，可以关闭本窗口。
pause >nul
