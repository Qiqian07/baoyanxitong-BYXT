"""V1.1 的核心业务规则。

把「算分、排名、冻结、发布、通知」这些规则集中在一个文件里，
接口层（api/ 目录）只负责收参数、做校验、返回 JSON。

这样写的好处：规则改的时候只改这里，8 个接口不用逐个找。
"""

import json
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

from db import execute, query_all, query_one
import config

# 时间格式：库里统一用这两种，比较大小就是比较时间
TIME_FMT = "%Y-%m-%d %H:%M"
TIME_FMT_SEC = "%Y-%m-%d %H:%M:%S"

# 材料类型 / 状态的中文名，返回给前端直接展示
MATERIAL_TYPE_LABEL = {
    "GPA": "绩点",
    "COMPETITION": "竞赛",
    "PAPER": "论文",
    "PATENT": "专利",
    "PROJECT": "大创",
}

MATERIAL_STATUS_LABEL = {
    "DRAFT": "草稿",
    "SUBMITTED": "待审核",
    "APPROVED": "已通过",
    "REJECTED": "已驳回",
    "TIMEOUT": "超时未审",
}

TERM_STATUS_LABEL = {
    "OPEN": "填报中",
    "FROZEN": "已冻结",
    "PUBLISHED": "已发布",
}

ROLE_LABEL = {
    "STUDENT": "学生",
    "COUNSELOR": "辅导员",
    "ADMIN": "管理员",
}

# 竞赛获奖等级系数、团队排名系数、论文作者排序系数
# PRD 只写了前三位，第 4 位及以后统一按最低系数计算
AWARD_FACTOR = {"特等奖": 1.2, "一等奖": 1.0, "二等奖": 0.8, "三等奖": 0.6, "优秀奖": 0.4}
TEAM_RANK_FACTOR = {1: 1.0, 2: 0.7, 3: 0.5}
TEAM_RANK_DEFAULT = 0.3
AUTHOR_ORDER_FACTOR = {1: 1.0, 2: 0.6, 3: 0.4}
AUTHOR_ORDER_DEFAULT = 0.2

# 每个大类的封顶分（竞赛、论文各自最多 100 分）
CATEGORY_CAP = 100.0


# ============================================================
# 一、时间与数字的小工具
# ============================================================
def now():
    """当前时间。统一从这里取，方便测试时替换。"""
    return datetime.now()


def now_str():
    """当前时间字符串（带秒），用于 created_at / submitted_at。"""
    return now().strftime(TIME_FMT_SEC)


def round2(value):
    """保留两位小数，四舍五入。

    Python 自带的 round(2.675, 2) 会得到 2.67（银行家舍入），
    用 Decimal 才能得到 2.68。成绩计算必须用这个函数。
    """
    if value is None:
        return None
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


def parse_dt(text):
    """把字符串转成 datetime，兼容带秒、不带秒、只有日期三种写法。"""
    if not text:
        return None
    for fmt in (TIME_FMT_SEC, TIME_FMT, "%Y-%m-%d"):
        try:
            return datetime.strptime(text, fmt)
        except (ValueError, TypeError):
            continue
    return None


def format_dt(value):
    """datetime 转成库里的标准格式（不带秒）。"""
    return value.strftime(TIME_FMT) if value else None


def countdown(target_text):
    """倒计时：返回天 / 时 / 分 / 秒，以及是否已过期。

    前端拿到后可以直接显示「还剩 3 天 02:15:30」。
    """
    target = parse_dt(target_text)
    if target is None:
        return {"days": 0, "hours": 0, "minutes": 0, "seconds": 0, "expired": True}
    seconds = int((target - now()).total_seconds())
    if seconds <= 0:
        return {"days": 0, "hours": 0, "minutes": 0, "seconds": 0, "expired": True}
    days, rest = divmod(seconds, 86400)
    hours, rest = divmod(rest, 3600)
    minutes, secs = divmod(rest, 60)
    return {"days": days, "hours": hours, "minutes": minutes, "seconds": secs, "expired": False}


# ============================================================
# 二、批次（term）与权重（rule）
# ============================================================
def current_term():
    """取当前批次。演示项目只有一条，按 id 取第一条。"""
    return query_one("SELECT * FROM term ORDER BY id LIMIT 1")


def current_rule():
    """取生效中的权重版本。"""
    return query_one(
        "SELECT * FROM rule_version WHERE status = 'EFFECTIVE' ORDER BY id DESC LIMIT 1"
    )


