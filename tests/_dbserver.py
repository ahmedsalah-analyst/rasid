"""Throwaway MySQL / MariaDB server for the test suite.

Starts the server binary with --no-defaults, a fresh temp data directory and a free
port on 127.0.0.1, so no installed service, config file or real database is touched.
Nothing here ever connects anywhere except the server it started itself.

Binaries are looked up in this order:
  MySQL    RASID_MYSQLD,   then mysqld on PATH,   then the default MySQL 8.0 install path
  MariaDB  RASID_MARIADBD, then mariadbd on PATH
"""
from __future__ import annotations

import os
import shutil
import socket
import subprocess
import tempfile
import time
from pathlib import Path

DEFAULT_MYSQLD = r"C:\Program Files\MySQL\MySQL Server 8.0\bin\mysqld.exe"


def find_server(kind: str) -> str | None:
    if kind == "mysql":
        candidates = [os.environ.get("RASID_MYSQLD"), shutil.which("mysqld"), DEFAULT_MYSQLD]
    elif kind == "mariadb":
        candidates = [os.environ.get("RASID_MARIADBD"), shutil.which("mariadbd")]
    else:
        raise ValueError(f"unknown server kind: {kind}")
    for c in candidates:
        if c and Path(c).is_file():
            return c
    return None


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class TempServer:
    """A disposable database server. Use start(), then stop() (always, in a finally)."""

    def __init__(self, kind: str, binary: str):
        self.kind = kind
        self.binary = binary
        self.base = Path(tempfile.mkdtemp(prefix=f"rasid_test_{kind}_"))
        self.datadir = self.base / "data"
        self.port = _free_port()
        self.proc: subprocess.Popen | None = None
        self._log = None
        self.version = ""

    def _initialize(self):
        if self.kind == "mysql":
            cmd = [self.binary, "--no-defaults", "--initialize-insecure", f"--datadir={self.datadir}"]
        else:
            install_db = Path(self.binary).with_name("mariadb-install-db.exe")
            if not install_db.exists():
                install_db = Path(self.binary).with_name("mysql_install_db.exe")
            cmd = [str(install_db), f"--datadir={self.datadir}"]
        subprocess.run(cmd, check=True, capture_output=True, timeout=300)

    def start(self) -> "TempServer":
        import pymysql
        self._initialize()
        self._log = open(self.base / "server.log", "wb")
        args = [self.binary, "--no-defaults", f"--datadir={self.datadir}", f"--port={self.port}",
                "--bind-address=127.0.0.1", "--console"]
        if self.kind == "mysql":
            args.append("--mysqlx=OFF")
        self.proc = subprocess.Popen(args, stdout=self._log, stderr=subprocess.STDOUT)
        deadline = time.time() + 120
        while time.time() < deadline:
            try:
                conn = self.root()
                with conn.cursor() as cur:
                    cur.execute("SELECT VERSION()")
                    self.version = cur.fetchone()[0]
                conn.close()
                return self
            except pymysql.err.OperationalError:
                if self.proc.poll() is not None:
                    raise RuntimeError(f"{self.kind} server exited early; see {self.base / 'server.log'}")
                time.sleep(0.5)
        self.stop()
        raise RuntimeError(f"{self.kind} server did not start within 120 s")

    def root(self):
        import pymysql
        return pymysql.connect(host="127.0.0.1", port=self.port, user="root", password="",
                               autocommit=True, charset="utf8mb4")

    def stop(self):
        if self.proc is not None and self.proc.poll() is None:
            try:
                conn = self.root()
                conn.cursor().execute("SHUTDOWN")
                conn.close()
            except Exception:
                pass
            try:
                self.proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait(timeout=30)
        if self._log:
            self._log.close()
            self._log = None
        shutil.rmtree(self.base, ignore_errors=True)


def run_sql_file(conn, path: Path):
    """Runs a fixture .sql file statement by statement (fixtures contain no triggers)."""
    text = path.read_text(encoding="utf-8")
    lines = [ln for ln in text.splitlines() if not ln.lstrip().startswith("--")]
    with conn.cursor() as cur:
        for stmt in "\n".join(lines).split(";"):
            if stmt.strip():
                cur.execute(stmt)
