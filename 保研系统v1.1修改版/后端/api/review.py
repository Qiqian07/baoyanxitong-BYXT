"""辅导员审核接口：待办、通过、驳回、代改、重复确认。

V1.1 的核心闭环在这里：
    学生提交 -> 辅导员待办 -> 通过（计入排名）/ 驳回（填原因并通知）
审核入口在冻结后自动关闭，这是 PRD 的硬规则。
"""

from flask import Blueprint, request

import business as biz
import config
from db import execute, execute_checked, query_all, query_one

from .common import (body, fail, operator_name, operator_role, page_args,
                     paginate, parse_float, success)
from .materials import validate_material

bp = Blueprint("review", __name__, url_prefix="/api/review")


def review_item(row):
    """审核列表的一行：材料 + 学生 + 是否超时 + 附件。"""
    item = dict(row)
    item["type_label"] = biz.MATERIAL_TYPE_LABEL.get(item["type"], item["type"])
    item["status_label"] = biz.MATERIAL_STATUS_LABEL.get(item["status"], item["status"])
    item["review_timeout"] = biz.is_review_timeout(item)
    item["files"] = query_all(
        "SELECT id, filename, size FROM material_file WHERE material_id = ?", (item["id"],)
    )
    item["duplicate"] = bool(item["dup_flag"])
    return item


@bp.get("/todos")
def todos():
    """GET /api/review/todos

    查询参数：
        class_name  只看某个班（辅导员用）
        status      默认 SUBMITTED，也可以传 APPROVED / REJECTED / TIMEOUT 查历史
        only_timeout 传 1 只看审核超时的
        page / page_size
    """
    class_name = (request.args.get("class_name") or "").strip()
    status = (request.args.get("status") or "SUBMITTED").strip().upper()
    only_timeout = request.args.get("only_timeout") == "1"

    sql = """
        SELECT m.*, s.name AS student_name, s.class_name, s.major, s.counselor
        FROM material m
        JOIN student s ON s.student_no = m.student_no
        WHERE m.status = ?
    """
    params = [status]
    if class_name:
        sql += " AND s.class_name = ?"
        params.append(class_name)
    sql += " ORDER BY m.submitted_at, m.id"

    rows = [review_item(row) for row in query_all(sql, params)]
    if only_timeout:
        rows = [row for row in rows if row["review_timeout"]]

    page, page_size = page_args()
    result = paginate(rows, page, page_size)
    result["review_timeout_hours"] = config.REVIEW_TIMEOUT_HOURS
    return success(result)


@bp.get("/summary")
def summary():
    """GET /api/review/summary

    辅导员 / 管理员首页的进度卡片：
        待审核、已通过、已驳回、超时未审、疑似重复、审核超时待升级。
    """
    term = biz.refresh_term_state()

    counts = {row["status"]: row["n"] for row in query_all(
        "SELECT status, COUNT(*) AS n FROM material GROUP BY status"
    )}
    pending_rows = query_all("SELECT * FROM material WHERE status = 'SUBMITTED'")
    escalated = [row for row in pending_rows if biz.is_review_timeout(row)]
    duplicates = query_one(
        "SELECT COUNT(*) AS n FROM material WHERE dup_flag = 1 AND status <> 'DRAFT'"
    )

    # 各班审核进度：待审 / 已审，方便管理员看哪个班卡住了
    classes = query_all("""
        SELECT s.class_name,
               COUNT(*) AS total,
               SUM(CASE WHEN m.status = 'SUBMITTED' THEN 1 ELSE 0 END) AS pending,
               SUM(CASE WHEN m.status IN ('APPROVED', 'REJECTED') THEN 1 ELSE 0 END) AS reviewed
        FROM material m JOIN student s ON s.student_no = m.student_no
        WHERE m.status <> 'DRAFT'
        GROUP BY s.class_name
        ORDER BY s.class_name
    """)

    return success({
        "term": {
            "status": term["status"] if term else None,
            "status_label": biz.TERM_STATUS_LABEL.get(term["status"], "") if term else "",
            "freeze_at": term["freeze_at"] if term else None,
            "freeze_countdown": biz.countdown(term["freeze_at"]) if term else None,
            "can_review": biz.can_review(term),
        },
        "counts": {
            "pending": counts.get("SUBMITTED", 0),
            "approved": counts.get("APPROVED", 0),
            "rejected": counts.get("REJECTED", 0),
            "timeout": counts.get("TIMEOUT", 0),
            "draft": counts.get("DRAFT", 0),
        },
        "escalated": len(escalated),
        "duplicates": int(duplicates["n"] if duplicates else 0),
        "classes": classes,
        "review_timeout_hours": config.REVIEW_TIMEOUT_HOURS,
    })


