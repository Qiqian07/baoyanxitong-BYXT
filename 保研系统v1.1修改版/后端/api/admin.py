"""管理员接口：批次时间、冻结、发布、规则、班级、看板、日志。

对应 PRD V1.1 管理员端：
    · 冻结时间设置、调整与校验
    · 审核进度与疑似重复看板
    · 发布榜单（手动 / 超时自动）
    · 历史快照查看
    · 无辅导员班级告警、班级辅导员移交
"""

from flask import Blueprint, request

import business as biz
import config
from db import execute, query_all, query_one

from .common import (body, fail, operator_name, operator_role, page_args,
                     paginate, parse_float, parse_int, success)

bp = Blueprint("admin", __name__, url_prefix="/api/admin")


# ============================================================
# 批次时间与冻结 / 发布
# ============================================================
@bp.put("/term")
def update_term():
    """PUT /api/admin/term：调整批次时间、名额、应参与人数。

    入参（想改哪个传哪个）：
        {
          "deadline_at": "2026-11-28 17:30",
          "freeze_at": "2026-11-30 18:00",
          "auto_publish_at": "2026-12-02 18:00",
          "quota": 15,
          "expected_students": 146
        }

    校验顺序（这是 PRD 明确要求的）：
        填报截止 <= 冻结时间 <= 自动发布时间
        冻结时间不能早于当前时间（已冻结的批次除外）
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)

    data = body()
    deadline_at = data.get("deadline_at", term["deadline_at"])
    freeze_at = data.get("freeze_at", term["freeze_at"])
    auto_publish_at = data.get("auto_publish_at", term["auto_publish_at"])

    for value, label in ((deadline_at, "填报截止"), (freeze_at, "冻结时间"),
                         (auto_publish_at, "自动发布时间")):
        if biz.parse_dt(value) is None:
            return fail(f"{label}格式应为 YYYY-MM-DD HH:MM，当前为 {value}")

    deadline_dt = biz.parse_dt(deadline_at)
    freeze_dt = biz.parse_dt(freeze_at)
    publish_dt = biz.parse_dt(auto_publish_at)

    if deadline_dt > freeze_dt:
        return fail("填报截止不能晚于冻结时间")
    if freeze_dt > publish_dt:
        return fail("冻结时间不能晚于自动发布时间")
    if term["status"] == "OPEN" and freeze_dt <= biz.now():
        return fail("冻结时间必须晚于当前时间")

    quota = parse_int(data.get("quota"), term["quota"])
    expected = parse_int(data.get("expected_students"), term["expected_students"])
    if quota <= 0:
        return fail("保研名额必须大于 0")
    if expected < 0:
        return fail("应参与人数不能为负")

    execute(
        "UPDATE term SET deadline_at = ?, freeze_at = ?, auto_publish_at = ?, "
        "quota = ?, expected_students = ? WHERE id = ?",
        (biz.format_dt(deadline_dt), biz.format_dt(freeze_dt), biz.format_dt(publish_dt),
         quota, expected, term["id"]),
    )
    biz.write_log(
        "调整批次时间", f"批次 {term['name']}",
        f"截止 {term['deadline_at']} -> {biz.format_dt(deadline_dt)}；"
        f"冻结 {term['freeze_at']} -> {biz.format_dt(freeze_dt)}；"
        f"发布 {term['auto_publish_at']} -> {biz.format_dt(publish_dt)}",
        operator=operator_name(), role="ADMIN",
    )
    return success({
        "deadline_at": biz.format_dt(deadline_dt),
        "freeze_at": biz.format_dt(freeze_dt),
        "auto_publish_at": biz.format_dt(publish_dt),
        "quota": quota,
        "expected_students": expected,
    }, "批次设置已更新")


@bp.post("/freeze")
def freeze():
    """POST /api/admin/freeze：立即冻结（也可以传 freeze_at 指定时间）。

    冻结会做三件事：
        1. 批次状态置 FROZEN
        2. 所有待审核材料置 TIMEOUT（超时未审，不计分）
        3. 给全体学生发通知
    这个动作不可逆，接口会返回被置为超时的材料数量。
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)
    if term["status"] != "OPEN":
        return fail(f"当前批次已是「{biz.TERM_STATUS_LABEL.get(term['status'])}」，无需冻结", 409)

    data = body()
    freeze_at = data.get("freeze_at")
    if freeze_at:
        if biz.parse_dt(freeze_at) is None:
            return fail("freeze_at 格式应为 YYYY-MM-DD HH:MM")
        execute("UPDATE term SET freeze_at = ? WHERE id = ?",
                (freeze_at, term["id"]))
    else:
        execute("UPDATE term SET freeze_at = ? WHERE id = ?",
                (biz.format_dt(biz.now()), term["id"]))

    before_timeout = query_one(
        "SELECT COUNT(*) AS n FROM material WHERE status = 'TIMEOUT'"
    )
    term = biz.refresh_term_state()   # 这里会真正执行冻结
    after_timeout = query_one(
        "SELECT COUNT(*) AS n FROM material WHERE status = 'TIMEOUT'"
    )

    if term["status"] == "FROZEN":
        message = "已冻结，未审核材料已置为超时未审"
    else:
        message = f"冻结时间已设为 {term['freeze_at']}，到点自动执行"

    return success({
        "status": term["status"],
        "status_label": biz.TERM_STATUS_LABEL.get(term["status"], ""),
        "freeze_at": term["freeze_at"],
        "timeout_count": int(after_timeout["n"]) - int(before_timeout["n"]),
    }, message)


