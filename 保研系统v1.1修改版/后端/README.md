# 保研评估系统 V1.2 · 后端接口（带统一鉴权）

按 PRD 11.3「V1.1 数据可信闭环」实现的一套**纯 JSON 接口**，前后端分离：
学生提交材料 → 辅导员审核 → 冻结 → 发布正式榜单。

V1.2 由 Flask 同时提供 JSON 接口和「前端」目录里的页面，不需要安装数据库服务。

---

## 一、快速开始

环境要求：Python 3.9 及以上（本机用 3.11 验证）。

```bash
# 1. 安装依赖（只有两个包）
py -3.11 -m pip install -r requirements.txt

# 2. 建表 + 写入演示数据（压缩包已自带 baoyan.db，可跳过这步）
py -3.11 seed.py

# 3. 启动服务
py -3.11 app.py
```

> **为什么写 `py -3.11` 而不是 `python`？**
> 本机默认的 `python` 指向 WorkBuddy 内置的 3.13，它装不了第三方包。
> 换成 `py -3.11`（已装好 Flask）即可。若你机器上没有 `py` 命令，
> 把上面三条的 `py -3.11` 全部替换成 `python`。

启动后浏览器打开 `http://127.0.0.1:5000/api/health`，看到 `"code": 0` 就说明成功。

**最省事的方式**：Windows 直接双击 `run.bat`，它会自动挑选能用的 Python、
缺依赖就装、缺数据库就建，然后启动服务。停止按 `Ctrl+C`。

### 演示账号（密码统一 `123456`）

| 角色 | 账号 | 姓名 | 说明 |
|---|---|---|---|
| 学生 | `2023010101` | 黄俊键 | 综合 91.60 分，第 14/15 名 |
| 辅导员 | `T2001` | 张老师 | 工商管理 2301 |
| 管理员 | `A1001` | 李管理员 | 可冻结、发布、调权重 |

> **V1.2 起所有 `/api/*` 接口都必须登录**：请求头带 `X-Token`，
> 学生 token 只能访问学生自己的数据；管理员 / 辅导员接口按角色拦截。
> `DEMO_MODE` 仅保留配置兼容，**不再放行任何匿名请求**。

---

## 二、V1.1 做了什么

| 模块 | 能力 |
|---|---|
| 学生 | 新增 / 修改 / 删除草稿；提交后锁定；待审核撤回（上限 3 次）；佐证附件上传（绩点强制）；数据状态总览；查看正式榜单 |
| 审核 | 待办列表；通过（自动算分）；驳回（必填原因）；代改；重复确认；审核超时标记（48 小时） |
| 冻结 | 设置冻结时间；立即冻结；冻结后学生不能改、辅导员不能审；未审材料自动置「超时未审」且不计分 |
| 发布 | 手动发布；到点自动发布；生成不可变快照；发布后改权重不影响已公示榜单 |
| 通知 | 驳回、冻结、发布、更正结果四类通知；支持已读 / 全部已读 |
| 更正 | 已通过数据填错时提交更正申请；同意后退回草稿重新审核 |
| 导入 | 材料批量导入先预检再入库；查重覆盖「库里已有」和「本批次内重复」 |
| 管理 | 批次时间校验、审核看板、疑似重复清单、无辅导员班级告警、辅导员移交、权重版本、审计日志 |

**不在 V1.1 范围**（按 PRD 留给后续版本）：申诉闭环、AI 提升方案、教务系统对接、万人级性能优化。

---

## 三、目录结构

```
保研系统-V1.1-API/
├─ app.py                 # 入口：跨域、蓝图、统一 JSON 错误处理
├─ config.py              # 端口、数据库路径、业务参数
├─ db.py                  # SQLite 连接与增删改查封装
├─ business.py            # 算分、排名、冻结、发布、通知（核心规则都在这里）
├─ schema.sql             # 11 张表
├─ seed.py                # 演示数据
├─ api/
│  ├─ common.py           # 统一返回格式、分页、登录身份
│  ├─ security.py         # V1.2 统一守卫：登录校验 / 角色校验 / 归属校验
│  ├─ auth.py             # 登录 / 当前用户 / 退出
│  ├─ meta.py             # 批次、枚举、加分规则
│  ├─ students.py         # 学生列表、详情、成绩、状态总览
│  ├─ materials.py        # 材料增删改查、提交、撤回、附件
│  ├─ review.py           # 辅导员审核
│  ├─ ranking.py          # 榜单与 CSV 导出
│  ├─ corrections.py      # 更正申请
│  ├─ notifications.py    # 通知
│  ├─ imports.py          # 批量导入与查重
│  └─ admin.py            # 批次、冻结、发布、看板、班级、规则、日志
├─ docs/
│  ├─ API.md              # 接口文档清单（51 个接口）
│  └─ frontend-api.js     # 前端 fetch 封装 + 页面示例
├─ tests/test_api.py      # 14 项自动化测试
├─ instance/baoyan.db     # SQLite 数据库（已带演示数据）
└─ uploads/               # 附件目录
```

---

## 四、接口一览

完整入参、返回示例见 [`docs/API.md`](docs/API.md)。共 51 个接口：

| 分组 | 数量 | 代表接口 |
|---|---|---|
| 基础 | 4 | `GET /api/health`、`GET /api/terms/current` |
| 登录 | 3 | `POST /api/auth/login` |
| 学生 | 4 | `GET /api/students/{学号}`、`GET /api/students/{学号}/overview` |
| 材料 | 10 | `POST /api/materials`、`POST /api/materials/{id}/submit`、`POST /api/materials/{id}/withdraw` |
| 审核 | 6 | `GET /api/review/todos`、`POST /api/review/materials/{id}/approve` |
| 榜单 | 2 | `GET /api/ranking`、`GET /api/ranking/export.csv` |
| 更正 | 4 | `POST /api/corrections` |
| 通知 | 3 | `GET /api/notifications` |
| 导入 | 2 | `POST /api/imports/materials/check` |
| 管理员 | 13 | `POST /api/admin/freeze`、`POST /api/admin/publish`、`PUT /api/admin/rule` |

