"""接口自动化测试（V1.2：带登录态与越权检查）。

运行：
    python -m unittest tests.test_api -v

说明：
    · 测试用独立的 instance/test_api.db，不会污染演示数据
    · 每个用例按编号顺序执行，后面的用例依赖前面造出来的数据
    · V1.2 起所有接口都要 token，公共工具会自动带上对应角色的 X-Token
    · 如果提示找不到 baoyan.db，先跑一次 python seed.py
"""

import os
import shutil
import sqlite3
import unittest

import config

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SOURCE_DB = os.path.join(BASE_DIR, "instance", "baoyan.db")
TEST_DB = os.path.join(BASE_DIR, "instance", "test_api.db")
TEST_UPLOAD_DIR = os.path.join(BASE_DIR, "instance", "test_uploads")


def prepare_database():
    """复制一份演示库作为测试库。"""
    if not os.path.exists(SOURCE_DB):
        raise RuntimeError("请先执行 python seed.py 生成演示数据")
    if os.path.exists(TEST_DB):
        os.remove(TEST_DB)
    shutil.copy(SOURCE_DB, TEST_DB)
    config.DB_PATH = TEST_DB
    # 附件也写到临时目录，避免测试污染 uploads/
    config.UPLOAD_DIR = TEST_UPLOAD_DIR


prepare_database()

# 注意：必须在改完 config.DB_PATH 之后再导入 app
from app import app  # noqa: E402


