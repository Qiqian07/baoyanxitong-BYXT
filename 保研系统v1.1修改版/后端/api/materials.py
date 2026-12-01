"""材料接口：新增、修改、删除、提交、撤回、上传附件、下载附件。

V1.1 的规则都体现在这里：
    · 只有草稿能改、能删
    · 提交后锁定，只能撤回（有次数上限）
    · 绩点材料必须上传佐证附件
    · 疑似重复要先确认才能提交
    · 冻结后一律不能再动
"""

import os
import uuid

from flask import Blueprint, g, request, send_from_directory

import business as biz
import config
from db import execute, query_all, query_one

from .common import (body, check_date, fail, is_student, operator_name,
                     operator_role, page_args, paginate, parse_float,
                     parse_int, require_fields, success)

bp = Blueprint("materials", __name__, url_prefix="/api/materials")

# 允许上传的附件类型。演示项目不放行 exe / html，避免安全问题
ALLOWED_EXTENSIONS = {"pdf", "jpg", "jpeg", "png"}
MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB


# ============================================================
# 小工具
# ============================================================
def next_material_no():
    """生成材料编号：M + 日期 + 3 位序号，例如 M20261125001。"""
    today = biz.now().strftime("%Y%m%d")
    row = query_one("SELECT MAX(id) AS max_id FROM material")
    next_id = int(row["max_id"] or 0) + 1
    return f"M{today}{next_id:03d}"


def material_files(material_id):
    """取一份材料的所有附件。"""
    return query_all(
        "SELECT id, filename, size, created_at FROM material_file WHERE material_id = ? ORDER BY id",
        (material_id,),
    )


def material_to_dict(material, with_files=True):
    """数据库行 -> 前端友好的字典（加中文标签、附件列表）。"""
    item = dict(material)
    item["type_label"] = biz.MATERIAL_TYPE_LABEL.get(item["type"], item["type"])
    item["status_label"] = biz.MATERIAL_STATUS_LABEL.get(item["status"], item["status"])
    item["review_timeout"] = biz.is_review_timeout(item)
    item["can_edit"] = item["status"] in ("DRAFT", "REJECTED")
    item["can_submit"] = item["status"] in ("DRAFT", "REJECTED")
    item["can_withdraw"] = item["status"] == "SUBMITTED"
    if with_files:
        item["files"] = material_files(item["id"])
    return item


def validate_material(data, material_type, partial=False):
    """校验材料字段，返回错误提示或 None。

    只在“新增”和“保存修改”时校验，提交时会再校验一次附件和重复项。
    """
    if material_type not in biz.MATERIAL_TYPE_LABEL:
        return f"材料类型必须是 {'/'.join(biz.MATERIAL_TYPE_LABEL)} 之一"

    # 绩点材料：必须有 0-5 之间的绩点值
    if material_type == "GPA":
        gpa = parse_float(data.get("gpa_value"))
        if gpa is None:
            return "绩点材料必须填写 gpa_value（0-5 之间）"
        if not (0 <= gpa <= 5):
            return "绩点取值范围为 0-5.00"
        return None

    # 竞赛 / 论文 / 专利 / 大创：级别必须在加分目录里
    level = (data.get("level") or "").strip()
    if not level:
        return "请选择材料级别（level）"
    if biz.find_bonus_score(material_type, level) <= 0:
        return f"级别「{level}」不在 {biz.MATERIAL_TYPE_LABEL[material_type]} 认定目录中"

    date_error = check_date(data.get("award_date"), "获奖 / 发表时间")
    if date_error:
        return date_error

    if material_type == "COMPETITION":
        if not (data.get("award") or "").strip():
            return "竞赛必须填写获奖等级（award）"
        team_rank = parse_int(data.get("team_rank"), 1)
        if team_rank not in (1, 2, 3, 4):
            return "团队排名 team_rank 只能是 1-4（4 表示第 4 位及以后）"

    if material_type == "PAPER":
        author_order = parse_int(data.get("author_order"), 1)
        if author_order not in (1, 2, 3, 4):
            return "作者排序 author_order 只能是 1-4（4 表示第 4 位及以后）"

    return None