@bp.post("/publish")
def publish():
    """POST /api/admin/publish：发布正式榜单。

    前置条件：批次必须已冻结（或已到冻结时间）。
    发布后生成快照，学生能看到正式名次，申诉时限从发布时点起算（V2.0 才做申诉）。
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)
    if term["status"] == "PUBLISHED":
        return fail("榜单已经发布过了；如需重新出榜，请等 V2.0 的重新发布功能", 409)
    if term["status"] != "FROZEN":
        return fail("必须先冻结才能发布：请先调用 /api/admin/freeze", 409)

    snapshot_id = biz.publish_term(term, operator=operator_name(), auto=False)
    snapshot = query_one("SELECT * FROM snapshot WHERE id = ?", (snapshot_id,))
    return success({
        "snapshot_id": snapshot_id,
        "version_no": snapshot["version_no"],
        "published_at": snapshot["published_at"],
        "published_by": snapshot["published_by"],
        "student_count": len(biz.snapshot_rows(snapshot)),
    }, "榜单已发布，学生可查看正式名次")


# ============================================================
# 看板与快照
# ============================================================
@bp.get("/dashboard")
def dashboard():
    """GET /api/admin/dashboard：管理员首页看板。

    一次返回：
        批次状态、覆盖率、审核进度、疑似重复清单、
        审核超时清单、无辅导员班级告警、历史榜单次数。
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)

    ranking, from_snapshot = biz.effective_ranking(term)
    expected = int(term["expected_students"] or 0)

    counts = {row["status"]: row["n"] for row in query_all(
        "SELECT status, COUNT(*) AS n FROM material GROUP BY status"
    )}
    pending = query_all("SELECT * FROM material WHERE status = 'SUBMITTED'")
    escalated = [row for row in pending if biz.is_review_timeout(row)]

    duplicates = query_all("""
        SELECT m.id, m.material_no, m.title, m.type, m.dup_note,
               s.name AS student_name, s.class_name, s.student_no
        FROM material m JOIN student s ON s.student_no = m.student_no
        WHERE m.dup_flag = 1 AND m.status <> 'DRAFT'
        ORDER BY m.id DESC
    """)

    no_counselor = query_all("""
        SELECT class_name, COUNT(*) AS student_count
        FROM student
        WHERE counselor IS NULL OR TRIM(counselor) = ''
        GROUP BY class_name
        ORDER BY class_name
    """)

    snapshot_count = query_one(
        "SELECT COUNT(*) AS n FROM snapshot WHERE term_id = ?", (term["id"],)
    )

    return success({
        "term": {
            "name": term["name"],
            "status": term["status"],
            "status_label": biz.TERM_STATUS_LABEL.get(term["status"], ""),
            "deadline_at": term["deadline_at"],
            "freeze_at": term["freeze_at"],
            "auto_publish_at": term["auto_publish_at"],
            "freeze_countdown": biz.countdown(term["freeze_at"]),
            "publish_countdown": biz.countdown(term["auto_publish_at"]),
        },
        "coverage": {
            "participant_count": len(ranking),
            "expected_students": expected,
            "rate": round(len(ranking) / expected * 100, 1) if expected else 0.0,
            "from_snapshot": from_snapshot,
        },
        "review": {
            "pending": counts.get("SUBMITTED", 0),
            "approved": counts.get("APPROVED", 0),
            "rejected": counts.get("REJECTED", 0),
            "timeout": counts.get("TIMEOUT", 0),
            "escalated": len(escalated),
            "timeout_hours": config.REVIEW_TIMEOUT_HOURS,
        },
        "duplicates": duplicates,
        "escalated": [{
            "id": row["id"], "material_no": row["material_no"], "title": row["title"],
            "student_no": row["student_no"], "submitted_at": row["submitted_at"],
        } for row in escalated],
        "no_counselor_classes": no_counselor,
        "snapshot_count": int(snapshot_count["n"] if snapshot_count else 0),
    })


