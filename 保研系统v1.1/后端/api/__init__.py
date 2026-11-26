"""把 api/ 目录下的所有蓝图注册到 Flask 应用。

每新增一个模块（例如以后加 appeals.py），在这里加一行就行。
"""

from .admin import bp as admin_bp
from .auth import bp as auth_bp
from .corrections import bp as corrections_bp
from .imports import bp as imports_bp
from .materials import bp as materials_bp
from .meta import bp as meta_bp
from .notifications import bp as notifications_bp
from .ranking import bp as ranking_bp
from .review import bp as review_bp
from .students import bp as students_bp

ALL_BLUEPRINTS = (
    meta_bp,
    auth_bp,
    students_bp,
    materials_bp,
    review_bp,
    ranking_bp,
    corrections_bp,
    notifications_bp,
    imports_bp,
    admin_bp,
)


def register_blueprints(app):
    """循环注册，避免 app.py 里写十几行 import。"""
    for blueprint in ALL_BLUEPRINTS:
        app.register_blueprint(blueprint)

    # 兼容别名：正式路径是 POST /api/auth/login，
    # 这里再挂一个 POST /api/login，前端按哪个写都能用。
    from .auth import login as login_view

    app.add_url_rule("/api/login", "login_compat", login_view, methods=["POST"])