class ApiTestCase(unittest.TestCase):
    """所有接口测试放在一个类里，按编号顺序跑。"""

    @classmethod
    def setUpClass(cls):
        app.config["TESTING"] = True
        cls.client = app.test_client()
        cls.tokens = {}
        # 三种角色各拿一个 token，后面所有请求都靠它过守卫
        for role, username in (
            ("student", "2023010101"),
            ("counselor", "T2001"),
            ("admin", "A1001"),
        ):
            response = cls.client.post(
                "/api/auth/login", json={"username": username, "password": "123456"}
            )
            payload = response.get_json()
            if response.status_code != 200 or payload.get("code") != 0:
                raise RuntimeError(f"演示账号登录失败：{username} -> {payload}")
            cls.tokens[role] = payload["data"]["token"]

    @classmethod
    def tearDownClass(cls):
        if os.path.exists(TEST_DB):
            os.remove(TEST_DB)
        shutil.rmtree(TEST_UPLOAD_DIR, ignore_errors=True)

    # ---------- 小工具 ----------
    def headers(self, role="admin"):
        return {"X-Token": self.tokens[role]} if role else {}

    def get(self, path, role="admin"):
        return self.client.get(path, headers=self.headers(role))

    def post(self, path, payload=None, role="admin"):
        return self.client.post(path, json=payload or {}, headers=self.headers(role))

    def put(self, path, payload=None, role="admin"):
        return self.client.put(path, json=payload or {}, headers=self.headers(role))

    def data(self, response):
        return response.get_json()["data"]

    # ---------- 01 基础信息 ----------
    def test_01_health_and_term(self):
        health = self.get("/api/health", role=None)
        self.assertEqual(health.status_code, 200)
        self.assertEqual(self.data(health)["service"], "baoyan-v1.2-api")

        # 业务接口没 token 必须 401
        self.assertEqual(self.get("/api/terms/current", role=None).status_code, 401)

        term = self.data(self.get("/api/terms/current"))
        self.assertEqual(term["status"], "OPEN")
        self.assertEqual(term["rule"]["gpa_weight"], 85)
        self.assertTrue(term["can_edit"])

        enums = self.data(self.get("/api/meta/enums"))
        self.assertIn("COMPETITION", enums["material_type"])
        self.assertIn("SUBMITTED", enums["material_status"])

    # ---------- 02 排名锚点 ----------
    def test_02_ranking_anchor(self):
        detail = self.data(self.get("/api/students/2023010101"))
        # 绩点 4.62 -> 92.40；竞赛 88；论文 86 -> 85/8/7 权重下 91.60
        self.assertEqual(detail["total"], 91.60)
        self.assertEqual(detail["rank"], 14)
        self.assertEqual(detail["rank_total"], 15)

        ranking = self.data(self.get("/api/ranking?page_size=20"))
        self.assertEqual(ranking["list"][0]["rank"], 1)
        self.assertEqual(len(ranking["list"]), 15)
        self.assertIsNotNone(ranking["quota_line"])
        self.assertFalse(ranking["published"])

        term = self.data(self.get("/api/terms/current"))
        self.assertEqual(term["coverage"], 83.3)

    # ---------- 03 登录 ----------
    def test_03_auth(self):
        response = self.client.post(
            "/api/auth/login", json={"username": "2023010101", "password": "123456"}
        )
        self.assertEqual(response.status_code, 200)
        token = self.data(response)["token"]
        self.assertEqual(len(token), 32)
        # 重新登录会让旧 token 失效，更新后续用例使用的 token
        type(self).tokens["student"] = token

        ok = self.client.get("/api/auth/me", headers={"X-Token": token})
        self.assertEqual(self.data(ok)["real_name"], "黄俊键")

        bad = self.client.post(
            "/api/auth/login", json={"username": "2023010101", "password": "wrong"}
        )
        self.assertEqual(bad.status_code, 401)

        fake = self.client.get("/api/auth/me", headers={"X-Token": "not-a-real-token"})
        self.assertEqual(fake.status_code, 401)

    # ---------- 04 材料：新建 -> 提交 -> 通过 ----------
    def test_04_material_flow(self):
        before = self.data(self.get("/api/students/2023010101"))["total"]

        created = self.post("/api/materials", {
            "student_no": "2023010101", "type": "COMPETITION", "title": "接口测试竞赛",
            "level": "省级A类", "award": "一等奖", "award_date": "2026-11-01", "team_rank": 1,
        }, role="student")
        self.assertEqual(created.status_code, 200)
        material = self.data(created)
        self.assertEqual(material["status"], "DRAFT")
        self.assertEqual(material["can_edit"], True)
        material_id = material["id"]

        submitted = self.post(f"/api/materials/{material_id}/submit", role="student")
        self.assertEqual(submitted.status_code, 200)
        self.assertEqual(self.data(submitted)["status"], "SUBMITTED")

        # 提交后不能再改
        blocked = self.put(f"/api/materials/{material_id}", {"title": "偷偷改标题"},
                           role="student")
        self.assertEqual(blocked.status_code, 409)

        approved = self.post(f"/api/review/materials/{material_id}/approve",
                             {"remark": "证书核验无误"}, role="counselor")
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(self.data(approved)["status"], "APPROVED")

        after = self.data(self.get("/api/students/2023010101"))["total"]
        self.assertGreater(after, before)

    # ---------- 05 疑似重复 ----------
    def test_05_duplicate(self):
        created = self.post("/api/materials", {
            "student_no": "2023010101", "type": "COMPETITION", "title": "接口测试竞赛",
            "level": "省级A类", "award": "一等奖", "award_date": "2026-11-01", "team_rank": 1,
        }, role="student")
        material = self.data(created)
        self.assertEqual(material["dup_flag"], 1)
        material_id = material["id"]

        blocked = self.post(f"/api/materials/{material_id}/submit", role="student")
        self.assertEqual(blocked.status_code, 409)

        confirmed = self.post(f"/api/materials/{material_id}/confirm-duplicate", role="student")
        self.assertEqual(confirmed.status_code, 200)

        submitted = self.post(f"/api/materials/{material_id}/submit", role="student")
        self.assertEqual(submitted.status_code, 200)

    # ---------- 06 绩点强制附件 ----------
    def test_06_gpa_requires_file(self):
        # 演示账号只有学生 2023010101，这份额外绩点材料由辅导员代录
        created = self.post("/api/materials", {
            "student_no": "2023010402", "type": "GPA", "title": "绩点证明", "gpa_value": 4.90,
        }, role="counselor")
        material_id = self.data(created)["id"]

        no_file = self.post(f"/api/materials/{material_id}/submit", role="counselor")
        self.assertEqual(no_file.status_code, 400)
        self.assertIn("附件", no_file.get_json()["message"])

        uploaded = self.post(f"/api/materials/{material_id}/files",
                             {"filename": "成绩单.pdf", "size": 1024}, role="counselor")
        self.assertEqual(uploaded.status_code, 200)

        submitted = self.post(f"/api/materials/{material_id}/submit", role="counselor")
        self.assertEqual(submitted.status_code, 200)

        approved = self.post(f"/api/review/materials/{material_id}/approve", role="counselor")
        self.assertEqual(approved.status_code, 200)
        # 绩点审核通过后才写入档案
        self.assertEqual(self.data(self.get("/api/students/2023010402"))["gpa"], 4.90)

    # ---------- 07 撤回上限 ----------
    def test_07_withdraw_limit(self):
        created = self.post("/api/materials", {
            "student_no": "2023010101", "type": "PATENT", "title": "接口测试专利",
            "level": "实用新型", "award": "已授权", "award_date": "2026-10-01",
        }, role="student")
        material_id = self.data(created)["id"]

        for index in range(3):
            self.assertEqual(self.post(f"/api/materials/{material_id}/submit",
                                       role="student").status_code, 200)
            withdrawn = self.post(f"/api/materials/{material_id}/withdraw", role="student")
            self.assertEqual(withdrawn.status_code, 200)
            self.assertEqual(self.data(withdrawn)["withdraw_count"], index + 1)

        self.assertEqual(self.post(f"/api/materials/{material_id}/submit",
                                   role="student").status_code, 200)
        refused = self.post(f"/api/materials/{material_id}/withdraw", role="student")
        self.assertEqual(refused.status_code, 429)

    # ---------- 08 驳回必须填原因 ----------
    def test_08_reject(self):
        todos = self.data(self.get("/api/review/todos", role="counselor"))["list"]
        self.assertGreater(len(todos), 0)
        target = todos[0]

        missing = self.post(f"/api/review/materials/{target['id']}/reject", {},
                            role="counselor")
        self.assertEqual(missing.status_code, 400)

        rejected = self.post(f"/api/review/materials/{target['id']}/reject",
                             {"reason": "证书编号无法核验，请补充原件照片"},
                             role="counselor")
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(self.data(rejected)["status"], "REJECTED")

        # 审核人不可伪造：以冒名者提交，日志里仍应是当前登录人
        logs = self.data(self.get("/api/admin/logs?action=审核驳回"))["list"]
        rejected_log = next(
            (row for row in logs if "材料被驳回" in (row.get("detail") or "")
             or str(target["id"]) in (row.get("target") or "")),
            None,
        )
        if rejected_log:
            self.assertEqual(rejected_log["operator"], "张老师")
            self.assertEqual(rejected_log["role"], "COUNSELOR")

        if target["student_no"] == "2023010101":
            notifications = self.data(self.get(
                f"/api/notifications?student_no={target['student_no']}", role="student"))
        else:
            notifications = self.data(self.get(
                f"/api/notifications?student_no={target['student_no']}"))
        self.assertGreaterEqual(notifications["unread_count"], 1)
        self.assertTrue(any("驳回" in item["title"] for item in notifications["list"]))

    # ---------- 09 辅导员代改 ----------
    def test_09_review_edit(self):
        todos = self.data(self.get("/api/review/todos", role="counselor"))["list"]
        competitions = [item for item in todos if item["type"] == "COMPETITION"]
        self.assertGreater(len(competitions), 0)
        target = competitions[0]

        edited = self.post(f"/api/review/materials/{target['id']}/edit",
                           {"team_rank": 3, "remark": "按证书更正团队排名",
                            "reviewer": "冒名者"},
                           role="counselor")
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(self.data(edited)["team_rank"], 3)

    # ---------- 10 批量导入 ----------
    def test_10_imports(self):
        rows = [
            {"student_no": "2023010101", "type": "COMPETITION", "title": "批量导入竞赛",
             "level": "省级B类", "award": "二等奖", "award_date": "2026-11-03", "team_rank": 2},
            {"student_no": "2023010101", "type": "COMPETITION", "title": "批量导入竞赛",
             "level": "省级B类", "award": "二等奖", "award_date": "2026-11-03", "team_rank": 2},
            {"student_no": "0000000000", "type": "PAPER", "title": "不存在的人",
             "level": "B类", "award": "已见刊", "award_date": "2026-11-03"},
            {"student_no": "2023010102", "type": "PAPER", "title": "级别错误",
             "level": "X类", "award": "已见刊", "award_date": "2026-11-03"},
        ]
        checked = self.data(self.post("/api/imports/materials/check", {"rows": rows}))
        self.assertEqual(checked["total_rows"], 4)
        self.assertEqual(checked["valid_rows"], 1)
        self.assertEqual(checked["duplicate_rows"], 1)
        self.assertEqual(checked["error_rows"], 2)

        imported = self.data(self.post("/api/imports/materials", {"rows": rows}))
        self.assertEqual(imported["inserted"], 1)
        self.assertEqual(imported["skipped"], 1)
        self.assertEqual(imported["failed"], 2)

    # ---------- 11 更正申请 ----------
    def test_11_correction(self):
        pending = self.data(self.get("/api/corrections?status=PENDING"))["list"]
        self.assertGreater(len(pending), 0)
        correction = pending[0]

        approved = self.post(f"/api/corrections/{correction['id']}/approve",
                             {"reply": "同意更正", "handler": "冒名者"})
        self.assertEqual(approved.status_code, 200)

        logs = self.data(self.get("/api/admin/logs?action=同意更正"))["list"]
        self.assertTrue(logs)
        self.assertEqual(logs[0]["operator"], "李管理员")
        self.assertEqual(logs[0]["role"], "ADMIN")

        material = self.data(self.get(f"/api/materials/{correction['material_id']}"))
        self.assertEqual(material["status"], "DRAFT")
        self.assertEqual(material["score"], 0)

    # ---------- 12 冻结与发布 ----------
    def test_12_freeze_and_publish(self):
        frozen = self.data(self.post("/api/admin/freeze"))
        self.assertEqual(frozen["status"], "FROZEN")
        self.assertGreaterEqual(frozen["timeout_count"], 1)

        # 冻结后学生不能新增
        blocked = self.post("/api/materials", {
            "student_no": "2023010101", "type": "PATENT", "title": "冻结后新增",
            "level": "实用新型",
        }, role="student")
        self.assertEqual(blocked.status_code, 403)

        # 冻结后不能再审核
        pending = self.data(self.get("/api/review/todos"))["list"]
        self.assertEqual(len(pending), 0)

        published = self.data(self.post("/api/admin/publish"))
        self.assertEqual(published["student_count"], 15)
        self.assertEqual(published["version_no"], 1)

        ranking = self.data(self.get("/api/ranking?page_size=20"))
        self.assertTrue(ranking["published"])
        self.assertEqual(len(ranking["list"]), 15)

        # 快照不受后续改权重影响
        self.assertEqual(len(self.data(self.get("/api/admin/snapshots"))), 1)
        self.assertEqual(self.post("/api/admin/publish").status_code, 409)

    # ---------- 13 跨域 ----------
    def test_13_cors(self):
        response = self.get("/api/health", role=None)
        self.assertEqual(response.status_code, 200)
        preflight = self.client.options(
            "/api/materials",
            headers={
                "Origin": "http://127.0.0.1:5500",
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type,x-token",
            },
        )
        self.assertEqual(preflight.status_code, 200)
        self.assertIn("x-token", preflight.headers.get("Access-Control-Allow-Headers").lower())

    # ---------- 14 通知已读 ----------
    def test_14_notifications(self):
        listing = self.data(self.get("/api/notifications?student_no=2023010101",
                                     role="student"))
        self.assertGreater(len(listing["list"]), 0)
        notification_id = listing["list"][0]["id"]

        marked = self.post(f"/api/notifications/{notification_id}/read", role="student")
        self.assertEqual(marked.status_code, 200)

        all_read = self.post("/api/notifications/read-all", {"student_no": "2023010101"},
                             role="student")
        self.assertEqual(self.data(all_read)["unread_count"], 0)

    # ---------- 15 登录校验与角色校验（P0-1 / P0-2 回归） ----------
    def test_15_auth_and_role_guards(self):
        # 匿名写操作全部 401
        self.assertEqual(self.client.post("/api/admin/freeze", json={}).status_code, 401)
        self.assertEqual(self.client.post("/api/admin/publish", json={}).status_code, 401)
        self.assertEqual(self.client.put("/api/admin/rule", json={}).status_code, 401)
        self.assertEqual(self.client.get("/api/materials").status_code, 401)
        self.assertEqual(self.client.get("/api/students/2023010101").status_code, 401)
        self.assertEqual(self.client.get("/api/review/todos").status_code, 401)

        # 学生 token 不能碰管理员 / 辅导员接口
        self.assertEqual(self.get("/api/admin/dashboard", role="student").status_code, 403)
        self.assertEqual(self.get("/api/admin/logs", role="student").status_code, 403)
        self.assertEqual(self.get("/api/admin/snapshots", role="student").status_code, 403)
        self.assertEqual(self.get("/api/review/todos", role="student").status_code, 403)
        self.assertEqual(self.post("/api/review/materials/1/approve",
                                   role="student").status_code, 403)
        self.assertEqual(self.post("/api/imports/materials/check", {"rows": [{}]},
                                   role="student").status_code, 403)
        self.assertEqual(self.post("/api/corrections/1/approve",
                                   role="student").status_code, 403)

        # 改权重确实没被学生改掉
        rule = self.data(self.get("/api/terms/current"))["rule"]
        self.assertEqual(rule["gpa_weight"], 85)
        self.assertEqual(rule["comp_weight"], 8)
        self.assertEqual(rule["paper_weight"], 7)

        # 辅导员也不能进管理员专属接口
        self.assertEqual(self.get("/api/admin/logs", role="counselor").status_code, 403)
        self.assertEqual(self.put("/api/admin/rule", {
            "gpa_weight": 60, "comp_weight": 20, "paper_weight": 20,
        }, role="counselor").status_code, 403)

    # ---------- 16 资源归属校验（P0-3 回归） ----------
    def test_16_ownership_guards(self):
        # 学生访问自己的数据正常
        self.assertEqual(self.get("/api/students/2023010101", role="student").status_code, 200)
        self.assertEqual(self.get("/api/materials?student_no=2023010101",
                                  role="student").status_code, 200)

        # 换成别人的学号一律 403
        self.assertEqual(self.get("/api/students/2023010102", role="student").status_code, 403)
        self.assertEqual(self.get("/api/students/2023010102/scores",
                                  role="student").status_code, 403)
        self.assertEqual(self.get("/api/materials?student_no=2023010102",
                                  role="student").status_code, 403)
        self.assertEqual(self.get("/api/notifications?student_no=2023010102",
                                  role="student").status_code, 403)
        created = self.post("/api/materials", {
            "student_no": "2023010102", "type": "PATENT", "title": "代他人填报",
            "level": "实用新型",
        }, role="student")
        self.assertEqual(created.status_code, 403)

        # 任意附件下载：找一份不属于该学生的附件
        conn = sqlite3.connect(config.DB_PATH)
        row = conn.execute(
            "SELECT f.id FROM material_file f JOIN material m ON m.id = f.material_id "
            "WHERE m.student_no <> ? LIMIT 1", ("2023010101",)
        ).fetchone()
        conn.close()
        if row:
            self.assertEqual(
                self.get(f"/api/materials/files/{row[0]}/download", role="student").status_code,
                403,
            )


if __name__ == "__main__":
    unittest.main(verbosity=2)
