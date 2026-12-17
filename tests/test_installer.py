"""R5 — the installed program: access modes, serve's start-up plan, rasid.exe commands and
the parts of the installer that can run without administrator rights.

(Installing real Windows services is checked by hand with the built installer — see
installer/README.md.)
"""
import json
import os
import shutil
import subprocess
from pathlib import Path

import pytest

import access
import backup
import rasid_cli
import serve
import settings
import win_install

REPO = Path(__file__).resolve().parent.parent


@pytest.fixture
def config(monkeypatch):
    """Lets a test set config.json keys; restores the file afterwards."""
    before = settings.CONFIG_FILE.read_text(encoding="utf-8") if settings.CONFIG_FILE.exists() else None

    def write(**values):
        cfg = json.loads(before) if before else {}
        cfg.update(values)
        settings.CONFIG_FILE.write_text(json.dumps(cfg), encoding="utf-8")
    yield write
    if before is None:
        settings.CONFIG_FILE.unlink(missing_ok=True)
    else:
        settings.CONFIG_FILE.write_text(before, encoding="utf-8")


def _openssl():
    for c in (shutil.which("openssl"), r"C:\Program Files\Git\usr\bin\openssl.exe"):
        if c and Path(c).is_file():
            return c
    return None


@pytest.fixture(scope="module")
def tls_pair(tmp_path_factory):
    exe = _openssl()
    if not exe:
        pytest.skip("openssl is not available to make a test certificate")
    d = tmp_path_factory.mktemp("tls")
    subprocess.run([exe, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-keyout", str(d / "key.pem"),
                    "-out", str(d / "cert.pem"), "-days", "2", "-subj", "/CN=localhost"],
                   check=True, capture_output=True, env=dict(os.environ, MSYS_NO_PATHCONV="1"))
    return str(d / "cert.pem"), str(d / "key.pem")


# ── access modes ─────────────────────────────────────────────────────────
def test_access_plans():
    local = access.plan({})
    assert (local["mode"], local["host"], local["port"], local["https"], local["trust_proxy"]) == \
        ("local", "127.0.0.1", 5000, False, False)
    ts = access.plan({"access_mode": "tailscale", "port": 5100})
    assert (ts["host"], ts["port"], ts["https"], ts["tls"], ts["trust_proxy"]) == ("127.0.0.1", 5100, True, False, True)
    cert = access.plan({"access_mode": "certificate", "tls_cert_file": "c.pem", "tls_key_file": "k.pem"})
    assert (cert["host"], cert["port"], cert["tls"], cert["trust_proxy"]) == ("0.0.0.0", 443, True, False)
    assert access.plan({"access_mode": "anything-else"})["mode"] == "local"
    assert access.local_plan({"access_mode": "certificate", "port": 5200})["port"] == 5200
    assert access.url(local) == "http://127.0.0.1:5000/"
    assert access.url(cert).startswith("https://") and access.url(cert).endswith("/")
    assert ":8443/" in access.url(dict(cert, port=8443))


def test_tls_files_are_checked(tmp_path, tls_pair):
    assert "اكتب" in access.check_tls_files("", "")
    assert "مش موجود" in access.check_tls_files(str(tmp_path / "nope.pem"), str(tmp_path / "nope.pem"))
    junk = tmp_path / "junk.pem"
    junk.write_text("not a certificate")
    assert "مش مظبوطين" in access.check_tls_files(str(junk), str(junk))
    assert access.check_tls_files(*tls_pair) is None


def test_broken_certificate_falls_back_to_this_computer(config):
    config(access_mode="certificate", tls_cert_file="C:\\missing\\c.pem", tls_key_file="C:\\missing\\k.pem")
    p = serve._choose_plan()
    assert p["mode"] == "local" and p["host"] == "127.0.0.1" and not p["tls"]


def test_good_certificate_is_used(config, tls_pair):
    config(access_mode="certificate", tls_cert_file=tls_pair[0], tls_key_file=tls_pair[1], https_port=8443)
    p = serve._choose_plan()
    assert p["tls"] and p["port"] == 8443 and p["host"] == "0.0.0.0"