def bonus_rules():
    """取全部加分规则，按类别分组，方便前端做下拉框。"""
    rows = query_all("SELECT * FROM bonus_rule ORDER BY category, base_score DESC")
    grouped = {}
    for row in rows:
        grouped.setdefault(row["category"], []).append(row)
    return grouped


def find_bonus_score(category, level):
    """查某个类别 + 级别的基础分。查不到返回 0。"""
    row = query_one(
        "SELECT base_score FROM bonus_rule WHERE category = ? AND level = ?",
        (category, level),
    )
    return float(row["base_score"]) if row else 0.0


# ============================================================
# 三、算分
# ============================================================
def gpa_to_score(gpa):
    """绩点折算：5 分制 GPA ÷ 5 × 100。例如 4.62 -> 92.40。"""
    if gpa is None:
        return 0.0
    return round2(min(max(float(gpa), 0), 5.0) / 5.0 * 100)


def calc_material_score(material):
    """审核通过时，按规则算出这一项材料的认定得分。

    竞赛：基础分 × 获奖等级系数 × 团队排名系数
    论文：基础分 × 作者排序系数
    专利 / 大创：基础分
    绩点：不在这里算，直接折算成百分制存在 score 里，方便展示
    """
    category = material["type"]
    level = material.get("level") or ""

    if category == "GPA":
        return gpa_to_score(material.get("gpa_value"))

    base = find_bonus_score(category, level)
    if base <= 0:
        return 0.0

    if category == "COMPETITION":
        award_factor = AWARD_FACTOR.get(material.get("award") or "", 0.6)
        team_rank = int(material.get("team_rank") or 1)
        team_factor = TEAM_RANK_FACTOR.get(team_rank, TEAM_RANK_DEFAULT)
        score = base * award_factor * team_factor
    elif category == "PAPER":
        author_order = int(material.get("author_order") or 1)
        author_factor = AUTHOR_ORDER_FACTOR.get(author_order, AUTHOR_ORDER_DEFAULT)
        score = base * author_factor
    else:
        score = base

    return round2(min(score, CATEGORY_CAP))


def student_score_parts(student_no):
    """汇总某学生「已通过」材料的分数。

    返回三块：绩点折算、竞赛折算、论文折算。
    竞赛和论文各自封顶 100 分，避免刷一堆小奖把分数堆爆。
    """
    student = query_one("SELECT * FROM student WHERE student_no = ?", (student_no,))
    if student is None:
        return {"gpa_score": 0.0, "comp_score": 0.0, "paper_score": 0.0, "gpa": None}

    approved = query_all(
        "SELECT type, score FROM material WHERE student_no = ? AND status = 'APPROVED'",
        (student_no,),
    )
    comp_total = 0.0
    paper_total = 0.0
    for row in approved:
        if row["type"] == "COMPETITION":
            comp_total += float(row["score"] or 0)
        elif row["type"] == "PAPER":
            paper_total += float(row["score"] or 0)

    return {
        "gpa": student["gpa"],
        "gpa_score": gpa_to_score(student["gpa"]),
        "comp_score": round2(min(comp_total, CATEGORY_CAP)),
        "paper_score": round2(min(paper_total, CATEGORY_CAP)),
    }


def compute_total(rule, parts):
    """综合成绩 = 绩点折算 × 权重 + 竞赛折算 × 权重 + 论文折算 × 权重。

    权重在库里存 85 / 8 / 7 这种百分数，计算时除以 100。
    """
    if not rule:
        return 0.0
    total = (
        parts["gpa_score"] * float(rule["gpa_weight"]) / 100
        + parts["comp_score"] * float(rule["comp_weight"]) / 100
        + parts["paper_score"] * float(rule["paper_weight"]) / 100
    )
    return round2(total)


def score_breakdown(student_no):
    """「我的成绩」页的三行明细，权重和折算分都带上。"""
    rule = current_rule()
    parts = student_score_parts(student_no)
    if not rule:
        return []

    rows = [
        ("绩点折算", "gpa", rule["gpa_weight"], parts["gpa_score"], "教务系统成绩库"),
        ("竞赛折算", "comp", rule["comp_weight"], parts["comp_score"], "学科竞赛认定"),
        ("论文折算", "paper", rule["paper_weight"], parts["paper_score"], "论文检索证明"),
    ]
    result = []
    for name, key, weight, score, source in rows:
        result.append({
            "module": name,
            "key": key,
            "weight": weight,
            "score": score,
            "weighted": round2(score * float(weight) / 100),
            "source": source,
        })
    return result


