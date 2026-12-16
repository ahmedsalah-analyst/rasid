"""Guards for the test setup itself: the suite must never leave this machine."""
import socket

import pytest
from sqlalchemy import text

import config
import core
import db_conn

TEST_DB = "rasid_test"


def test_external_connection_is_refused():
    s = socket.socket()
    try:
        with pytest.raises(ConnectionRefusedError, match="only connect to this machine"):
            s.connect(("203.0.113.10", 3306))
    finally:
        s.close()


def test_external_name_lookup_is_refused():
    with pytest.raises(socket.gaierror):
        socket.getaddrinfo("pzsql", 3306)


@pytest.mark.parametrize("host", ["pzsql", "26.1.4.164", "example.com"])
def test_external_host_lookup_or_connect_is_refused(host):
    with pytest.raises((ConnectionRefusedError, socket.gaierror)):
        socket.create_connection((host, 3306), timeout=2)


def test_app_points_at_the_temporary_server(db_server):
    c = db_conn.connection_params()
    assert c["host"] == "127.0.0.1" and c["port"] == db_server.port and c["database"] == TEST_DB


def test_both_engines_reach_the_temporary_database():
    for engine in (db_conn.get_engine(), config.get_engine()):
        with engine.connect() as conn:
            assert conn.execute(text("SELECT DATABASE()")).scalar() == TEST_DB


def test_db_conn_is_the_repo_copy():
    assert db_conn.__file__.replace("\\", "/").rsplit("/", 2)[-2] == core.BASE_DIR.replace("\\", "/").rsplit("/", 1)[-1]


def test_importing_conftest_reuses_the_same_server(db_server):
    import conftest   # بعض الاختبارات بتستورد login_as منه — لازم مايشغّلش سيرفر تاني
    assert conftest.SERVER is db_server
