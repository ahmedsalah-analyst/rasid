"""
crm.py — واجهات CRM (عرض فقط): بروفايل العملاء ومقاولين الباطن من الداتا الموجودة.

العملاء  = قيم Owner_Main_Contract المميّزة من «المشاريع» + ربط بـ client_invoice.
المقاولون = «المقاولين» + ربط بـ «جدول مقاولات الباطن».
"""
from flask import Blueprint, request, jsonify, g

import core
import reports
from core import _db, limiter, login_required, db_required, _ce_error

bp_crm = Blueprint("crm", __name__)

_S = reports._json_safe


def _rows(conn, sql, params=None):
    from sqlalchemy import text
    res = conn.execute(text(sql), params or {})
    cols = list(res.keys())
    out = []
    for r in res:
        out.append({c: (None if core.pd.isna(v) else _S(v)) for c, v in zip(cols, r)})
    return out


# ════════════ مقاولون الباطن ════════════
@bp_crm.route("/api/crm/subcontractors")
@limiter.exempt
@login_required
@db_required
def crm_subcontractors():
    """قائمة المقاولين + إحصائية سريعة (عدد مشاريع + إجمالي قيمة العقود)."""
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            data = _rows(conn, """
                SELECT m.`كود المقاول` AS code, m.`اسم المقاول` AS name,
                       m.`تخصص المقاولين` AS spec,
                       COUNT(DISTINCT s.`كود المشروع`) AS projects,
                       COALESCE(SUM(s.`قيمة العقد`), 0) AS contractVal
                FROM `المقاولين` m
                LEFT JOIN `جدول مقاولات الباطن` s
                     ON s.`كود المقاول` = m.`كود المقاول` AND s.`is_deleted` = 0
                GROUP BY m.`كود المقاول`, m.`اسم المقاول`, m.`تخصص المقاولين`
                ORDER BY name
            """)
        return jsonify({"success": True, "items": data}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_crm.route("/api/crm/subcontractor")
@limiter.exempt
@login_required
@db_required
def crm_subcontractor():
    """بروفايل مقاول واحد: header + KPIs + كل بنوده."""
    try:
        code = int(request.args.get("code"))
    except (ValueError, TypeError):
        return _ce_error("كود المقاول مطلوب")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            head = _rows(conn,
                "SELECT `كود المقاول` AS code, `اسم المقاول` AS name, `تخصص المقاولين` AS spec "
                "FROM `المقاولين` WHERE `كود المقاول` = :c", {"c": code})
            if not head:
                return _ce_error("المقاول غير موجود", 404)
            kpi = _rows(conn, """
                SELECT COUNT(DISTINCT `كود المشروع`) AS projects,
                       COUNT(*) AS items,
                       COUNT(DISTINCT `رقم المستخلص`) AS invoices,
                       COALESCE(SUM(`قيمة العقد`), 0) AS contractVal,
                       COALESCE(SUM(`الاجمالي شامل ضريبة القيمة المضافة`), 0) AS totalWithTax,
                       COALESCE(AVG(`نسبة الانجاز`), 0) AS avgProgress
                FROM `جدول مقاولات الباطن`
                WHERE `كود المقاول` = :c AND `is_deleted` = 0
            """, {"c": code})[0]
            rows = _rows(conn, """
                SELECT s.`تاريخ` AS date, s.`رقم المستخلص` AS invoice,
                       p.`اسم المشروع` AS project, act.`النشاط` AS activity,
                       s.`اسم العنصر` AS item, s.`الكمية` AS qty, s.`السعر` AS price,
                       s.`قيمة العقد` AS contractVal, s.`نسبة الانجاز` AS progress,
                       s.`الاجمالي شامل ضريبة القيمة المضافة` AS totalWithTax
                FROM `جدول مقاولات الباطن` s
                LEFT JOIN `المشاريع` p ON p.`كود المشروع` = s.`كود المشروع`
                LEFT JOIN `النشاط` act ON act.`id` = s.`كود النشاط`
                WHERE s.`كود المقاول` = :c AND s.`is_deleted` = 0
                ORDER BY s.`تاريخ` DESC, s.`id` DESC
            """, {"c": code})
        return jsonify({"success": True, "head": head[0], "kpi": kpi, "rows": rows}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


# ════════════ العملاء ════════════
@bp_crm.route("/api/crm/customers")
@limiter.exempt
@login_required
@db_required
def crm_customers():
    """قائمة العملاء (Owner_Main_Contract المميّزة) + عدد مشاريع + إجمالي عقود."""
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            data = _rows(conn, """
                SELECT TRIM(`Owner_Main_Contract`) AS name,
                       COUNT(*) AS projects,
                       COALESCE(SUM(COALESCE(`Total_Contract`, `Contract_Value`, 0)), 0) AS contractVal
                FROM `المشاريع`
                WHERE `is_deleted` = 0
                  AND `Owner_Main_Contract` IS NOT NULL AND TRIM(`Owner_Main_Contract`) <> ''
                GROUP BY TRIM(`Owner_Main_Contract`)
                ORDER BY name
            """)
        return jsonify({"success": True, "items": data}), 200
    except Exception as e:
        return _ce_error(str(e), 500)


@bp_crm.route("/api/crm/customer")
@limiter.exempt
@login_required
@db_required
def crm_customer():
    """بروفايل عميل: KPIs + مشاريعه + مستخلصاته (من client_invoice)."""
    name = (request.args.get("name") or "").strip()
    if not name:
        return _ce_error("اسم العميل مطلوب")
    engine = _db.get_engine()
    if engine is None:
        return _ce_error("لا يوجد اتصال بقاعدة البيانات", 503)
    try:
        with engine.connect() as conn:
            projects = _rows(conn, """
                SELECT `كود المشروع` AS code, `اسم المشروع` AS name, `Status` AS status,
                       `Pzone_Role` AS role, mn.`المنطقة` AS area,
                       COALESCE(`Contract_Value`, 0) AS contractVal,
                       COALESCE(`V.Os_Value`, 0) AS vos,
                       COALESCE(`Total_Contract`, `Contract_Value`, 0) AS totalContract
                FROM `المشاريع`
                LEFT JOIN `المناطق` mn ON mn.`id` = `المشاريع`.`id_Project_Area`
                WHERE `is_deleted` = 0 AND TRIM(`Owner_Main_Contract`) = :n
                ORDER BY `كود المشروع`
            """, {"n": name})
            if not projects:
                return _ce_error("العميل غير موجود", 404)
            role = projects[0].get("role")
            codes = [p["code"] for p in projects if p.get("code") is not None]

            invoices, inv_kpi = [], {"submitted": 0, "underReview": 0, "approved": 0, "collected": 0}
            if codes:
                inv_kpi_rows = _rows(conn, """
                    SELECT COUNT(*) AS submitted,
                           COALESCE(SUM(`إجمالي تحت الاعتماد`), 0) AS underReview,
                           COALESCE(SUM(`إجمالي معتمد`), 0) AS approved,
                           COALESCE(SUM(`تحصيلات الشهر`), 0) AS collected
                    FROM `client_invoice`
                    WHERE `is_deleted` = 0 AND `project_code` IN :codes
                """, {"codes": tuple(codes)})
                if inv_kpi_rows:
                    inv_kpi = inv_kpi_rows[0]
                invoices = _rows(conn, """
                    SELECT ci.`project_code` AS code, p.`اسم المشروع` AS project,
                           ci.`abstract_no` AS abstractNo, ci.`Submitted_Date` AS submitted,
                           COALESCE(ci.`إجمالي تحت الاعتماد`, 0) AS underReview,
                           COALESCE(ci.`إجمالي معتمد`, 0) AS approved,
                           COALESCE(ci.`تحصيلات الشهر`, 0) AS collected
                    FROM `client_invoice` ci
                    LEFT JOIN `المشاريع` p ON p.`كود المشروع` = ci.`project_code`
                    WHERE ci.`is_deleted` = 0 AND ci.`project_code` IN :codes
                    ORDER BY ci.`Submitted_Date` DESC
                """, {"codes": tuple(codes)})

        kpi = {
            "projects": len(projects),
            "contractVal": sum((p.get("totalContract") or 0) for p in projects),
            "vos": sum((p.get("vos") or 0) for p in projects),
            "submitted": inv_kpi.get("submitted", 0),
            "underReview": inv_kpi.get("underReview", 0),
            "approved": inv_kpi.get("approved", 0),
            "collected": inv_kpi.get("collected", 0),
        }
        return jsonify({"success": True, "name": name, "role": role,
                        "kpi": kpi, "projects": projects, "invoices": invoices}), 200
    except Exception as e:
        return _ce_error(str(e), 500)