# ============================================================
# 四、排名
# ============================================================
def participant_students(class_name=None, major=None):
    """参与排名的学生：至少提交过一份材料（草稿不算）。

    参数 class_name / major 用于辅导员看本班、学生看本专业。
    """
    sql = """
        SELECT s.* FROM student s
        WHERE EXISTS (
            SELECT 1 FROM material m
            WHERE m.student_no = s.student_no
              AND m.status IN ('SUBMITTED', 'APPROVED', 'REJECTED', 'TIMEOUT')
        )
    """
    params = []
    if class_name:
        sql += " AND s.class_name = ?"
        params.append(class_name)
    if major:
        sql += " AND s.major = ?"
        params.append(major)
    sql += " ORDER BY s.student_no"
    return query_all(sql, params)


def ranking_list(class_name=None, major=None):
    """实时榜单：按当前权重算分并排序。

    排序规则：综合成绩降序 -> 绩点折算降序 -> 竞赛降序 -> 论文降序。
    分数相同则按学号升序，保证结果稳定（不会两次刷新换位置）。
    """
    rule = current_rule()
    students = participant_students(class_name, major)

    rows = []
    for student in students:
        parts = student_score_parts(student["student_no"])
        rows.append({
            "student_no": student["student_no"],
            "name": student["name"],
            "major": student["major"],
            "class_name": student["class_name"],
            "gpa": parts["gpa"],
            "gpa_score": parts["gpa_score"],
            "comp_score": parts["comp_score"],
            "paper_score": parts["paper_score"],
            "total": compute_total(rule, parts),
        })

    rows.sort(
        key=lambda item: (
            -item["total"], -item["gpa_score"], -item["comp_score"],
            -item["paper_score"], item["student_no"],
        )
    )
    for index, row in enumerate(rows, start=1):
        row["rank"] = index
    return rows


def quota_line(rows, quota):
    """保研线：第 quota 名学生的综合成绩。人数不足名额时取最后一名。"""
    if not rows:
        return None
    index = min(int(quota or 0), len(rows)) - 1
    if index < 0:
        return None
    return rows[index]["total"]


# ============================================================
# 五、冻结与发布（V1.1 最关键的两个动作）
# ============================================================
def latest_snapshot(term_id):
    """取最近一次发布的榜单快照。"""
    return query_one(
        "SELECT * FROM snapshot WHERE term_id = ? ORDER BY version_no DESC LIMIT 1",
        (term_id,),
    )


def snapshot_rows(snapshot):
    """快照里的 JSON 还原成列表。"""
    if not snapshot:
        return []
    try:
        return json.loads(snapshot["rows_json"])
    except (TypeError, ValueError):
        return []


def effective_ranking(term=None):
    """当前应该展示的榜单。

    已发布 -> 用快照（名次不会再变，公示才有意义）
    未发布 -> 实时算（学生能看到预估名次）

    返回：(榜单列表, 是否来自快照)
    """
    term = term or current_term()
    if term and term["status"] == "PUBLISHED":
        snapshot = latest_snapshot(term["id"])
        if snapshot:
            return snapshot_rows(snapshot), True
    return ranking_list(), False


def publish_term(term, operator="管理员", auto=False):
    """发布榜单：把当前排名整份存成快照，并给学生发通知。

    为什么要快照？因为发布之后管理员可能调权重、补录材料，
    如果榜单是实时算的，学生看到的名次会变，公示就没有意义了。
    """
    if term["status"] == "PUBLISHED":
        return None

    rows = ranking_list()
    published_at = now_str()
    last = query_one(
        "SELECT MAX(version_no) AS v FROM snapshot WHERE term_id = ?", (term["id"],)
    )
    version_no = int(last["v"] or 0) + 1

    snapshot_id = execute(
        "INSERT INTO snapshot (term_id, version_no, published_at, published_by, "
        "auto_published, rows_json) VALUES (?, ?, ?, ?, ?, ?)",
        (term["id"], version_no, published_at, operator, 1 if auto else 0,
         json.dumps(rows, ensure_ascii=False)),
    )

    execute(
        "UPDATE term SET status = 'PUBLISHED', published_at = ?, published_by = ? WHERE id = ?",
        (published_at, operator, term["id"]),
    )

    # 给每个上榜学生发一条通知
    for row in rows:
        notify(
            row["student_no"], "PUBLISH",
            "正式榜单已发布",
            f"你在本届推免中的正式名次为第 {row['rank']} 名，综合成绩 {row['total']} 分。",
        )

    write_log(
        "系统自动发布榜单" if auto else "发布榜单",
        f"批次 {term['name']}",
        f"第 {version_no} 次发布，共 {len(rows)} 人",
        operator=operator,
    )
    return snapshot_id


