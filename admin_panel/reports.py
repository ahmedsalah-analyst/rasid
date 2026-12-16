"""reports.py — روابط التقارير (للأدمن): إضافة/تعديل/حذف، ومين يشوف كل تقرير."""
import report_links
from . import bp_admin
from ._shared import *   # noqa: F401,F403


@bp_admin.route("/api/reports")
@limiter.exempt
@admin_required
def admin_reports_list():
    from sqlalchemy import text
    users = []
    engine = _db.get_engine()
    if engine is not None:
        with engine.connect() as conn:
            users = [r[0] for r in conn.execute(text("SELECT username FROM rasid_users ORDER BY username"))]
    return jsonify({"success": True, "reports": report_links.all_links(), "users": users,
                    "icons": sorted(report_links.ICONS), "roles": list(report_links.ROLES)}), 200


@bp_admin.route("/api/reports", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
def admin_reports_save():
    data = request.get_json(silent=True) or {}
    existing = data.get("id")
    if existing and not report_links.get(existing):
        return _admin_error("التقرير مش موجود", 404)
    link, err = report_links.validate(data, existing_id=existing)
    if err:
        return _admin_error(err)
    try:
        with _db.get_engine().begin() as conn:
            report_links.save(link, conn=conn)
    except ValueError as e:
        return _admin_error(str(e))
    except Exception as e:
        return server_error(e)
    logger.info("REPORT_SAVED id=%s by=%s", link["id"], session.get("username"))
    return jsonify({"success": True, "report": link}), 200


@bp_admin.route("/api/reports/delete", methods=["POST"])
@limiter.limit("30 per minute")
@admin_required
def admin_reports_delete():
    link_id = (request.get_json(silent=True) or {}).get("id") or ""
    with _db.get_engine().begin() as conn:
        ok = report_links.delete(link_id, conn=conn)
    if not ok:
        return _admin_error("التقرير مش موجود", 404)
    return jsonify({"success": True}), 200
