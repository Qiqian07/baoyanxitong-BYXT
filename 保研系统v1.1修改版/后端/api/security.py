"""V1.2 统一安全守卫。

所有 /api/* 请求在这里过三道关：

    1. 登录校验：没有有效 X-Token -> 401（登录、健康检查、CORS 预检除外）
    2. 角色校验：按路由前缀放行，学生碰不到管理员 / 辅导员接口 -> 403
    3. 归属校验：学生只能读写自己的材料、附件、成绩、通知 -> 403

写在这里而不是每个接口里各写一遍，是为了避免以后新增接口时漏掉守卫。
"""

import re

from flask import g, request

from db import query_one

from .common import current_user, fail

# 不需要登录就能访问的接口（只有登录本身和健康检查）
PUBLIC_PATHS = {"/api/health", "/api/auth/login", "/api/login"}

# 角色白名单：路径前缀 -> 允许的角色集合
STAFF = ("ADMIN", "COUNSELOR")
ROLE_PREFIXES = (
    ("/api/admin", ("ADMIN",)),
    ("/api/review", STAFF),
    ("/api/imports", STAFF),
)

# 处理更正申请属于管理动作，普通学生只能提交 / 查看自己的申请
STAFF_ACTION_PATTERNS = (
    (re.compile(r"^/api/corrections/\d+/(approve|reject)$"), ("ADMIN", "COUNSELOR")),
)

# 资源归属用路径匹配
MATERIAL_ID_RE = re.compile(r"^/api/materials/(\d+)(?:/|$)")
FILE_ID_RE = re.compile(r"^/api/materials/files/(\d+)/download$")
STUDENT_NO_RE = re.compile(r"^/api/students/([^/]+)")
NOTIFICATION_ID_RE = re.compile(r"^/api/notifications/(\d+)/read$")
CORRECTION_ID_RE = re.compile(r"^/api/corrections/(\d+)/(approve|reject)$")

ROLE_CN = {"ADMIN": "管理员", "COUNSELOR": "辅导员", "STUDENT": "学生"}


def _allowed_roles(path):
    """返回该路径要求的角色集合；None 表示只要求已登录。"""
    for prefix, roles in ROLE_PREFIXES:
        if path == prefix or path.startswith(prefix + "/"):
            return roles
    for pattern, roles in STAFF_ACTION_PATTERNS:
        if pattern.match(path):
            return roles
    return None


def _student_no_of_material(material_id):
    row = query_one("SELECT student_no FROM material WHERE id = ?", (material_id,))
    return row["student_no"] if row else None


def _student_no_of_file(file_id):
    row = query_one(
        "SELECT m.student_no FROM material_file f "
        "JOIN material m ON m.id = f.material_id WHERE f.id = ?",
        (file_id,),
    )
    return row["student_no"] if row else None


def _student_no_of(notification_id):
    row = query_one("SELECT student_no FROM notification WHERE id = ?", (notification_id,))
    return row["student_no"] if row else None


def _student_no_of_correction(correction_id):
    row = query_one("SELECT student_no FROM correction WHERE id = ?", (correction_id,))
    return row["student_no"] if row else None


def install_security(app):
    """把守卫挂到 Flask app 上。要在蓝图注册之前或之后都可以。"""

    @app.before_request
    def security_guard():
        # CORS 预检不带 token，必须放行，否则浏览器跨域全部失败
        if request.method == "OPTIONS":
            return None

        path = request.path
        if not path.startswith("/api/"):
            return None          # 静态页面、favicon 等不走 API 鉴权
        if path in PUBLIC_PATHS:
            return None

        user = current_user()
        if user is None:
            return fail("未登录或登录已失效，请先登录", 401)

        # 把身份挂到 g 上，后面的接口不用再查一次库
        g.current_user = user

        roles = _allowed_roles(path)
        if roles and user["role"] not in roles:
            need = "/".join(ROLE_CN.get(r, r) for r in roles)
            got = ROLE_CN.get(user["role"], user["role"])
            return fail(f"权限不足：该接口需要 {need} 身份，当前为 {got}", 403)

        # 只有学生需要再做归属校验；教职工可以处理全库数据
        if user["role"] != "STUDENT":
            return None

        mine = user.get("student_no")

        match = FILE_ID_RE.match(path)
        if match:
            owner = _student_no_of_file(match.group(1))
            if owner is not None and owner != mine:
                return fail("无权下载他人的附件", 403)
            return None

        match = MATERIAL_ID_RE.match(path)
        if match:
            owner = _student_no_of_material(match.group(1))
            if owner is not None and owner != mine:
                return fail("无权操作他人的材料", 403)
            return None

        match = STUDENT_NO_RE.match(path)
        if match and match.group(1) != mine:
            return fail("无权查看他人的成绩或档案", 403)

        match = NOTIFICATION_ID_RE.match(path)
        if match:
            owner = _student_no_of(match.group(1))
            if owner is not None and owner != mine:
                return fail("无权操作他人的通知", 403)
            return None

        match = CORRECTION_ID_RE.match(path)
        if match:
            owner = _student_no_of_correction(match.group(1))
            if owner is not None and owner != mine:
                return fail("无权处理他人的更正申请", 403)
            return None

        return None