def test_restart_only_inside_the_service(monkeypatch):
    monkeypatch.delenv("RASID_SERVICE", raising=False)
    assert access.request_restart() is False                 # by hand: the admin restarts


def test_public_url_file(config):
    access.publish_url(access.plan({"port": 5123}))
    try:
        assert access.public_url_file().read_text(encoding="utf-8") == "http://127.0.0.1:5123/"
    finally:
        access.public_url_file().unlink(missing_ok=True)


# ── rasid.exe commands ───────────────────────────────────────────────────
def test_cli_version_and_unknown(capsys):
    from version import __version__
    assert rasid_cli.main(["version"]) == 0 and capsys.readouterr().out.strip() == __version__
    assert rasid_cli.main(["no-such-command"]) == 2


def test_cli_open_uses_the_public_address(monkeypatch):
    opened = []
    monkeypatch.setattr("webbrowser.open", opened.append)
    access.publish_url(access.plan({"port": 5321}))
    try:
        assert rasid_cli.main(["open"]) == 0 and opened == ["http://127.0.0.1:5321/"]
    finally:
        access.public_url_file().unlink(missing_ok=True)


def test_service_definition():
    xml = win_install._service_xml(depend_db=True)
    assert "<id>Rasid</id>" in xml and "<arguments>serve</arguments>" in xml
    assert "<depend>RasidDB</depend>" in xml and 'name="RASID_SERVICE" value="1"' in xml
    assert f'value="{settings.DATA_DIR}"' in xml and '<onfailure action="restart"' in xml
    assert "<depend>" not in win_install._service_xml(depend_db=False)


def test_embedded_db_listens_on_this_computer_only():
    ini = win_install._MY_INI.format(datadir="C:/ProgramData/Rasid/mariadb", port=3307)
    assert "bind-address=127.0.0.1" in ini and "port=3307" in ini and "utf8mb4" in ini


def test_start_url_before_and_after_setup(config, monkeypatch):
    config(port=5055)
    monkeypatch.setattr(settings, "setup_done", lambda: False)
    url = win_install.start_url()
    assert url.startswith("http://127.0.0.1:5055/setup/?token=")
    settings.data_path("setup_token").unlink(missing_ok=True)
    monkeypatch.setattr(settings, "setup_done", lambda: True)
    assert win_install.start_url() == "http://127.0.0.1:5055/"


def test_pre_upgrade_takes_a_backup():
    before = {b["name"] for b in backup.list_backups()}
    assert win_install.pre_upgrade() == 0
    new = [b["name"] for b in backup.list_backups() if b["name"] not in before]
    try:
        assert len(new) == 1 and new[0].endswith("-upgrade.sql.gz")
    finally:
        for n in new:
            (backup.backups_dir() / n).unlink()


def test_pre_upgrade_reports_a_failed_backup(monkeypatch):
    def boom(*a, **kw):
        raise RuntimeError("disk full")
    monkeypatch.setattr(backup, "create_backup", boom)
    assert win_install.pre_upgrade() == 2


def test_pre_upgrade_before_setup_has_nothing_to_do(monkeypatch):
    monkeypatch.setattr(settings, "setup_done", lambda: False)
    assert win_install.pre_upgrade() == 0


def test_existing_mariadb_folder_is_never_overwritten(monkeypatch, tmp_path):
    (tmp_path / "mariadb").mkdir()
    (tmp_path / "mariadb" / "ibdata1").write_text("company data")
    monkeypatch.setattr(settings, "DATA_DIR", tmp_path)
    monkeypatch.setattr(settings, "embedded_database", lambda: None)
    with pytest.raises(win_install.InstallError, match="move that folder away"):
        win_install.setup_embedded_db()
    assert (tmp_path / "mariadb" / "ibdata1").read_text() == "company data"


