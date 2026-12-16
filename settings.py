"""
settings.py — where Rasid keeps its configuration.

Two layers:

1. Connection settings, needed before the database can be reached:
   environment variables RASID_DB_HOST / RASID_DB_PORT / RASID_DB_NAME / RASID_DB_USER /
   RASID_DB_PASSWORD take priority, otherwise <data dir>/config.json (written by the
   setup wizard). When neither exists Rasid runs "not configured" and the database
   features stay off until the wizard fills them in.

2. Application settings (branding, lists, report links …): one row per key in the
   rasid_settings table, read through get()/set() with a short in-memory cache.
   Every key has a default below, so an empty table behaves like a fresh install.

The data directory holds everything that changes at run time (config, secret key,
logs, uploads, caches). It is RASID_DATA_DIR, or %ProgramData%/Rasid for the installed
program (rasid.exe), or ./instance next to the code when running from source.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent


def _default_data_dir() -> Path:
    if getattr(sys, "frozen", False):            # the installed rasid.exe
        return Path(os.environ.get("ProgramData") or r"C:\ProgramData") / "Rasid"
    return BASE_DIR / "instance"


DATA_DIR = Path(os.environ.get("RASID_DATA_DIR") or _default_data_dir()).resolve()

SETTINGS_TABLE = "rasid_settings"


def data_path(*parts: str, mkdir: bool = True) -> Path:
    """A path inside the data directory; its parent folder is created when needed."""
    p = DATA_DIR.joinpath(*parts)
    if mkdir:
        p.parent.mkdir(parents=True, exist_ok=True)
    return p


def write_private_file(path: Path, data: str) -> None:
    """Writes atomically (temp file + replace), readable by the current account only where possible."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(data)
        if os.name != "nt":
            os.chmod(tmp, 0o600)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


# ════════════════════════════════════════
#   1) connection settings
# ════════════════════════════════════════
CONFIG_FILE = DATA_DIR / "config.json"


def _read_config_file() -> dict:
    try:
        if CONFIG_FILE.exists():
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8")) or {}
    except Exception as e:
        logger.warning("could not read %s: %s", CONFIG_FILE, e)
    return {}


def db_connection() -> dict | None:
    """{host, port, database, user, password}, or None when Rasid is not configured yet."""
    db = (_read_config_file().get("database") or {})
    env = os.environ
    host = env.get("RASID_DB_HOST") or db.get("host")
    name = env.get("RASID_DB_NAME") or db.get("database")
    if not host or not name:
        return None
    return {
        "host": host,
        "port": int(env.get("RASID_DB_PORT") or db.get("port") or 3306),
        "database": name,
        "user": env.get("RASID_DB_USER") or db.get("user") or "",
        "password": env.get("RASID_DB_PASSWORD") or db.get("password") or "",
    }


def save_db_connection(host: str, port: int, database: str, user: str, password: str) -> None:
    """Stores the connection in config.json (used by the setup wizard)."""
    cfg = _read_config_file()
    cfg["database"] = {"host": host, "port": int(port), "database": database,
                       "user": user, "password": password}
    write_private_file(CONFIG_FILE, json.dumps(cfg, ensure_ascii=False, indent=2))


def update_config(**values) -> None:
    """يحدّث مفاتيح في config.json (setup_done، …) من غير ما يلمس الباقي."""
    cfg = _read_config_file()
    cfg.update(values)
    write_private_file(CONFIG_FILE, json.dumps(cfg, ensure_ascii=False, indent=2))


def config_value(key, default=None):
    return _read_config_file().get(key, default)


def embedded_database() -> dict | None:
    """القاعدة المدمجة اللي المثبّت جهّزها (لو فيه) — المعالج بيعرضها كاختيار."""
    db = _read_config_file().get("embedded_database")
    return db if isinstance(db, dict) and db.get("host") and db.get("database") else None


def setup_done() -> bool:
    """الإعداد خلص؟ (المعالج خلّص، أو الاتصال جاي من متغيرات البيئة = تشغيل مُدار يدوياً)."""
    return bool(_read_config_file().get("setup_done")) or bool(os.environ.get("RASID_DB_HOST"))


