# 保研评估系统 V2.0 · 接口文档清单

- 基础地址：`http://127.0.0.1:5000/api`
- 数据格式：请求与响应均为 JSON（上传接口除外，使用 `multipart/form-data`）
- 编码：UTF-8
- 跨域：已开启，任意来源可访问 `/api/*`；允许请求头 `Content-Type`、`X-Token`

---

## 0. 通用约定

### 0.1 统一返回结构

成功：

```json
{ "code": 0, "message": "success", "data": { } }
```

失败：

```json
{ "code": 400, "message": "缺少必填字段：student_no", "data": null }
```

`code` 同时作为 HTTP 状态码返回，前端判断 `code === 0` 即可。

### 0.2 状态码

| HTTP | code | 含义 |
|---|---|---|
| 200 / 201 | 0 | 成功（201 表示新建成功） |
| 400 | 400 | 参数不合法 |
| 401 | 401 | 未登录 / 账号密码错误 |
| 403 | 403 | 无权限 / 当前状态不允许该操作 / 入口已关闭 |
| 404 | 404 | 资源不存在 |
| 405 | 405 | 请求方式不对 |
| 409 | 409 | 重复操作（重复入库、重复终审） |
| 413 | 413 | 文件超过 20MB |
| 500 | 500 | 服务器内部错误 |

### 0.3 鉴权（演示版可选）

1. `POST /api/auth/login` 拿到 `token`
2. 后续请求加请求头 `X-Token: <token>`

演示模式（`DEMO_MODE=True`）下所有接口都不校验登录，方便本地联调。
把 `config.py` 的 `DEMO_MODE` 改成 `False` 后，带 `@login_required` 的接口会校验令牌。

### 0.4 枚举值

| 字段 | 取值 |
|---|---|
| 材料类型 `type` | `COMPETITION` 竞赛 / `PAPER` 论文 / `PATENT` 专利 / `PROJECT` 大创 |
| 材料状态 `status` | `DRAFT` 草稿 / `SUBMITTED` 待审核 / `APPROVED` 已通过 / `REJECTED` 已驳回 / `APPEALING` 申诉中 |
| 申诉状态 | `PENDING` 待终审 / `UPHOLD` 已维持 / `OVERTURN` 已改判 |
| 角色 `role` | `STUDENT` 学生 / `COUNSELOR` 辅导员 / `ADMIN` 管理员 |
| 批次状态 | `OPEN` 填报中 / `PUBLISHED` 已公示 |
| 团队排名 `team_rank` | `1` 第一完成人 … `4` 第四位及以后 |

---

## 1. 接口总表（42 个）