# ── every script parses (a broken file stops the whole page) ─────────────
def test_frontend_scripts_parse():
    node = shutil.which("node")
    if not node:
        pytest.skip("node is not installed")
    files = [p for p in (REPO / "frontend").rglob("*.js") if "vendor" not in p.parts]
    files.append(REPO / "service-worker.js")
    bad = []
    for f in files:
        r = subprocess.run([node, "--check", str(f)], capture_output=True, text=True)
        if r.returncode != 0:
            bad.append(f"{f.relative_to(REPO)}: {r.stderr.strip().splitlines()[-1]}")
    assert not bad, "\n".join(bad)


# ── «طريقة الوصول» في لوحة الأدمن ────────────────────────────────────────
def test_admin_can_change_the_access_mode(app, config, monkeypatch):
    from conftest import login_as
    restarts = []
    monkeypatch.setattr(access, "request_restart", lambda delay=1.5: restarts.append(delay) or True)
    monkeypatch.setenv("RASID_ACCESS_RUNNING", access.signature(access.plan()))
    admin = login_as(app.test_client(), "ax.admin", "admin", reauth=True)
    d = admin.get("/admin/api/access").get_json()
    assert d["success"] and d["mode"] == "local" and d["tailscale_command"].startswith("tailscale funnel --bg ")
    assert d["tls_dir"].endswith("tls") and d["local_url"].startswith("http://127.0.0.1:")
    bad = admin.post("/admin/api/access", json={"mode": "certificate", "tls_cert_file": "C:/no/c.pem",
                                                "tls_key_file": "C:/no/k.pem"})
    assert bad.status_code == 400 and settings.config_value("access_mode", "local") == "local"
    try:
        ok = admin.post("/admin/api/access", json={"mode": "tailscale"}).get_json()
        assert ok["success"] and ok["restarting"] is True and restarts
        assert settings.config_value("access_mode") == "tailscale"
        settings.invalidate()
        assert settings.get("access_mode") == "tailscale"
    finally:
        settings.set("access_mode", "local")


def test_access_mode_is_admin_only(app):
    from conftest import login_as
    viewer = login_as(app.test_client(), "ax.viewer", "viewer")
    assert viewer.get("/admin/api/access").status_code in (401, 403)
    assert viewer.post("/admin/api/access", json={"mode": "tailscale"}).status_code in (401, 403)


# ── أدمن نسي كلمة المرور ──────────────────────────────────────────────────
def test_reset_password_unlocks_and_signs_out(app, monkeypatch, capsys):
    from conftest import login_as, ensure_user
    import db_conn
    from sqlalchemy import text
    uid = ensure_user("rp.admin", "viewer")
    c = login_as(app.test_client(), "rp.admin", "viewer")
    with db_conn.get_engine().begin() as conn:
        conn.execute(text("UPDATE rasid_users SET failed_attempts = 9, locked_until = NOW() + INTERVAL 1 HOUR "
                          "WHERE user_id = :u"), {"u": uid})
    answers = iter(["Fresh-Pass-123!", "Fresh-Pass-123!"])
    monkeypatch.setattr("getpass.getpass", lambda prompt="": next(answers))
    assert rasid_cli.main(["reset-password", "rp.admin", "--admin"]) == 0
    assert c.get("/api/me").status_code == 401                              # الجلسة القديمة اتقفلت
    res = app.test_client().post("/api/login", json={"username": "rp.admin", "password": "Fresh-Pass-123!"})
    assert res.status_code == 200
    with db_conn.get_engine().connect() as conn:
        assert conn.execute(text("SELECT role FROM rasid_users WHERE user_id = :u"), {"u": uid}).scalar() == "admin"


def test_reset_password_refuses_weak_or_unknown(monkeypatch):
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "123")
    assert rasid_cli.main(["reset-password", "rp.admin"]) == 1
    monkeypatch.setattr("getpass.getpass", lambda prompt="": "Fresh-Pass-123!")
    assert rasid_cli.main(["reset-password", "nobody.here"]) == 1
    assert rasid_cli.main(["reset-password"]) == 2
