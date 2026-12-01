"""数据库工具的封装。

这一层只做三件事：
    1. 建立连接（每个请求一个连接，请求结束自动关闭）
    2. 提供 query_all / query_one / execute 三个最常用的函数
    3. 提供 init_db() 用于从 schema.sql 建表

为什么要封装？因为 sqlite3 原生写法要自己 commit、自己 close，
每个接口都写一遍很容易漏。封装好之后接口里只关心 SQL 本身。
"""

import os
import sqlite3

from flask import g

import config


def get_db():
    """取当前请求的数据库连接（第一次调用时创建）。"""
    if "db" not in g:
        # 确保 instance 目录存在，否则 sqlite 会报 unable to open database file
        os.makedirs(os.path.dirname(config.DB_PATH), exist_ok=True)
        conn = sqlite3.connect(config.DB_PATH)
        conn.row_factory = sqlite3.Row       # 让查询结果可以按列名取值：row["name"]
        conn.execute("PRAGMA foreign_keys = ON")
        g.db = conn
    return g.db


def close_db(exception=None):
    """请求结束时关闭连接，由 app.teardown_appcontext 调用。"""
    conn = g.pop("db", None)
    if conn is not None:
        conn.close()


def query_all(sql, params=()):
    """查询多行，返回 [dict, dict, ...]，JSON 序列化方便。"""
    rows = get_db().execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def query_one(sql, params=()):
    """查询一行，返回 dict 或 None。"""
    row = get_db().execute(sql, params).fetchone()
    return dict(row) if row else None


def execute(sql, params=()):
    """执行 INSERT / UPDATE / DELETE，自动提交，返回自增 id。"""
    conn = get_db()
    cursor = conn.execute(sql, params)
    conn.commit()
    return cursor.lastrowid


def execute_checked(sql, params=()):
    """执行带条件的 UPDATE，返回受影响行数。

    用于审批这类“先查后改”的场景：把状态判断放进 WHERE，
    只有抢到状态 transfer 的那一次请求会影响 1 行，其他并发请求拿到 0 行。
    """
    conn = get_db()
    cursor = conn.execute(sql, params)
    conn.commit()
    return cursor.rowcount


def init_db():
    """按 schema.sql 建表。seed.py 会调用它。"""
    schema_path = os.path.join(config.BASE_DIR, "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as file:
        sql = file.read()
    conn = get_db()
    conn.executescript(sql)
    conn.commit()


def register(app):
    """把关闭连接的钩子注册到 Flask 应用上。"""
    app.teardown_appcontext(close_db)
