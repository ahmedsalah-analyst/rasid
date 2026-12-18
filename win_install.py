"""
win_install.py — the steps the Windows installer asks rasid.exe to run (administrator rights).

    rasid.exe install [--embedded] [--url-file F]   after the files are copied (new install or upgrade)
    rasid.exe pre-upgrade                          before files are replaced: takes a backup
                                                   (exit 2 = the backup failed, the installer asks)
    rasid.exe stop-services                        stops Rasid and its database so files can be replaced
    rasid.exe uninstall                            removes the services and the firewall rule; data stays

What "install" sets up:
  * C:\\ProgramData\\Rasid (the data folder) readable only by SYSTEM, Administrators and the
    LocalService account the services run under — never by ordinary users.
  * Optional embedded MariaDB: its own data folder, listening on 127.0.0.1 only, a service
    "RasidDB" under LocalService, and a database + user for Rasid written to config.json
    (the setup wizard then offers it). An existing MariaDB data folder is never overwritten.
  * The "Rasid" service (WinSW runs rasid.exe serve) under LocalService, restarted on failure.
  * A firewall rule for the HTTPS port, open to the local subnet on domain/private networks
    only (used when the admin picks the company-certificate access mode).
  * The setup token, then waits until Rasid answers and writes the address to open.
"""
from __future__ import annotations

import ctypes
import datetime
import secrets
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
from ctypes import wintypes
from pathlib import Path
from xml.sax.saxutils import escape, quoteattr

import settings

SERVICE = "Rasid"
DB_SERVICE = "RasidDB"
FIREWALL_RULE = "Rasid-HTTPS"
DB_NAME = "rasid"
DB_USER = "rasid"
DB_PORT_FIRST = 3307                       # 3306 is left for a MySQL/MariaDB the company may already run
LOCAL_SERVICE = r"NT AUTHORITY\LocalService"
# SIDs, not names: account names are translated on Arabic or French Windows
SID_SYSTEM, SID_ADMINS, SID_LOCAL_SERVICE = "*S-1-5-18", "*S-1-5-32-544", "*S-1-5-19"
SID_USERS = "*S-1-5-32-545"
_NO_WINDOW = 0x08000000


class InstallError(Exception):
    pass


# ── logging ──────────────────────────────────────────────────────────────
_log_file: Path | None = None


def log(msg: str) -> None:
    line = f"{datetime.datetime.now():%Y-%m-%d %H:%M:%S} {msg}"
    print(line, flush=True)
    if _log_file is not None:
        try:
            with open(_log_file, "a", encoding="utf-8") as f:
                f.write(line + "\n")
        except OSError:
            pass


def _run(args, check=True, timeout=180, secret: str = ""):
    args = [str(a) for a in args]
    shown = " ".join(a.replace(secret, "***") if secret else a for a in args)
    try:
        r = subprocess.run(args, capture_output=True, timeout=timeout, creationflags=_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise InstallError(f"{shown}: {e}") from e
    out = (r.stdout + r.stderr).decode("oem", errors="replace").strip()
    if secret:
        out = out.replace(secret, "***")
    log(f"$ {shown} -> {r.returncode}" + (f"\n    {out}" if out else ""))
    if check and r.returncode != 0:
        raise InstallError(f"{shown} failed ({r.returncode}): {out[:400]}")
    return r


# ── paths ────────────────────────────────────────────────────────────────
def app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


def mariadb_bin() -> Path:
    return app_dir() / "mariadb" / "bin"


def db_data_dir() -> Path:
    return settings.DATA_DIR / "mariadb"


# ── Windows services (status through the service manager API: no localized text to parse) ──
class _SERVICE_STATUS(ctypes.Structure):
    _fields_ = [(n, wintypes.DWORD) for n in ("type", "state", "controls", "win32_exit", "svc_exit",
                                               "checkpoint", "wait_hint")]


STOPPED, RUNNING = 1, 4             # SERVICE_STOPPED / SERVICE_RUNNING


def service_state(name: str) -> int | None:
    """None when the service doesn't exist, otherwise STOPPED / RUNNING / …"""
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    adv.OpenSCManagerW.restype = wintypes.HANDLE
    adv.OpenServiceW.restype = wintypes.HANDLE
    adv.OpenServiceW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.DWORD]
    adv.QueryServiceStatus.argtypes = [wintypes.HANDLE, ctypes.POINTER(_SERVICE_STATUS)]
    adv.CloseServiceHandle.argtypes = [wintypes.HANDLE]
    scm = adv.OpenSCManagerW(None, None, 0x0001)          # SC_MANAGER_CONNECT
    if not scm:
        raise InstallError(f"can't open the service manager (error {ctypes.get_last_error()})")
    try:
        h = adv.OpenServiceW(scm, name, 0x0004)            # SERVICE_QUERY_STATUS
        if not h:
            return None
        try:
            st = _SERVICE_STATUS()
            if not adv.QueryServiceStatus(h, ctypes.byref(st)):
                return None
            return st.state
        finally:
            adv.CloseServiceHandle(h)
    finally:
        adv.CloseServiceHandle(scm)


