"""演示数据生成脚本。

第一次运行：
    python seed.py

会做三件事：
    1. 按 schema.sql 重建所有表（旧数据会被清空）
    2. 写入 1 个批次、1 套权重、加分目录、16 个账号
    3. 写入 15 名学生和他们的材料，覆盖 V1.1 的各种状态：
       草稿 / 待审核 / 已通过 / 已驳回 / 超时未审 / 疑似重复 / 更正申请

演示账号（密码统一 123456）：
    学生    2023010101  黄俊键
    辅导员  T2001       张老师（工商管理 2301）
    管理员  A1001       李管理员
"""

import os
from datetime import timedelta

from werkzeug.security import generate_password_hash

import business as biz
import config
import db
from app import app

PASSWORD = "123456"

# 学生数据：(学号, 姓名, 专业, 班级, 辅导员, 绩点, 竞赛折算分, 论文折算分)
# 竞赛 / 论文分数直接作为“已通过材料的认定得分”写入，保证演示榜单接近原型
STUDENTS = [
    ("2023010102", "张明阳", "工商管理", "工商管理 2301", "张老师", 4.77, 92.00, 90.00),
    ("2023010301", "李思涵", "会计学", "会计学 2301", "陈老师", 4.75, 91.50, 89.00),
    ("2023010103", "王宇轩", "工商管理", "工商管理 2301", "张老师", 4.74, 90.50, 88.00),
    ("2023010302", "刘雨彤", "会计学", "会计学 2302", "陈老师", 4.73, 90.00, 88.00),
    ("2023010401", "赵子轩", "信息管理与信息系统", "信息管理 2301", "", 4.72, 90.00, 87.00),
    ("2023010105", "周浩然", "工商管理", "工商管理 2302", "王老师", 4.71, 89.50, 87.00),
    ("2023010304", "吴美婷", "会计学", "会计学 2301", "陈老师", 4.70, 89.00, 86.00),
    ("2023010403", "徐博文", "信息管理与信息系统", "信息管理 2302", "", 4.69, 89.00, 86.00),
    ("2023010104", "孙悦", "工商管理", "工商管理 2301", "张老师", 4.68, 88.50, 85.00),
    ("2023010305", "马骁", "会计学", "会计学 2302", "陈老师", 4.68, 88.00, 85.00),
    ("2023010404", "郑文", "信息管理与信息系统", "信息管理 2301", "", 4.67, 88.00, 84.00),
    ("2023010303", "胡宁", "会计学", "会计学 2301", "陈老师", 4.66, 87.50, 84.00),
    ("2023010202", "陈琪", "工商管理", "工商管理 2302", "王老师", 4.66, 87.00, 83.00),
    ("2023010101", "黄俊键", "工商管理", "工商管理 2301", "张老师", 4.62, 88.00, 86.00),
    ("2023010402", "高远", "信息管理与信息系统", "信息管理 2302", "", 4.62, 87.00, 84.00),
]

# 竞赛 / 论文标题池，循环使用，避免 15 个人材料名完全一样
COMPETITION_TITLES = [
    "全国大学生数学建模竞赛",
    "全国大学生市场调查与分析大赛",
    "全国大学生创业综合模拟大赛",
    "全国大学生会计技能大赛",
    "全国大学生审计精英挑战赛",
]
PAPER_TITLES = [
    "企业ESG表现与融资约束研究",
    "数字化转型对制造企业绩效的影响",
    "绿色金融与企业创新投入",
    "乡村振兴背景下的文旅融合研究",
    "供应链协同对中小企业绩效的影响",
]


def add_user(username, real_name, role, student_no=None, class_name=None):
    """新增一个登录账号。"""
    db.execute(
        "INSERT INTO app_user (username, password_hash, real_name, role, student_no, "
        "class_name, status, created_at) VALUES (?, ?, ?, ?, ?, ?, 1, ?)",
        (username, generate_password_hash(PASSWORD), real_name, role,
         student_no, class_name, biz.now_str()),
    )


