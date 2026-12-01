"""更正申请接口（V1.1：已通过数据的更正）。

场景：材料已经审核通过、已经计入排名，学生发现填错了。
不能直接改（否则排名悄悄变化），必须走更正申请：
    学生提交 -> 管理员/辅导员同意 -> 材料退回草稿 -> 学生改完重新提交审核
"""

from flask import Blueprint, g, request

import business as biz
from db import execute, query_all, query_one

from .common import (body, fail, is_student, operator_name, operator_role,
                     page_args, paginate, success)

bp = Blueprint("corrections", __name__, url_prefix="/api/corrections")


@bp.post("")
def create_correction():
    """POST /api/corrections：提交更正申请。

    入参：
        {
          "student_no": "2023010101",
          "material_id": 12,
          "reason": "竞赛获奖等级填错，应为国家级B类一等奖"
        }
    """
    data = body()
    student_no = (data.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        if student_no and student_no != user["student_no"]:
            return fail("只能给自己的材料提交更正申请", 403)
        student_no = user["student_no"]
    material_id = data.get("material_id")
    reason = (data.get("reason") or "").strip()

    if not student_no or not material_id or not reason:
        return fail("student_no、material_id、reason 三项都不能为空")

    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["student_no"] != student_no:
        return fail("这份材料不属于该学生", 403)
    if material["status"] != "APPROVED":
        return fail("只有已通过的材料才需要走更正申请", 409)

    pending = query_one(
        "SELECT id FROM correction WHERE material_id = ? AND status = 'PENDING'",
        (material_id,),
    )
    if pending:
        return fail(f"该材料已有一条待处理的更正申请（编号 {pending['id']}）", 409)

    correction_id = execute(
        "INSERT INTO correction (student_no, material_id, reason, status, created_at) "
        "VALUES (?, ?, ?, 'PENDING', ?)",
        (student_no, material_id, reason, biz.now_str()),
    )
    biz.write_log("提交更正申请", f"材料 {material['material_no']}", reason,
                  operator=operator_name(), role=operator_role())
    return success({"id": correction_id, "status": "PENDING"}, "更正申请已提交")


@bp.get("")
def list_corrections():
    """GET /api/corrections?status=PENDING&student_no=2023010101

    管理员看全部待处理，学生只看自己的。
    """
    status = (request.args.get("status") or "").strip().upper()
    student_no = (request.args.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        if student_no and student_no != user["student_no"]:
            return fail("无权查看他人的更正申请", 403)
        student_no = user["student_no"]

    sql = """
        SELECT c.*, m.material_no, m.title AS material_title, m.type,
               s.name AS student_name, s.class_name
        FROM correction c
        JOIN material m ON m.id = c.material_id
        JOIN student s ON s.student_no = c.student_no
        WHERE 1 = 1
    """
    params = []
    if status:
        sql += " AND c.status = ?"
        params.append(status)
    if student_no:
        sql += " AND c.student_no = ?"
        params.append(student_no)
    sql += " ORDER BY c.id DESC"

    rows = query_all(sql, params)
    for row in rows:
        row["type_label"] = biz.MATERIAL_TYPE_LABEL.get(row["type"], row["type"])

    page, page_size = page_args()
    return success(paginate(rows, page, page_size))


@bp.post("/<int:correction_id>/approve")
def approve_correction(correction_id):
    """POST /api/corrections/3/approve：同意更正。

    同意后材料退回草稿、得分清零，学生改完必须重新提交审核。
    这样排名的每一次变化都有审核记录，不会出现“悄悄改分”。
    """
    correction = query_one("SELECT * FROM correction WHERE id = ?", (correction_id,))
    if correction is None:
        return fail("更正申请不存在", 404)
    if correction["status"] != "PENDING":
        return fail("该申请已经处理过了", 409)

    data = body()
    # 审计日志里的处理人只能来自 token，不能信请求体
    handler = operator_name()
    reply = (data.get("reply") or "同意更正，请修改后重新提交审核").strip()

    execute(
        "UPDATE correction SET status = 'APPROVED', handler = ?, reply = ?, "
        "handled_at = ? WHERE id = ?",
        (handler, reply, biz.now_str(), correction_id),
    )
    # 材料退回草稿：得分清零、提交时间清空，重新走审核
    execute(
        "UPDATE material SET status = 'DRAFT', score = 0, submitted_at = NULL, "
        "reviewed_at = NULL, updated_at = ? WHERE id = ?",
        (biz.now_str(), correction["material_id"]),
    )

    material = query_one("SELECT * FROM material WHERE id = ?", (correction["material_id"],))
    biz.notify(
        correction["student_no"], "CORRECTION",
        "更正申请已通过",
        f"《{material['title']}》已退回草稿，请修改后在截止前重新提交审核。",
    )
    biz.write_log("同意更正", f"材料 {material['material_no']}", reply,
                  operator=handler, role=operator_role())
    return success({"id": correction_id, "status": "APPROVED"}, "已同意，材料退回草稿")


@bp.post("/<int:correction_id>/reject")
def reject_correction(correction_id):
    """POST /api/corrections/3/reject：不同意更正，必须写原因。"""
    correction = query_one("SELECT * FROM correction WHERE id = ?", (correction_id,))
    if correction is None:
        return fail("更正申请不存在", 404)
    if correction["status"] != "PENDING":
        return fail("该申请已经处理过了", 409)

    data = body()
    reply = (data.get("reply") or "").strip()
    if not reply:
        return fail("不同意时必须填写 reply，说明理由")
    handler = (data.get("handler") or operator_name()).strip()

    execute(
        "UPDATE correction SET status = 'REJECTED', handler = ?, reply = ?, "
        "handled_at = ? WHERE id = ?",
        (handler, reply, biz.now_str(), correction_id),
    )
    material = query_one("SELECT * FROM material WHERE id = ?", (correction["material_id"],))
    biz.notify(
        correction["student_no"], "CORRECTION",
        "更正申请未通过",
        f"《{material['title']}》的更正申请未通过：{reply}",
    )
    biz.write_log("拒绝更正", f"材料 {material['material_no']}", reply,
                  operator=handler, role=operator_role())
    return success({"id": correction_id, "status": "REJECTED"}, "已拒绝并通知学生")