| # | 方法 | 地址 | 说明 |
|---|---|---|---|
| 1 | GET | `/api/health` | 健康检查 |
| 2 | POST | `/api/auth/login` | 登录 |
| 3 | POST | `/api/auth/logout` | 退出 |
| 4 | GET | `/api/auth/me` | 当前登录人 |
| 5 | GET | `/api/terms/current` | 当前批次、截止、倒计时、名额、权重 |
| 6 | GET | `/api/dashboard/summary` | 学生首页概览 |
| 7 | GET | `/api/students` | 学生列表 |
| 8 | GET | `/api/students/{学号}` | 学生详情 |
| 9 | GET | `/api/students/{学号}/scores` | 成绩构成明细 |
| 10 | GET | `/api/students/{学号}/progress` | 评估进度 |
| 11 | GET | `/api/students/{学号}/ai-suggestions` | AI 提升建议 |
| 12 | GET | `/api/ranking` | 排名榜 |
| 13 | GET | `/api/materials` | 材料列表 |
| 14 | GET | `/api/materials/{id}` | 材料详情 |
| 15 | POST | `/api/materials` | 新增材料 |
| 16 | PUT | `/api/materials/{id}` | 修改材料 |
| 17 | DELETE | `/api/materials/{id}` | 删除材料（仅草稿） |
| 18 | POST | `/api/materials/{id}/submit` | 提交审核 |
| 19 | POST | `/api/materials/upload` | 上传附件 |
| 20 | GET | `/api/materials/files/{文件名}` | 访问附件 |
| 21 | GET | `/api/review/summary` | 审核页顶部统计 |
| 22 | GET | `/api/review/students` | 按学生聚合的审核列表 |
| 23 | POST | `/api/review/materials/{id}/approve` | 审核通过 |
| 24 | POST | `/api/review/materials/{id}/reject` | 审核驳回 |
| 25 | GET | `/api/admin/rules` | 规则配置总览 |
| 26 | PUT | `/api/admin/rules/weights` | 发布新版权重 |
| 27 | GET | `/api/admin/rules/history` | 权重历史版本 |
| 28 | GET | `/api/admin/bonus-rules` | 加分表列表 |
| 29 | POST | `/api/admin/bonus-rules` | 新增加分规则 |
| 30 | PUT | `/api/admin/bonus-rules/{id}` | 修改加分规则 |
| 31 | DELETE | `/api/admin/bonus-rules/{id}` | 删除加分规则 |
| 32 | PUT | `/api/admin/term` | 修改名额 / 截止 / 延期 |
| 33 | GET | `/api/admin/logs` | 操作日志 |
| 34 | GET | `/api/appeals` | 申诉列表 |
| 35 | GET | `/api/appeals/{申诉编号}` | 申诉详情 |
| 36 | POST | `/api/appeals` | 学生提交申诉 |
| 37 | POST | `/api/appeals/{编号}/uphold` | 终审维持驳回 |
| 38 | POST | `/api/appeals/{编号}/overturn` | 终审改判通过 |
| 39 | GET | `/api/admin/imports` | 导入批次列表 |
| 40 | POST | `/api/admin/imports/preview` | 上传并预检 |
| 41 | POST | `/api/admin/imports/{id}/commit` | 确认入库 |
| 42 | GET | `/api/admin/imports/{id}` | 导入批次详情 |

---

## 2. 健康检查与登录

### 2.1 GET `/api/health`

无入参。

```json
{
  "code": 0,
  "message": "success",
  "data": { "service": "baoyan-api", "version": "2.0", "database": "ok" }
}
```

### 2.2 POST `/api/auth/login`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| username | string | 是 | 学号或工号 |
| password | string | 是 | 密码 |

```json
// 请求
{ "username": "2023010101", "password": "123456" }

// 返回
{
  "code": 0,
  "message": "登录成功",
  "data": {
    "token": "8fc2bc0fbf204556b26ae6160c5ff476",
    "user": {
      "username": "2023010101",
      "real_name": "黄俊键",
      "role": "STUDENT",
      "student_no": "2023010101"
    }
  }
}
```

### 2.3 POST `/api/auth/logout`

请求头带 `X-Token`，无 body。返回 `data: null`，`message: "已退出"`。

### 2.4 GET `/api/auth/me`

请求头带 `X-Token`。未登录时返回 `data: null`、`message: "未登录"`（HTTP 仍为 200）。

---

## 3. 批次与首页

### 3.1 GET `/api/terms/current`

无入参。返回截止时间、倒计时、名额、覆盖率、当前权重。

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1,
    "year": "2025-2026",
    "name": "2026 届推免",
    "college": "管理学院",
    "grade": "2023 级",
    "status": "OPEN",
    "deadline_text": "2026-11-27 17:30",
    "effective_deadline_text": "2026-11-29 17:30",
    "extended": true,
    "extension_hours": 48,
    "countdown": { "days": 3, "hours": 3, "minutes": 48, "expired": false },
    "closed": false,
    "quota": 12,
    "confirmed_count": 126,
    "expected_count": 146,
    "coverage": 86.3,
    "rule": { "version": "V2.4", "gpa_weight": 85.0, "comp_weight": 8.0, "paper_weight": 7.0 }
  }
}
```

### 3.2 GET `/api/dashboard/summary`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| student_no | query | 是 | 学号 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "student": {
      "student_no": "2023010101", "name": "黄俊键",
      "major": "工商管理", "class_name": "工商管理 2301", "confirmed": true
    },
    "total_score": 91.6,
    "rank": 14,
    "total_students": 126,
    "quota": 12,
    "quota_line": 92.18,
    "materials": { "total": 4, "draft": 1, "submitted": 2, "approved": 0, "rejected": 0, "appealing": 1 },
    "stage": "材料填报",
    "deadline_text": "2026-11-27 17:30",
    "countdown": { "days": 3, "hours": 3, "minutes": 48, "expired": false }
  }
}
```