# ============================================================
# 查询
# ============================================================
@bp.get("")
def list_materials():
    """GET /api/materials

    查询参数（都可选）：
        student_no  学号
        status      DRAFT / SUBMITTED / APPROVED / REJECTED / TIMEOUT
        type        GPA / COMPETITION / PAPER / PATENT / PROJECT
        class_name  按班级（会关联 student 表）
        keyword     名称模糊搜索
        page / page_size
    """
    student_no = (request.args.get("student_no") or "").strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        # 学生既不能靠参数看别人的材料，也不能靠省略参数看全库
        if student_no and student_no != user["student_no"]:
            return fail("无权查看他人的材料", 403)
        student_no = user["student_no"]
    status = (request.args.get("status") or "").strip()
    material_type = (request.args.get("type") or "").strip()
    class_name = (request.args.get("class_name") or "").strip()
    keyword = (request.args.get("keyword") or "").strip()

    sql = """
        SELECT m.*, s.name AS student_name, s.class_name, s.major
        FROM material m
        JOIN student s ON s.student_no = m.student_no
        WHERE 1 = 1
    """
    params = []
    if student_no:
        sql += " AND m.student_no = ?"
        params.append(student_no)
    if status:
        sql += " AND m.status = ?"
        params.append(status)
    if material_type:
        sql += " AND m.type = ?"
        params.append(material_type)
    if class_name:
        sql += " AND s.class_name = ?"
        params.append(class_name)
    if keyword:
        sql += " AND m.title LIKE ?"
        params.append(f"%{keyword}%")
    sql += " ORDER BY m.id DESC"

    rows = [material_to_dict(row, with_files=False) for row in query_all(sql, params)]
    page, page_size = page_args()
    return success(paginate(rows, page, page_size))


@bp.get("/<int:material_id>")
def material_detail(material_id):
    """GET /api/materials/12：单份材料详情（含附件列表）。"""
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    item = material_to_dict(material)
    item["student"] = query_one(
        "SELECT name, class_name, major FROM student WHERE student_no = ?",
        (material["student_no"],),
    )
    return success(item)


@bp.get("/files/<int:file_id>/download")
def download_file(file_id):
    """GET /api/materials/files/3/download：下载附件。

    演示项目直接返回 uploads 目录里的文件，生产环境建议换成对象存储的签名地址。
    """
    file_row = query_one("SELECT * FROM material_file WHERE id = ?", (file_id,))
    if file_row is None:
        return fail("附件不存在", 404)
    directory = os.path.join(config.UPLOAD_DIR, os.path.dirname(file_row["path"]))
    filename = os.path.basename(file_row["path"])
    return send_from_directory(directory, filename, as_attachment=True,
                               download_name=file_row["filename"])