@bp.get("/snapshots")
def snapshots():
    """GET /api/admin/snapshots：历次发布的榜单快照列表（不含明细）。"""
    rows = query_all("""
        SELECT id, term_id, version_no, published_at, published_by, auto_published
        FROM snapshot ORDER BY version_no DESC
    """)
    for row in rows:
        snapshot = query_one("SELECT rows_json FROM snapshot WHERE id = ?", (row["id"],))
        row["student_count"] = len(biz.snapshot_rows(snapshot))
    return success(rows)


@bp.get("/snapshots/<int:snapshot_id>")
def snapshot_detail(snapshot_id):
    """GET /api/admin/snapshots/1：某次发布的完整榜单。

    管理员可以拿它和当前数据对比，看发布后有没有人改过数据。
    """
    snapshot = query_one("SELECT * FROM snapshot WHERE id = ?", (snapshot_id,))
    if snapshot is None:
        return fail("快照不存在", 404)
    return success({
        "id": snapshot["id"],
        "version_no": snapshot["version_no"],
        "published_at": snapshot["published_at"],
        "published_by": snapshot["published_by"],
        "auto_published": bool(snapshot["auto_published"]),
        "rows": biz.snapshot_rows(snapshot),
    })


# ============================================================
# 班级与辅导员
# ============================================================
@bp.get("/classes")
def classes():
    """GET /api/admin/classes：班级列表 + 辅导员 + 审核进度。

    has_counselor=false 的班级会在前端标红，对应 PRD 的“无辅导员班级告警”。
    """
    rows = query_all("""
        SELECT s.class_name,
               MAX(s.counselor) AS counselor,
               COUNT(DISTINCT s.student_no) AS student_count,
               SUM(CASE WHEN m.status = 'SUBMITTED' THEN 1 ELSE 0 END) AS pending,
               SUM(CASE WHEN m.status = 'APPROVED' THEN 1 ELSE 0 END) AS approved,
               SUM(CASE WHEN m.status = 'REJECTED' THEN 1 ELSE 0 END) AS rejected
        FROM student s
        LEFT JOIN material m ON m.student_no = s.student_no
        GROUP BY s.class_name
        ORDER BY s.class_name
    """)
    for row in rows:
        row["pending"] = int(row["pending"] or 0)
        row["approved"] = int(row["approved"] or 0)
        row["rejected"] = int(row["rejected"] or 0)
        row["has_counselor"] = bool(row["counselor"])
    return success(rows)


@bp.post("/classes/transfer")
def transfer_class():
    """POST /api/admin/classes/transfer：班级辅导员移交。

    入参：{"class_name": "工商管理 2301", "new_counselor": "李老师"}
    会把该班所有学生的 counselor 一起改掉，并写日志。
    """
    data = body()
    class_name = (data.get("class_name") or "").strip()
    new_counselor = (data.get("new_counselor") or "").strip()
    if not class_name or not new_counselor:
        return fail("class_name 和 new_counselor 都不能为空")

    exists = query_one("SELECT COUNT(*) AS n FROM student WHERE class_name = ?", (class_name,))
    if not exists or int(exists["n"]) == 0:
        return fail(f"班级 {class_name} 不存在", 404)

    old = query_one("SELECT counselor FROM student WHERE class_name = ? LIMIT 1", (class_name,))
    execute("UPDATE student SET counselor = ? WHERE class_name = ?", (new_counselor, class_name))

    biz.write_log("班级辅导员移交", f"班级 {class_name}",
                  f"{old['counselor'] or '空'} -> {new_counselor}",
                  operator=operator_name(), role=operator_role())
    return success({"class_name": class_name, "new_counselor": new_counselor},
                   "辅导员已移交")