def _wait_state(name: str, wanted: set, timeout: float) -> int | None:
    end = time.monotonic() + timeout
    state = service_state(name)
    while state not in wanted and time.monotonic() < end:
        time.sleep(1)
        state = service_state(name)
    return state


def stop_service(name: str, timeout: float = 120) -> None:
    state = service_state(name)
    if state in (None, STOPPED):
        return
    _run(["sc.exe", "stop", name], check=False)
    if _wait_state(name, {STOPPED, None}, timeout) not in (STOPPED, None):
        raise InstallError(f"the {name} service did not stop within {int(timeout)} seconds")


def start_service(name: str, timeout: float = 90) -> None:
    if service_state(name) == RUNNING:
        return
    _run(["sc.exe", "start", name], check=False)
    state = _wait_state(name, {RUNNING, STOPPED}, timeout)
    if state != RUNNING:
        raise InstallError(f"the {name} service did not start — see {settings.DATA_DIR / 'logs'}")


def _wait_gone(name: str, timeout: float = 30) -> None:
    end = time.monotonic() + timeout
    while service_state(name) is not None and time.monotonic() < end:
        time.sleep(1)
    if service_state(name) is not None:
        raise InstallError(f"Windows has not removed the old {name} service yet — "
                           "close the Services window and run the installer again")


# ── data folder ──────────────────────────────────────────────────────────
def secure_dir(path: Path, service_access: str = "M") -> None:
    """Only SYSTEM + Administrators (full) and LocalService (modify, or none) — inherited below."""
    path.mkdir(parents=True, exist_ok=True)
    grants = [f"{SID_SYSTEM}:(OI)(CI)F", f"{SID_ADMINS}:(OI)(CI)F"]
    if service_access:
        grants.append(f"{SID_LOCAL_SERVICE}:(OI)(CI){service_access}")
    _run(["icacls", path, "/inheritance:r", "/grant:r", *grants, "/Q"])


def _admin_only_file(path: Path) -> None:
    _run(["icacls", path, "/inheritance:r", "/grant:r", f"{SID_SYSTEM}:F", f"{SID_ADMINS}:F", "/Q"])


def _port_free(port: int) -> bool:
    with socket.socket() as s:
        try:
            s.bind(("127.0.0.1", port))
            return True
        except OSError:
            return False


def _free_port(first: int, count: int = 100) -> int:
    for p in range(first, first + count):
        if _port_free(p):
            return p
    raise InstallError(f"no free port between {first} and {first + count - 1}")


# ── embedded MariaDB ─────────────────────────────────────────────────────
_MY_INI = """[mysqld]
datadir={datadir}
port={port}
bind-address=127.0.0.1
character-set-server=utf8mb4
collation-server=utf8mb4_unicode_ci
max_allowed_packet=64M
innodb_buffer_pool_size=256M
[client]
port={port}
"""