---

## 4. 学生与排名

### 4.1 GET `/api/students`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| major | query | 否 | 专业名，如 `工商管理` |
| keyword | query | 否 | 姓名或学号模糊搜索 |
| page | query | 否 | 默认 1 |
| page_size | query | 否 | 默认 20，最大 200 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "student_no": "2023010101", "name": "黄俊键", "major": "工商管理",
        "class_name": "工商管理 2301", "gpa": 4.62,
        "gpa_score": 92.4, "comp_score": 88.0, "paper_score": 86.0,
        "total": 91.6, "rank": null, "confirmed": true
      }
    ],
    "total": 126, "page": 1, "page_size": 20, "pages": 7
  }
}
```

### 4.2 GET `/api/students/{student_no}`

无 query 参数。返回单个学生，额外含 `apply_direction`、`rank`、`total_students`、`materials`。

### 4.3 GET `/api/students/{student_no}/scores`

成绩构成明细，对应“我的成绩”页表格。

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "student_no": "2023010101",
    "name": "黄俊键",
    "year": "2025-2026",
    "total_score": 91.6,
    "rank": 14,
    "total_students": 126,
    "quota": 12,
    "quota_line": 92.18,
    "rule": { "version": "V2.4", "gpa_weight": 85.0, "comp_weight": 8.0, "paper_weight": 7.0 },
    "modules": [
      { "module": "绩点折算", "weight": 85.0, "score": 92.4, "weighted": 78.54, "source": "教务系统成绩库", "verified": true },
      { "module": "竞赛折算", "weight": 8.0, "score": 88.0, "weighted": 7.04, "source": "学科竞赛认定库", "verified": true },
      { "module": "论文折算", "weight": 7.0, "score": 86.0, "weighted": 6.02, "source": "论文检索证明", "verified": true }
    ],
    "note": "成绩保留两位小数，四舍五入；核验完成后成绩自动锁定"
  }
}
```

### 4.4 GET `/api/students/{student_no}/progress`

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "student_no": "2023010101",
    "current_step": 3,
    "steps": [
      { "step": 1, "name": "资格确认", "state": "done" },
      { "step": 2, "name": "材料填报", "state": "doing" },
      { "step": 3, "name": "学院审核", "state": "waiting" },
      { "step": 4, "name": "学校公示", "state": "waiting" }
    ],
    "materials": { "total": 4, "draft": 1, "submitted": 2, "approved": 0, "rejected": 0, "appealing": 1 },
    "deadline_text": "2026-11-27 17:30",
    "closed": false
  }
}
```

### 4.5 GET `/api/students/{student_no}/ai-suggestions`

规则版建议，不调用外部大模型。

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "student_no": "2023010101",
    "summary": "综合成绩 91.6 · 有效顺位 14/12 名额",
    "items": [
      {
        "priority": "high",
        "title": "距保研线还差 0.58 分",
        "detail": "当前综合成绩 91.6，第 12 名（保研线）为 92.18。若把竞赛折算成绩提高 7.25 分，即可追平保研线。",
        "action": "查看排名榜"
      }
    ]
  }
}
```

### 4.6 GET `/api/ranking`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| major | query | 否 | 只看某个专业 |
| student_no | query | 否 | 传了会额外返回 `mine` |
| page | query | 否 | 默认 1 |
| page_size | query | 否 | 默认 20 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "year": "2025-2026",
    "quota": 12,
    "quota_line": 92.18,
    "total_students": 126,
    "list": [
      {
        "rank": 1, "student_no": "2023010102", "name": "张明阳",
        "major": "工商管理", "class_name": "工商管理 2301",
        "total": 94.82, "gpa_score": 95.48, "comp_score": 92.0, "paper_score": 90.0,
        "is_me": false, "gap_to_line": -2.64
      }
    ],
    "mine": {
      "rank": 14, "student_no": "2023010101", "name": "黄俊键",
      "total": 91.6, "is_me": true, "gap_to_line": 0.58
    },
    "total": 126, "page": 1, "page_size": 20, "pages": 7
  }
}
```

> `gap_to_line` = 保研线 − 本人成绩。正数表示还差多少分，负数表示高出保研线。

---

## 5. 材料

### 5.1 GET `/api/materials`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| student_no | query | 否 | 不传返回全部（审核页用） |
| type | query | 否 | `COMPETITION` / `PAPER` / `PATENT` / `PROJECT` |
| status | query | 否 | `DRAFT` / `SUBMITTED` / `APPROVED` / `REJECTED` / `APPEALING` |
| page / page_size | query | 否 | 默认 1 / 20 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1, "material_no": "M20261124001",
        "student_id": 14, "student_name": "黄俊键", "student_no": "2023010101",
        "class_name": "工商管理 2301",
        "type": "COMPETITION", "type_label": "竞赛",
        "title": "全国大学生数学建模竞赛", "level": "省级A类", "award": "一等奖",
        "award_date": "2026-10-18", "team_rank": 2,
        "status": "SUBMITTED", "status_label": "待审核",
        "reject_reason": null, "reviewer": null, "reviewed_at": null,
        "file_count": 3, "created_at": "2026-11-23 13:40:00", "updated_at": "2026-11-23 13:40:00"
      }
    ],
    "total": 4, "page": 1, "page_size": 20, "pages": 1
  }
}
```

