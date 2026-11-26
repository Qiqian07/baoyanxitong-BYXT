# -*- coding: utf-8 -*-
"""保研评估系统 · 一键启动

双击「启动系统.bat」后会运行这个脚本，它做四件事：
  1. 检查 Python 环境与依赖（缺了自动装）
  2. 在后台启动 Flask 接口服务（127.0.0.1:5000）
  3. 启动静态页面服务（127.0.0.1:8080，只服务「前端」目录）
  4. 等接口就绪后自动打开浏览器

关闭黑窗口 = 后端和页面服务一起停止。
"""

import http.server
import os
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
BACKEND_DIR = os.path.join(BASE_DIR, "后端")
FRONTEND_DIR = os.path.join(BASE_DIR, "前端")

API_PORT = 5000
WEB_PORT = 8080
LOGIN_URL = f"http://127.0.0.1:{WEB_PORT}/login.html"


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
    say("[1/4] 缺少 Flask 依赖，正在自动安装（第一次会慢一点）...")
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
    say("[2/4] 首次运行，正在生成演示数据...")
    return subprocess.call([sys.executable, "seed.py"], cwd=BACKEND_DIR) == 0


def start_backend():
    """如果 5000 还没被占用，就在子进程里起 Flask。"""
    if port_busy(API_PORT):
        say(f"[3/4] 检测到 {API_PORT} 端口已有后端在运行，直接复用")
        return None

    env = dict(os.environ)
    env["PYTHONUNBUFFERED"] = "1"
    proc = subprocess.Popen(
        [sys.executable, "app.py"],
        cwd=BACKEND_DIR,
        env=env,
    )
    return proc


class QuietHandler(http.server.SimpleHTTPRequestHandler):
    """少打点日志，只保留错误，窗口更干净。"""

    def log_message(self, fmt, *args):
        pass


def start_web():
    """在前端目录起一个静态文件服务。"""
    handler = lambda *a, **kw: QuietHandler(*a, directory=FRONTEND_DIR, **kw)  # noqa: E731
    server = http.server.ThreadingHTTPServer(("127.0.0.1", WEB_PORT), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main():
    say("=" * 62)
    say("  保研排名与 AI 提升方案平台  ·  一键启动")
    say("=" * 62)

    if not os.path.isdir(BACKEND_DIR) or not os.path.isdir(FRONTEND_DIR):
        say("目录不完整：需要同时存在「后端」和「前端」两个文件夹。")
        return 1

    if not ensure_deps():
        return 1
    if not ensure_db():
        say("演示数据生成失败，请检查后端目录。")
        return 1

    say(f"[3/4] 正在启动后端接口服务（{API_PORT}）...")
    backend = start_backend()

    if not wait_api():
        say("      后端启动超时。常见原因：5000 端口被别的程序占用，或 Python 环境异常。")
        if backend and backend.poll() is not None:
            say("      后端进程已退出，请查看上面的报错信息。")
        return 1
    say("      接口就绪：http://127.0.0.1:5000/api/health")

    web_server = None
    if port_busy(WEB_PORT):
        say(f"[4/4] {WEB_PORT} 端口已有页面服务，直接打开浏览器")
        say("      如果看到的还是旧页面，请关掉之前那个黑窗口后重新双击本文件。")
    else:
        try:
            web_server = start_web()
            say(f"[4/4] 页面服务已启动：{LOGIN_URL}")
        except OSError as e:
            say(f"      页面服务启动失败：{e}")
            return 1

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
    say("  演示账号（密码都是 123456）：")
    say("      学生    2023010101")
    say("      辅导员  T2001")
    say("      管理员  A1001")
    say("")
    say("  本窗口不要关！关掉它，后端和页面就都停了。")
    say("  停止服务：直接关闭窗口，或按 Ctrl+C。")
    say("-" * 62)

    # 守着进程：后端意外退出就提示，窗口不会自己消失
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
    if web_server is not None:
        web_server.shutdown()
    say("已停止。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
