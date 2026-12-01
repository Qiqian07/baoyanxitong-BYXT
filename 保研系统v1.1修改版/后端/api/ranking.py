"""榜单接口：正式榜单 / 预估榜单、本人名次、CSV 导出。

规则：
    · 未发布 -> 实时算，标注“预估”，仅供学生参考
    · 已发布 -> 直接读快照，名次不会再变，这是公示依据
"""

import csv
import io
from urllib.parse import quote

from flask import Blueprint, Response, g, request

import business as biz

from .common import csv_safe, fail, is_student, page_args, paginate, success

bp = Blueprint("ranking", __name__, url_prefix="/api/ranking")


@bp.get("")
def ranking():
    """GET /api/ranking

    查询参数（都可选）：
        class_name  只看某个班
        major       只看某个专业
        student_no  传了会额外返回 mine（本人名次、是否过线）
        page / page_size

    返回字段说明：
        published     true 表示这是正式榜单（来自快照）
        quota_line    保研线（第 quota 名的分数）
        rows[].is_me  是否是查询者本人
    """
    class_name = (request.args.get("class_name") or "").strip()
    major = (request.args.get("major") or "").strip()
    student_no = (request.args.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        # 榜单本身全员可见，但“本人名次”不能查别人
        student_no = user["student_no"]

    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)

    all_rows, from_snapshot = biz.effective_ranking(term)
    line = biz.quota_line(all_rows, term["quota"])

    rows = all_rows
    if class_name:
        rows = [row for row in rows if row["class_name"] == class_name]
    if major:
        rows = [row for row in rows if row["major"] == major]

    rows = [dict(row) for row in rows]
    for row in rows:
        row["is_me"] = bool(student_no) and row["student_no"] == student_no
        row["above_line"] = line is not None and row["total"] >= line

    mine = None
    if student_no:
        target = next((row for row in rows if row["student_no"] == student_no), None)
        if target:
            mine = {
                "rank": target["rank"],
                "total": target["total"],
                "quota_line": line,
                "gap": biz.round2(line - target["total"]) if line is not None else None,
                "above_line": target["above_line"],
                "total_students": len(all_rows),
            }

    page, page_size = page_args()
    result = paginate(rows, page, page_size)
    result.update({
        "published": from_snapshot,
        "status": term["status"],
        "status_label": biz.TERM_STATUS_LABEL.get(term["status"], ""),
        "published_at": term["published_at"],
        "quota": term["quota"],
        "quota_line": line,
        "mine": mine,
    })
    return success(result)


@bp.get("/export.csv")
def export_csv():
    """GET /api/ranking/export.csv?class_name=工商管理 2301

    导出 CSV，Excel 直接能打开。
    两个细节：
        1. 开头加 UTF-8 BOM，否则 Excel 打开中文会乱码
        2. 每个单元格过一遍 csv_safe，防止公式注入
    """
    term = biz.refresh_term_state()
    if term is None:
        return fail("还没有配置批次", 404)

    class_name = (request.args.get("class_name") or "").strip()
    all_rows, from_snapshot = biz.effective_ranking(term)
    rows = [row for row in all_rows if not class_name or row["class_name"] == class_name]

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["名次", "学号", "姓名", "专业", "班级", "绩点",
                     "绩点折算", "竞赛折算", "论文折算", "综合成绩"])
    for row in rows:
        writer.writerow([
            row["rank"], csv_safe(row["student_no"]), csv_safe(row["name"]),
            csv_safe(row["major"]), csv_safe(row["class_name"]), row["gpa"],
            row["gpa_score"], row["comp_score"], row["paper_score"], row["total"],
        ])

    content = "\ufeff" + buffer.getvalue()
    filename = f"ranking-{class_name or 'all'}.csv"
    # 中文文件名要按 RFC 5987 编码，否则 HTTP 头里的中文会报错
    disposition = f"attachment; filename=ranking.csv; filename*=UTF-8''{quote(filename)}"
    return Response(
        content,
        mimetype="text/csv; charset=utf-8",
        headers={"Content-Disposition": disposition},
    )