### 5.2 GET `/api/materials/{id}`

返回单条材料，含 `files` 数组和 `student` 信息。

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "id": 1, "material_no": "M20261124001", "type": "COMPETITION", "type_label": "竞赛",
    "title": "全国大学生数学建模竞赛", "status": "SUBMITTED", "status_label": "待审核",
    "files": [
      { "id": 1, "filename": "数学建模证书.pdf", "size": 921600, "mime": "application/pdf" }
    ],
    "student": { "name": "黄俊键", "student_no": "2023010101", "class_name": "工商管理 2301" }
  }
}
```

### 5.3 POST `/api/materials`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| student_no | string | 是 | 学号 |
| type | string | 是 | 成果类型 |
| title | string | 是 | 成果名称 |
| level | string | 否 | 级别，如 `省级A类` |
| award | string | 否 | 获奖等级 / 收录类型 |
| award_date | string | 否 | `YYYY-MM-DD` |
| team_rank | int | 否 | 1–4，默认 1 |
| status | string | 否 | `DRAFT`（默认）或 `SUBMITTED` |
| files | array | 否 | `[{"filename":"证书.pdf","size":1024,"mime":"application/pdf"}]` |

```json
// 请求
{
  "student_no": "2023010101",
  "type": "COMPETITION",
  "title": "全国大学生数学建模竞赛",
  "level": "省级A类",
  "award": "一等奖",
  "award_date": "2026-10-18",
  "team_rank": 2,
  "status": "SUBMITTED",
  "files": [{ "filename": "证书.pdf", "size": 1024 }]
}

// 返回（HTTP 201）
{ "code": 0, "message": "材料已保存", "data": { "id": 39, "status": "SUBMITTED" } }
```

校验失败示例：

```json
{ "code": 400, "message": "team_rank 取值为 1-4（4 表示第 4 位及以后）", "data": null }
```

截止后新增返回 403：`{"code":403,"message":"填报入口已关闭，无法新增材料","data":null}`

### 5.4 PUT `/api/materials/{id}`

只能修改 `DRAFT` 或 `REJECTED` 状态的材料，字段同新增，全部可选。
修改成功后状态自动回到 `DRAFT`，需要重新提交。审核中 / 已通过 / 申诉中返回 403。

### 5.5 DELETE `/api/materials/{id}`

仅草稿可删。成功返回 `{"code":0,"message":"已删除","data":null}`。

### 5.6 POST `/api/materials/{id}/submit`

无 body。`DRAFT` / `REJECTED` → `SUBMITTED`。

```json
{
  "code": 0,
  "message": "已提交，等待辅导员审核",
  "data": { "id": 39, "status": "SUBMITTED", "status_label": "待审核" }
}
```

### 5.7 POST `/api/materials/upload`

`multipart/form-data`，字段名 `file`，支持 pdf / jpg / jpeg / png，单文件 ≤ 10MB（服务上限 20MB）。

```json
{
  "code": 0,
  "message": "上传成功",
  "data": {
    "filename": "证书.pdf",
    "saved_name": "3f2a...c9.pdf",
    "size": 921600,
    "url": "/api/materials/files/3f2a...c9.pdf"
  }
}
```

### 5.8 GET `/api/materials/files/{文件名}`

返回文件二进制（`send_from_directory`），不是 JSON。

---

## 6. 辅导员审核

### 6.1 GET `/api/review/summary`

```json
{
  "code": 0,
  "message": "success",
  "data": { "pending": 13, "appealing": 4, "reviewed_today": 0 }
}
```

### 6.2 GET `/api/review/students`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| status | query | 否 | 只看有该状态材料的学生 |
| keyword | query | 否 | 姓名 / 学号 |
| page / page_size | query | 否 | 默认 1 / 20 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "student_no": "2023010101", "name": "黄俊键", "major": "工商管理",
        "class_name": "工商管理 2301", "total": 91.6, "rank": 14,
        "material_total": 4, "submitted_count": 2, "appealing_count": 1,
        "latest_submitted_at": "2026-11-23 13:40:00",
        "status": "SUBMITTED", "status_label": "待审核"
      }
    ],
    "total": 8, "page": 1, "page_size": 20, "pages": 1
  }
}
```

