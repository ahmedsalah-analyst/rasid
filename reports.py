"""
reports.py — بيانات لوحة Cost.

بتتقرا حية من الداتابيز عبر تحديث دوري في الخلفية (كل 20 دقيقة + فوراً بعد أي
Insert/Update/Delete ناجح)، ولو فشل الاتصال بتخدم آخر نسخة (snapshot) محفوظة
محلياً بدل ما الصفحة تقع بالكامل.
"""
import datetime
import decimal
import threading
import time

from flask import Blueprint, jsonify, request

import core
from core import _db, _DB_READY, pd, logger, cache, limiter, login_required

bp_reports = Blueprint("reports", __name__)

_REPORTS_REFRESH_INTERVAL_SECONDS = 20 * 60  # 20 دقيقة
_CACHE_PAYLOAD = "reports:payload"
_CACHE_AT = "reports:cached_at"
_app = None   # مرجع الـFlask app عشان app_context جوّه الـthreads الخلفية


def _json_safe(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if isinstance(value, (pd.Timestamp, datetime.datetime, datetime.date)):
        return value.isoformat()
    return value


def _df_records(df):
    df = df.astype(object).where(pd.notnull(df), None)
    return [{k: _json_safe(v) for k, v in row.items()} for row in df.to_dict(orient="records")]


def _read_active(engine, table, cols=None):
    """يقرا الجدول مع استبعاد الصفوف المحذوفة (soft-delete) — بيضيف WHERE is_deleted=0
    بس لو العمود موجود فعلاً. cols=قائمة أعمدة → يقرا الأعمدة دي بس (تقليل حجم الـpayload).
    (أسماء الجداول/الأعمدة هنا ثوابت موثوقة — مفيش إدخال مستخدم)."""
    where = ""
    try:
        if "is_deleted" in _db.get_table_columns(table):
            where = " WHERE is_deleted = 0"
    except Exception:
        pass
    sel = "*" if not cols else ", ".join(f"`{c}`" for c in cols)
    return pd.read_sql(f"SELECT {sel} FROM `{table}`{where}", engine)


# التحليل النهائي جدول ضخم (42 ألف صف × 16 عمود = ~23 ميجا) — الفرونت بيستخدم 4 أعمدة بس
# (كود المشروع/اجمالي التكلفة/كود تفاصيل التكاليف/تاريخ القيد). نبعتهم بس بدل الكل.
_ANALYSIS_COLS = ["كود المشروع", "اجمالي التكلفة", "كود تفاصيل التكاليف", "تاريخ القيد"]


def _fetch_reports_payload():
    engine = _db.get_engine()
    if engine is None:
        raise RuntimeError("no DB engine")

    projects = _read_active(engine, "المشاريع")
    # "مر من الجدول الزمني" اتشالت من الجدول عشان MySQL بيرفض CURDATE() جوه
    # generated column — بنحسبها هنا بنفس الاسم عشان الفرونت إند ميتغيّرش
    if "Finish_Date_Actual" in projects.columns:
        today = pd.Timestamp(datetime.date.today())
        finish = pd.to_datetime(projects["Finish_Date_Actual"], errors="coerce")
        projects["مر من الجدول الزمني"] = (today - finish).dt.days

    # المنطقة: الاسم بيتجاب بالكود (id_Project_Area) من جدول «المناطق» ويتحط تحت نفس
    # المفتاح Project_Area — عشان بعد ما يتشال عمود النص يفضل الفرونت شايف الاسم.
    try:
        area_df = pd.read_sql("SELECT `id`, `المنطقة` FROM `المناطق`", engine)
        amap = dict(zip(area_df["id"], area_df["المنطقة"]))
        if "id_Project_Area" in projects.columns:
            projects["Project_Area"] = projects["id_Project_Area"].map(amap)
    except Exception as e:
        logger.warning("area name map failed: %s", e)

    return {
        "data":            _df_records(_read_active(engine, "شجرة الحسابات")),
        "التحليل النهائي": _df_records(_read_active(engine, "التحليل النهائي", _ANALYSIS_COLS)),
        "المشاريع":        _df_records(projects),
        "DimDate":         _df_records(_read_active(engine, "dimdate")),
    }


def _refresh_reports_cache(reason="periodic"):
    """يجيب بيانات التقارير الحية ويخزّنها في الكاش (Flask-Caching/FileSystemCache).
    لازم يتنفّذ داخل app context — الـthreads الخلفية بتستخدم _refresh_in_context."""
    if not _DB_READY:
        return False
    try:
        payload = _fetch_reports_payload()
        cached_at = datetime.datetime.now().isoformat()
        cache.set(_CACHE_PAYLOAD, payload)
        cache.set(_CACHE_AT, cached_at)
        logger.info("reports cache refreshed (%s)", reason)
        return True
    except Exception as e:
        logger.warning("reports cache refresh failed (%s): %s", reason, e)
        return False


def _refresh_in_context(reason):
    """نفس التحديث بس بيضمن app context (للـthreads اللي مالهاش سياق)."""
    if _app is None:
        return _refresh_reports_cache(reason)
    with _app.app_context():
        return _refresh_reports_cache(reason)


def _reports_refresh_after_write():
    """بتتنادى في Thread منفصل بعد Insert/Update/Delete ناجح — من غير ما توقّف رد المستخدم."""
    threading.Thread(target=_refresh_in_context, args=("after-write",), daemon=True).start()
    # كاش المطابقة (pvt_بالقيد) بيعتمد على مركز التكلفة/تحليل التكاليف — نبطّله كمان بعد أي كتابة
    try:
        import reconcile
        reconcile.invalidate("data-entry-write")
    except Exception:
        pass


def _reports_refresh_loop():
    _refresh_in_context("startup")  # أول نسخة جاهزة من بداية تشغيل السيرفر
    while True:
        time.sleep(_REPORTS_REFRESH_INTERVAL_SECONDS)
        _refresh_in_context("periodic")


def start_reports_jobs(app):
    global _app
    _app = app
    threading.Thread(target=_reports_refresh_loop, daemon=True).start()


def _get_cached_reports():
    """يرجّع (payload, cached_at) من الكاش، وإلا (None, None)."""
    return cache.get(_CACHE_PAYLOAD), cache.get(_CACHE_AT)


def _reports_is_stale(cached_at_iso):
    """لو آخر تحديث ناجح أقدم من ضعف فترة التحديث الدوري، نعتبرها قديمة."""
    if not cached_at_iso:
        return True
    try:
        cached_dt = datetime.datetime.fromisoformat(cached_at_iso)
        return (datetime.datetime.now() - cached_dt).total_seconds() > (_REPORTS_REFRESH_INTERVAL_SECONDS * 2)
    except Exception:
        return True


@bp_reports.route("/api/reports/dashboard-data")
@limiter.exempt
@login_required
def reports_dashboard_data():
    payload, cached_at = _get_cached_reports()
    if payload is not None:
        return jsonify({
            "success": True, "cached": True, "cached_at": cached_at,
            "stale": _reports_is_stale(cached_at), "payload": payload,
        })

    # مفيش أي نسخة خالص لسّه — نجرّب استعلام حي كحل أخير
    if not _DB_READY:
        return jsonify({"success": False, "message": "DB module not ready"}), 503
    if _refresh_reports_cache("on-demand"):
        payload, cached_at = _get_cached_reports()
        return jsonify({
            "success": True, "cached": False, "cached_at": cached_at,
            "stale": False, "payload": payload,
        })
    return jsonify({"success": False, "message": "تعذّر تحميل التقارير ومفيش نسخة محفوظة لسّه"}), 503


# ── إحصائيات الصفحة الرئيسية (للأدمن فقط) — KPI strip + آخر نشاط ──
@bp_reports.route("/api/home-stats")
@limiter.exempt
@login_required
def home_stats():
    from flask import session
    from sqlalchemy import text
    if session.get("permissions") != "admin":
        return jsonify({"success": False, "message": "admin only"}), 403
    engine = _db.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "no db"}), 503

    def _scalar(conn, sql):
        try:
            return conn.execute(text(sql)).scalar() or 0
        except Exception:
            return 0

    try:
        with engine.connect() as conn:
            proj     = _scalar(conn, "SELECT COUNT(*) FROM `المشاريع` WHERE `is_deleted`=0")
            active   = _scalar(conn, "SELECT COUNT(*) FROM `المشاريع` WHERE `is_deleted`=0 AND `Status` <> 'Finished'")
            contract = _scalar(conn, "SELECT COALESCE(SUM(COALESCE(`Total_Contract`,`Contract_Value`,0)),0) FROM `المشاريع` WHERE `is_deleted`=0")
            customers= _scalar(conn, "SELECT COUNT(DISTINCT TRIM(`Owner_Main_Contract`)) FROM `المشاريع` WHERE `is_deleted`=0 AND `Owner_Main_Contract` IS NOT NULL AND TRIM(`Owner_Main_Contract`)<>''")
            subs     = _scalar(conn, "SELECT COUNT(*) FROM `المقاولين`")
            under    = _scalar(conn, "SELECT COALESCE(SUM(`إجمالي تحت الاعتماد`),0) FROM `client_invoice` WHERE `is_deleted`=0")
            recent = []
            try:
                for r in conn.execute(text(
                    "SELECT operation, table_name, changed_by, changed_at FROM audit_log "
                    "WHERE source='app' AND operation<>'UNDO' ORDER BY id DESC LIMIT 6")):
                    recent.append({"op": r[0], "table": r[1], "by": r[2],
                                   "at": core.fmt_dt(r[3])})
            except Exception:
                pass
        return jsonify({"success": True,
                        "stats": {"projects": int(proj), "active": int(active),
                                  "contract": float(contract), "customers": int(customers),
                                  "subs": int(subs), "underReview": float(under)},
                        "recent": recent}), 200
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500