def add_student(student_no, name, major, class_name, counselor, gpa):
    """新增学生档案。"""
    db.execute(
        "INSERT INTO student (student_no, name, major, class_name, counselor, gpa, created_at) "
        "VALUES (?, ?, ?, ?, ?, ?, ?)",
        (student_no, name, major, class_name, counselor or None, gpa, biz.now_str()),
    )


def add_material(student_no, material_type, title, level=None, award=None,
                 award_date=None, team_rank=1, author_order=1, gpa_value=None,
                 status="APPROVED", score=0, reject_reason=None, reject_deadline=None,
                 dup_flag=0, dup_confirmed=0, dup_note=None, submitted_at=None,
                 with_file=False):
    """新增一份材料，返回材料 id。"""
    material_id = db.execute(
        """
        INSERT INTO material (
            material_no, student_no, type, title, level, award, award_date,
            gpa_value, team_rank, author_order, score, status, reject_reason,
            reject_deadline, submitted_at, reviewed_at, reviewer, withdraw_count,
            dup_flag, dup_confirmed, dup_note, created_at, updated_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0, ?, ?, ?, ?, ?)
        """,
        (
            f"M2026{1000 + db.query_one('SELECT COUNT(*) AS n FROM material')['n'] + 1}",
            student_no, material_type, title, level, award, award_date,
            gpa_value, team_rank, author_order, score, status, reject_reason,
            reject_deadline, submitted_at,
            biz.now_str() if status in ("APPROVED", "REJECTED") else None,
            "张老师" if status in ("APPROVED", "REJECTED") else None,
            dup_flag, dup_confirmed, dup_note, biz.now_str(), biz.now_str(),
        ),
    )

    if with_file:
        # 真写一个小文件，保证下载附件接口能跑通
        relative_path = os.path.join(str(material_id), "demo-gpa.pdf")
        absolute_path = os.path.join(config.UPLOAD_DIR, relative_path)
        os.makedirs(os.path.dirname(absolute_path), exist_ok=True)
        content = f"演示附件：{title}（{student_no}）".encode("utf-8")
        with open(absolute_path, "wb") as file:
            file.write(content)
        db.execute(
            "INSERT INTO material_file (material_id, filename, size, path, created_at) "
            "VALUES (?, ?, ?, ?, ?)",
            (material_id, "绩点证明.pdf", len(content),
             relative_path.replace("\\", "/"), biz.now_str()),
        )

    return material_id


