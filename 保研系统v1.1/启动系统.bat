@echo off
title 保研评估系统 - 一键启动
cd /d %~dp0

set PY=python
py -3.11 --version >nul 2>&1
if not errorlevel 1 set PY=py -3.11

%PY% launcher.py

echo.
echo 程序已结束，按任意键关闭窗口。
pause >nul
