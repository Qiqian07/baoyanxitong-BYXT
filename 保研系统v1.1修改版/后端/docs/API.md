# 保研评估系统 V1.1 · 接口文档

> 对应 PRD 11.3「V1.1 数据可信闭环」：提交 → 审核 → 冻结 → 发布。
> 本文档只描述后端 JSON 接口，不含前端页面。

## 目录

1. [通用约定](#一通用约定)
2. [基础信息](#二基础信息4-个)
3. [登录](#三登录3-个)
4. [学生](#四学生4-个)
5. [材料](#五材料10-个)
6. [审核](#六审核6-个)
7. [榜单](#七榜单2-个)
8. [更正申请](#八更正申请4-个)
9. [通知](#九通知3-个)
10. [批量导入](#十批量导入2-个)
11. [管理员](#十一管理员13-个)
12. [状态码与常见问题](#十二状态码与常见问题)

---

## 一、通用约定

| 项目 | 说明 |
|---|---|
| 服务地址 | `http://127.0.0.1:5000` |
| 数据格式 | 请求、响应都是 `application/json; charset=utf-8` |
| 鉴权 | 登录后拿到 `token`，之后请求头带 `X-Token: <token>`；除 `/api/health` 和登录接口外全部强制校验 |
| 角色 | `/api/admin/*` 仅管理员；`/api/review/*`、`/api/imports/*` 仅辅导员/管理员；学生只能读写自己的数据 |
| 演示模式 | V1.2 已移除匿名放行，`DEMO_MODE` 仅保留配置兼容，不再影响鉴权 |
| 分页 | 列表接口统一支持 `page`（默认 1）、`page_size`（默认 20，最大 200） |
| 时间格式 | `YYYY-MM-DD HH:MM`；只有日期的字段用 `YYYY-MM-DD` |

### 统一返回结构

成功：

```json
{
  "code": 0,
  "message": "ok",
  "data": { }
}
```

失败：

```json
{
  "code": 400,
  "message": "缺少必填参数：材料名称（title）",
  "data": null
}
```

> 前端只需要判断 `code === 0`。失败时 `message` 可以直接弹给用户看。

### 枚举值

| 枚举 | 取值 |
|---|---|
| 材料类型 `type` | `GPA` 绩点、`COMPETITION` 竞赛、`PAPER` 论文、`PATENT` 专利、`PROJECT` 大创 |
| 材料状态 `status` | `DRAFT` 草稿、`SUBMITTED` 待审核、`APPROVED` 已通过、`REJECTED` 已驳回、`TIMEOUT` 超时未审 |
| 批次状态 | `OPEN` 填报中、`FROZEN` 已冻结、`PUBLISHED` 已发布 |
| 角色 | `STUDENT` 学生、`COUNSELOR` 辅导员、`ADMIN` 管理员 |
| 更正状态 | `PENDING` 待处理、`APPROVED` 已同意、`REJECTED` 已拒绝 |

---

## 二、基础信息（4 个）

### 1. 健康检查

`GET /api/health`

| 参数 | 位置 | 必填 | 说明 |
|---|---|---|---|
| — | — | — | 无 |

```json
{"code":0,"message":"ok","data":{"service":"baoyan-v1.2-api","time":"2026-12-01 12:00:00"}}
```

### 2. 当前批次

`GET /api/terms/current`

返回批次状态、三个倒计时、权重、保研线、覆盖率。页面顶部的时间条用这个接口。

```json
{
  "code": 0,
  "data": {
    "name": "2027 届推免",
    "status": "OPEN",
    "status_label": "填报中",
    "deadline_at": "2026-11-28 17:30",
    "freeze_at": "2026-11-30 18:00",
    "auto_publish_at": "2026-12-02 18:00",
    "published_at": null,
    "quota": 10,
    "quota_line": 92.55,
    "participant_count": 15,
    "expected_students": 18,
    "coverage": 83.3,
    "countdown": {
      "deadline": {"days": 2, "hours": 21, "minutes": 3, "seconds": 18, "expired": false},
      "freeze": {"days": 4, "hours": 21, "minutes": 33, "seconds": 18, "expired": false},
      "publish": {"days": 6, "hours": 21, "minutes": 33, "seconds": 18, "expired": false}
    },
    "rule": {"version": "V1.1", "gpa_weight": 85, "comp_weight": 8, "paper_weight": 7},
    "can_edit": true,
    "can_review": true,
    "review_timeout_hours": 48
  }
}
```

### 3. 枚举字典

`GET /api/meta/enums`

前端下拉框的选项来源：材料类型、状态、获奖等级、各种折算系数。

```json
{
  "code": 0,
  "data": {
    "material_type": {"GPA": "绩点", "COMPETITION": "竞赛", "PAPER": "论文",
                      "PATENT": "专利", "PROJECT": "大创"},
    "material_status": {"DRAFT": "草稿", "SUBMITTED": "待审核", "APPROVED": "已通过",
                        "REJECTED": "已驳回", "TIMEOUT": "超时未审"},
    "competition_award": ["特等奖", "一等奖", "二等奖", "三等奖", "优秀奖"],
    "paper_status": ["已见刊", "已录用", "拟投稿"],
    "patent_status": ["已授权", "已受理"],
    "team_rank_factor": {"1": 1.0, "2": 0.7, "3": 0.5},
    "author_order_factor": {"1": 1.0, "2": 0.6, "3": 0.4}
  }
}
```

### 4. 加分规则

`GET /api/meta/bonus-rules`

按类别分组，前端选择「级别」时可以提示这个级别值多少分。

```json
{
  "code": 0,
  "data": {
    "COMPETITION": [
      {"id": 1, "category": "COMPETITION", "level": "国家级A类",
       "base_score": 100.0, "max_score": 100.0, "note": "国家级重点赛事，最高认定"}
    ],
    "PAPER": [
      {"id": 6, "category": "PAPER", "level": "A类",
       "base_score": 100.0, "max_score": 100.0, "note": "SCI / SSCI 等高水平期刊"}
    ]
  }
}
```

---

## 三、登录（3 个）

### 5. 登录

`POST /api/auth/login`

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| username | string | 是 | 学号 / 工号 |
| password | string | 是 | 密码 |

```json
{
  "code": 0,
  "message": "登录成功",
  "data": {
    "token": "e1c6452a3d614ed29a3655c97371b0c9",
    "user": {"username": "2023010101", "real_name": "黄俊键", "role": "STUDENT",
             "role_label": "学生", "student_no": "2023010101", "class_name": null}
  }
}
```

失败：`401` 账号或密码不正确；`403` 账号停用。

### 6. 当前用户

`GET /api/auth/me`

请求头带 `X-Token`，刷新页面后用它确认登录状态。

```json
{"code":0,"data":{"id":1,"username":"2023010101","real_name":"黄俊键","role":"STUDENT","role_label":"学生","student_no":"2023010101","class_name":null}}
```

### 7. 退出登录

`POST /api/auth/logout`

请求头带 `X-Token`，服务端把 token 清空。

```json
{"code":0,"message":"已退出登录","data":null}
```

---

## 四、学生（4 个）

### 8. 学生列表

`GET /api/students`

| 参数 | 必填 | 说明 |
|---|---|---|
| class_name | 否 | 班级，如 `工商管理 2301` |
| major | 否 | 专业 |
| keyword | 否 | 姓名或学号模糊搜索 |
| only_participated | 否 | 传 `1` 只看已提交材料的学生 |
| page / page_size | 否 | 分页 |

```json
{
  "code": 0,
  "data": {
    "list": [
      {"student_no": "2023010102", "name": "张明阳", "major": "工商管理",
       "class_name": "工商管理 2301", "counselor": "张老师", "gpa": 4.77,
       "gpa_score": 95.4, "total": 94.75, "rank": 1, "has_counselor": true}
    ],
    "total": 15, "page": 1, "page_size": 20, "pages": 1,
    "from_snapshot": false
  }
}
```

### 9. 学生详情

`GET /api/students/{student_no}`

返回成绩、学院内名次、专业内名次、保研线、差距、材料数量。

```json
{
  "code": 0,
  "data": {
    "student_no": "2023010101", "name": "黄俊键", "major": "工商管理",
    "class_name": "工商管理 2301", "counselor": "张老师",
    "gpa": 4.62, "gpa_score": 92.4, "comp_score": 88.0, "paper_score": 86.0,
    "total": 91.6, "rank": 14, "rank_total": 15,
    "major_rank": 6, "major_total": 6,
    "quota_line": 92.55, "gap_to_line": 0.95, "from_snapshot": false,
    "counts": {"total": 6, "draft": 1, "submitted": 1, "approved": 3,
               "rejected": 1, "timeout": 0},
    "rule": {"version": "V1.1", "gpa_weight": 85, "comp_weight": 8, "paper_weight": 7}
  }
}
```

`404`：学号不存在。

### 10. 成绩构成

`GET /api/students/{student_no}/scores`

```json
{
  "code": 0,
  "data": {
    "student_no": "2023010101", "name": "黄俊键", "gpa": 4.62, "total": 91.6,
    "modules": [
      {"module": "绩点折算", "key": "gpa", "weight": 85, "score": 92.4,
       "weighted": 78.54, "source": "教务系统成绩库"},
      {"module": "竞赛折算", "key": "comp", "weight": 8, "score": 88.0,
       "weighted": 7.04, "source": "学科竞赛认定"},
      {"module": "论文折算", "key": "paper", "weight": 7, "score": 86.0,
       "weighted": 6.02, "source": "论文检索证明"}
    ],
    "rule_version": "V1.1"
  }
}
```

### 11. 数据状态总览

`GET /api/students/{student_no}/overview`

学生首页卡片：各状态数量、被驳回材料（含剩余天数）、待审核、需确认的重复项、冻结倒计时、撤回剩余次数、未读通知。

```json
{
  "code": 0,
  "data": {
    "student_no": "2023010101",
    "term": {"name": "2027 届推免", "status": "OPEN", "status_label": "填报中",
             "deadline_at": "2026-11-28 17:30", "freeze_at": "2026-11-30 18:00",
             "publish_at": "2026-12-02 18:00",
             "deadline_countdown": {"days": 2, "hours": 21, "minutes": 3, "seconds": 18, "expired": false},
             "freeze_countdown": {"days": 4, "hours": 21, "minutes": 33, "seconds": 18, "expired": false}},
    "counts": {"total": 6, "draft": 1, "submitted": 1, "approved": 3,
               "rejected": 1, "timeout": 0},
    "rejected": [{"id": 49, "material_no": "M20261049",
                  "title": "一种便于采样的人工湿地装置",
                  "reject_reason": "专利证书权属人为企业，非本人，不符合认定口径。",
                  "reject_deadline": "2026-11-28 20:24", "remaining_days": 2}],
    "pending": [{"id": 46, "material_no": "M20261046",
                 "title": "全国大学生市场调查与分析大赛",
                 "submitted_at": "2026-11-25 20:24:05"}],
    "needs_confirm": [{"id": 50, "material_no": "M20261050",
                       "title": "全国大学生会计技能大赛",
                       "dup_note": "与已通过的《全国大学生会计技能大赛》疑似重复，请确认后提交"}],
    "can_edit": true,
    "withdraw_used": 0, "withdraw_remaining": 3,
    "unread_notifications": 1
  }
}
```

---

## 五、材料（10 个）

### 12. 材料列表

`GET /api/materials`

| 参数 | 必填 | 说明 |
|---|---|---|
| student_no | 否 | 学号 |
| status | 否 | 材料状态 |
| type | 否 | 材料类型 |
| class_name | 否 | 班级 |
| keyword | 否 | 名称模糊搜索 |
| page / page_size | 否 | 分页 |

```json
{
  "code": 0,
  "data": {
    "list": [{
      "id": 46, "material_no": "M20261046", "student_no": "2023010101",
      "student_name": "黄俊键", "class_name": "工商管理 2301",
      "type": "COMPETITION", "type_label": "竞赛",
      "title": "全国大学生市场调查与分析大赛", "level": "国家级B类", "award": "一等奖",
      "award_date": "2026-10-20", "team_rank": 2, "score": 0,
      "status": "SUBMITTED", "status_label": "待审核",
      "review_timeout": false, "can_edit": false, "can_submit": false, "can_withdraw": true
    }],
    "total": 1, "page": 1, "page_size": 20, "pages": 1
  }
}
```

### 13. 材料详情

`GET /api/materials/{id}`

在列表字段基础上增加 `files` 和 `student`。

```json
{
  "code": 0,
  "data": {
    "id": 46, "title": "全国大学生市场调查与分析大赛", "status": "SUBMITTED",
    "files": [{"id": 12, "filename": "竞赛证书.pdf", "size": 655360}],
    "student": {"name": "黄俊键", "class_name": "工商管理 2301", "major": "工商管理"}
  }
}
```

### 14. 新增材料

`POST /api/materials`

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| student_no | string | 是 | 学号 |
| type | string | 是 | 材料类型 |
| title | string | 是 | 材料名称 |
| level | string | 竞赛/论文/专利/大创必填 | 级别，必须在加分目录里 |
| award | string | 竞赛必填 | 获奖等级；论文可填「已见刊」 |
| award_date | string | 竞赛/论文必填 | `YYYY-MM-DD` |
| team_rank | int | 否 | 竞赛本人排名 1-4，4 表示第 4 位及以后 |
| author_order | int | 否 | 论文作者排序 1-4 |
| gpa_value | float | 绩点必填 | 0-5 之间 |

```json
{
  "student_no": "2023010101",
  "type": "COMPETITION",
  "title": "全国大学生数学建模竞赛",
  "level": "省级A类",
  "award": "一等奖",
  "award_date": "2026-09-15",
  "team_rank": 2
}
```

返回新材料的完整对象（同详情），`status` 为 `DRAFT`。

```json
{"code":0,"message":"已保存为草稿","data":{"id":52,"material_no":"M20261125052","status":"DRAFT","dup_flag":0}}
```

常见失败：

- `403` 已过截止 / 已冻结
- `400` 级别不在目录、日期格式错、团队排名超范围
- `404` 学号不存在

### 15. 修改材料

`PUT /api/materials/{id}`

只能改 `DRAFT` / `REJECTED`。只传要改的字段即可。

```json
{"title": "全国大学生数学建模竞赛（省一）", "team_rank": 1}
```

```json
{"code":0,"message":"修改已保存","data":{"id":52,"title":"全国大学生数学建模竞赛（省一）","status":"DRAFT"}}
```

`409`：待审核状态不能改，请先撤回。

### 16. 删除草稿

`DELETE /api/materials/{id}`

只有草稿能删。

```json
{"code":0,"message":"草稿已删除","data":null}
```

`409`：已提交的材料不能删，请先撤回。

### 17. 提交审核

`POST /api/materials/{id}/submit`

无请求体。提交前会检查：

1. 是否在填报时间内、是否已冻结；
2. 绩点材料是否上传附件；
3. 疑似重复是否已确认；
4. 被驳回的材料是否还在重填截止前。

```json
{"code":0,"message":"已提交，等待辅导员审核","data":{"id":52,"status":"SUBMITTED","submitted_at":"2026-11-25 20:30:00"}}
```

失败示例：

```json
{"code":400,"message":"绩点材料必须上传佐证附件（成绩单截图或教务系统导出件）","data":null}
{"code":409,"message":"该材料疑似重复：与已有材料《…》疑似重复，请确认。请先调用确认重复接口，或删除后重新填写","data":null}
```

### 18. 撤回

`POST /api/materials/{id}/withdraw`

待审核状态下撤回，默认上限 3 次（`WITHDRAW_LIMIT`）。

```json
{"code":0,"message":"已撤回，可继续修改","data":{"id":52,"status":"DRAFT","withdraw_count":1}}
```

`429`：撤回次数已用完；`403`：已冻结。

### 19. 确认重复

`POST /api/materials/{id}/confirm-duplicate`

学生确认「确实要重复录入」后，`dup_confirmed=1`，才能提交。

```json
{"code":0,"message":"已确认重复，可以提交","data":null}
```

### 20. 上传附件

`POST /api/materials/{id}/files`

两种传法：

**真实文件**（推荐）：`multipart/form-data`，字段名 `file`，支持 pdf / jpg / jpeg / png，最大 10MB。

**只登记文件信息**（纯接口联调）：

```json
{"filename": "成绩单.pdf", "size": 1024}
```

```json
{"code":0,"message":"上传成功","data":{"id":16,"filename":"成绩单.pdf","size":1024,"download_url":"/api/materials/files/16/download"}}
```

### 21. 下载附件

`GET /api/materials/files/{file_id}/download`

返回文件二进制流（`Content-Disposition: attachment`），不是 JSON。

---

## 六、审核（6 个）

### 22. 待办列表

`GET /api/review/todos`

| 参数 | 必填 | 说明 |
|---|---|---|
| class_name | 否 | 只看某个班 |
| status | 否 | 默认 `SUBMITTED`，也可查 `APPROVED` / `REJECTED` / `TIMEOUT` |
| only_timeout | 否 | 传 `1` 只看审核超时的 |
| page / page_size | 否 | 分页 |

```json
{
  "code": 0,
  "data": {
    "list": [{
      "id": 46, "material_no": "M20261046", "student_no": "2023010101",
      "student_name": "黄俊键", "class_name": "工商管理 2301",
      "type": "COMPETITION", "type_label": "竞赛",
      "title": "全国大学生市场调查与分析大赛", "level": "国家级B类", "award": "一等奖",
      "team_rank": 2, "status": "SUBMITTED", "status_label": "待审核",
      "submitted_at": "2026-11-25 20:24:05",
      "review_timeout": false, "duplicate": false,
      "files": [{"id": 12, "filename": "竞赛证书.pdf", "size": 655360}]
    }],
    "total": 1, "page": 1, "page_size": 20, "pages": 1,
    "review_timeout_hours": 48
  }
}
```

### 23. 审核进度

`GET /api/review/summary`

```json
{
  "code": 0,
  "data": {
    "term": {"status": "OPEN", "status_label": "填报中",
             "freeze_at": "2026-11-30 18:00",
             "freeze_countdown": {"days": 4, "hours": 21, "minutes": 33, "seconds": 18, "expired": false},
             "can_review": true},
    "counts": {"pending": 3, "approved": 45, "rejected": 2, "timeout": 0, "draft": 1},
    "escalated": 0,
    "duplicates": 0,
    "classes": [{"class_name": "工商管理 2301", "total": 18, "pending": 1, "reviewed": 17}],
    "review_timeout_hours": 48
  }
}
```

### 24. 审核通过

`POST /api/review/materials/{id}/approve`

| 参数 | 必填 | 说明 |
|---|---|---|
| reviewer | 否 | 审核人，默认取登录用户 / 演示用户 |
| remark | 否 | 备注 |
| score | 否 | 手工认定分（0-100）；不传就按规则自动算 |

```json
{"code":0,"message":"审核通过","data":{"id":46,"status":"APPROVED","score":64.0,"reviewer":"张老师"}}
```

通过后：状态变 `APPROVED`、得分计入排名、绩点材料会更新学生档案、给学生发通知。

`403`：已冻结；`409`：不是待审核状态。

### 25. 驳回

`POST /api/review/materials/{id}/reject`

| 参数 | 必填 | 说明 |
|---|---|---|
| reason | 是 | 驳回原因，学生端原样展示 |
| reviewer | 否 | 审核人 |

```json
{"reason": "证书编号无法核验，请补充原件照片", "reviewer": "张老师"}
```

```json
{"code":0,"message":"已驳回并通知学生","data":{"id":46,"status":"REJECTED","reject_reason":"证书编号无法核验，请补充原件照片","reject_deadline":"2026-11-28 20:30"}}
```

### 26. 辅导员代改

`POST /api/review/materials/{id}/edit`

只能改待审核材料，可改字段：`title`、`level`、`award`、`award_date`、`team_rank`、`author_order`。

```json
{"level": "国家级B类", "team_rank": 3, "remark": "按证书更正团队排名"}
```

```json
{"code":0,"message":"代改已保存，请继续审核","data":{"id":46,"level":"国家级B类","team_rank":3}}
```

### 27. 辅导员确认重复

`POST /api/review/materials/{id}/confirm-duplicate`

处理论文作者冲突、同一竞赛重复申报。确认后仍要正常走通过 / 驳回。

```json
{"code":0,"message":"已记录重复确认","data":null}
```

---

## 七、榜单（2 个）

### 28. 榜单

`GET /api/ranking`

| 参数 | 必填 | 说明 |
|---|---|---|
| class_name | 否 | 只看某个班 |
| major | 否 | 只看某个专业 |
| student_no | 否 | 传了会额外返回 `mine` |
| page / page_size | 否 | 分页 |

```json
{
  "code": 0,
  "data": {
    "list": [
      {"rank": 1, "student_no": "2023010102", "name": "张明阳", "major": "工商管理",
       "class_name": "工商管理 2301", "gpa": 4.77, "gpa_score": 95.4,
       "comp_score": 92.0, "paper_score": 90.0, "total": 94.75,
       "is_me": false, "above_line": true}
    ],
    "total": 15, "page": 1, "page_size": 20, "pages": 1,
    "published": false,
    "status": "OPEN", "status_label": "填报中",
    "published_at": null,
    "quota": 10, "quota_line": 92.55,
    "mine": {"rank": 14, "total": 91.6, "quota_line": 92.55,
             "gap": 0.95, "above_line": false, "total_students": 15}
  }
}
```

> `published: true` 表示读的是发布快照，名次不会再变；`false` 是实时预估榜。

### 29. 导出 CSV

`GET /api/ranking/export.csv?class_name=工商管理 2301`

返回 `text/csv`，带 UTF-8 BOM（Excel 打开不乱码），单元格已做公式注入转义。

```
名次,学号,姓名,专业,班级,绩点,绩点折算,竞赛折算,论文折算,综合成绩
1,2023010102,张明阳,工商管理,工商管理 2301,4.77,95.4,92.0,90.0,94.75
```

---

## 八、更正申请（4 个）

### 30. 提交更正

`POST /api/corrections`

| 参数 | 必填 | 说明 |
|---|---|---|
| student_no | 是 | 学号 |
| material_id | 是 | 已通过材料的 id |
| reason | 是 | 更正原因 |

```json
{"code":0,"message":"更正申请已提交","data":{"id":1,"status":"PENDING"}}
```

### 31. 更正列表

`GET /api/corrections?status=PENDING&student_no=2023010101`

```json
{
  "code": 0,
  "data": {
    "list": [{"id": 1, "student_no": "2023010103", "student_name": "王宇轩",
              "class_name": "工商管理 2301", "material_id": 3,
              "material_no": "M20261003", "material_title": "企业ESG表现与融资约束研究",
              "type": "PAPER", "type_label": "论文",
              "reason": "论文作者排序填错，本人应为第二作者，申请更正后重新审核。",
              "status": "PENDING", "handler": null, "reply": null,
              "handled_at": null, "created_at": "2026-11-25 20:24:05"}],
    "total": 1, "page": 1, "page_size": 20, "pages": 1
  }
}
```

### 32. 同意更正

`POST /api/corrections/{id}/approve`

| 参数 | 必填 | 说明 |
|---|---|---|
| handler | 否 | 处理人 |
| reply | 否 | 回复，默认「同意更正，请修改后重新提交审核」 |

```json
{"code":0,"message":"已同意，材料退回草稿","data":{"id":1,"status":"APPROVED"}}
```

同意后材料变回 `DRAFT`、得分清零，学生改完必须重新提交审核。

### 33. 拒绝更正

`POST /api/corrections/{id}/reject`

| 参数 | 必填 | 说明 |
|---|---|---|
| reply | 是 | 拒绝理由 |
| handler | 否 | 处理人 |

```json
{"code":0,"message":"已拒绝并通知学生","data":{"id":1,"status":"REJECTED"}}
```

---

## 九、通知（3 个）

### 34. 通知列表

`GET /api/notifications?student_no=2023010101&unread_only=1`

| 参数 | 必填 | 说明 |
|---|---|---|
| student_no | 是 | 学号 |
| unread_only | 否 | 传 `1` 只看未读 |

```json
{
  "code": 0,
  "data": {
    "list": [{"id": 7, "student_no": "2023010101", "type": "REJECT",
              "title": "材料被驳回",
              "content": "《一种便于采样的人工湿地装置》被驳回：专利证书权属人为企业，非本人，不符合认定口径。",
              "is_read": false, "created_at": "2026-11-25 20:24:05"}],
    "unread_count": 1
  }
}
```

### 35. 标记已读

`POST /api/notifications/{id}/read`

```json
{"code":0,"message":"已读","data":{"id":7,"is_read":true}}
```

### 36. 全部已读

`POST /api/notifications/read-all`

```json
{"student_no": "2023010101"}
```

```json
{"code":0,"message":"全部标记为已读","data":{"student_no":"2023010101","unread_count":0}}
```

---

## 十、批量导入（2 个）

### 37. 导入预检

`POST /api/imports/materials/check`

只检查、不写库。一次最多 500 行。

```json
{
  "rows": [
    {"student_no": "2023010101", "type": "COMPETITION", "title": "全国大学生数学建模竞赛",
     "level": "省级A类", "award": "一等奖", "award_date": "2026-09-15", "team_rank": 1}
  ]
}
```

```json
{
  "code": 0,
  "data": {
    "total_rows": 4, "valid_rows": 1, "duplicate_rows": 1, "error_rows": 2,
    "results": [
      {"row": 1, "status": "ok", "message": "可以导入", "data": {"...": "..."},
       "duplicate_material_no": null},
      {"row": 2, "status": "duplicate", "message": "与本批次第 1 行完全重复",
       "data": {"...": "..."}, "duplicate_material_no": "第 1 行"},
      {"row": 3, "status": "error", "message": "学号 9999999999 不存在",
       "data": {"...": "..."}, "duplicate_material_no": null},
      {"row": 4, "status": "error", "message": "级别「X类」不在 论文 认定目录中",
       "data": {"...": "..."}, "duplicate_material_no": null}
    ]
  }
}
```

### 38. 正式导入

`POST /api/imports/materials`

| 参数 | 类型 | 必填 | 说明 |
|---|---|---|---|
| rows | array | 是 | 同预检 |
| skip_duplicates | bool | 否 | 默认 `true`，重复行跳过 |
| submit | bool | 否 | 默认 `false` 存草稿；`true` 直接提交审核 |

```json
{
  "code": 0,
  "message": "导入完成",
  "data": {"total_rows": 4, "inserted": 1, "skipped": 1, "failed": 2, "status": "DRAFT"}
}
```

---

## 十一、管理员（13 个）

### 39. 调整批次

`PUT /api/admin/term`

| 参数 | 必填 | 说明 |
|---|---|---|
| deadline_at | 否 | 填报截止 |
| freeze_at | 否 | 冻结时间 |
| auto_publish_at | 否 | 自动发布时间 |
| quota | 否 | 保研名额 |
| expected_students | 否 | 应参与人数 |

校验：`deadline_at <= freeze_at <= auto_publish_at`，冻结时间必须晚于当前时间。

```json
{"deadline_at": "2026-11-28 17:30", "freeze_at": "2026-11-30 18:00",
 "auto_publish_at": "2026-12-02 18:00", "quota": 10, "expected_students": 18}
```

```json
{"code":0,"message":"批次设置已更新","data":{"deadline_at":"2026-11-28 17:30","freeze_at":"2026-11-30 18:00","auto_publish_at":"2026-12-02 18:00","quota":10,"expected_students":18}}
```

### 40. 冻结

`POST /api/admin/freeze`

不传参数表示「立即冻结」；传 `{"freeze_at": "2026-11-30 18:00"}` 表示改到指定时间（到点自动执行）。

```json
{"code":0,"message":"已冻结，未审核材料已置为超时未审","data":{"status":"FROZEN","status_label":"已冻结","freeze_at":"2026-11-25 20:30","timeout_count":3}}
```

### 41. 发布榜单

`POST /api/admin/publish`

必须已冻结。发布后生成快照、给学生发通知。

```json
{"code":0,"message":"榜单已发布，学生可查看正式名次","data":{"snapshot_id":1,"version_no":1,"published_at":"2026-11-25 20:31:00","published_by":"李管理员","student_count":15}}
```

`409`：未冻结 / 已发布。

### 42. 管理看板

`GET /api/admin/dashboard`

```json
{
  "code": 0,
  "data": {
    "term": {"name": "2027 届推免", "status": "OPEN", "status_label": "填报中",
             "freeze_countdown": {"days": 4, "hours": 21, "minutes": 33, "seconds": 18, "expired": false},
             "publish_countdown": {"days": 6, "hours": 21, "minutes": 33, "seconds": 18, "expired": false}},
    "coverage": {"participant_count": 15, "expected_students": 18,
                 "rate": 83.3, "from_snapshot": false},
    "review": {"pending": 3, "approved": 45, "rejected": 2, "timeout": 0,
               "escalated": 0, "timeout_hours": 48},
    "duplicates": [],
    "escalated": [],
    "no_counselor_classes": [
      {"class_name": "信息管理 2301", "student_count": 2},
      {"class_name": "信息管理 2302", "student_count": 2}
    ],
    "snapshot_count": 0
  }
}
```

### 43. 快照列表

`GET /api/admin/snapshots`

```json
{"code":0,"data":[{"id":1,"term_id":1,"version_no":1,"published_at":"2026-11-25 20:31:00","published_by":"李管理员","auto_published":0,"student_count":15}]}
```

### 44. 快照详情

`GET /api/admin/snapshots/{id}`

返回发布时的完整榜单 `rows`（字段同 `/api/ranking` 的列表项）。

### 45. 班级列表

`GET /api/admin/classes`

```json
{
  "code": 0,
  "data": [{"class_name": "工商管理 2301", "counselor": "张老师",
            "student_count": 3, "pending": 1, "approved": 8, "rejected": 1,
            "has_counselor": true}]
}
```

`has_counselor: false` 即「无辅导员班级告警」。

### 46. 辅导员移交

`POST /api/admin/classes/transfer`

```json
{"class_name": "工商管理 2301", "new_counselor": "李老师"}
```

```json
{"code":0,"message":"辅导员已移交","data":{"class_name":"工商管理 2301","new_counselor":"李老师"}}
```

### 47. 调整权重

`PUT /api/admin/rule`

| 参数 | 必填 | 说明 |
|---|---|---|
| gpa_weight | 是 | 绩点权重 |
| comp_weight | 是 | 竞赛权重 |
| paper_weight | 是 | 论文权重 |

三项非负且合计必须为 100。旧版本自动归档，榜单实时重算（已发布的快照不受影响）。

```json
{"gpa_weight": 85, "comp_weight": 8, "paper_weight": 7}
```

```json
{"code":0,"message":"权重已更新，榜单会实时重算","data":{"version":"V1.2","gpa_weight":85,"comp_weight":8,"paper_weight":7}}
```

### 48. 权重历史

`GET /api/admin/rule/history`

```json
{"code":0,"data":[{"id":2,"term_id":1,"version":"V1.2","gpa_weight":85,"comp_weight":8,"paper_weight":7,"status":"EFFECTIVE","created_at":"2026-11-25 20:32:00"}]}
```

### 49. 审计日志

`GET /api/admin/logs?operator=张老师&action=审核`

| 参数 | 必填 | 说明 |
|---|---|---|
| operator | 否 | 操作人模糊匹配 |
| action | 否 | 动作模糊匹配 |
| page / page_size | 否 | 分页 |

```json
{
  "code": 0,
  "data": {
    "list": [{"id": 12, "operator": "张老师", "role": "COUNSELOR",
              "action": "审核通过", "target": "材料 M20261046",
              "detail": "得分 64.0；备注：证书核验无误", "ip": null,
              "created_at": "2026-11-25 20:30:00"}],
    "total": 5, "page": 1, "page_size": 20, "pages": 1
  }
}
```

### 50. 加分目录

`GET /api/admin/bonus-rules`

返回全部规则（含 id），用于管理页表格。

### 51. 修改加分规则

`PUT /api/admin/bonus-rules/{id}`

```json
{"base_score": 90, "max_score": 100}
```

```json
{"code":0,"message":"加分规则已更新","data":{"id":3,"category":"COMPETITION","level":"省级A类","base_score":90,"max_score":100}}
```

---

## 十二、状态码与常见问题

| HTTP | 含义 | 常见原因 |
|---|---|---|
| 200 | 成功 | — |
| 400 | 参数错误 | 缺字段、日期格式不对、级别不存在、驳回没写原因 |
| 401 | 未登录 | 没带 `X-Token`、token 失效或登录密码错 |
| 403 | 无权限 / 已关闭 | 角色不符、访问他人数据、冻结后提交 |
| 404 | 不存在 | 学号、材料、快照不存在 |
| 405 | 方法不对 | 把 POST 写成了 GET |
| 409 | 状态冲突 | 待审核材料被修改、重复提交、重复发布 |
| 413 | 文件过大 | 附件超过 10MB |
| 429 | 次数超限 | 撤回超过 3 次 |
| 500 | 服务端错误 | 看后端控制台日志 |

### 为什么调接口提示 `no such table`

还没建库。执行一次：

```bash
py -3.11 seed.py
```

### 为什么提交材料一直 403

批次已过填报截止或已冻结。演示数据把截止设成「运行当天 + 3 天」，放久了就会过期。改 `seed.py` 里的 `deadline` 变量后重跑，或者用管理员接口 `PUT /api/admin/term` 把时间往后调。

### 冻结和发布是什么关系

必须先冻结（`FROZEN`）才能发布（`PUBLISHED`）。冻结会把还在待审核的材料置为 `TIMEOUT`，这些材料不计分；发布时把当前排名存成快照，之后改权重、补材料都不影响已发布的榜单。