### 6.3 POST `/api/review/materials/{id}/approve`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| comment | string | 否 | 审核意见，写入操作日志 |

```json
{ "code": 0, "message": "已通过", "data": { "id": 1, "status": "APPROVED", "status_label": "已通过" } }
```

### 6.4 POST `/api/review/materials/{id}/reject`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| reason | string | 是 | `材料不完整` / `信息与原件不符` / `不符合认定口径` / `其他` |
| comment | string | 是 | 补充说明，至少 5 个字 |

```json
// 请求
{ "reason": "材料不完整", "comment": "缺少期刊首页，请补充后重新提交" }

// 返回
{
  "code": 0,
  "message": "已驳回",
  "data": {
    "id": 1, "status": "REJECTED", "status_label": "已驳回",
    "reject_reason": "材料不完整：缺少期刊首页，请补充后重新提交"
  }
}
```

申诉中的材料调用通过 / 驳回均返回 403：`"该材料申诉复核中，暂不可操作"`。

---

## 7. 规则配置（管理员）

### 7.1 GET `/api/admin/rules`

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "version": "V2.4",
    "published_at": "2026-11-12 09:30:00",
    "publisher": "王老师",
    "weights": { "gpa_weight": 85.0, "comp_weight": 8.0, "paper_weight": 7.0, "total": 100.0 },
    "bonus_rules": [
      {
        "id": 1, "level": "国家级A类", "score": 100.0,
        "applicable_to": "学科竞赛、论文、专利", "max_score": 20.0,
        "status": 1, "sort_order": 1
      }
    ],
    "term": {
      "quota": 12,
      "deadline_at": "2026-11-27 17:30",
      "extension_enabled": true,
      "extension_hours": 48,
      "effective_deadline": "2026-11-29 17:30",
      "status": "OPEN"
    }
  }
}
```

### 7.2 PUT `/api/admin/rules/weights`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| gpa_weight | number | 是 | 百分数，如 85 |
| comp_weight | number | 是 | 百分数 |
| paper_weight | number | 是 | 百分数 |
| version | string | 否 | 不传自动 +0.1，如 `V2.5` |

三项必须非负且合计 100，否则 400。

```json
// 请求
{ "gpa_weight": 80, "comp_weight": 12, "paper_weight": 8, "version": "V2.5" }

// 返回
{
  "code": 0,
  "message": "新版本已发布，榜单将按新权重重算",
  "data": {
    "version": "V2.5",
    "weights": { "gpa_weight": 80.0, "comp_weight": 12.0, "paper_weight": 8.0 }
  }
}
```

> 旧版本只把 `status` 改成 `ARCHIVED`，权重原样保留，历史可追溯。

### 7.3 GET `/api/admin/rules/history`

```json
{
  "code": 0,
  "message": "success",
  "data": [
    { "version": "V2.4", "gpa_weight": 85.0, "comp_weight": 8.0, "paper_weight": 7.0, "status": "EFFECTIVE", "published_at": "2026-11-12 09:30:00" },
    { "version": "V2.3", "gpa_weight": 80.0, "comp_weight": 12.0, "paper_weight": 8.0, "status": "ARCHIVED", "published_at": "2026-08-20 10:00:00" }
  ]
}
```

### 7.4 GET `/api/admin/bonus-rules`

返回数组（不带分页），每项字段同 7.1 的 `bonus_rules`。

### 7.5 POST `/api/admin/bonus-rules`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| level | string | 是 | 成果级别 |
| score | number | 是 | 折算分值 0–100 |
| applicable_to | string | 是 | 适用成果 |
| max_score | number | 是 | 单次上限 |
| status | int | 否 | 1 启用（默认）/ 0 停用 |

```json
// 请求
{ "level": "校级", "score": 40, "applicable_to": "学科竞赛、大创", "max_score": 6 }