def refresh_term_state():
    """惰性推进批次状态：每次读批次/榜单/审核页时调用一次。

    为什么不写定时任务？因为演示项目不想引入 celery / APScheduler，
    「有人访问时顺手检查一下时间」就够用了，效果和定时任务一致。

    两件事：
        1. 到冻结时间 -> 状态置 FROZEN，把还在待审核的材料置 TIMEOUT
        2. 到自动发布时间 -> 自动 publish_term()
    """
    term = current_term()
    if term is None:
        return None

    # --- 第一步：冻结 ---
    if term["status"] == "OPEN":
        freeze_at = parse_dt(term["freeze_at"])
        if freeze_at and now() >= freeze_at:
            # 冻结瞬间仍未审核的材料，全部记为“超时未审”，不计分
            pending = query_all(
                "SELECT id, student_no, title FROM material WHERE status = 'SUBMITTED'"
            )
            for item in pending:
                execute(
                    "UPDATE material SET status = 'TIMEOUT', updated_at = ? WHERE id = ?",
                    (now_str(), item["id"]),
                )
                notify(
                    item["student_no"], "TIMEOUT",
                    "材料超时未审",
                    f"《{item['title']}》在冻结前未完成审核，本次不计分。",
                )

            execute(
                "UPDATE term SET status = 'FROZEN' WHERE id = ?", (term["id"],)
            )
            write_log("执行冻结", f"批次 {term['name']}",
                      f"{len(pending)} 份待审核材料置为超时未审", operator="系统")
            notify_all(
                "FREEZE", "材料已冻结",
                "本届材料填报与审核已冻结，榜单即将发布，请留意通知。",
            )
            term = current_term()

    # --- 第二步：自动发布 ---
    if term["status"] == "FROZEN":
        auto_at = parse_dt(term["auto_publish_at"])
        if auto_at and now() >= auto_at:
            publish_term(term, operator="系统自动发布", auto=True)
            term = current_term()

    return term


def can_student_edit(term):
    """学生现在还能不能改材料：批次填报中、未到截止、未到冻结。"""
    if term is None or term["status"] != "OPEN":
        return False
    deadline = parse_dt(term["deadline_at"])
    freeze_at = parse_dt(term["freeze_at"])
    current = now()
    if deadline and current > deadline:
        return False
    if freeze_at and current >= freeze_at:
        return False
    return True


def can_review(term):
    """辅导员现在还能不能审核：冻结前、填报中。"""
    if term is None or term["status"] != "OPEN":
        return False
    freeze_at = parse_dt(term["freeze_at"])
    return not (freeze_at and now() >= freeze_at)


def reject_deadline(term):
    """驳回后的重填截止：取「驳回后 3 天」与「冻结时间」里更早的那个。"""
    by_days = now() + timedelta(days=config.REJECT_DAYS)
    freeze_at = parse_dt(term["freeze_at"]) if term else None
    if freeze_at and freeze_at < by_days:
        return freeze_at
    return by_days


# ============================================================
# 六、材料状态与重复校验
# ============================================================
def is_review_timeout(material):
    """这份材料是否已审核超时（提交超过 48 小时还没人处理）。"""
    if material["status"] != "SUBMITTED" or not material["submitted_at"]:
        return False
    submitted = parse_dt(material["submitted_at"])
    if submitted is None:
        return False
    return now() > submitted + timedelta(hours=config.REVIEW_TIMEOUT_HOURS)


def find_duplicate(student_no, material_type, title, level, award_date, exclude_id=None):
    """查重：同一学生、同一类型、名称相同，且级别或时间有一项相同，视为疑似重复。

    对应 PRD S-11：保存草稿时提示，提交时再校验一次。
    """
    sql = """
        SELECT * FROM material
        WHERE student_no = ? AND type = ? AND title = ?
    """
    params = [student_no, material_type, title]
    if exclude_id:
        sql += " AND id <> ?"
        params.append(exclude_id)
    candidates = query_all(sql, params)

    for item in candidates:
        same_level = (item["level"] or "") == (level or "")
        same_date = (item["award_date"] or "") == (award_date or "")
        if same_level or same_date:
            return item
    return None