def _register_db_service(datadir: Path) -> None:
    exe = mariadb_bin() / "mariadbd.exe"
    if not exe.exists():
        raise InstallError(f"{exe} is missing — run the installer again with the database option ticked")
    # mariadbd knows it runs as a service when the service name is its last argument
    binpath = f'"{exe}" --defaults-file="{datadir / "my.ini"}" {DB_SERVICE}'
    verb = "create" if service_state(DB_SERVICE) is None else "config"
    _run(["sc.exe", verb, DB_SERVICE, "binPath=", binpath, "start=", "auto",
          "obj=", LOCAL_SERVICE, "password=", "", "DisplayName=", "Rasid database (MariaDB)"])
    _run(["sc.exe", "description", DB_SERVICE, "The database that comes with Rasid (127.0.0.1 only)"],
         check=False)
    _run(["sc.exe", "failure", DB_SERVICE, "reset=", "86400", "actions=",
          "restart/5000/restart/15000/restart/60000"], check=False)


def _wait_db(port: int, password: str, timeout: float = 90):
    import pymysql
    end, last = time.monotonic() + timeout, None
    while time.monotonic() < end:
        try:
            return pymysql.connect(host="127.0.0.1", port=port, user="root", password=password,
                                   connect_timeout=5, autocommit=True)
        except Exception as e:      # noqa: BLE001 — still starting
            last = e
            time.sleep(1.5)
    raise InstallError(f"the embedded database did not answer: {last}")


def setup_embedded_db() -> dict:
    """Creates (first time) or re-registers (upgrade) the embedded database. Returns its connection."""
    datadir = db_data_dir()
    existing = settings.embedded_database()
    if existing and (datadir / "my.ini").exists():
        log(f"embedded database already set up in {datadir} — keeping it")
        _register_db_service(datadir)
        start_service(DB_SERVICE)
        return existing
    if datadir.exists() and any(datadir.iterdir()):
        raise InstallError(f"{datadir} already has files but Rasid has no record of them — "
                           "nothing was changed; move that folder away (don't delete it) and run "
                           "the installer again")
    port = _free_port(DB_PORT_FIRST)
    root_pw = secrets.token_urlsafe(18)
    datadir.parent.mkdir(parents=True, exist_ok=True)
    _run([mariadb_bin() / "mariadb-install-db.exe", f"--datadir={datadir}", f"--port={port}",
          f"--password={root_pw}", "--silent"], secret=root_pw)
    (datadir / "my.ini").write_text(_MY_INI.format(datadir=datadir.as_posix(), port=port), encoding="ascii")
    root_file = settings.DATA_DIR / "mariadb-root.txt"
    root_file.write_text(
        "Embedded database (MariaDB) administrator — keep this safe.\n"
        f"host=127.0.0.1\nport={port}\nuser=root\npassword={root_pw}\n", encoding="utf-8")
    _admin_only_file(root_file)
    _register_db_service(datadir)
    start_service(DB_SERVICE)
    user_pw = secrets.token_urlsafe(18)
    conn = _wait_db(port, root_pw)
    try:
        with conn.cursor() as cur:
            cur.execute(f"CREATE DATABASE IF NOT EXISTS `{DB_NAME}` "
                        "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci")
            for host in ("localhost", "127.0.0.1"):
                cur.execute(f"CREATE USER IF NOT EXISTS '{DB_USER}'@'{host}' IDENTIFIED BY %s", (user_pw,))
                cur.execute(f"GRANT ALL PRIVILEGES ON `{DB_NAME}`.* TO '{DB_USER}'@'{host}'")
    finally:
        conn.close()
    db = {"host": "127.0.0.1", "port": port, "database": DB_NAME, "user": DB_USER, "password": user_pw}
    settings.update_config(embedded_database=db)
    log(f"embedded database ready on 127.0.0.1:{port}")
    return db


