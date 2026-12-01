"""保研评估系统 V1.2 · 后端接口入口。

启动方式：
    python seed.py      # 第一次运行：建表 + 写入演示数据
    python app.py       # 启动服务，默认 http://127.0.0.1:5000

V1.2 由同一个 Flask 服务同时提供 JSON 接口和「前端」目录里的页面，
浏览器访问 http://127.0.0.1:5000/login.html 即可，不需要再起第二个静态服务。
"""

import os

from flask import Flask, jsonify, request, send_from_directory
from flask_cors import CORS

import config
import db
from api import register_blueprints
from api.security import install_security

# 前端目录：与「后端」平级的「前端」文件夹。
# V1.2 由 Flask 直接托管页面，浏览器只访问一个端口，页面和接口都是动态服务。
FRONTEND_DIR = os.path.abspath(os.path.join(config.BASE_DIR, os.pardir, "前端"))


def create_app():
    """应用工厂：把跨域、数据库、蓝图、错误处理都装到 app 上。"""
    app = Flask(__name__)

    # 允许上传 10MB 以内的附件
    app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024

    # 返回 JSON 时保留中文，不要转成 \uXXXX
    app.json.ensure_ascii = False

    # --------------------------------------------------------
    # 跨域：静态 HTML 用 file:// 打开，或者用 5500 端口起服务，
    # 都会访问 5000 端口的接口，所以必须开 CORS
    # --------------------------------------------------------
    CORS(
        app,
        resources={r"/api/*": {"origins": config.CORS_ORIGINS}},
        allow_headers=["Content-Type", "X-Token"],
        methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    )

    # 数据库连接的生命周期交给 Flask 管理
    db.register(app)

    # 注册所有接口
    register_blueprints(app)

    # 统一安全守卫：登录校验 -> 角色校验 -> 学生归属校验
    # 必须在蓝图注册之后挂，保证所有路由都被覆盖到
    install_security(app)

    # --------------------------------------------------------
    # 统一错误处理：无论出什么错，前端收到的都是 JSON
    # --------------------------------------------------------
    @app.errorhandler(404)
    def not_found(error):
        if request.path.startswith("/api/"):
            return jsonify({"code": 404, "message": f"接口不存在：{request.path}", "data": None}), 404
        return jsonify({
            "code": 404,
            "message": "这是一个纯接口服务，没有页面。可用接口见 /api/health",
            "data": None,
        }), 404

    @app.errorhandler(405)
    def method_not_allowed(error):
        return jsonify({
            "code": 405,
            "message": f"{request.method} 方法不被支持，请检查接口文档",
            "data": None,
        }), 405

    @app.errorhandler(413)
    def too_large(error):
        return jsonify({"code": 413, "message": "上传文件不能超过 10MB", "data": None}), 413

    @app.errorhandler(500)
    def server_error(error):
        # 开发时把真实异常打印到控制台，方便定位；返回给前端的不暴露细节
        app.logger.exception("服务器内部错误")
        return jsonify({"code": 500, "message": "服务器内部错误，请查看后端控制台日志",
                        "data": None}), 500

    @app.get("/")
    def index():
        """根路径直接进登录页；接口健康检查仍在 /api/health。"""
        login_page = os.path.join(FRONTEND_DIR, "login.html")
        if os.path.isfile(login_page):
            return send_from_directory(FRONTEND_DIR, "login.html")
        return jsonify({
            "code": 0,
            "message": "保研评估系统 V1.2 接口服务（未找到前端目录）",
            "data": {"health": "/api/health"},
        })

    @app.get("/<path:filename>")
    def frontend_file(filename):
        """由 Flask 托管「前端」目录里的 HTML / CSS / JS。"""
        if filename.startswith("api/"):
            return jsonify({"code": 404, "message": "接口不存在", "data": None}), 404
        full_path = os.path.join(FRONTEND_DIR, filename)
        if not os.path.isfile(full_path):
            return jsonify({"code": 404, "message": "页面不存在", "data": None}), 404
        return send_from_directory(FRONTEND_DIR, filename)

    return app


app = create_app()


if __name__ == "__main__":
    # 首次启动时提醒一下，避免直接调接口报 “no such table”
    if not os.path.exists(config.DB_PATH):
        print("=" * 60)
        print("  还没有数据库文件，请先执行：python seed.py")
        print("=" * 60)

    print("=" * 60)
    print("  保研评估系统 V1.2 · 接口 + 页面（单端口）")
    print(f"  服务地址：http://{config.HOST}:{config.PORT}")
    print(f"  健康检查：http://{config.HOST}:{config.PORT}/api/health")
    print("  演示账号：学生 2023010101 / 辅导员 T2001 / 管理员 A1001")
    print("  密码统一：123456")
    print("=" * 60)

    app.run(host=config.HOST, port=config.PORT, debug=config.DEBUG)