// 返回（HTTP 201）
{ "code": 0, "message": "已新增", "data": { "id": 7, "level": "校级", "score": 40.0, "max_score": 6.0, "status": 1 } }
```

### 7.6 PUT `/api/admin/bonus-rules/{id}`

字段同新增，全部可选（只传要改的）。

### 7.7 DELETE `/api/admin/bonus-rules/{id}`

成功返回 `{"code":0,"message":"已删除","data":null}`。

### 7.8 PUT `/api/admin/term`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| quota | int | 否 | 保研名额，> 0 |
| deadline_at | string | 否 | `YYYY-MM-DD HH:MM` |
| extension_enabled | bool | 否 | 是否开延期 |
| extension_hours | int | 否 | 延期小时数 |
| status | string | 否 | `OPEN` / `PUBLISHED` |

```json
// 请求
{ "quota": 12, "deadline_at": "2026-11-28 17:30", "extension_enabled": true, "extension_hours": 48 }

// 返回
{
  "code": 0,
  "message": "已保存",
  "data": {
    "quota": 12,
    "deadline_at": "2026-11-28 17:30",
    "effective_deadline": "2026-11-30 17:30",
    "extension_enabled": true,
    "extension_hours": 48,
    "status": "OPEN"
  }
}
```

### 7.9 GET `/api/admin/logs`

返回最新 100 条操作日志：

```json
{
  "code": 0,
  "message": "success",
  "data": [
    { "id": 12, "username": "演示用户", "action": "审核通过材料", "target": "material:1", "detail": "材料齐全", "created_at": "2026-11-24 13:41:03" }
  ]
}
```

---

## 8. 申诉

### 8.1 GET `/api/appeals`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| status | query | 否 | `PENDING` / `UPHOLD` / `OVERTURN` |
| page / page_size | query | 否 | 默认 1 / 20 |

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "list": [
      {
        "id": 1, "appeal_no": "AP-2026-0117", "material_id": 5,
        "student_id": 13, "student_name": "陈琪", "student_no": "2023010202",
        "material_title": "企业ESG表现与融资约束研究", "material_type": "PAPER",
        "material_status": "APPEALING", "material_status_label": "申诉中",
        "reason": "论文检索证明已包含期刊首页和检索号……",
        "supplement": "已补充图书馆盖章证明",
        "status": "PENDING", "status_label": "待终审",
        "final_reason": null, "handler": null,
        "created_at": "2026-11-18 09:20:00", "handled_at": null
      }
    ],
    "total": 6, "page": 1, "page_size": 20, "pages": 1, "pending_count": 3
  }
}
```

### 8.2 GET `/api/appeals/{appeal_no}`

返回单条申诉，额外含学生信息、材料信息、`reject_reason`（原驳回理由）和 `files` 附件列表。

### 8.3 POST `/api/appeals`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| student_no | string | 是 | 学号 |
| material_id | int | 是 | 被驳回的材料 ID |
| reason | string | 是 | 申诉理由，至少 10 字 |
| supplement | string | 否 | 补充说明 |

```json
// 请求
{
  "student_no": "2023010101",
  "material_id": 3,
  "reason": "论文检索证明已包含期刊首页与检索号，申请重新核验",
  "supplement": "已补充图书馆盖章证明"
}

// 返回（HTTP 201）
{
  "code": 0,
  "message": "申诉已提交",
  "data": { "id": 7, "appeal_no": "AP-2026-0095", "status": "PENDING", "status_label": "待终审" }
}
```

提交成功后材料状态自动变成 `APPEALING`。

### 8.4 POST `/api/appeals/{appeal_no}/uphold`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| reason | string | 否 | 终审理由，不传用默认文案 |