def material_counts(student_no):
    """某学生各状态的材料数量，用于「数据状态总览」。"""
    rows = query_all(
        "SELECT status, COUNT(*) AS n FROM material WHERE student_no = ? GROUP BY status",
        (student_no,),
    )
    counts = {row["status"]: row["n"] for row in rows}
    return {
        "total": sum(counts.values()),
        "draft": counts.get("DRAFT", 0),
        "submitted": counts.get("SUBMITTED", 0),
        "approved": counts.get("APPROVED", 0),
        "rejected": counts.get("REJECTED", 0),
        "timeout": counts.get("TIMEOUT", 0),
    }


# ============================================================
# 七、通知与日志
# ============================================================
def notify(student_no, kind, title, content):
    """给一个学生发通知。"""
    execute(
        "INSERT INTO notification (student_no, type, title, content, is_read, created_at) "
        "VALUES (?, ?, ?, ?, 0, ?)",
        (student_no, kind, title, content, now_str()),
    )


def notify_all(kind, title, content):
    """给所有学生发通知（冻结、发布这类全员消息）。"""
    for student in query_all("SELECT student_no FROM student"):
        notify(student["student_no"], kind, title, content)


def unread_count(student_no):
    row = query_one(
        "SELECT COUNT(*) AS n FROM notification WHERE student_no = ? AND is_read = 0",
        (student_no,),
    )
    return int(row["n"] if row else 0)


def write_log(action, target=None, detail=None, operator="system", role=None, ip=None):
    """写审计日志。日志只追加，不提供修改和删除。"""
    execute(
        "INSERT INTO operation_log (operator, role, action, target, detail, ip, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (operator or "system", role, action, target, detail, ip, now_str()),
    )


# ============================================================
# 八、数据状态总览（学生首页）
# ============================================================
def student_overview(student_no):
    """把学生端首页需要的数字一次算完。

    包含：材料数量、待审核、驳回剩余天数、冻结/发布倒计时、
          还能不能编辑、还能撤回几次、未读通知数。
    """
    term = refresh_term_state()
    counts = material_counts(student_no)

    rejected = query_all(
        "SELECT id, material_no, title, reject_reason, reject_deadline "
        "FROM material WHERE student_no = ? AND status = 'REJECTED' ORDER BY id",
        (student_no,),
    )
    for item in rejected:
        deadline = parse_dt(item["reject_deadline"])
        item["remaining_days"] = (
            max((deadline - now()).days, 0) if deadline else None
        )

    pending = query_all(
        "SELECT id, material_no, title, submitted_at FROM material "
        "WHERE student_no = ? AND status = 'SUBMITTED' ORDER BY submitted_at",
        (student_no,),
    )

    needs_confirm = query_all(
        "SELECT id, material_no, title, dup_note FROM material "
        "WHERE student_no = ? AND dup_flag = 1 AND dup_confirmed = 0 AND status = 'DRAFT'",
        (student_no,),
    )

    # 撤回剩余次数：取所有已撤回次数最多的那条作为参考
    used = query_one(
        "SELECT MAX(withdraw_count) AS n FROM material WHERE student_no = ?",
        (student_no,),
    )
    withdraw_used = int(used["n"] or 0) if used else 0

    return {
        "student_no": student_no,
        "term": {
            "name": term["name"] if term else None,
            "status": term["status"] if term else None,
            "status_label": TERM_STATUS_LABEL.get(term["status"], "") if term else "",
            "deadline_at": term["deadline_at"] if term else None,
            "freeze_at": term["freeze_at"] if term else None,
            "publish_at": term["auto_publish_at"] if term else None,
            "deadline_countdown": countdown(term["deadline_at"]) if term else None,
            "freeze_countdown": countdown(term["freeze_at"]) if term else None,
        },
        "counts": counts,
        "rejected": rejected,
        "pending": pending,
        "needs_confirm": needs_confirm,
        "can_edit": can_student_edit(term),
        "withdraw_used": withdraw_used,
        "withdraw_remaining": max(config.WITHDRAW_LIMIT - withdraw_used, 0),
        "unread_notifications": unread_count(student_no),
    }