def seed():
    """主流程。"""
    with app.app_context():
        print("1/5 重建数据库表……")
        db.init_db()

        # ----------------------------------------------------
        # 批次：截止 +3 天、冻结 +5 天、自动发布 +7 天
        # 这样跑起来就能完整演示“填报 -> 冻结 -> 发布”
        # ----------------------------------------------------
        now = biz.now()
        deadline = (now + timedelta(days=3)).replace(hour=17, minute=30, second=0, microsecond=0)
        freeze_at = (now + timedelta(days=5)).replace(hour=18, minute=0, second=0, microsecond=0)
        auto_publish = (now + timedelta(days=7)).replace(hour=18, minute=0, second=0, microsecond=0)

        term_id = db.execute(
            """
            INSERT INTO term (year, name, college, grade, deadline_at, freeze_at,
                              auto_publish_at, quota, expected_students, status, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'OPEN', ?)
            """,
            ("2026-2027", "2027 届推免", "管理学院", "2024 级",
             biz.format_dt(deadline), biz.format_dt(freeze_at), biz.format_dt(auto_publish),
             10, 18, biz.now_str()),
        )
        print(f"    批次：{biz.format_dt(deadline)} 截止 / {biz.format_dt(freeze_at)} 冻结")

        # ----------------------------------------------------
        # 权重：85 / 8 / 7
        # ----------------------------------------------------
        db.execute(
            "INSERT INTO rule_version (term_id, version, gpa_weight, comp_weight, "
            "paper_weight, status, created_at) VALUES (?, 'V1.1', 85, 8, 7, 'EFFECTIVE', ?)",
            (term_id, biz.now_str()),
        )

        # ----------------------------------------------------
        # 加分目录：级别 -> 基础分
        # ----------------------------------------------------
        bonus_rules = [
            ("COMPETITION", "国家级A类", 100, "国家级重点赛事，最高认定"),
            ("COMPETITION", "国家级B类", 80, "国家级一般赛事"),
            ("COMPETITION", "省级A类", 60, "省级重点赛事"),
            ("COMPETITION", "省级B类", 45, "省级一般赛事"),
            ("COMPETITION", "校级", 20, "校级赛事"),
            ("PAPER", "A类", 100, "SCI / SSCI 等高水平期刊"),
            ("PAPER", "B类", 70, "CSSCI / 北大核心"),
            ("PAPER", "C类", 50, "普通期刊"),
            ("PAPER", "会议论文", 40, "正式出版的会议论文"),
            ("PATENT", "发明专利", 80, "已授权发明专利"),
            ("PATENT", "实用新型", 50, "已授权实用新型"),
            ("PATENT", "软件著作权", 40, "已登记软著"),
            ("PROJECT", "国家级", 80, "国家级大创结题"),
            ("PROJECT", "省级", 50, "省级大创结题"),
            ("PROJECT", "校级", 20, "校级大创结题"),
        ]
        for category, level, base_score, note in bonus_rules:
            db.execute(
                "INSERT INTO bonus_rule (category, level, base_score, max_score, note) "
                "VALUES (?, ?, ?, 100, ?)",
                (category, level, base_score, note),
            )

        # ----------------------------------------------------
        # 账号
        # ----------------------------------------------------
        print("2/5 写入账号与班级……")
        add_user("2023010101", "黄俊键", "STUDENT", student_no="2023010101")
        add_user("T2001", "张老师", "COUNSELOR", class_name="工商管理 2301")
        add_user("T2002", "陈老师", "COUNSELOR", class_name="会计学 2301")
        add_user("A1001", "李管理员", "ADMIN")

        # ----------------------------------------------------
        # 学生与材料
        # ----------------------------------------------------
        print("3/5 写入 15 名学生……")
        for index, row in enumerate(STUDENTS):
            student_no, name, major, class_name, counselor, gpa, comp_score, paper_score = row
            add_student(student_no, name, major, class_name, counselor, gpa)

            # 绩点材料：已通过，带附件
            add_material(
                student_no, "GPA", "绩点证明", gpa_value=gpa,
                status="APPROVED", score=biz.gpa_to_score(gpa), with_file=True,
            )

            # 竞赛材料：已通过，分数直接给定（模拟辅导员已按规则认定）
            add_material(
                student_no, "COMPETITION", COMPETITION_TITLES[index % len(COMPETITION_TITLES)],
                level="国家级B类" if index % 2 == 0 else "省级A类",
                award="一等奖" if index % 3 else "二等奖",
                award_date=f"2026-0{(index % 8) + 1}-15",
                team_rank=1 if index % 2 == 0 else 2,
                status="APPROVED", score=comp_score,
            )

            # 论文材料：已通过
            add_material(
                student_no, "PAPER", PAPER_TITLES[index % len(PAPER_TITLES)],
                level="B类" if index % 2 == 0 else "C类", award="已见刊",
                award_date=f"2026-0{(index % 6) + 1}-20",
                author_order=1 if index % 3 else 2,
                status="APPROVED", score=paper_score,
            )

        print("4/5 写入审核 / 驳回 / 重复 / 更正等演示状态……")
        rejected_deadline = biz.format_dt(biz.reject_deadline(biz.current_term()))

        # 1) 三份待审核材料：辅导员待办列表有东西可审
        add_material("2023010101", "COMPETITION", "全国大学生市场调查与分析大赛",
                     "国家级B类", "一等奖", "2026-10-20", team_rank=2,
                     status="SUBMITTED", submitted_at=biz.now_str())
        add_material("2023010102", "PAPER", "数字经济对区域创新效率的影响",
                     "B类", "已录用", "2026-10-18", author_order=1,
                     status="SUBMITTED", submitted_at=biz.now_str())
        add_material("2023010301", "COMPETITION", "全国大学生创业综合模拟大赛",
                     "省级A类", "一等奖", "2026-10-15", team_rank=1,
                     status="SUBMITTED", submitted_at=biz.now_str())

        # 2) 黄俊键：一份被驳回的专利（附驳回原因和重填截止）
        add_material("2023010101", "PATENT", "一种便于采样的人工湿地装置",
                     "实用新型", "已授权", "2026-09-01",
                     status="REJECTED", reject_reason="专利证书权属人为企业，非本人，不符合认定口径。",
                     reject_deadline=rejected_deadline)

        # 3) 黄俊键：一个和已通过竞赛同名的草稿，演示“疑似重复”
        #    名称、级别、获奖时间与他的已通过竞赛完全一致，才会被查重命中
        add_material("2023010101", "COMPETITION", "全国大学生会计技能大赛",
                     "省级A类", "一等奖", "2026-06-15", team_rank=2,
                     status="DRAFT", dup_flag=1, dup_confirmed=0,
                     dup_note="与已通过的《全国大学生会计技能大赛》疑似重复，请确认后提交")

        # 4) 刘雨彤：一份被驳回的竞赛
        add_material("2023010302", "COMPETITION", "全国大学生审计精英挑战赛",
                     "省级B类", "二等奖", "2026-08-16", team_rank=2,
                     status="REJECTED", reject_reason="信息与原件不符：证书上的参赛队员与填报的团队排名不一致。",
                     reject_deadline=rejected_deadline)

        # 5) 王宇轩：已通过的论文提交更正申请（等管理员处理）
        paper = db.query_one(
            "SELECT id FROM material WHERE student_no = '2023010103' AND type = 'PAPER' "
            "AND status = 'APPROVED'"
        )
        db.execute(
            "INSERT INTO correction (student_no, material_id, reason, status, created_at) "
            "VALUES (?, ?, ?, 'PENDING', ?)",
            ("2023010103", paper["id"],
             "论文作者排序填错，本人应为第二作者，申请更正后重新审核。", biz.now_str()),
        )

        # 6) 通知：驳回通知未读，学生登录能看到小红点
        biz.notify("2023010101", "REJECT", "材料被驳回",
                   "《一种便于采样的人工湿地装置》被驳回：专利证书权属人为企业，非本人，不符合认定口径。")
        biz.notify("2023010302", "REJECT", "材料被驳回",
                   "《全国大学生审计精英挑战赛》被驳回：证书上的参赛队员与填报的团队排名不一致。")

        # 7) 几条审计日志，管理员日志页不是空的
        biz.write_log("配置权重", "批次 2027 届推免", "85/8/7", operator="李管理员", role="ADMIN")
        biz.write_log("审核通过", "材料 M20261001", "得分 92.00", operator="张老师", role="COUNSELOR")

        print("5/5 完成。")
        print("-" * 60)
        student_count = db.query_one("SELECT COUNT(*) AS n FROM student")["n"]
        material_count = db.query_one("SELECT COUNT(*) AS n FROM material")["n"]
        pending_count = db.query_one(
            "SELECT COUNT(*) AS n FROM material WHERE status = 'SUBMITTED'"
        )["n"]
        print(f"学生 {student_count} 人，材料 {material_count} 份，待审核 {pending_count} 份")
        print("演示账号：2023010101 / T2001 / A1001，密码 123456")
        print(f"数据库：{config.DB_PATH}")


if __name__ == "__main__":
    seed()