# ============================================================
# 新增 / 修改 / 删除
# ============================================================
@bp.post("")
def create_material():
    """POST /api/materials：新增一份材料（默认草稿）。

    请求体示例：
        {
          "student_no": "2023010101",
          "type": "COMPETITION",
          "title": "全国大学生数学建模竞赛",
          "level": "省级A类",
          "award": "一等奖",
          "award_date": "2026-09-15",
          "team_rank": 2
        }

    绩点材料的写法：
        {"student_no": "...", "type": "GPA", "title": "绩点证明", "gpa_value": 4.62}
    """
    data = body()
    error = require_fields(data, {"student_no": "学号", "type": "材料类型", "title": "材料名称"})
    if error:
        return fail(error)

    student_no = str(data["student_no"]).strip()
    user = getattr(g, "current_user", None)
    if is_student(user):
        if student_no != user["student_no"]:
            return fail("只能给自己填报材料，不能代他人提交", 403)
        student_no = user["student_no"]
    material_type = str(data["type"]).strip().upper()

    student = query_one("SELECT * FROM student WHERE student_no = ?", (student_no,))
    if student is None:
        return fail(f"学号 {student_no} 不存在", 404)

    term = biz.refresh_term_state()
    if not biz.can_student_edit(term):
        return fail("当前不在填报时间内（已过截止或已冻结），无法新增材料", 403)

    error = validate_material(data, material_type)
    if error:
        return fail(error)

    title = str(data["title"]).strip()
    level = (data.get("level") or "").strip() or None
    award = (data.get("award") or "").strip() or None
    award_date = (data.get("award_date") or "").strip() or None

    # 查重：同一学生、同类型、同名，级别或时间有一项相同就提示。
    # 绩点材料不查重：每个学生只应有一份“绩点证明”，同名是正常的
    duplicate = None
    if material_type != "GPA":
        duplicate = biz.find_duplicate(student_no, material_type, title, level, award_date)
    dup_flag = 1 if duplicate else 0
    dup_note = (
        f"与已有材料《{duplicate['title']}》（{duplicate['material_no']}）疑似重复，请确认"
        if duplicate else None
    )

    material_id = execute(
        """
        INSERT INTO material (
            material_no, student_no, type, title, level, award, award_date,
            gpa_value, team_rank, author_order, status, dup_flag, dup_confirmed,
            dup_note, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', ?, 0, ?, ?, ?)
        """,
        (
            next_material_no(), student_no, material_type, title, level, award, award_date,
            parse_float(data.get("gpa_value")),
            parse_int(data.get("team_rank"), 1),
            parse_int(data.get("author_order"), 1),
            dup_flag, dup_note, biz.now_str(), biz.now_str(),
        ),
    )

    biz.write_log(
        "新增材料", f"材料 {material_id}",
        f"{biz.MATERIAL_TYPE_LABEL[material_type]}：{title}", operator=operator_name(),
        role=operator_role(),
    )

    created = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    return success(material_to_dict(created), "已保存为草稿")


@bp.put("/<int:material_id>")
def update_material(material_id):
    """PUT /api/materials/12：修改草稿或被驳回的材料。

    只允许传要改的字段，没传的保持原值。提交后（SUBMITTED）不能改。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] not in ("DRAFT", "REJECTED"):
        return fail("只有草稿或已驳回的材料可以修改；待审核请先撤回", 409)

    term = biz.refresh_term_state()
    if not biz.can_student_edit(term):
        return fail("已过截止时间或已冻结，无法修改", 403)

    data = body()
    material_type = material["type"]  # 类型不允许改，避免分数口径混乱

    # 合并成一个完整对象后再校验，避免只改一个字段时校验拿不到其他字段
    merged = {
        "title": data.get("title", material["title"]),
        "level": data.get("level", material["level"]),
        "award": data.get("award", material["award"]),
        "award_date": data.get("award_date", material["award_date"]),
        "gpa_value": data.get("gpa_value", material["gpa_value"]),
        "team_rank": data.get("team_rank", material["team_rank"]),
        "author_order": data.get("author_order", material["author_order"]),
    }
    error = validate_material(merged, material_type)
    if error:
        return fail(error)

    title = str(merged["title"]).strip()
    level = (merged["level"] or "").strip() or None
    award = (merged["award"] or "").strip() or None
    award_date = (merged["award_date"] or "").strip() or None

    duplicate = None
    if material_type != "GPA":
        duplicate = biz.find_duplicate(
            material["student_no"], material_type, title, level, award_date, exclude_id=material_id
        )
    dup_flag = 1 if duplicate else 0
    dup_note = (
        f"与已有材料《{duplicate['title']}》（{duplicate['material_no']}）疑似重复，请确认"
        if duplicate else None
    )

    execute(
        """
        UPDATE material SET title = ?, level = ?, award = ?, award_date = ?,
            gpa_value = ?, team_rank = ?, author_order = ?,
            dup_flag = ?, dup_confirmed = 0, dup_note = ?, updated_at = ?
        WHERE id = ?
        """,
        (
            title, level, award, award_date, parse_float(merged["gpa_value"]),
            parse_int(merged["team_rank"], 1), parse_int(merged["author_order"], 1),
            dup_flag, dup_note, biz.now_str(), material_id,
        ),
    )

    biz.write_log(
        "修改材料", f"材料 {material['material_no']}",
        f"原标题：{material['title']}；新标题：{title}",
        operator=operator_name(), role=operator_role(),
    )
    updated = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    return success(material_to_dict(updated), "修改已保存")


@bp.delete("/<int:material_id>")
def delete_material(material_id):
    """DELETE /api/materials/12：删除草稿。

    只允许删草稿。被驳回的材料要改完重新提交，不走删除，避免出现“删了当没发生”。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] != "DRAFT":
        return fail("只有草稿可以删除；已提交的材料请先撤回", 409)
    if not biz.can_student_edit(biz.refresh_term_state()):
        return fail("已过截止时间或已冻结，无法删除", 403)

    # 附件记录一起删掉，文件本体保留（演示项目不做物理删除，方便排查）
    execute("DELETE FROM material_file WHERE material_id = ?", (material_id,))
    execute("DELETE FROM material WHERE id = ?", (material_id,))

    biz.write_log("删除草稿", f"材料 {material['material_no']}",
                  f"名称：{material['title']}", operator=operator_name(), role=operator_role())
    return success(None, "草稿已删除")