# ── بيانات تقرير مستخلصات العملاء (من client_invoice + المشاريع) ──
@bp_reports.route("/api/customer-invoices")
@limiter.exempt
@login_required
def customer_invoices():
    from sqlalchemy import text
    engine = _db.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "no db"}), 503
    try:
        with engine.connect() as conn:
            res = conn.execute(text("""
                SELECT ci.`project_code` AS code, ci.`abstract_no` AS abstractNo,
                       ci.`Submitted_Date` AS submitted,
                       p.`اسم المشروع` AS name, mn.`المنطقة` AS area,
                       ci.`سابق تحت الاعتماد` AS p_prev, ci.`حالي تحت الاعتماد` AS p_curr,
                       ci.`إجمالي تحت الاعتماد` AS p_total, ci.`صافي الاستقطاعات تحت الاعتماد` AS p_ded,
                       ci.`سابق بعد الاستقطاعات تحت الاعتماد` AS p_prevnet,
                       ci.`حالي بعد الاستقطاعات تحت الاعتماد` AS p_net,
                       ci.`إجمالي بعد الاستقطاعات تحت الاعتماد` AS p_totnet,
                       ci.`سابق معتمد` AS a_prev, ci.`حالي معتمد` AS a_curr,
                       ci.`إجمالي معتمد` AS a_total, ci.`صافي الاستقطاعات معتمد` AS a_ded,
                       ci.`سابق بعد الاستقطاعات معتمد` AS a_prevnet,
                       ci.`حالي بعد الاستقطاعات معتمد` AS a_net,
                       ci.`إجمالي بعد الاستقطاعات معتمد` AS a_totnet
                FROM `client_invoice` ci
                LEFT JOIN `المشاريع` p ON p.`كود المشروع` = ci.`project_code`
                LEFT JOIN `المناطق` mn ON mn.`id` = p.`id_Project_Area`
                WHERE ci.`is_deleted` = 0
                ORDER BY mn.`المنطقة`, ci.`project_code`, ci.`abstract_no`
            """))
            cols = list(res.keys())
            num = {"p_prev","p_curr","p_total","p_ded","p_prevnet","p_net","p_totnet",
                   "a_prev","a_curr","a_total","a_ded","a_prevnet","a_net","a_totnet"}
            rows = []
            for r in res:
                rec = {}
                for c, v in zip(cols, r):
                    if c in num:
                        rec[c] = float(v) if v is not None and not pd.isna(v) else 0.0
                    elif c == "submitted":
                        rec[c] = None if (v is None or pd.isna(v)) else str(v)[:10]  # YYYY-MM-DD
                    else:
                        rec[c] = None if (v is None or pd.isna(v)) else _json_safe(v)
                rows.append(rec)
        return jsonify({"success": True, "rows": rows}), 200
    except Exception as e:
        return jsonify({"success": False, "message": str(e)}), 500
