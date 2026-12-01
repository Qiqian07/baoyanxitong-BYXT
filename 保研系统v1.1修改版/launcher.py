# -*- coding: utf-8 -*-
"""保研评估系统 V1.2 · 一键启动

双击「启动系统.bat」或「run.bat」后会运行这个脚本：

  1. 检查 Python 环境与依赖（缺了自动装）
  2. 数据库不存在时自动生成演示数据
  3. 启动 Flask 服务（127.0.0.1:5000）
     —— 这一个进程同时提供 JSON 接口和前端页面
  4. 等接口就绪后自动打开登录页

关闭黑窗口 = 后端服务一起停止。
"""

import os
import socket
import subprocess
import sys
import time
import urllib.request
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "后端")
FRONTEND_DIR = os.path.join(BASE_DIR, "前端")

API_PORT = 5000
LOGIN_URL = f"http://127.0.0.1:{API_PORT}/login.html"


def say(msg=""):
    print(msg, flush=True)


def port_busy(port):
    """判断端口是否已经被别的进程占用。"""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.settimeout(0.4)
        return s.connect_ex(("127.0.0.1", port)) == 0


def api_ready():
    """接口能不能正常响应。"""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{API_PORT}/api/health", timeout=1.5) as r:
            return r.status == 200
    except Exception:
        return False


def wait_api(seconds=45):
    """等后端把端口和服务都准备好。"""
    deadline = time.time() + seconds
    while time.time() < deadline:
        if api_ready():
            return True
        time.sleep(0.5)
    return False


def ensure_deps():
    """flask / flask-cors 没装就装一次。"""
    try:
        import flask  # noqa: F401
        import flask_cors  # noqa: F401
        return True
    except ImportError:
        pass

    req = os.path.join(BACKEND_DIR, "requirements.txt")
    say("[1/3] 缺少 Flask 依赖，正在自动安装（第一次会慢一点）...")
    code = subprocess.call(
        [sys.executable, "-m", "pip", "install", "-r", req],
        cwd=BACKEND_DIR,
    )
    if code != 0:
        say("      安装失败。请手动执行：py -3.11 -m pip install -r 后端\\requirements.txt")
        return False
    return True


def ensure_db():
    """数据库不存在时生成演示数据，避免页面报“没有数据”。"""
    db = os.path.join(BACKEND_DIR, "instance", "baoyan.db")
    if os.path.exists(db):
        return True
    say("[2/3] 首次运行，正在生成演示数据...")
    return subprocess.call([sys.executable, "seed.py"], cwd=BACKEND_DIR) == 0


def start_backend():
    """如果 5000 端口空闲，就在子进程里启动 Flask。"""
    if port_busy(API_PORT):
        if api_ready():
            say(f"[3/3] 检测到 {API_PORT} 端口已有本系统在运行，直接复用")
            return None
        say(f"端口 {API_PORT} 被其他程序占用，但不是本系统接口。")
        say("      请先关闭占用该端口的程序，或设置环境变量 PORT 换一个端口。")
        return False
    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "app.py"],
        cwd=BACKEND_DIR,
        env=env,
    )
    return proc


def main():
    say("=" * 62)
    say("  保研评估系统 V1.2  ·  一键启动（接口 + 动态网页）")
    say("=" * 62)

    if not os.path.isdir(BACKEND_DIR) or not os.path.isdir(FRONTEND_DIR):
        say("目录不完整：需要同时存在「后端」和「前端」两个文件夹。")
        return 1

    if not ensure_deps():
        return 1
    if not ensure_db():
        say("演示数据生成失败，请检查后端目录。")
        return 1

    say(f"[3/3] 正在启动服务（{API_PORT}）...")
    backend = start_backend()
    if backend is False:
        return 1

    if not wait_api():
        say("      启动超时。常见原因：端口被占用、数据库异常或 Python 环境异常。")
        if backend and backend.poll() is not None:
            say("      后端进程已退出，请查看上面的报错信息。")
        return 1

    say("      接口就绪：http://127.0.0.1:5000/api/health")
    say(f"      页面就绪：{LOGIN_URL}")

    time.sleep(0.6)
    try:
        webbrowser.open(LOGIN_URL)
    except Exception:
        pass

    say("")
    say("-" * 62)
    say("  浏览器应该已经打开了。没弹出来的话，手动访问：")
    say(f"      {LOGIN_URL}")
    say("")
    say("  演示账号（密码统一 123456，登录后按真实角色跳转）：")
    say("      学生    2023010101")
    say("      辅导员  T2001")
    say("      管理员  A1001")
    say("")
    say("  V1.2 安全说明：所有接口都必须带登录 token，学生无法调用管理员/辅导员接口。")
    say("  本窗口不要关！关掉它，服务就停了。停止服务请按 Ctrl+C。")
    say("-" * 62)

    try:
        while True:
            time.sleep(1)
            if backend is not None and backend.poll() is not None:
                say("")
                say("后端进程已退出（请往上翻查看报错）。按任意键结束...")
                break
    except KeyboardInterrupt:
        say("")
        say("正在停止服务...")

    if backend is not None and backend.poll() is None:
        backend.terminate()
        try:
            backend.wait(timeout=5)
        except subprocess.TimeoutExpired:
            backend.kill()
    say("已停止。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