# ============================================================
# 提交 / 撤回 / 重复确认 / 上传附件
# ============================================================
@bp.post("/<int:material_id>/submit")
def submit_material(material_id):
    """POST /api/materials/12/submit：提交审核。

    提交前会检查：
        1. 当前时间是否允许提交（未过截止、未冻结）
        2. 绩点材料是否上传了附件
        3. 疑似重复是否已经确认
        4. 必填字段是否齐全
    提交后状态变 SUBMITTED，学生端编辑入口关闭。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] not in ("DRAFT", "REJECTED"):
        return fail(f"当前状态（{biz.MATERIAL_STATUS_LABEL.get(material['status'])}）不能提交", 409)

    term = biz.refresh_term_state()
    if not biz.can_student_edit(term):
        return fail("已过截止时间或已冻结，无法提交", 403)

    # 被驳回的材料：必须在驳回重填截止前提交
    if material["status"] == "REJECTED" and material["reject_deadline"]:
        deadline = biz.parse_dt(material["reject_deadline"])
        if deadline and biz.now() > deadline:
            return fail(f"已超过重填截止时间（{material['reject_deadline']}），该材料本次不计分", 403)

    # 绩点材料强制上传佐证
    if material["type"] == "GPA":
        files = material_files(material_id)
        if not files:
            return fail("绩点材料必须上传佐证附件（成绩单截图或教务系统导出件）", 400)

    # 疑似重复未确认，不允许提交
    if material["dup_flag"] == 1 and material["dup_confirmed"] == 0:
        return fail(
            f"该材料疑似重复：{material['dup_note']}。"
            "请先调用确认重复接口，或删除后重新填写",
            409,
        )

    execute(
        "UPDATE material SET status = 'SUBMITTED', submitted_at = ?, updated_at = ?, "
        "reject_reason = NULL, reject_deadline = NULL, reviewer = NULL, reviewed_at = NULL "
        "WHERE id = ?",
        (biz.now_str(), biz.now_str(), material_id),
    )

    biz.write_log("提交审核", f"材料 {material['material_no']}",
                  f"名称：{material['title']}", operator=operator_name(), role=operator_role())
    return success(material_to_dict(query_one("SELECT * FROM material WHERE id = ?", (material_id,))),
                   "已提交，等待辅导员审核")


@bp.post("/<int:material_id>/withdraw")
def withdraw_material(material_id):
    """POST /api/materials/12/withdraw：待审核状态下撤回。

    PRD 要求“受上限”，默认最多 3 次（config.WITHDRAW_LIMIT）。
    冻结后不能撤回。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] != "SUBMITTED":
        return fail("只有待审核状态可以撤回", 409)
    if not biz.can_student_edit(biz.refresh_term_state()):
        return fail("已冻结，无法撤回", 403)

    if int(material["withdraw_count"] or 0) >= config.WITHDRAW_LIMIT:
        return fail(f"撤回次数已用完（上限 {config.WITHDRAW_LIMIT} 次）", 429)

    execute(
        "UPDATE material SET status = 'DRAFT', submitted_at = NULL, "
        "withdraw_count = withdraw_count + 1, updated_at = ? WHERE id = ?",
        (biz.now_str(), material_id),
    )
    biz.write_log("撤回材料", f"材料 {material['material_no']}",
                  f"第 {int(material['withdraw_count']) + 1} 次撤回",
                  operator=operator_name(), role=operator_role())
    return success(material_to_dict(query_one("SELECT * FROM material WHERE id = ?", (material_id,))),
                   "已撤回，可继续修改")


