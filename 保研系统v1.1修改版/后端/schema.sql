-- ============================================================
-- 保研评估系统 V1.1 · 数据库结构（SQLite）
--
-- 对应 PRD「11.3 V1.1 数据可信闭环」：
--   学生提交材料 -> 辅导员审核 -> 冻结 -> 发布正式榜单
--
-- 说明：
--   1. 表名、字段名全部小写下划线，注释写清中文含义
--   2. 想重置数据：先删 instance/baoyan.db，再执行 python seed.py
--   3. 所有时间都存字符串，格式 "2026-11-25 18:00" 或带秒
--      这样 SQLite 里直接比较大小就是比较时间，简单可靠
-- ============================================================

-- 每次重建都先删旧表，避免重复执行报错
DROP TABLE IF EXISTS material_file;
DROP TABLE IF EXISTS material;
DROP TABLE IF EXISTS correction;
DROP TABLE IF EXISTS notification;
DROP TABLE IF EXISTS snapshot;
DROP TABLE IF EXISTS student;
DROP TABLE IF EXISTS bonus_rule;
DROP TABLE IF EXISTS rule_version;
DROP TABLE IF EXISTS term;
DROP TABLE IF EXISTS operation_log;
DROP TABLE IF EXISTS app_user;

-- ------------------------------------------------------------
-- 1. 账号表：登录用
--    演示账号密码统一 123456，库里只存哈希，不存明文
-- ------------------------------------------------------------
CREATE TABLE app_user (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT    NOT NULL UNIQUE,   -- 登录账号：学号 / 工号
    password_hash TEXT    NOT NULL,          -- 密码哈希
    real_name     TEXT    NOT NULL,          -- 姓名
    role          TEXT    NOT NULL,          -- STUDENT 学生 / COUNSELOR 辅导员 / ADMIN 管理员
    student_no    TEXT,                      -- 学生账号对应的学号；其他角色为空
    class_name    TEXT,                      -- 辅导员所带班级；管理员为空
    token         TEXT,                      -- 登录后生成的令牌（本项目用最简单的 token 方案）
    status        INTEGER NOT NULL DEFAULT 1,-- 1 正常 / 0 停用
    created_at    TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 2. 批次表：一条记录代表一届保研
--    V1.1 新增两个关键时间：冻结时间 freeze_at、自动发布时间 auto_publish_at
-- ------------------------------------------------------------
CREATE TABLE term (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    year              TEXT    NOT NULL,          -- 2026-2027
    name              TEXT    NOT NULL,          -- 2027 届推免
    college           TEXT    NOT NULL,          -- 管理学院
    grade             TEXT    NOT NULL,          -- 2024 级
    deadline_at       TEXT    NOT NULL,          -- 学生填报截止：2026-11-28 17:30
    freeze_at         TEXT    NOT NULL,          -- 冻结时间：到点后学生不能改、辅导员不能审
    auto_publish_at   TEXT    NOT NULL,          -- 自动发布时间：到点系统自动出榜
    quota             INTEGER NOT NULL DEFAULT 12,   -- 保研名额
    expected_students INTEGER NOT NULL DEFAULT 0,    -- 应参与人数（用于算覆盖率）
    status            TEXT    NOT NULL DEFAULT 'OPEN', -- OPEN 填报中 / FROZEN 已冻结 / PUBLISHED 已发布
    published_at      TEXT,                      -- 实际发布时间
    published_by      TEXT,                      -- 发布人（或“系统自动发布”）
    created_at        TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 3. 权重版本表：综合成绩 = 绩点×85% + 竞赛×8% + 论文×7%
--    每次管理员改权重就新增一条，旧的置为 ARCHIVED，历史可追溯
-- ------------------------------------------------------------
CREATE TABLE rule_version (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    term_id     INTEGER NOT NULL,
    version     TEXT    NOT NULL,             -- V1.0 / V1.1 ...
    gpa_weight  REAL    NOT NULL,             -- 绩点权重，85 表示 85%
    comp_weight REAL    NOT NULL,             -- 竞赛权重
    paper_weight REAL   NOT NULL,             -- 论文权重
    status      TEXT    NOT NULL DEFAULT 'EFFECTIVE', -- EFFECTIVE 生效 / ARCHIVED 已归档
    created_at  TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 4. 加分规则表：每个“级别”对应一个基础分
--    竞赛再乘获奖等级系数、团队排名系数；论文乘作者排序系数
-- ------------------------------------------------------------
CREATE TABLE bonus_rule (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    category   TEXT    NOT NULL,   -- COMPETITION 竞赛 / PAPER 论文 / PATENT 专利 / PROJECT 大创
    level      TEXT    NOT NULL,   -- 国家级A类、省级A类、B类、实用新型……
    base_score REAL    NOT NULL,   -- 基础分（满分 100 制）
    max_score  REAL    NOT NULL DEFAULT 100, -- 该类合计封顶
    note       TEXT,               -- 说明，前端下拉框可以显示
    UNIQUE (category, level)
);

-- ------------------------------------------------------------
-- 5. 学生表
--    gpa 存 5 分制原始绩点；折算分 = gpa / 5 × 100，实时算不落库
--    counselor 存辅导员姓名，用于“无辅导员班级告警”和班级移交
-- ------------------------------------------------------------
CREATE TABLE student (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no TEXT    NOT NULL UNIQUE,   -- 学号
    name       TEXT    NOT NULL,          -- 姓名
    major      TEXT    NOT NULL,          -- 专业
    class_name TEXT    NOT NULL,          -- 班级
    counselor  TEXT,                      -- 辅导员姓名，空表示还没分配
    gpa        REAL,                      -- 绩点，5 分制
    created_at TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 6. 材料表：一条记录 = 一项申报（绩点证明 / 竞赛 / 论文 / 专利 / 大创）
--
--    状态流转（V1.1 的核心）：
--      DRAFT 草稿 --提交--> SUBMITTED 待审核
--      SUBMITTED --通过--> APPROVED 已通过（计入排名）
--      SUBMITTED --驳回--> REJECTED 已驳回（可在截止前改完重提）
--      SUBMITTED --撤回--> DRAFT（有次数上限）
--      SUBMITTED --冻结时仍未审--> TIMEOUT 超时未审（不计分）
--      APPROVED --更正申请通过--> DRAFT（重新走审核）
-- ------------------------------------------------------------
CREATE TABLE material (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    material_no    TEXT    NOT NULL UNIQUE,  -- 材料编号，如 M20261125001
    student_no     TEXT    NOT NULL,         -- 归属学生
    type           TEXT    NOT NULL,         -- GPA / COMPETITION / PAPER / PATENT / PROJECT
    title          TEXT    NOT NULL,         -- 名称（竞赛名 / 论文标题 / 专利名）
    level          TEXT,                     -- 级别（国家级A类 / B类 / 实用新型……）
    award          TEXT,                     -- 获奖等级或状态（一等奖 / 已见刊 / 已授权）
    award_date     TEXT,                     -- 获奖或发表时间 YYYY-MM-DD
    gpa_value      REAL,                     -- 仅 GPA 类型使用：申报的绩点
    team_rank      INTEGER DEFAULT 1,        -- 竞赛：本人是第几位参赛者（1-4，4 表示第 4 位及以后）
    author_order   INTEGER DEFAULT 1,        -- 论文：作者排序（1-4，4 表示第 4 位及以后）
    score          REAL    NOT NULL DEFAULT 0, -- 审核通过时算出的认定得分，排名直接加总
    status         TEXT    NOT NULL DEFAULT 'DRAFT',
    reject_reason  TEXT,                     -- 驳回原因（驳回必填）
    reject_deadline TEXT,                    -- 驳回后最晚重提时间（取驳回期限与冻结时间较早者）
    submitted_at   TEXT,                     -- 提交时间（审核超时从这里起算）
    reviewed_at    TEXT,                     -- 审核时间
    reviewer       TEXT,                     -- 审核人
    remark         TEXT,                     -- 备注 / 代改说明
    withdraw_count INTEGER NOT NULL DEFAULT 0, -- 已撤回次数
    dup_flag       INTEGER NOT NULL DEFAULT 0, -- 1 表示疑似重复，需要学生确认
    dup_confirmed  INTEGER NOT NULL DEFAULT 0, -- 1 表示学生已确认“确实要重复录入”
    dup_note       TEXT,                     -- 重复提示文案
    created_at     TEXT    NOT NULL,
    updated_at     TEXT    NOT NULL
);

CREATE INDEX idx_material_student ON material (student_no);
CREATE INDEX idx_material_status  ON material (status);

-- ------------------------------------------------------------
-- 7. 附件表：一个材料可以传多张证书
--    演示项目只存文件信息，文件本体放 uploads/ 目录
-- ------------------------------------------------------------
CREATE TABLE material_file (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    material_id INTEGER NOT NULL,
    filename    TEXT    NOT NULL,   -- 原始文件名
    size        INTEGER NOT NULL,   -- 字节数
    path        TEXT    NOT NULL,   -- 服务器上的相对路径
    created_at  TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 8. 通知表：驳回、冻结、发布、更正结果都要通知学生
--    is_read 用于“驳回通知已读状态”
-- ------------------------------------------------------------
CREATE TABLE notification (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no TEXT    NOT NULL,
    type       TEXT    NOT NULL,   -- REJECT / FREEZE / PUBLISH / CORRECTION / TIMEOUT
    title      TEXT    NOT NULL,
    content    TEXT    NOT NULL,
    is_read    INTEGER NOT NULL DEFAULT 0,
    created_at TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 9. 更正申请表：已通过的数据发现填错，学生申请更正
--    通过后材料退回草稿，重新走审核
-- ------------------------------------------------------------
CREATE TABLE correction (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_no  TEXT    NOT NULL,
    material_id INTEGER NOT NULL,
    reason      TEXT    NOT NULL,
    status      TEXT    NOT NULL DEFAULT 'PENDING', -- PENDING / APPROVED / REJECTED
    handler     TEXT,
    reply       TEXT,
    handled_at  TEXT,
    created_at  TEXT    NOT NULL
);

-- ------------------------------------------------------------
-- 10. 榜单快照表：发布时把当时的排名整份存成 JSON
--     之后改写权重、补录材料都不会影响已发布的榜单
-- ------------------------------------------------------------
CREATE TABLE snapshot (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    term_id       INTEGER NOT NULL,
    version_no    INTEGER NOT NULL,       -- 第几次出榜：1、2、3……
    published_at  TEXT    NOT NULL,
    published_by  TEXT    NOT NULL,
    auto_published INTEGER NOT NULL DEFAULT 0, -- 1 表示系统自动发布
    rows_json     TEXT    NOT NULL        -- 榜单明细（JSON 字符串）
);

-- ------------------------------------------------------------
-- 11. 操作日志表：只追加，不提供修改/删除接口
-- ------------------------------------------------------------
CREATE TABLE operation_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    operator   TEXT    NOT NULL,   -- 操作人
    role       TEXT,               -- 角色
    action     TEXT    NOT NULL,   -- 动作：提交材料 / 审核通过 / 驳回 / 冻结 / 发布……
    target     TEXT,               -- 操作对象，如 材料 M20261125001
    detail     TEXT,               -- 变更详情（前后值）
    ip         TEXT,               -- 来源 IP
    created_at TEXT    NOT NULL
);
