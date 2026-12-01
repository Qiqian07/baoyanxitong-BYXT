"""材料批量导入 + 查重。

辅导员手里常有一批纸质材料要录，逐条点太慢，
所以提供“先预检、再入库”两步：

    1. POST /api/imports/materials/check   只检查，不写库
    2. POST /api/imports/materials         确认没问题后真正写库

预检会告诉你：哪些行缺字段、哪些行重复、哪些行级别不存在。
"""

from flask import Blueprint

import business as biz
from db import execute, query_one

from .common import body, fail, operator_name, operator_role, parse_float, parse_int, success
from .materials import next_material_no, validate_material

bp = Blueprint("imports", __name__, url_prefix="/api/imports")

# 导入时只认这几个字段，多余字段忽略
ROW_FIELDS = ("student_no", "type", "title", "level", "award", "award_date",
              "team_rank", "author_order", "gpa_value")


def normalize_row(raw):
    """把一行原始数据整理成标准字段，顺便去掉字符串两边空格。"""
    row = {}
    for field in ROW_FIELDS:
        value = raw.get(field)
        if isinstance(value, str):
            value = value.strip()
        row[field] = value
    if row["type"]:
        row["type"] = str(row["type"]).upper()
    return row


def check_rows(raw_rows):
    """逐行检查，返回（检查结果列表, 可入库的行）。

    检查项：
        · 学生是否存在
        · 必填字段 / 级别 / 日期是否合法
        · 是否与库里已有材料重复
        · 同一批数据内部是否重复
    """
    results = []
    valid_rows = []
    seen = {}   # key -> 第一次出现的行号，用来发现“同一批里自己重复自己”

    for index, raw in enumerate(raw_rows, start=1):
        row = normalize_row(raw)
        errors = []

        if not row["student_no"]:
            errors.append("缺少学号 student_no")
        elif query_one("SELECT id FROM student WHERE student_no = ?", (row["student_no"],)) is None:
            errors.append(f"学号 {row['student_no']} 不存在")

        if not row["type"]:
            errors.append("缺少材料类型 type")
        if not row["title"]:
            errors.append("缺少材料名称 title")

        if not errors:
            error = validate_material(row, row["type"])
            if error:
                errors.append(error)

        # 库里查重
        duplicate = None
        if not errors:
            duplicate = biz.find_duplicate(
                row["student_no"], row["type"], row["title"], row["level"], row["award_date"]
            )

        # 本批数据内部查重
        key = (row["student_no"], row["type"], row["title"], row["level"], row["award_date"])
        same_batch_row = seen.get(key)

        status = "error" if errors else "ok"
        message = "可以导入"
        duplicate_no = None
        if errors:
            status = "error"
            message = "；".join(errors)
        elif same_batch_row is not None:
            status = "duplicate"
            message = f"与本批次第 {same_batch_row} 行完全重复"
            duplicate_no = f"第 {same_batch_row} 行"
        elif duplicate:
            status = "duplicate"
            message = f"与已有材料 {duplicate['material_no']} 疑似重复"
            duplicate_no = duplicate["material_no"]
        else:
            seen[key] = index

        results.append({
            "row": index,
            "status": status,
            "message": message,
            "data": row,
            "duplicate_material_no": duplicate_no,
        })
        if status == "ok":
            valid_rows.append(row)

    return results, valid_rows


@bp.post("/materials/check")
def check_materials():
    """POST /api/imports/materials/check：只预检，不写库。

    请求体：
        {"rows": [
            {"student_no": "2023010101", "type": "COMPETITION",
             "title": "全国大学生数学建模竞赛", "level": "省级A类",
             "award": "一等奖", "award_date": "2026-09-15", "team_rank": 1}
        ]}

    返回：总行数、可导入、重复、错误，以及每一行的详细结果。
    """
    data = body()
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        return fail("rows 必须是非空数组")
    if len(rows) > 500:
        return fail("一次最多检查 500 行，请分批导入")

    results, valid_rows = check_rows(rows)
    return success({
        "total_rows": len(results),
        "valid_rows": len(valid_rows),
        "duplicate_rows": sum(1 for r in results if r["status"] == "duplicate"),
        "error_rows": sum(1 for r in results if r["status"] == "error"),
        "results": results,
    })


@bp.post("/materials")
def import_materials():
    """POST /api/imports/materials：正式导入。

    请求体：
        {
          "rows": [...],
          "skip_duplicates": true,   // 重复行跳过（默认 true）
          "submit": false            // true 直接提交审核，false 存草稿（默认）
        }

    返回：成功写入多少、跳过多少、失败多少。
    """
    data = body()
    rows = data.get("rows")
    if not isinstance(rows, list) or not rows:
        return fail("rows 必须是非空数组")

    skip_duplicates = data.get("skip_duplicates", True) not in (False, "false", 0, "0")
    as_submit = data.get("submit", False) in (True, "true", 1, "1")

    term = biz.refresh_term_state()
    if as_submit and not biz.can_student_edit(term):
        return fail("当前不在填报时间内，只能导入为草稿", 403)

    results, valid_rows = check_rows(rows)
    inserted = 0
    skipped = 0
    failed = 0
    target_status = "SUBMITTED" if as_submit else "DRAFT"

    for item in results:
        if item["status"] == "error":
            failed += 1
            continue
        if item["status"] == "duplicate" and skip_duplicates:
            skipped += 1
            continue

        row = item["data"]
        execute(
            """
            INSERT INTO material (
                material_no, student_no, type, title, level, award, award_date,
                gpa_value, team_rank, author_order, status, submitted_at,
                dup_flag, dup_confirmed, dup_note, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?)
            """,
            (
                next_material_no(), row["student_no"], row["type"], row["title"],
                row["level"] or None, row["award"] or None, row["award_date"] or None,
                parse_float(row["gpa_value"]),
                parse_int(row["team_rank"], 1), parse_int(row["author_order"], 1),
                target_status,
                biz.now_str() if target_status == "SUBMITTED" else None,
                1 if item["status"] == "duplicate" else 0,
                item["message"] if item["status"] == "duplicate" else None,
                biz.now_str(), biz.now_str(),
            ),
        )
        inserted += 1

    biz.write_log(
        "批量导入材料", "导入接口",
        f"共 {len(rows)} 行，写入 {inserted}，跳过 {skipped}，失败 {failed}",
        operator=operator_name(), role=operator_role(),
    )
    return success({
        "total_rows": len(rows),
        "inserted": inserted,
        "skipped": skipped,
        "failed": failed,
        "status": target_status,
    }, "导入完成")
