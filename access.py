"""
access.py — how Rasid listens, from the access mode chosen in the setup wizard.

The mode lives in config.json (it is needed before the database is reachable):

    local        this computer only       http://127.0.0.1:5000
    tailscale    through Tailscale        http on 127.0.0.1:5000; Tailscale Serve/Funnel
                                          adds HTTPS in front, so cookies are Secure and
                                          X-Forwarded-For from the local proxy is trusted
    certificate  the company network      https on 0.0.0.0:443 with the company's PEM files

serve.py reads plan() at start-up. When the wizard changes the mode, the installed
service restarts itself (request_restart) so the new address takes effect.
"""
from __future__ import annotations

import os
import socket
import ssl
import threading

import settings

MODES = ("local", "tailscale", "certificate")
DEFAULT_PORT = 5000
DEFAULT_HTTPS_PORT = 443
RESTART_EXIT_CODE = 75          # the Windows service sees a non-zero exit and starts Rasid again


def plan(cfg: dict | None = None) -> dict:
    """{mode, host, port, https, tls, trust_proxy, cert, key} for the current config."""
    cfg = settings._read_config_file() if cfg is None else cfg
    mode = cfg.get("access_mode") if cfg.get("access_mode") in MODES else "local"
    port = int(cfg.get("port") or DEFAULT_PORT)
    if mode == "certificate":
        return {"mode": mode, "host": "0.0.0.0", "port": int(cfg.get("https_port") or DEFAULT_HTTPS_PORT),
                "https": True, "tls": True, "trust_proxy": False,
                "cert": cfg.get("tls_cert_file") or "", "key": cfg.get("tls_key_file") or ""}
    if mode == "tailscale":
        return {"mode": mode, "host": "127.0.0.1", "port": port, "https": True, "tls": False,
                "trust_proxy": True, "cert": "", "key": ""}
    return {"mode": "local", "host": "127.0.0.1", "port": port, "https": False, "tls": False,
            "trust_proxy": False, "cert": "", "key": ""}


def local_plan(cfg: dict | None = None) -> dict:
    """The "this computer only" plan with the configured port (fallback when TLS can't start)."""
    cfg = dict(settings._read_config_file() if cfg is None else cfg)
    cfg["access_mode"] = "local"
    return plan(cfg)


def url(p: dict) -> str:
    """The address to open on the server itself after the mode takes effect."""
    if p["tls"]:
        host = socket.gethostname().lower()
        return f"https://{host}/" if p["port"] == 443 else f"https://{host}:{p['port']}/"
    return f"http://127.0.0.1:{p['port']}/"


def public_url_file():
    """A non-secret copy of the address, readable by every Windows user (the Start-menu shortcut)."""
    return settings.DATA_DIR / "public" / "url.txt"


def publish_url(p: dict) -> None:
    try:
        f = public_url_file()
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(url(p), encoding="utf-8")
    except OSError:
        pass


def check_tls_files(cert: str, key: str) -> str | None:
    """None when the files load as a certificate + key pair, otherwise a message for the admin."""
    if not cert or not key:
        return "اكتب مكان ملف الشهادة والمفتاح"
    for path in (cert, key):
        if not os.path.isfile(path):
            return f"الملف مش موجود: {path}"
        try:
            with open(path, "rb"):
                pass
        except OSError:
            return (f"راصد مش قادر يقرا الملف: {path} — "
                    f"انقل الشهادة والمفتاح لمجلد {settings.data_path('tls', 'x').parent}")
    try:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ctx.load_cert_chain(cert, key)
    except (ssl.SSLError, OSError, ValueError):
        return "الشهادة والمفتاح مش مظبوطين (لازم ملفين PEM، والمفتاح من غير كلمة سر ويخص الشهادة دي)"
    return None


def running_signature() -> str:
    """What the current process is serving, set by serve.py ("" when not run through serve.py)."""
    return os.environ.get("RASID_ACCESS_RUNNING", "")


def signature(p: dict) -> str:
    return f"{p['mode']}|{p['host']}|{p['port']}|{int(p['https'])}|{p['cert']}|{p['key']}"


def tls_dir():
    return settings.DATA_DIR / "tls"


def info(cfg: dict | None = None) -> dict:
    """What the access choice screens show (wizard + admin panel)."""
    cfg = settings._read_config_file() if cfg is None else cfg
    p = plan(cfg)
    local = local_plan(cfg)
    cert_plan = plan(dict(cfg, access_mode="certificate"))
    return {"mode": p["mode"], "port": local["port"], "https_port": cert_plan["port"],
            "tls_cert_file": cfg.get("tls_cert_file") or "", "tls_key_file": cfg.get("tls_key_file") or "",
            "tls_dir": str(tls_dir()), "local_url": url(local), "network_url": url(cert_plan),
            "tailscale_command": f"tailscale funnel --bg {local['port']}",
            "is_service": is_service()}


def save_config(mode: str, cert: str = "", key: str = "") -> None:
    if mode not in MODES:
        raise ValueError(mode)
    settings.update_config(access_mode=mode, tls_cert_file=cert if mode == "certificate" else "",
                           tls_key_file=key if mode == "certificate" else "")


def apply_change() -> dict:
    """After the mode was saved: restart the service when the address changed.
    {restarting, next_url, restart_needed} — restart_needed = run by hand, restart it yourself."""
    new_plan = plan()
    running = running_signature()
    changed = bool(running) and running != signature(new_plan)
    restarting = changed and request_restart()
    return {"restarting": restarting, "next_url": url(new_plan) if restarting else "/",
            "restart_needed": changed and not restarting}


def is_service() -> bool:
    return os.environ.get("RASID_SERVICE") == "1"


def request_restart(delay: float = 1.5) -> bool:
    """Ends the process shortly so the Windows service starts it again with the new settings.
    Only inside the installed service — anywhere else it returns False and the admin restarts."""
    if not is_service():
        return False
    t = threading.Timer(delay, os._exit, (RESTART_EXIT_CODE,))
    t.daemon = True
    t.start()
    return True