@bp.post("/materials/<int:material_id>/approve")
def approve(material_id):
    """POST /api/review/materials/12/approve：审核通过。

    入参（都可选）：
        {"remark": "证书核验无误", "score": 88.5}

    审核人一律取当前 token 的身份，请求体里的 reviewer 会被忽略。
    不传 score 时按加分规则自动算；传了就以辅导员填的为准（代改场景）。
    通过后：
        · 状态变 APPROVED，计入排名
        · 绩点材料会把 student.gpa 更新成申报值
        · 给学生发一条通过通知
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] != "SUBMITTED":
        return fail("只有待审核的材料可以审核通过", 409)
    if not biz.can_review(biz.refresh_term_state()):
        return fail("已冻结或已发布，审核入口已关闭", 403)

    data = body()
    # 审核人只能来自 token，避免调用方伪造审计记录
    reviewer = operator_name()
    remark = (data.get("remark") or "").strip() or None

    score = parse_float(data.get("score"))
    if score is None:
        score = biz.calc_material_score(material)
    if score < 0 or score > 100:
        return fail("认定得分必须在 0-100 之间")

    # 条件更新：多人同时审批时，只有第一个把 SUBMITTED 改成 APPROVED 的请求生效
    changed = execute_checked(
        "UPDATE material SET status = 'APPROVED', score = ?, reviewer = ?, "
        "reviewed_at = ?, remark = ?, reject_reason = NULL, reject_deadline = NULL, "
        "updated_at = ? WHERE id = ? AND status = 'SUBMITTED'",
        (biz.round2(score), reviewer, biz.now_str(), remark, biz.now_str(), material_id),
    )
    if changed == 0:
        return fail("该材料已被其他审核人处理，请刷新后再试", 409)

    # 绩点材料通过后，才把绩点写进学生档案；
    # 这样没审核的绩点不会提前影响排名
    if material["type"] == "GPA" and material["gpa_value"] is not None:
        execute(
            "UPDATE student SET gpa = ? WHERE student_no = ?",
            (biz.round2(material["gpa_value"]), material["student_no"]),
        )

    biz.notify(
        material["student_no"], "APPROVED",
        "材料审核通过",
        f"《{material['title']}》已通过审核，认定得分 {biz.round2(score)} 分，已计入排名。",
    )
    biz.write_log("审核通过", f"材料 {material['material_no']}",
                  f"得分 {biz.round2(score)}；备注：{remark or '无'}",
                  operator=reviewer, role=operator_role())

    updated = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    return success(review_item(updated), "审核通过")


@bp.post("/materials/<int:material_id>/reject")
def reject(material_id):
    """POST /api/review/materials/12/reject：驳回，必须填原因。

    驳回后：
        · 状态变 REJECTED，不计分
        · 生成重填截止（驳回后 3 天与冻结时间取较早者）
        · 给学生发通知（含驳回原因）
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] != "SUBMITTED":
        return fail("只有待审核的材料可以驳回", 409)
    if not biz.can_review(biz.refresh_term_state()):
        return fail("已冻结或已发布，审核入口已关闭", 403)

    data = body()
    reason = (data.get("reason") or "").strip()
    if not reason:
        return fail("驳回必须填写原因（reason），学生端会原样展示")
    reviewer = operator_name()

    term = biz.current_term()
    deadline = biz.reject_deadline(term)
    changed = execute_checked(
        "UPDATE material SET status = 'REJECTED', score = 0, reject_reason = ?, "
        "reject_deadline = ?, reviewer = ?, reviewed_at = ?, updated_at = ? "
        "WHERE id = ? AND status = 'SUBMITTED'",
        (reason, biz.format_dt(deadline), reviewer, biz.now_str(), biz.now_str(), material_id),
    )
    if changed == 0:
        return fail("该材料已被其他审核人处理，请刷新后再试", 409)

    biz.notify(
        material["student_no"], "REJECT",
        "材料被驳回",
        f"《{material['title']}》被驳回：{reason}。请在 {biz.format_dt(deadline)} 前修改并重新提交。",
    )
    biz.write_log("审核驳回", f"材料 {material['material_no']}", f"原因：{reason}",
                  operator=reviewer, role=operator_role())

    updated = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    return success(review_item(updated), "已驳回并通知学生")


@bp.post("/materials/<int:material_id>/edit")
def edit_for_student(material_id):
    """POST /api/review/materials/12/edit：辅导员代改。

    场景：学生填的竞赛级别错了，辅导员在审核时直接改正。
    只能改待审核的材料，改完仍然是待审核，由辅导员再点通过。
    每次代改都会记录改前改后，写进审计日志。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] != "SUBMITTED":
        return fail("只有待审核的材料可以代改", 409)
    if not biz.can_review(biz.refresh_term_state()):
        return fail("已冻结，审核入口已关闭", 403)

    data = body()
    editable = ["title", "level", "award", "award_date", "team_rank", "author_order"]
    changes = []
    new_values = {}
    for field in editable:
        if field in data:
            new_values[field] = data[field]
            old = material[field]
            if str(old) != str(data[field]):
                changes.append(f"{field}: {old} -> {data[field]}")

    if not changes:
        return fail("没有检测到任何修改")

    # 用合并后的数据跑一遍校验，防止改成不存在的级别
    merged = {**material, **new_values}
    error = validate_material(merged, material["type"])
    if error:
        return fail(error)

    sql = "UPDATE material SET " + ", ".join(f"{f} = ?" for f in new_values) + \
          ", updated_at = ? WHERE id = ? AND status = 'SUBMITTED'"
    changed = execute_checked(sql, (*new_values.values(), biz.now_str(), material_id))
    if changed == 0:
        return fail("材料状态已变化，请刷新后再试", 409)

    biz.write_log("辅导员代改", f"材料 {material['material_no']}", "；".join(changes),
                  operator=operator_name(), role="COUNSELOR")

    updated = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    return success(review_item(updated), "代改已保存，请继续审核")


@bp.post("/materials/<int:material_id>/confirm-duplicate")
def confirm_duplicate(material_id):
    """POST /api/review/materials/12/confirm-duplicate：辅导员确认“确实重复”。

    用于论文作者冲突、同一竞赛重复申报等场景。
    确认后 dup_confirmed=1，但材料仍要正常走通过 / 驳回。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)

    execute(
        "UPDATE material SET dup_confirmed = 1, updated_at = ? WHERE id = ?",
        (biz.now_str(), material_id),
    )
    biz.write_log("辅导员确认重复", f"材料 {material['material_no']}",
                  material["dup_note"] or "人工确认", operator=operator_name(), role="COUNSELOR")
    return success(None, "已记录重复确认")