# ============================================================
# 规则与日志
# ============================================================
@bp.put("/rule")
def update_rule():
    """PUT /api/admin/rule：调整综合成绩权重。

    入参：{"gpa_weight": 85, "comp_weight": 8, "paper_weight": 7}
    校验：三项都 >= 0，且合计必须正好 100。
    调整后旧的权重版本置 ARCHIVED，新增一条 EFFECTIVE，历史可查。
    """
    data = body()
    gpa_w = parse_float(data.get("gpa_weight"))
    comp_w = parse_float(data.get("comp_weight"))
    paper_w = parse_float(data.get("paper_weight"))
    if None in (gpa_w, comp_w, paper_w):
        return fail("gpa_weight / comp_weight / paper_weight 三项都要传")

    for label, value in (("绩点", gpa_w), ("竞赛", comp_w), ("论文", paper_w)):
        if value < 0:
            return fail(f"{label}权重不能为负数")

    total = biz.round2(gpa_w + comp_w + paper_w)
    if total != 100.0:
        return fail(f"三项权重合计必须为 100%，当前为 {total}%")

    term = biz.refresh_term_state()
    old = biz.current_rule()
    execute("UPDATE rule_version SET status = 'ARCHIVED' WHERE status = 'EFFECTIVE'")

    next_version = f"V1.{int(old['id']) + 1 if old else 2}"
    execute(
        "INSERT INTO rule_version (term_id, version, gpa_weight, comp_weight, "
        "paper_weight, status, created_at) VALUES (?, ?, ?, ?, ?, 'EFFECTIVE', ?)",
        (term["id"], next_version, gpa_w, comp_w, paper_w, biz.now_str()),
    )

    biz.write_log(
        "调整权重", f"批次 {term['name']}",
        f"{old['gpa_weight'] if old else '-'}/{old['comp_weight'] if old else '-'}/"
        f"{old['paper_weight'] if old else '-'} -> {gpa_w}/{comp_w}/{paper_w}",
        operator=operator_name(), role="ADMIN",
    )
    return success({
        "version": next_version,
        "gpa_weight": gpa_w,
        "comp_weight": comp_w,
        "paper_weight": paper_w,
    }, "权重已更新，榜单会实时重算")


@bp.get("/rule/history")
def rule_history():
    """GET /api/admin/rule/history：权重版本历史。"""
    return success(query_all("SELECT * FROM rule_version ORDER BY id DESC"))


@bp.get("/logs")
def logs():
    """GET /api/admin/logs：审计日志。

    查询参数：operator（操作人）、action（动作关键字）、page、page_size
    日志只读，没有提供修改和删除接口。
    """
    operator = (request.args.get("operator") or "").strip()
    action = (request.args.get("action") or "").strip()

    sql = "SELECT * FROM operation_log WHERE 1 = 1"
    params = []
    if operator:
        sql += " AND operator LIKE ?"
        params.append(f"%{operator}%")
    if action:
        sql += " AND action LIKE ?"
        params.append(f"%{action}%")
    sql += " ORDER BY id DESC"

    rows = query_all(sql, params)
    page, page_size = page_args()
    return success(paginate(rows, page, page_size))


@bp.get("/bonus-rules")
def list_bonus_rules():
    """GET /api/admin/bonus-rules：加分目录全量（含 id，便于修改）。"""
    rows = query_all("SELECT * FROM bonus_rule ORDER BY category, base_score DESC")
    return success(rows)


@bp.put("/bonus-rules/<int:rule_id>")
def update_bonus_rule(rule_id):
    """PUT /api/admin/bonus-rules/3：修改某个级别的分值 / 封顶。

    入参：{"base_score": 90, "max_score": 100}
    """
    rule = query_one("SELECT * FROM bonus_rule WHERE id = ?", (rule_id,))
    if rule is None:
        return fail("加分规则不存在", 404)

    data = body()
    base_score = parse_float(data.get("base_score"), rule["base_score"])
    max_score = parse_float(data.get("max_score"), rule["max_score"])
    if base_score < 0 or max_score <= 0:
        return fail("分值不能为负，封顶必须大于 0")
    if base_score > max_score:
        return fail("基础分不能高于封顶分")

    execute("UPDATE bonus_rule SET base_score = ?, max_score = ? WHERE id = ?",
            (base_score, max_score, rule_id))
    biz.write_log("修改加分规则", f"规则 {rule['category']}-{rule['level']}",
                  f"{rule['base_score']} -> {base_score}",
                  operator=operator_name(), role=operator_role())
    return success(query_one("SELECT * FROM bonus_rule WHERE id = ?", (rule_id,)),
                   "加分规则已更新")
