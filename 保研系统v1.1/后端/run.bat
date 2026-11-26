@echo off
title 保研评估系统 V1.1 - 后端接口
cd /d %~dp0

echo ============================================================
echo   保研评估系统 V1.1 - 后端接口
echo   接口地址: http://127.0.0.1:5000
echo   按 Ctrl+C 停止
echo ============================================================
echo.

set PY=python
py -3.11 -c "import flask, flask_cors" >nul 2>&1
if not errorlevel 1 (
    set PY=py -3.11
    echo [1/3] 依赖已就绪 (py -3.11)
) else (
    python -c "import flask, flask_cors" >nul 2>&1
    if errorlevel 1 (
        echo [1/3] 正在安装 Flask 和 Flask-Cors, 请稍等...
        python -m pip install -r requirements.txt
    ) else (
        echo [1/3] 依赖已就绪 (python)
    )
)

echo [2/3] 检查数据库...
if not exist "instance\baoyan.db" (
    echo     首次运行, 正在生成演示数据...
    %PY% seed.py
)

echo [3/3] 启动服务...
echo.
%PY% app.py

echo.
echo 后端服务已停止。
pause
