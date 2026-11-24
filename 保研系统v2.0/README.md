# 保研评估系统 V2.0 · 后端接口

按《保研排名与 AI 提升方案平台 产品需求文档》V2.0 实现，把 `baoyan-prototype` 里 8 个静态页面
（成绩、排名、材料填报、材料审核、规则配置、申诉处理、数据导入）需要的数据做成 **纯 JSON 接口**。

- 技术栈：Python 3.9+ / Flask 3 / SQLite（内置，不用装数据库）/ flask-cors
- 只输出 JSON，不含任何前端页面
- 已开启跨域，本地静态 HTML 可直接 `fetch`
- 代码按模块拆分，每个函数都有中文注释

## 一、快速启动

```bash
# 1. 进目录
cd 保研系统-V2.0-API

# 2. 安装依赖（只有两个包）
pip install -r requirements.txt

# 3. 建表 + 写演示数据（126 名学生、38 条材料、6 张申诉单）
python seed.py

# 4. 启动，默认 http://127.0.0.1:5000
python app.py
```

Windows 也可以直接双击 `run.bat`。

启动后先访问 <http://127.0.0.1:5000/api/health>，看到
`{"code":0,"data":{"service":"baoyan-api","database":"ok"}}` 就说明服务正常。

## 二、演示账号

| 角色 | 账号 | 密码 |
|---|---|---|
| 学生（黄俊键） | `2023010101` | `123456` |
| 学生（陈琪） | `2023010202` | `123456` |
| 辅导员 | `T2001` | `123456` |
| 管理员 | `A1001` | `123456` |

演示模式（`config.py` 里 `DEMO_MODE = True`）下，写接口不强制登录，方便直接对接静态页。
上线时把它设为 `False`，再给需要保护的路由加上 `@login_required(["ADMIN"])` 即可。

## 三、目录说明

```
保研系统-V2.0-API/
├── app.py                 应用入口：创建 Flask、开跨域、注册路由、统一错误
├── config.py              配置：数据库路径、端口、演示模式
├── db.py                  SQLite 连接、建表、查询辅助
├── business.py            业务计算：综合成绩、排名、倒计时、日志
├── schema.sql             11 张表的结构
├── seed.py                演示数据
├── api/
│   ├── common.py          统一返回格式、参数读取、登录装饰器
│   ├── auth.py            登录 / 退出 / 当前用户
│   ├── meta.py            健康检查、批次信息、首页概览
│   ├── students.py        学生详情、成绩明细、进度、AI 建议、排名榜
│   ├── materials.py       材料增删改查、提交、附件上传
│   ├── review.py          辅导员审核列表、通过、驳回
│   ├── rules.py           权重、加分表、名额与截止、操作日志
│   ├── appeals.py         申诉提交与终审
│   └── imports.py         CSV 预检与入库
├── docs/
│   ├── API.md             接口文档清单（42 个接口，含入参和返回示例）
│   └── frontend-api.js    前端 fetch 封装 + 页面接入示例
└── tests/test_api.py      24 项自动化测试
```

## 四、核心口径

- 综合成绩 = 绩点折算 × 权重 + 竞赛折算 × 权重 + 论文折算 × 权重，**实时计算，不落库**，改权重后榜单立刻变化。
- 排名只统计 `confirmed = 1`（已确认参与）的学生；综合成绩相同时依次比绩点、竞赛、论文折算。
- 保研线取第 `quota` 名学生的综合成绩；演示数据里是第 12 名 = 92.18 分。
- 学生黄俊键：91.60 分、第 14/126 名、距保研线 0.58 分，和原型完全一致。
- 截止时间在 `seed.py` 里设为“当前时间 + 3 天”，否则原型里 2026-11-06 的日期早就过了，没法演示填报。

## 五、测试

```bash
python -m unittest tests.test_api -v
```

测试会复制一份数据库到临时文件，不会污染 `instance/baoyan.db`。

## 六、部署前要改的

1. `config.py` 的 `DEMO_MODE` 改成 `False`，登录接口签发令牌，写接口带 `X-Token`
2. `app.py` 里 `CORS(origins="*")` 改成实际前端域名
3. `app.run(debug=True)` 改成 `debug=False`，用 gunicorn / waitress 起服务
4. SQLite 换 MySQL / PostgreSQL（本项目 SQL 较标准，改动量不大）

## 七、和静态页面的关系

静态 HTML 不用改结构，只要把页面里写死的数据换成 `fetch` 调用。
`docs/frontend-api.js` 里已经写好封装，粘贴到页面底部即可，具体用法见文件末尾的四个示例
（成绩页、排名榜、材料填报、材料审核）。
