"""数据库方言适配单元测试：connect_args 必须匹配驱动，否则超时保护失效。"""

from app.database import DB_CONNECTION_TIMEOUT, DB_QUERY_TIMEOUT, build_connect_args


def test_sqlite_args():
    args = build_connect_args("sqlite+aiosqlite:///data/api.db")
    assert args == {"check_same_thread": False, "timeout": DB_CONNECTION_TIMEOUT}


def test_asyncpg_args_use_server_settings():
    args = build_connect_args("postgresql+asyncpg://u:p@db:5432/app")
    assert args["timeout"] == DB_CONNECTION_TIMEOUT
    assert args["command_timeout"] == DB_QUERY_TIMEOUT
    # asyncpg 不认 connect_timeout / options，必须走 server_settings
    assert "connect_timeout" not in args
    assert "options" not in args
    assert args["server_settings"]["statement_timeout"] == str(DB_QUERY_TIMEOUT * 1000)
    assert args["server_settings"]["application_name"] == "api-pilot"


def test_psycopg2_args_use_options():
    args = build_connect_args("postgresql://u:p@db:5432/app")
    assert args["connect_timeout"] == DB_CONNECTION_TIMEOUT
    assert "statement_timeout" in args["options"]


def test_unknown_dialect_returns_empty():
    assert build_connect_args("mysql://u:p@db/app") == {}
