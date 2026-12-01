"""项目配置。

所有配置集中在这里，改端口、改数据库路径只改这一个文件。
新手提示：环境变量可以覆盖默认值，不设置就用括号里的默认值。
"""

import os

# 项目根目录：config.py 所在的位置
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# SQLite 数据库文件。SQLite 不需要安装数据库服务，文件存在就能用
DB_PATH = os.environ.get("DB_PATH", os.path.join(BASE_DIR, "instance", "baoyan.db"))

# 上传附件的保存目录
UPLOAD_DIR = os.environ.get("UPLOAD_DIR", os.path.join(BASE_DIR, "uploads"))

# 服务监听地址。0.0.0.0 表示同一局域网的手机也能访问
HOST = os.environ.get("HOST", "127.0.0.1")
PORT = int(os.environ.get("PORT", "5000"))
DEBUG = os.environ.get("DEBUG", "0") == "1"

# 跨域：* 表示允许任意本地 HTML 页面调用（file:// 或 localhost 都行）
# 上线到公网时建议改成具体域名，例如 ["https://baoyan.example.com"]
CORS_ORIGINS = os.environ.get("CORS_ORIGINS", "*")

# ------------------------------------------------------------
# 业务参数：V1.1 的几条硬规则，集中在这里方便修改
# ------------------------------------------------------------
# 审核超时时间（小时）：提交后超过这个时间没审，标记为“审核超时”，
# 提醒学院管理员代办。演示用 48 小时。
REVIEW_TIMEOUT_HOURS = int(os.environ.get("REVIEW_TIMEOUT_HOURS", "48"))

# 驳回后允许重填的天数：实际截止会取“驳回后 3 天”与“冻结时间”里更早的那个
REJECT_DAYS = int(os.environ.get("REJECT_DAYS", "3"))

# 待审核状态下允许撤回的次数上限
WITHDRAW_LIMIT = int(os.environ.get("WITHDRAW_LIMIT", "3"))

# 兼容旧配置保留的开关。V1.2 起它不再影响鉴权：
# 所有 /api/* 业务接口一律强制校验 X-Token + 角色，匿名请求不会再被放行。
# 保留这个变量只是为了让旧的环境变量写法不报错。
DEMO_MODE = os.environ.get("DEMO_MODE", "0") == "1"
