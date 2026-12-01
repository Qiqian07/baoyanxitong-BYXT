"""基础信息接口：健康检查、当前批次、枚举字典、加分规则。

前端页面初始化时先调这几个接口，把下拉框的选项、倒计时、权重拿到手。
"""

from flask import Blueprint

import business as biz
import config

from .common import fail, success

bp = Blueprint("meta", __name__, url_prefix="/api")


@bp.get("/health")
def health():
    """GET /api/health：确认服务活着。部署后第一个要访问的地址。"""
    return success({"service": "baoyan-v1.2-api", "time": biz.now_str()})


@bp.get("/terms/current")
def current_term():
    """GET /api/terms/current

    返回当前批次 + 权重 + 三个倒计时 + 保研线。
    学生端顶部的「距填报截止 3 天」、辅导员端的「距冻结 2 天」都用这个接口。
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次，请先执行 python seed.py", 404)

    rule = biz.current_rule()
    rows = biz.ranking_list()
    snapshot = biz.latest_snapshot(term["id"])

    # 已发布就用快照里的人数，未发布用实时参与人数
    if term["status"] == "PUBLISHED" and snapshot:
        published_rows = biz.snapshot_rows(snapshot)
        participant_count = len(published_rows)
        line = biz.quota_line(published_rows, term["quota"])
    else:
        participant_count = len(rows)
        line = biz.quota_line(rows, term["quota"])

    expected = int(term["expected_students"] or 0)
    coverage = round(participant_count / expected * 100, 1) if expected else 0.0

    return success({
        "id": term["id"],
        "name": term["name"],
        "year": term["year"],
        "college": term["college"],
        "grade": term["grade"],
        "status": term["status"],
        "status_label": biz.TERM_STATUS_LABEL.get(term["status"], ""),
        "deadline_at": term["deadline_at"],
        "freeze_at": term["freeze_at"],
        "auto_publish_at": term["auto_publish_at"],
        "published_at": term["published_at"],
        "published_by": term["published_by"],
        "quota": term["quota"],
        "quota_line": line,
        "expected_students": expected,
        "participant_count": participant_count,
        "coverage": coverage,
        "countdown": {
            "deadline": biz.countdown(term["deadline_at"]),
            "freeze": biz.countdown(term["freeze_at"]),
            "publish": biz.countdown(term["auto_publish_at"]),
        },
        "rule": {
            "version": rule["version"] if rule else None,
            "gpa_weight": rule["gpa_weight"] if rule else None,
            "comp_weight": rule["comp_weight"] if rule else None,
            "paper_weight": rule["paper_weight"] if rule else None,
        } if rule else None,
        "can_edit": biz.can_student_edit(term),
        "can_review": biz.can_review(term),
        "review_timeout_hours": config.REVIEW_TIMEOUT_HOURS,
    })


@bp.get("/meta/enums")
def enums():
    """GET /api/meta/enums

    前端下拉框的选项来源。不用在前端写死中文，后端改一处就够。
    """
    return success({
        "material_type": biz.MATERIAL_TYPE_LABEL,
        "material_status": biz.MATERIAL_STATUS_LABEL,
        "term_status": biz.TERM_STATUS_LABEL,
        "role": biz.ROLE_LABEL,
        "competition_award": ["特等奖", "一等奖", "二等奖", "三等奖", "优秀奖"],
        "paper_status": ["已见刊", "已录用", "拟投稿"],
        "patent_status": ["已授权", "已受理"],
        "award_factor": biz.AWARD_FACTOR,
        "team_rank_factor": {str(k): v for k, v in biz.TEAM_RANK_FACTOR.items()},
        "author_order_factor": {str(k): v for k, v in biz.AUTHOR_ORDER_FACTOR.items()},
    })


@bp.get("/meta/bonus-rules")
def bonus_rules():
    """GET /api/meta/bonus-rules：加分规则，前端填表时可提示“这个级别值多少分”。"""
    return success(biz.bonus_rules())