@bp.post("/<int:material_id>/confirm-duplicate")
def confirm_duplicate(material_id):
    """POST /api/materials/12/confirm-duplicate：学生确认“确实要重复录入”。

    确认后 dup_confirmed=1，才能提交。辅导员审核页仍会看到重复标记。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] not in ("DRAFT", "REJECTED"):
        return fail("只有草稿或已驳回的材料可以确认", 409)
    if not biz.can_student_edit(biz.refresh_term_state()):
        return fail("已过截止时间或已冻结，无法操作", 403)

    execute(
        "UPDATE material SET dup_confirmed = 1, updated_at = ? WHERE id = ?",
        (biz.now_str(), material_id),
    )
    biz.write_log("确认重复录入", f"材料 {material['material_no']}",
                  material["dup_note"], operator=operator_name(), role=operator_role())
    return success(None, "已确认重复，可以提交")


@bp.post("/<int:material_id>/files")
def upload_file(material_id):
    """POST /api/materials/12/files：上传附件（multipart/form-data，字段名 file）。

    也支持 JSON 里直接传文件信息（filename / size），方便没有真实文件时做演示。
    """
    material = query_one("SELECT * FROM material WHERE id = ?", (material_id,))
    if material is None:
        return fail("材料不存在", 404)
    if material["status"] not in ("DRAFT", "REJECTED"):
        return fail("材料已提交，不能再上传附件", 409)
    if not biz.can_student_edit(biz.refresh_term_state()):
        return fail("已过截止时间或已冻结，无法上传附件", 403)

    os.makedirs(config.UPLOAD_DIR, exist_ok=True)
    upload = request.files.get("file")

    if upload and upload.filename:
        original_name = upload.filename
        extension = original_name.rsplit(".", 1)[-1].lower() if "." in original_name else ""
        if extension not in ALLOWED_EXTENSIONS:
            return fail(f"只允许上传 {'/'.join(sorted(ALLOWED_EXTENSIONS))} 格式", 400)

        safe_name = f"{uuid.uuid4().hex}.{extension}"
        relative_path = os.path.join(str(material_id), safe_name)
        save_path = os.path.join(config.UPLOAD_DIR, relative_path)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        upload.save(save_path)
        size = os.path.getsize(save_path)
        filename = os.path.basename(original_name)
    else:
        # 没有真实文件时，允许只登记文件名，方便纯接口联调
        data = body()
        filename = (data.get("filename") or "").strip()
        if not filename:
            return fail("请选择要上传的文件（字段名 file）")
        size = parse_int(data.get("size"), 0)
        relative_path = os.path.join(str(material_id), f"demo-{uuid.uuid4().hex}.pdf")
        save_path = os.path.join(config.UPLOAD_DIR, relative_path)
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        with open(save_path, "wb") as file:
            file.write("演示附件占位文件".encode("utf-8"))

    if size > MAX_FILE_SIZE:
        os.remove(save_path)
        return fail("文件不能超过 10MB", 413)

    file_id = execute(
        "INSERT INTO material_file (material_id, filename, size, path, created_at) "
        "VALUES (?, ?, ?, ?, ?)",
        (material_id, filename, size, relative_path.replace("\\", "/"), biz.now_str()),
    )
    biz.write_log("上传附件", f"材料 {material['material_no']}", filename,
                  operator=operator_name(), role=operator_role())
    return success({"id": file_id, "filename": filename, "size": size,
                    "download_url": f"/api/materials/files/{file_id}/download"}, "上传成功")
