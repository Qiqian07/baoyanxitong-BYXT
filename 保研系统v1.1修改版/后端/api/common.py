"""接口层公共工具。

所有接口都用同一套返回格式，前端只需要判断一个 code：

    成功：{"code": 0, "message": "ok", "data": ...}
    失败：{"code": 400, "message": "具体原因", "data": null}

code 的含义和 HTTP 状态码一致：400 参数错、401 没登录、403 没权限、404 不存在。
"""

from datetime import datetime

from flask import jsonify, request

from db import query_one


# ============================================================
# 一、统一返回格式
# ============================================================
def success(data=None, message="ok"):
    """成功响应。"""
    return jsonify({"code": 0, "message": message, "data": data})


def fail(message, status=400):
    """失败响应。第二个参数传 HTTP 状态码，默认 400。"""
    return jsonify({"code": status, "message": message, "data": None}), status


# ============================================================
# 二、读取请求参数
# ============================================================
def body():
    """读取请求体。

    同时支持两种写法：
        Content-Type: application/json  -> {"title": "..."}
        Content-Type: application/x-www-form-urlencoded -> title=...
    这样前端用 fetch 传 JSON，或者用普通表单提交，都能跑。
    """
    if request.is_json:
        return request.get_json(silent=True) or {}
    return request.form.to_dict()


def page_args():
    """读分页参数，做兜底和上限保护，防止有人传 page_size=999999。"""
    try:
        page = max(int(request.args.get("page", 1)), 1)
        page_size = min(max(int(request.args.get("page_size", 20)), 1), 200)
    except (TypeError, ValueError):
        page, page_size = 1, 20
    return page, page_size


def paginate(items, page, page_size):
    """把一个列表切成当前页，返回前端常用的分页结构。"""
    total = len(items)
    start = (page - 1) * page_size
    return {
        "list": items[start:start + page_size],
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size if page_size else 0,
    }


def require_fields(data, fields):
    """检查必填字段，返回第一个缺失字段的中文提示；都填了返回 None。

    fields 传法：{"title": "材料名称", "type": "材料类型"}
    """
    for key, label in fields.items():
        value = data.get(key)
        if value is None or (isinstance(value, str) and not value.strip()):
            return f"缺少必填参数：{label}（{key}）"
    return None


def check_date(text, label="日期"):
    """校验 YYYY-MM-DD，返回错误提示或 None。"""
    if not text:
        return None
    try:
        datetime.strptime(str(text), "%Y-%m-%d")
    except ValueError:
        return f"{label}格式应为 YYYY-MM-DD，当前为 {text}"
    return None


def parse_int(value, default=1):
    """把前端传来的字符串转成整数，转不了就用默认值。"""
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_float(value, default=None):
    """把前端传来的字符串转成小数，转不了就用默认值。"""
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


# ============================================================
# 三、登录身份（故意做得很简单）
# ============================================================
def current_user():
    """取当前登录用户。

    前端登录后拿到 token，之后每次请求放在请求头：
        X-Token: 一串十六进制字符

    V1.2 起严格模式下不再有“演示用户”兜底：
    token 无效 / 缺失 / 账号停用，一律返回 None，由统一守卫回 401。
    DEMO_MODE 只保留配置兼容，不再参与任何放行判断。
    """
    token = request.headers.get("X-Token") or request.args.get("token")
    if not token:
        return None
    row = query_one("SELECT * FROM app_user WHERE token = ? AND status = 1", (token,))
    if row is None:
        return None
    return {
        "id": row["id"],
        "username": row["username"],
        "real_name": row["real_name"],
        "role": row["role"],
        "student_no": row["student_no"],
        "class_name": row["class_name"],
    }


# ============================================================
# 三（补充）、权限小工具
# ============================================================
STAFF_ROLES = ("ADMIN", "COUNSELOR")


def is_staff(user):
    """管理员 / 辅导员都是“教职工”，可以审核、导入、看汇总。"""
    return bool(user) and user.get("role") in STAFF_ROLES


def is_student(user):
    return bool(user) and user.get("role") == "STUDENT"


def role_label(user):
    """从 token 身份取角色，禁止信任请求体里的 role / reviewer / handler。"""
    return biz_role_label(user["role"]) if user else ""


def biz_role_label(role):
    # 延迟导入，避免 common 与 business 形成循环依赖
    import business as biz
    return biz.ROLE_LABEL.get(role, "")


def operator_name():
    """操作人姓名，写日志和审核人字段用。"""
    user = current_user()
    return user["real_name"] if user else "未登录用户"


def operator_role():
    user = current_user()
    return user["role"] if user else None


# ============================================================
# 四、导出 CSV 的小工具
# ============================================================
def csv_safe(value):
    """防止 CSV 公式注入。

    如果单元格以 = + - @ 开头，Excel 会当公式执行。
    在前面加一个单引号，Excel 会当纯文本显示。
    """
    text = "" if value is None else str(value)
    if text[:1] in ("=", "+", "-", "@"):
        return "'" + text
    return text