统一返回：

```json
{"code": 0, "message": "ok", "data": {}}
```

失败时 `code` 为 400 / 401 / 403 / 404 / 409 / 429，`message` 可直接展示给学生。

---

## 五、把静态 HTML 接上后端

1. 把 `docs/frontend-api.js` 复制到静态页面目录，改名 `api.js`。
2. 在页面 `</body>` 前引入：
   ```html
   <script src="api.js"></script>
   ```
3. 给表格 / 表单加上示例里约定的 id：
   - 成绩表：`<tbody id="score-tbody">`
   - 榜单表：`<tbody id="ranking-tbody">`
   - 材料表单：`#achievement-name`、`#achievement-level`、`#award-level`、`#award-date`、`#team-rank`、`#material-file`
   - 审核列表：`<div id="review-list">`

脚本底部已经按「页面上存在哪个元素就跑哪段」自动初始化，不存在的元素会自动跳过。
直接双击 HTML（`file://`）也能调，后端已对 `/api/*` 开了 CORS。

---

## 六、数据与规则说明

### 综合成绩

```
绩点折算 = 绩点 ÷ 5 × 100
竞赛折算 = Σ 各项认定分，封顶 100
论文折算 = Σ 各项认定分，封顶 100
综合成绩 = 绩点 × 85% + 竞赛 × 8% + 论文 × 7%
```

单项认定分：

| 类型 | 公式 |
|---|---|
| 竞赛 | 级别基础分 × 获奖等级系数 × 团队排名系数 |
| 论文 | 级别基础分 × 作者排序系数 |
| 专利 / 大创 | 级别基础分 |

团队排名：1 / 2 / 3 / 第 4 位及以后 → 1.0 / 0.7 / 0.5 / 0.3
作者排序：1 / 2 / 3 / 第 4 位及以后 → 1.0 / 0.6 / 0.4 / 0.2

### 材料状态机

```
DRAFT --提交--> SUBMITTED --通过--> APPROVED（计入排名）
                   |  |
                   |  驳回--> REJECTED --重填--> SUBMITTED
                   撤回--> DRAFT（最多 3 次）
                   冻结时未审--> TIMEOUT（不计分）
APPROVED --更正申请通过--> DRAFT（重新审核）
```

### 三个时间点

| 时间 | 到点后发生什么 |
|---|---|
| `deadline_at` 填报截止 | 学生不能再新增 / 修改 / 提交 |
| `freeze_at` 冻结 | 辅导员审核入口关闭；待审核材料置 `TIMEOUT`；全员收到通知 |
| `auto_publish_at` 自动发布 | 系统自动生成快照并发布；在此之前管理员可手动发布 |

> 演示数据的截止是「运行当天 + 3 天」。放太久会过期，重跑 `py -3.11 seed.py` 即可刷新。

---

## 七、测试

```bash
python -m unittest tests.test_api -v
```

16 组用例覆盖：原有业务链（排名锚点、登录、提交锁定、重复确认、绩点强制附件、撤回上限、驳回、代改、导入查重、更正、冻结发布、CORS、通知），
外加 V1.2 安全回归：匿名 401、学生越权管理员/辅导员接口 403、跨学号读写/下载附件 403、审计人字段不可伪造。

测试使用独立的 `instance/test_api.db`，不会改坏演示数据。

---

## 八、常见问题

**提示 `no such table`**
没建库。执行 `py -3.11 seed.py`。

**提交材料一直返回 403**
已过截止或已冻结。用管理员接口 `PUT /api/admin/term` 把 `deadline_at` / `freeze_at` 往后调，或重跑 `seed.py`。

**前端报 CORS 错误**
确认访问的是 `http://127.0.0.1:5000`，且 `config.py` 里 `CORS_ORIGINS = "*"`。如果改了端口，记得同步 `frontend-api.js` 的 `BASE_URL`。

**想清空重来**
删掉 `instance/baoyan.db`，再执行 `py -3.11 seed.py`。

**想改成 MySQL / PostgreSQL**
只需要改 `db.py` 里的连接和占位符（`?` 换成 `%s`），业务代码不用动。

---

## 九、安全说明（V1.2 已修复项）

- **登录校验**：除 `/api/health`、登录接口和 CORS 预检外，所有 `/api/*` 路由统一在 `before_request` 校验 `X-Token`，无效返回 401。
- **角色校验**：`/api/admin/*` 仅管理员；`/api/review/*`、`/api/imports/*` 及更正审批仅管理员/辅导员；学生访问返回 403。
- **归属校验**：学生只能读写自己的材料、附件、成绩、通知、更正申请；跨学号一律 403。
- **审计防伪造**：`reviewer` / `handler` 等字段不再取自请求体，一律用 token 身份；日志角色取真实角色。
- **并发审批**：approve / reject / 代改改为带状态条件的 UPDATE，冲突返回 409，避免重复审批和重复通知。
- 密码用 PBKDF2 哈希存储；附件限制 pdf / jpg / png、单文件 10MB、UUID 重命名；CSV 公式注入转义；SQL 全部参数化。
- 生产部署仍建议：加 HTTPS、限制 CORS 域名、换正式数据库、定期轮换 token。