# ════════════════════════════════════════
#   2) application settings
# ════════════════════════════════════════
DEFAULTS: dict = {
    # identity shown in the UI, the installed app and exported files
    "brand_name_ar": "راصد",
    "brand_name_en": "Rasid",
    "support_email": "",
    "default_lang": "ar",            # لغة الواجهة لأي حد لسه ما اختارش لغته
    "color_primary": "#1F5FD6",      # buttons, links, export header
    "color_theme": "#0F2A5C",        # status bar of the installed app
    "color_background": "#0D121C",   # splash background of the installed app
    "logo_file": None,               # logo uploaded by the company (file in <data>/branding), or the Rasid icon
    "background_kind": "default",    # "default" (Rasid gradient) | "image" | "video"
    "background_file": None,         # image or video for the sign-in/home background
    "background_poster": None,       # still image shown instead of the video on phones / reduced motion
    # data manager
    "hidden_tables": [],             # never offered to users (e.g. calendar/dimension tables)
    "reference_tables": None,        # None = detect from foreign keys; or an explicit list
    "lookup_overrides": {},          # {"table.column": {"table": ..., "id": ..., "label": ...}} or null to disable
    "audited_tables": [],            # tables whose every change is recorded by triggers (admin's choice)
    # access (setup wizard; the service/installer uses these)
    "access_mode": "local",          # "local" (this PC only) | "tailscale" | "certificate"
    "tls_cert_file": "",             # company certificate (PEM) when access_mode = certificate
    "tls_key_file": "",
    # reports
    "report_links": [],
    # updates (updates.py) — GitHub "latest release" API of Rasid; empty string turns the check off
    "update_check_url": "https://api.github.com/repos/ahmedsalah-analyst/rasid/releases/latest",
    # backups (backup.py)
    "backup_scope": "rasid",         # "rasid" = Rasid's own tables only; "all" = the whole (embedded) database
    "backup_auto": True,             # a copy every 24 hours
    "backup_keep": 14,               # automatic copies kept
}

_CACHE_TTL = 30.0
_cache: dict = {}
_cache_at = 0.0
_lock = threading.Lock()


def _engine():
    import db_conn   # late import: db_conn reads the connection settings from this module
    return db_conn.get_engine()


def _load_all() -> dict:
    global _cache, _cache_at
    with _lock:
        if time.monotonic() - _cache_at < _CACHE_TTL:
            return _cache
        values: dict = {}
        engine = _engine()
        if engine is not None:
            try:
                from sqlalchemy import text
                with engine.connect() as conn:
                    for k, v in conn.execute(text(f"SELECT k, v FROM {SETTINGS_TABLE}")):
                        try:
                            values[k] = json.loads(v) if v is not None else None
                        except (TypeError, ValueError):
                            logger.warning("setting %s is not valid JSON; using the default", k)
            except Exception as e:
                logger.warning("could not read settings (%s); using defaults", e)
                return dict(_cache)   # keep the last good copy, don't cache the failure
        _cache, _cache_at = values, time.monotonic()
        return _cache


def get(key: str):
    if key not in DEFAULTS:
        raise KeyError(f"unknown setting: {key}")
    values = _load_all()
    return values[key] if key in values else DEFAULTS[key]


def get_all() -> dict:
    values = _load_all()
    return {k: (values[k] if k in values else d) for k, d in DEFAULTS.items()}


def set(key: str, value, conn=None) -> None:   # noqa: A001 (module-level API name)
    """Saves one setting. Pass conn to take part in a caller's transaction."""
    if key not in DEFAULTS:
        raise KeyError(f"unknown setting: {key}")
    from sqlalchemy import text
    sql = text(f"INSERT INTO {SETTINGS_TABLE} (k, v) VALUES (:k, :v) "
               "ON DUPLICATE KEY UPDATE v = VALUES(v)")
    params = {"k": key, "v": json.dumps(value, ensure_ascii=False)}
    if conn is not None:
        conn.execute(sql, params)
    else:
        engine = _engine()
        if engine is None:
            raise RuntimeError("Rasid is not connected to a database")
        with engine.begin() as c:
            c.execute(sql, params)
    invalidate()


def invalidate() -> None:
    global _cache_at
    with _lock:
        _cache_at = 0.0


def brand_name(lang: str = "ar") -> str:
    return get("brand_name_ar" if lang == "ar" else "brand_name_en") or DEFAULTS["brand_name_ar"]