# ── the Rasid service (WinSW) ────────────────────────────────────────────
def _service_xml(depend_db: bool) -> str:
    exe, data = app_dir() / "rasid.exe", settings.DATA_DIR
    depend = f"  <depend>{DB_SERVICE}</depend>\n" if depend_db else ""
    return (
        "<service>\n"
        f"  <id>{SERVICE}</id>\n"
        "  <name>Rasid</name>\n"
        "  <description>Rasid — company data manager (web, desktop and phone)</description>\n"
        f"  <executable>{escape(str(exe))}</executable>\n"
        "  <arguments>serve</arguments>\n"
        f"  <workingdirectory>{escape(str(data))}</workingdirectory>\n"
        f"  <env name=\"RASID_DATA_DIR\" value={quoteattr(str(data))}/>\n"
        "  <env name=\"RASID_SERVICE\" value=\"1\"/>\n"
        f"{depend}"
        "  <startmode>Automatic</startmode>\n"
        "  <onfailure action=\"restart\" delay=\"2 sec\"/>\n"
        "  <onfailure action=\"restart\" delay=\"10 sec\"/>\n"
        "  <onfailure action=\"restart\" delay=\"60 sec\"/>\n"
        "  <resetfailure>1 hour</resetfailure>\n"
        "  <stoptimeout>20 sec</stoptimeout>\n"
        f"  <logpath>{escape(str(data / 'logs'))}</logpath>\n"
        "  <log mode=\"roll-by-size\"><sizeThreshold>5120</sizeThreshold><keepFiles>3</keepFiles></log>\n"
        "</service>\n")


def register_app_service(depend_db: bool) -> None:
    wrapper = app_dir() / "service" / "RasidService.exe"
    if not wrapper.exists():
        raise InstallError(f"{wrapper} is missing")
    (wrapper.parent / "RasidService.xml").write_text(_service_xml(depend_db), encoding="utf-8")
    if service_state(SERVICE) is not None:
        stop_service(SERVICE)
        _run([wrapper, "uninstall"], check=False)
        if service_state(SERVICE) is not None:
            _run(["sc.exe", "delete", SERVICE], check=False)
        _wait_gone(SERVICE)
    _run([wrapper, "install"])
    _run(["sc.exe", "config", SERVICE, "obj=", LOCAL_SERVICE, "password=", ""])
    _run(["sc.exe", "failureflag", SERVICE, "1"], check=False)


def firewall_rule(port: int) -> None:
    _run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"], check=False)
    _run(["netsh", "advfirewall", "firewall", "add", "rule", f"name={FIREWALL_RULE}", "dir=in",
          "action=allow", "protocol=TCP", f"localport={port}", "remoteip=localsubnet",
          "profile=domain,private", f"program={app_dir() / 'rasid.exe'}", "enable=yes"])


# ── waiting for Rasid ────────────────────────────────────────────────────
def _probe_url() -> str:
    import access
    p = access.plan()
    if p["tls"] and not access.check_tls_files(p["cert"], p["key"]):
        return f"https://127.0.0.1:{p['port']}/api/version"
    return f"http://127.0.0.1:{access.local_plan()['port']}/api/version"


def wait_until_up(timeout: float = 120) -> None:
    url = _probe_url()
    ctx = ssl.create_default_context()
    ctx.check_hostname, ctx.verify_mode = False, ssl.CERT_NONE     # our own server, by address
    end, last = time.monotonic() + timeout, None
    while time.monotonic() < end:
        try:
            with urllib.request.urlopen(url, timeout=5, context=ctx) as r:
                if r.status == 200:
                    log(f"Rasid answers on {url}")
                    return
        except Exception as e:      # noqa: BLE001 — still starting
            last = e
        if service_state(SERVICE) == STOPPED:
            break
        time.sleep(1.5)
    raise InstallError(f"Rasid did not answer on {url} ({last}) — see {settings.DATA_DIR / 'logs'}")


