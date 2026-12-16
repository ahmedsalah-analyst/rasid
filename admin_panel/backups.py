"""backups.py — النسخ الاحتياطي (للأدمن): قائمة، نسخة دلوقتي، تحميل، استرجاع، مسح،
ونسخ الجداول اللي اتاخدت قبل تفعيل الحذف القابل للاسترجاع (rasid_bak_…)."""
import re

from flask import send_from_directory
from sqlalchemy import text

import backup
import settings
from . import bp_admin
from ._shared import *   # noqa: F401,F403

_TABLE_COPY = re.compile(r"^rasid_bak_[0-9a-f]{8}_\d{14}$")


@bp_admin.route("/api/backups")
@limiter.exempt
@admin_required
def admin_backups_list():
    copies = []
    engine = _db.get_engine()
    if engine is not None:
        with engine.connect() as conn:
            for name, rows, created in conn.execute(text(
                    "SELECT TABLE_NAME, TABLE_ROWS, CREATE_TIME FROM information_schema.TABLES "
                    "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME LIKE 'rasid\\\\_bak\\\\_%' ORDER BY TABLE_NAME DESC")):
                src = conn.execute(text(
                    f"SELECT table_name FROM {_db.AUDIT_TABLE} WHERE operation = 'ALTER' AND error_msg LIKE :m "
                    "ORDER BY id DESC LIMIT 1"), {"m": f"%{name}"}).scalar()
                copies.append({"name": name, "source": src, "rows": int(rows or 0),
                               "created": created.strftime("%d/%m/%Y %H:%M") if created else None})
    return jsonify({"success": True, "backups": backup.list_backups(), "table_copies": copies,
                    "scope": settings.get("backup_scope"), "auto": bool(settings.get("backup_auto")),
                    "keep": settings.get("backup_keep")}), 200


@bp_admin.route("/api/backups", methods=["POST"])
@limiter.limit("6 per minute")
@admin_required
def admin_backups_create():
    try:
        name = backup.create_backup(_db.get_engine())
        logger.info("BACKUP_BY_ADMIN %s by=%s", name, session.get("username"))
        return jsonify({"success": True, "name": name}), 200
    except Exception as e:
        return server_error(e)


@bp_admin.route("/api/backups/download/<name>")
@limiter.limit("20 per minute")
@admin_required
def admin_backups_download(name):
    if not backup.valid_name(name) or not (backup.backups_dir() / name).exists():
        return _admin_error("الملف مش موجود", 404)
    return send_from_directory(backup.backups_dir(), name, as_attachment=True, mimetype="application/gzip")


@bp_admin.route("/api/backups/restore", methods=["POST"])
@limiter.limit("3 per minute")
@admin_required
def admin_backups_restore():
    data = request.get_json(silent=True) or {}
    name = data.get("name") or ""
    if not backup.valid_name(name):
        return _admin_error("اسم ملف غير صالح")
    if data.get("confirm") is not True:
        return jsonify({"success": False, "needs_confirmation": True,
                        "message": "الاسترجاع بيرجّع البيانات لوقت النسخة دي، وأي تغيير بعدها هيضيع. "
                                   "راصد هياخد نسخة من الوضع الحالي الأول عشان تقدر ترجع لو احتجت."}), 409
    try:
        res = backup.restore_backup(_db.get_engine(), name)
        _db.invalidate_table_info()
        settings.invalidate()
        logger.warning("BACKUP_RESTORE %s by=%s", name, session.get("username"))
        return jsonify({"success": True, **res}), 200
    except FileNotFoundError:
        return _admin_error("الملف مش موجود", 404)
    except ValueError as e:
        return _admin_error(str(e))
    except Exception as e:
        return server_error(e)


@bp_admin.route("/api/backups/delete", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
def admin_backups_delete():
    name = (request.get_json(silent=True) or {}).get("name") or ""
    if backup.valid_name(name):
        p = backup.backups_dir() / name
        if p.exists():
            p.unlink()
            return jsonify({"success": True}), 200
    elif _TABLE_COPY.match(name):
        engine = _db.get_engine()
        with engine.connect() as conn:
            exists = conn.execute(text(
                "SELECT COUNT(*) FROM information_schema.TABLES WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = :n"),
                {"n": name}).scalar()
            if exists:
                conn.execute(text(f"DROP TABLE `{name}`"))
                conn.commit()
                logger.info("TABLE_COPY_DROPPED %s by=%s", name, session.get("username"))
                return jsonify({"success": True}), 200
    return _admin_error("مش موجود", 404)


@bp_admin.route("/api/backups/settings", methods=["POST"])
@limiter.limit("20 per minute")
@admin_required
def admin_backups_settings():
    data = request.get_json(silent=True) or {}
    with _db.get_engine().begin() as conn:
        if "auto" in data:
            settings.set("backup_auto", bool(data["auto"]), conn=conn)
        if "keep" in data:
            try:
                keep = int(data["keep"])
            except (TypeError, ValueError):
                return _admin_error("عدد النسخ لازم يكون رقم")
            if not 1 <= keep <= 365:
                return _admin_error("عدد النسخ من 1 لـ 365")
            settings.set("backup_keep", keep, conn=conn)
    return jsonify({"success": True}), 200