```json
{ "code": 0, "message": "已维持驳回", "data": { "appeal_no": "AP-2026-0117", "status": "UPHOLD", "status_label": "已维持" } }
```

### 8.5 POST `/api/appeals/{appeal_no}/overturn`

字段同上。材料改为 `APPROVED`，成绩与排名实时重算。

```json
{
  "code": 0,
  "message": "已改判，成绩与排名已重新计算",
  "data": { "appeal_no": "AP-2026-0117", "status": "OVERTURN", "status_label": "已改判", "recalculated": true }
}
```

已处理过的申诉再次终审返回 409。

---

## 9. 数据导入

### 9.1 POST `/api/admin/imports/preview`

预检不写正式库。支持两种传法：

**方式 A：上传 CSV（推荐）**

`multipart/form-data`，字段名 `file`。表头固定为：

```csv
学号,姓名,专业,班级,绩点,绩点折算,竞赛折算,论文折算
2023999901,测试甲,工商管理,工商管理 2301,4.5,90,85,80
```

编码支持 UTF-8 / GBK（Excel 另存为 CSV 时选 CSV UTF-8 最稳）。

**方式 B：直接传 JSON**

```json
{ "rows": [ { "学号": "2023999901", "姓名": "测试甲", "专业": "工商管理", "班级": "工商管理 2301", "绩点": "4.5", "绩点折算": "90", "竞赛折算": "85", "论文折算": "80" } ] }
```

返回：

```json
{
  "code": 0,
  "message": "预检完成",
  "data": {
    "batch_id": 1,
    "filename": "成绩.csv",
    "total_rows": 4,
    "valid_rows": 2,
    "duplicate_rows": 1,
    "error_rows": 2,
    "errors": [
      { "row_no": 4, "column": "学号", "reason": "与第 2 行重复", "current_value": "2023999901", "suggestion": "按冲突策略处理" },
      { "row_no": 5, "column": "学号", "reason": "格式错误（应为 8-12 位数字）", "current_value": "202399", "suggestion": "补全后重新导入" }
    ],
    "need_confirm": true,
    "message": "本次将导入 2 条有效数据，冲突 1 条"
  }
}
```

校验规则：学号 8–12 位数字、姓名/专业非空、折算成绩 0–100、绩点 0–5、文件内学号去重。

### 9.2 POST `/api/admin/imports/{batch_id}/commit`

| 字段 | 类型 | 必填 | 说明 |
|---|---|---|---|
| conflict_strategy | string | 否 | `skip` 跳过（默认）/ `max` 取较高值 / `overwrite` 覆盖 |

```json
// 请求
{ "conflict_strategy": "skip" }

// 返回
{
  "code": 0,
  "message": "入库完成",
  "data": { "batch_id": 1, "inserted": 2, "updated": 0, "skipped": 0, "strategy": "skip" }
}
```

重复入库返回 409。

### 9.3 GET `/api/admin/imports`

返回最近 50 个批次（不含原始数据）。

```json
{
  "code": 0,
  "message": "success",
  "data": [
    {
      "id": 1, "filename": "成绩.csv", "total_rows": 4, "valid_rows": 2,
      "duplicate_rows": 1, "error_rows": 2,
      "conflict_strategy": "skip", "status": "COMMITTED",
      "created_at": "2026-11-24 13:41:03"
    }
  ]
}
```

### 9.4 GET `/api/admin/imports/{batch_id}`

批次详情，含完整错误明细 `errors`（`row_no`、`column_name`、`reason`、`current_value`、`suggestion`）。

---

## 10. 常见错误对照

| 场景 | 返回 |
|---|---|
| 学号不存在 | 404 `学号 2023010199 不存在` |
| 缺必填字段 | 400 `缺少必填字段：student_no, type` |
| 非草稿删除 | 403 `只有草稿可以删除` |
| 审核中修改 | 403 `当前状态为「待审核」，不可修改` |
| 权重合计不是 100 | 400 `三项权重合计必须为 100%，当前为 98.0%` |
| 截止后提交材料 | 403 `填报入口已关闭，无法提交` |
| 重复终审 | 409 `该申诉已处理，不能重复终审` |
| 文件超限 | 413 `文件超过 20MB 限制` |
| 接口地址写错 | 404 `接口不存在，请核对地址` |
