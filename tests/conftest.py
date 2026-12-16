"""
Test isolation: every test run gets its own throwaway database server.

Before the app is imported we start MySQL (or MariaDB) from tests/_dbserver.py on a free
port of 127.0.0.1 with a fresh data directory, load a small made-up company schema
(tests/fixtures/demo_schema.sql), and point every RASID_DB_* variable at it. Importing the
app then creates Rasid's own tables (rasid_*) through migrate.py, exactly like a fresh install. The server and its data are deleted when the run ends.

On top of that, a network guard refuses any socket connection or name lookup that is not
for this machine, so no test can reach a company server even by mistake.

Choose the server with RASID_TEST_DB=mysql (default) or RASID_TEST_DB=mariadb.
Binaries: see tests/_dbserver.py (RASID_MYSQLD / RASID_MARIADBD).
"""
import atexit
import os
import shutil
import socket
import sys
import tempfile
from pathlib import Path

import pytest

_TESTS_DIR = Path(__file__).resolve().parent
_WEB_DIR = _TESTS_DIR.parent
sys.path.insert(0, str(_WEB_DIR))
sys.path.insert(0, str(_TESTS_DIR))

# ── 1) network guard: only this machine ──────────────────────────────────────
_LOCAL_HOSTS = {"127.0.0.1", "::1", "localhost", "0.0.0.0"}
_orig_connect = socket.socket.connect
_orig_connect_ex = socket.socket.connect_ex
_orig_getaddrinfo = socket.getaddrinfo


class ExternalConnectionBlocked(ConnectionRefusedError):
    pass


def _check_addr(address):
    if isinstance(address, tuple) and address and str(address[0]) not in _LOCAL_HOSTS:
        raise ExternalConnectionBlocked(f"tests may only connect to this machine, not {address[0]!r}")


def _guarded_connect(self, address):
    _check_addr(address)
    return _orig_connect(self, address)


def _guarded_connect_ex(self, address):
    _check_addr(address)
    return _orig_connect_ex(self, address)


def _guarded_getaddrinfo(host, *args, **kwargs):
    if host is not None and str(host) not in _LOCAL_HOSTS:
        raise socket.gaierror(f"tests may not resolve external host {host!r}")
    return _orig_getaddrinfo(host, *args, **kwargs)


socket.socket.connect = _guarded_connect
socket.socket.connect_ex = _guarded_connect_ex
socket.getaddrinfo = _guarded_getaddrinfo

# ── 2) throwaway database server ─────────────────────────────────────────────
from _dbserver import TempServer, find_server, run_sql_file  # noqa: E402

TEST_DB = "rasid_test"
APP_USER, APP_PASSWORD = "rasid_app", "Rasid-Test-Pass-1"
_KIND = os.environ.get("RASID_TEST_DB", "mysql").lower()
_binary = find_server(_KIND)
if _binary is None:
    raise pytest.UsageError(
        f"No {_KIND} server binary found for the tests. Install MySQL 8 / MariaDB, "
        f"or set RASID_MYSQLD / RASID_MARIADBD to mysqld.exe / mariadbd.exe.")

SERVER = TempServer(_KIND, _binary).start()
atexit.register(SERVER.stop)   # also covers crashes and Ctrl+C

_root = SERVER.root()
with _root.cursor() as _cur:
    _cur.execute(f"CREATE DATABASE `{TEST_DB}` CHARACTER SET utf8mb4")
    _cur.execute(f"CREATE USER '{APP_USER}'@'%' IDENTIFIED BY '{APP_PASSWORD}'")
    # the app user owns every rasid_* database (e2e creates its own) and nothing else
    _cur.execute(f"GRANT ALL PRIVILEGES ON `rasid\\_%`.* TO '{APP_USER}'@'%'")
    _cur.execute(f"USE `{TEST_DB}`")
run_sql_file(_root, _TESTS_DIR / "fixtures" / "demo_schema.sql")
_root.close()

_DATA_DIR = tempfile.mkdtemp(prefix="rasid_test_data_")   # secret key, logs, config: never the repo
os.environ.update({
    "RASID_DATA_DIR": _DATA_DIR,
    "RASID_DB_HOST": "127.0.0.1",
    "RASID_DB_PORT": str(SERVER.port),
    "RASID_DB_NAME": TEST_DB,
    "RASID_DB_USER": APP_USER,
    "RASID_DB_PASSWORD": APP_PASSWORD,
    "FLASK_HTTPS": "0",
    "FLASK_SECRET_KEY": "rasid-test-secret",          # never write .secret_key into the repo
    "ADMIN_PANEL_PASSWORD": "pz-unit-test-admin-pw",  # never write the admin hash file
    "RATELIMIT_STORAGE_URI": "memory://",
})

import app as app_module   # noqa: E402  (must come after the RASID_DB_* variables above)


def pytest_report_header(config):
    return f"database: temporary {_KIND} {SERVER.version} on 127.0.0.1:{SERVER.port} (deleted after the run)"


def pytest_sessionfinish(session, exitstatus):
    try:
        app_module.core._db.dispose_all_engines()
    except Exception:
        pass
    SERVER.stop()
    # ملف اللوج لسه مفتوح (ويندوز مش بيسمح بمسح ملف مفتوح) — نقفله الأول
    import logging
    for h in list(logging.getLogger().handlers):
        if getattr(h, "baseFilename", "").startswith(_DATA_DIR):
            logging.getLogger().removeHandler(h)
            h.close()
    shutil.rmtree(_DATA_DIR, ignore_errors=True)


@pytest.fixture(scope="session")
def db_server():
    """The temporary server: .port, .root() for a root connection, .kind, .version."""
    return SERVER


@pytest.fixture
def app():
    app_module.app.config.update(TESTING=True)
    return app_module.app


@pytest.fixture(autouse=True)
def _reset_shared_state():
    """يمنع تسرّب rate-limit counters أو ملفات excel محفوظة بين الاختبارات."""
    app_module.limiter.reset()
    app_module._excel_cache.clear()
    yield
    app_module.limiter.reset()
    app_module._excel_cache.clear()


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def auth_client(client):
    """يوزر admin بشكل افتراضي — بيشوف كل الجداول وعنده كل الصلاحيات، عشان
    الاختبارات العامة (اللي مش بتختبر الصلاحيات نفسها) تفضل شغالة زي الأول."""
    with client.session_transaction() as sess:
        sess["username"] = "testuser"
        sess["user_id"] = 1
        sess["name"] = "Test User"
        sess["permissions"] = "admin"
    return client


@pytest.fixture
def viewer_client(client):
    with client.session_transaction() as sess:
        sess["username"] = "testviewer"
        sess["user_id"] = 2
        sess["name"] = "Test Viewer"
        sess["permissions"] = "viewer"
        sess["allowed_tables"] = "products, المنتجات"
    return client


@pytest.fixture
def editor_client(client):
    with client.session_transaction() as sess:
        sess["username"] = "testeditor"
        sess["user_id"] = 3
        sess["name"] = "Test Editor"
        sess["permissions"] = "editor"
        sess["allowed_tables"] = "products, المنتجات"
    return client