def start_url() -> str:
    import access
    if settings.setup_done():
        return access.url(access.plan())
    import setup_wizard
    port = access.local_plan()["port"]
    return f"http://127.0.0.1:{port}/setup/?token={setup_wizard.setup_token()}"


# ── commands ─────────────────────────────────────────────────────────────
def install(embedded: bool, url_file: str | None) -> None:
    import access
    log(f"Rasid install: app={app_dir()} data={settings.DATA_DIR} embedded={embedded}")
    secure_dir(settings.DATA_DIR)
    (settings.DATA_DIR / "tls").mkdir(exist_ok=True)
    public = settings.DATA_DIR / "public"            # only the address for the Start-menu shortcut
    public.mkdir(exist_ok=True)
    _run(["icacls", public, "/grant", f"{SID_USERS}:(OI)(CI)RX", "/Q"])
    stop_service(SERVICE)
    if embedded or settings.embedded_database():
        setup_embedded_db()
    cfg = settings._read_config_file()
    if not cfg.get("port"):
        port = access.DEFAULT_PORT if _port_free(access.DEFAULT_PORT) else _free_port(access.DEFAULT_PORT + 1)
        settings.update_config(port=port)
    register_app_service(depend_db=service_state(DB_SERVICE) is not None)
    firewall_rule(int(cfg.get("https_port") or access.DEFAULT_HTTPS_PORT))
    url = start_url()                          # creates the setup token before the service reads it
    start_service(SERVICE)
    wait_until_up()
    if url_file:
        Path(url_file).write_text(url, encoding="utf-8")
    log("Rasid install finished")


def pre_upgrade() -> int:
    """Backup before the files are replaced. 0 = done or nothing to back up, 2 = failed."""
    if not settings.setup_done():
        log("pre-upgrade: Rasid isn't set up yet — nothing to back up")
        return 0
    try:
        import backup
        import db_conn
        engine = db_conn.get_engine()
        if engine is None:
            log("pre-upgrade: no database configured — nothing to back up")
            return 0
        name = backup.create_backup(engine, label="upgrade")
        log(f"pre-upgrade: backup {name} saved in {backup.backups_dir()}")
        return 0
    except Exception as e:      # noqa: BLE001 — reported to the installer
        log(f"pre-upgrade: backup failed: {e}")
        return 2


def stop_services() -> None:
    stop_service(SERVICE)
    stop_service(DB_SERVICE)


def uninstall() -> None:
    log("Rasid uninstall (the data folder is kept)")
    wrapper = app_dir() / "service" / "RasidService.exe"
    for name in (SERVICE, DB_SERVICE):
        if service_state(name) is None:
            continue
        stop_service(name)
        if name == SERVICE and wrapper.exists():
            _run([wrapper, "uninstall"], check=False)
        if service_state(name) is not None:
            _run(["sc.exe", "delete", name], check=False)
    _run(["netsh", "advfirewall", "firewall", "delete", "rule", f"name={FIREWALL_RULE}"], check=False)


def cli(cmd: str, args: list) -> int:
    global _log_file
    try:
        _log_file = settings.data_path("logs", "install.log")
    except OSError:
        _log_file = None
    try:
        if cmd == "install":
            url_file = args[args.index("--url-file") + 1] if "--url-file" in args else None
            install("--embedded" in args, url_file)
        elif cmd == "pre-upgrade":
            return pre_upgrade()
        elif cmd == "stop-services":
            stop_services()
        elif cmd == "uninstall":
            uninstall()
        elif cmd == "setup-url":
            print(start_url())
        else:
            return 2
        return 0
    except InstallError as e:
        log(f"ERROR: {e}")
        return 1
    except Exception as e:      # noqa: BLE001
        log(f"ERROR (unexpected): {e!r}")
        return 1
