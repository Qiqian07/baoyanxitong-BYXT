"""通知接口：驳回、冻结、发布、更正结果都在这里查。

通知只由系统写入（审核、冻结、发布时自动生成），前端只需要读和标记已读。
"""

from flask import Blueprint, g, request

import business as biz
from db import execute, query_all, query_one

from .common import body, fail, is_student, success

bp = Blueprint("notifications", __name__, url_prefix="/api/notifications")


@bp.get("")
def list_notifications():
    """GET /api/notifications?student_no=2023010101&unread_only=1

    学生端右上角的小红点：先调这个接口拿未读数。
    """
    student_no = (request.args.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        if student_no and student_no != user["student_no"]:
            return fail("无权查看他人的通知", 403)
        student_no = user["student_no"]
    if not student_no:
        return fail("缺少参数 student_no")
    unread_only = request.args.get("unread_only") == "1"

    sql = "SELECT * FROM notification WHERE student_no = ?"
    params = [student_no]
    if unread_only:
        sql += " AND is_read = 0"
    sql += " ORDER BY id DESC"

    rows = query_all(sql, params)
    for row in rows:
        row["is_read"] = bool(row["is_read"])
    return success({
        "list": rows,
        "unread_count": biz.unread_count(student_no),
    })


@bp.post("/<int:notification_id>/read")
def mark_read(notification_id):
    """POST /api/notifications/5/read：标记一条已读。"""
    row = query_one("SELECT * FROM notification WHERE id = ?", (notification_id,))
    if row is None:
        return fail("通知不存在", 404)
    execute("UPDATE notification SET is_read = 1 WHERE id = ?", (notification_id,))
    return success({"id": notification_id, "is_read": True}, "已读")


@bp.post("/read-all")
def mark_all_read():
    """POST /api/notifications/read-all：一键全部已读。

    入参：{"student_no": "2023010101"}
    """
    data = body()
    student_no = (data.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        if student_no and student_no != user["student_no"]:
            return fail("无权操作他人的通知", 403)
        student_no = user["student_no"]
    if not student_no:
        return fail("缺少参数 student_no")
    execute("UPDATE notification SET is_read = 1 WHERE student_no = ? AND is_read = 0",
            (student_no,))
    return success({"student_no": student_no, "unread_count": 0}, "全部标记为已读")
