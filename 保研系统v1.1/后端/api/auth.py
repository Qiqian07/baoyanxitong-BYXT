"""登录相关接口。

只做三件事：登录换 token、查当前用户、退出登录。
密码用 werkzeug 的哈希校验，库里看不到明文。
"""

import uuid

from flask import Blueprint, request
from werkzeug.security import check_password_hash

import business as biz
from db import execute, query_one

from .common import body, current_user, fail, require_fields, success

bp = Blueprint("auth", __name__, url_prefix="/api/auth")


@bp.post("/login")
def login():
    """POST /api/auth/login

    入参：{"username": "2023010101", "password": "123456"}
    返回：token + 用户信息（前端存 localStorage，之后放 X-Token 头）
    """
    data = body()
    error = require_fields(data, {"username": "账号", "password": "密码"})
    if error:
        return fail(error)

    user = query_one(
        "SELECT * FROM app_user WHERE username = ?", (data["username"].strip(),)
    )
    if user is None or not check_password_hash(user["password_hash"], data["password"]):
        return fail("账号或密码不正确", 401)
    if user["status"] != 1:
        return fail("该账号已停用，请联系管理员", 403)

    # 每次登录生成新 token，旧 token 自动失效
    token = uuid.uuid4().hex
    execute("UPDATE app_user SET token = ? WHERE id = ?", (token, user["id"]))
    biz.write_log("登录系统", f"账号 {user['username']}", operator=user["real_name"],
                  role=user["role"])

    return success({
        "token": token,
        "user": {
            "username": user["username"],
            "real_name": user["real_name"],
            "role": user["role"],
            "role_label": biz.ROLE_LABEL.get(user["role"], ""),
            "student_no": user["student_no"],
            "class_name": user["class_name"],
        },
    }, "登录成功")


@bp.get("/me")
def me():
    """GET /api/auth/me：前端刷新页面后用它确认登录是否还有效。"""
    user = current_user()
    if user is None:
        return fail("未登录", 401)
    user = dict(user)
    user["role_label"] = biz.ROLE_LABEL.get(user["role"], "")
    return success(user)


@bp.post("/logout")
def logout():
    """POST /api/auth/logout：清掉库里的 token。"""
    token = request.headers.get("X-Token")
    if token:
        execute("UPDATE app_user SET token = NULL WHERE token = ?", (token,))
    return success(None, "已退出登录")
