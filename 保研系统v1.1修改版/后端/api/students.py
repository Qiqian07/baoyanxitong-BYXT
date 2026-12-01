"""学生相关接口：列表、详情、成绩构成、数据状态总览。

这批接口是“只读”的，但 V1.2 起同样需要登录。
学生只能查自己的档案；教职工可以看全库。
"""

from flask import Blueprint, g, request

import business as biz
from db import query_all, query_one

from .common import fail, is_student, page_args, paginate, success

bp = Blueprint("students", __name__, url_prefix="/api/students")


def build_student_row(student, rank_map, total_map):
    """把学生基础信息和排名拼成一行，列表和详情共用。"""
    student_no = student["student_no"]
    return {
        "student_no": student_no,
        "name": student["name"],
        "major": student["major"],
        "class_name": student["class_name"],
        "counselor": student["counselor"],
        "gpa": student["gpa"],
        "gpa_score": biz.gpa_to_score(student["gpa"]),
        "total": total_map.get(student_no),
        "rank": rank_map.get(student_no),
        "has_counselor": bool(student["counselor"]),
    }


@bp.get("")
def list_students():
    """GET /api/students

    查询参数（都可选）：
        class_name  按班级筛选，如 工商管理 2301
        major       按专业筛选
        keyword     按姓名或学号模糊搜索
        only_participated  传 1 只看已提交材料的学生
        page / page_size   分页，默认第 1 页、每页 20 条
    """
    class_name = request_args("class_name")
    major = request_args("major")
    keyword = request_args("keyword")
    only_participated = request_args("only_participated") == "1"

    term = biz.refresh_term_state()
    ranking, from_snapshot = biz.effective_ranking(term)
    rank_map = {row["student_no"]: row["rank"] for row in ranking}
    total_map = {row["student_no"]: row["total"] for row in ranking}
    participant_nos = {row["student_no"] for row in ranking}

    sql = "SELECT * FROM student WHERE 1 = 1"
    params = []
    if class_name:
        sql += " AND class_name = ?"
        params.append(class_name)
    if major:
        sql += " AND major = ?"
        params.append(major)
    if keyword:
        sql += " AND (name LIKE ? OR student_no LIKE ?)"
        params.append(f"%{keyword}%")
        params.append(f"%{keyword}%")
    # 学生即使直接调列表接口，也只能看到自己那一条
    user = getattr(g, "current_user", None)
    if is_student(user):
        sql += " AND student_no = ?"
        params.append(user["student_no"])
    sql += " ORDER BY student_no"

    students = query_all(sql, params)
    if only_participated:
        students = [s for s in students if s["student_no"] in participant_nos]

    rows = [build_student_row(s, rank_map, total_map) for s in students]
    page, page_size = page_args()
    result = paginate(rows, page, page_size)
    result["from_snapshot"] = from_snapshot
    return success(result)


@bp.get("/<student_no>")
def student_detail(student_no):
    """GET /api/students/2023010101

    返回学生档案、三块成绩、综合分、学院内名次、专业内名次、材料数量。
    学生端「我的成绩」页顶部那一块数据就是它。
    """
    term = biz.refresh_term_state()
    student = query_one("SELECT * FROM student WHERE student_no = ?", (student_no,))
    if student is None:
        return fail(f"学号 {student_no} 不存在", 404)

    rule = biz.current_rule()
    parts = biz.student_score_parts(student_no)
    total = biz.compute_total(rule, parts)

    ranking, from_snapshot = biz.effective_ranking(term)
    my_rank = next((r["rank"] for r in ranking if r["student_no"] == student_no), None)
    total_students = len(ranking)

    # 专业内名次：只在同专业的人里再排一次
    major_rows = [r for r in ranking if r["major"] == student["major"]]
    major_rank = next(
        (index for index, r in enumerate(major_rows, start=1) if r["student_no"] == student_no),
        None,
    )

    counts = biz.material_counts(student_no)
    return success({
        "student_no": student["student_no"],
        "name": student["name"],
        "major": student["major"],
        "class_name": student["class_name"],
        "counselor": student["counselor"],
        "gpa": student["gpa"],
        "gpa_score": parts["gpa_score"],
        "comp_score": parts["comp_score"],
        "paper_score": parts["paper_score"],
        "total": total,
        "rank": my_rank,
        "rank_total": total_students,
        "major_rank": major_rank,
        "major_total": len(major_rows),
        "quota_line": biz.quota_line(ranking, term["quota"] if term else 0),
        "gap_to_line": (
            biz.round2(biz.quota_line(ranking, term["quota"]) - total)
            if term and biz.quota_line(ranking, term["quota"]) is not None else None
        ),
        "from_snapshot": from_snapshot,
        "counts": counts,
        "rule": {
            "version": rule["version"] if rule else None,
            "gpa_weight": rule["gpa_weight"] if rule else None,
            "comp_weight": rule["comp_weight"] if rule else None,
            "paper_weight": rule["paper_weight"] if rule else None,
        } if rule else None,
    })


@bp.get("/<student_no>/scores")
def student_scores(student_no):
    """GET /api/students/2023010101/scores

    只要成绩构成，返回三行明细 + 综合分，够渲染「成绩构成」表格。
    """
    student = query_one("SELECT * FROM student WHERE student_no = ?", (student_no,))
    if student is None:
        return fail(f"学号 {student_no} 不存在", 404)

    rule = biz.current_rule()
    parts = biz.student_score_parts(student_no)
    return success({
        "student_no": student_no,
        "name": student["name"],
        "gpa": student["gpa"],
        "modules": biz.score_breakdown(student_no),
        "total": biz.compute_total(rule, parts),
        "rule_version": rule["version"] if rule else None,
    })


@bp.get("/<student_no>/overview")
def student_overview(student_no):
    """GET /api/students/2023010101/overview

    学生首页的「数据状态总览」：
        各状态材料数量、待审核、被驳回（含剩余天数）、需要确认的重复项、
        冻结倒计时、还能不能编辑、还能撤回几次、未读通知数。
    """
    student = query_one("SELECT * FROM student WHERE student_no = ?", (student_no,))
    if student is None:
        return fail(f"学号 {student_no} 不存在", 404)
    return success(biz.student_overview(student_no))


def request_args(name, default=""):
    """读查询参数的短写法，统一去空格。"""
    return (request.args.get(name) or default).strip()
