"""
reconcile.py — شاشة «مطابقة القيود».

بتعرض الـview ‏`pvt_بالقيد` (مطابقة مركز التكلفة ↔ التحليل النهائي لكل قيد+مشروع)
مع: فلاتر أعمدة (checklist للنصّي، رقمي للأرقام) + بحث + فرز + ترقيم + فلتر لون.

الأداء/الأمان:
  - كاش في الذاكرة فقط (RAM، صفر قرص) — يروح مع الـrestart، يتحسب تاني.
  - أول تحميل بيتحسب متزامن؛ التحديث بعدها في الخلفية (المستخدم مايستناش).
  - TTL قصير + إبطال يدوي/تلقائي (data_entry بينده invalidate بعد أي كتابة على الجدولين).
  - كل request بيعدّي البوابة (_can_see_reconcile) — الكاش عمره ما بيتخطّى الصلاحية.
"""
import threading
import datetime

from flask import Blueprint, jsonify, request, session
from sqlalchemy import text

from core import _db, _DB_READY, logger, limiter, login_required, is_logged_in, _can_see_reconcile
from core import EXPORT_GREEN, EXPORT_GREEN_TEXT, EXPORT_RED_FILL, EXPORT_RED_TEXT
from core import fmt_date, fmt_dt, set_audit_actor

bp_reconcile = Blueprint("reconcile", __name__)

VIEW = "pvt_بالقيد"
NOTE_TABLE = "ملاحظات_القيود"          # ملاحظة لكل (رقم القيد + كود المشروع)
NOTE_MAXLEN = 5000                      # سقف طول الملاحظة (حماية)
RED_THRESHOLD = 10                       # |الفرق| > 10 ⇒ أحمر (يتفلتر بيه)
CACHE_TTL_SECONDS = 600                  # بعدها يتحسب في الخلفية عند أول طلب

COLS = ["رقم القيد", "كود المشروع", "الحالة", "مدين_المركز", "دائن_المركز",
        "صافي_المركز", "إجمالي_التحليل", "الفرق"]
NUM_COLS = {"رقم القيد", "مدين_المركز", "دائن_المركز", "صافي_المركز", "إجمالي_التحليل", "الفرق"}
TEXT_COLS = {"كود المشروع", "الحالة"}

# ── كاش RAM ──
_lock = threading.Lock()
_state = {"rows": None, "at": None, "data_date": None, "loading": False}


def _note_key(qayd, project):
    """مفتاح موحّد للملاحظة من (رقم القيد، كود المشروع) — مقاوم لاختلاف النوع (float/int/str)."""
    try:
        qk = str(int(round(float(qayd))))
    except (TypeError, ValueError):
        qk = str(qayd).strip()
    return (qk, str(project).strip())


def _load_notes(conn):
    """{(رقم القيد، كود المشروع): ملاحظة} من جدول الملاحظات."""
    notes = {}
    try:
        for qayd, proj, note in conn.execute(text(
                "SELECT `رقم القيد`,`كود المشروع`,`ملاحظة` FROM `" + NOTE_TABLE + "`")):
            notes[_note_key(qayd, proj)] = note or ""
    except Exception as e:
        logger.warning("reconcile load notes failed: %s", e)
    return notes


def _can_edit_notes() -> bool:
    """كتابة/تعديل الملاحظات: admin أو editor فقط (العرض متاح لكل من يرى الشاشة)."""
    return session.get("permissions") in ("admin", "editor")


# ════════════════════════════════════════ الحساب + الكاش ════════════════════════════════════════
def _compute_rows():
    """يقرا الـview كامل ويرجّع (rows, data_date). data_date = أكبر «تاريخ القيد» في البيانات."""
    engine = _db.get_engine()
    if engine is None:
        raise RuntimeError("تعذّر الاتصال بقاعدة البيانات")
    q = ("SELECT `رقم القيد`,`كود المشروع`,`الحالة`,`مدين_المركز`,`دائن_المركز`,"
         "`صافي_المركز`,`إجمالي_التحليل`,`الفرق` FROM `" + VIEW + "`")
    rows = []
    data_date = None
    with engine.connect() as conn:
        notes = _load_notes(conn)
        for r in conn.execute(text(q)):
            d = dict(zip(COLS, r))
            for c in NUM_COLS:
                d[c] = float(d[c]) if d[c] is not None else 0.0
            d["red"] = abs(d["الفرق"]) > RED_THRESHOLD
            d["ملاحظة"] = notes.get(_note_key(d["رقم القيد"], d["كود المشروع"]), "")
            rows.append(d)
        try:
            mx = conn.execute(text("SELECT MAX(`تاريخ القيد`) FROM `تحليل التكاليف` WHERE `is_deleted` = 0")).scalar()
            data_date = fmt_date(mx) if mx is not None else None
        except Exception:
            data_date = None
    return rows, data_date


def _age_seconds(at_iso):
    if not at_iso:
        return None
    try:
        return (datetime.datetime.now() - datetime.datetime.fromisoformat(at_iso)).total_seconds()
    except Exception:
        return None


def _background_refresh():
    """يعيد الحساب في خيط منفصل ويبدّل الكاش (المستخدم مايستناش)."""
    try:
        rows, data_date = _compute_rows()
        at = datetime.datetime.now().isoformat(timespec="seconds")
        with _lock:
            _state["rows"], _state["at"], _state["data_date"], _state["loading"] = rows, at, data_date, False
        logger.info("reconcile cache refreshed rows=%s", len(rows))
    except Exception as e:
        with _lock:
            _state["loading"] = False
        logger.warning("reconcile refresh failed: %s", e)


def _get_rows():
    """يرجّع (rows, at). أول تحميل متزامن؛ لو قديم بيحدّث في الخلفية ويرجّع الحالي."""
    with _lock:
        rows, at, loading = _state["rows"], _state["at"], _state["loading"]
    if rows is None:                         # مفيش كاش لسه ⇒ حساب متزامن
        rows, data_date = _compute_rows()
        at = datetime.datetime.now().isoformat(timespec="seconds")
        with _lock:
            _state["rows"], _state["at"], _state["data_date"] = rows, at, data_date
        return rows, at
    age = _age_seconds(at)
    if not loading and age is not None and age > CACHE_TTL_SECONDS:
        with _lock:
            _state["loading"] = True
        threading.Thread(target=_background_refresh, daemon=True).start()
    return rows, at


def invalidate(reason="write"):
    """إبطال + تحديث خلفي — ينده من data_entry بعد أي كتابة على مركز التكلفة/تحليل التكاليف."""
    with _lock:
        if _state["loading"]:
            return
        _state["loading"] = True
    logger.info("reconcile cache invalidate (%s)", reason)
    threading.Thread(target=_background_refresh, daemon=True).start()


# ════════════════════════════════════════ فلترة/فرز/ترقيم (على الكاش) ════════════════════════════════════════
def _num_ok(val, f):
    op = (f or {}).get("op")
    try:
        v1 = float(f.get("v1")) if f.get("v1") not in (None, "") else None
        v2 = float(f.get("v2")) if f.get("v2") not in (None, "") else None
    except (TypeError, ValueError):
        return True
    if op == "gt":       return v1 is None or val > v1
    if op == "lt":       return v1 is None or val < v1
    if op == "eq":       return v1 is None or val == v1
    if op == "between":  return (v1 is None or val >= v1) and (v2 is None or val <= v2)
    return True


def _apply(rows, body):
    projects = set(str(p) for p in (body.get("projects") or []) if str(p) != "")
    statuses = set(body.get("statuses") or [])
    search = (body.get("search") or "").strip().lower()
    color = body.get("color") or "all"
    num_filters = body.get("numFilters") or {}

    out = []
    for r in rows:
        if projects and str(r["كود المشروع"]) not in projects:
            continue
        if statuses and r["الحالة"] not in statuses:
            continue
        if color == "red" and not r["red"]:
            continue
        ok = True
        for col, f in num_filters.items():
            if col in NUM_COLS and not _num_ok(r.get(col, 0.0), f):
                ok = False
                break
        if not ok:
            continue
        if search:
            hay = (str(r["رقم القيد"]) + " " + str(r["كود المشروع"]) + " " + str(r["الحالة"])).lower()
            if search not in hay:
                continue
        out.append(r)

    sort = body.get("sort") or {}
    col = sort.get("col")
    if col in COLS:
        rev = (sort.get("dir") == "desc")
        if col in NUM_COLS:
            out.sort(key=lambda x: x.get(col, 0.0), reverse=rev)
        else:
            out.sort(key=lambda x: str(x.get(col, "")), reverse=rev)
    return out


# ════════════════════════════════════════ الـEndpoints ════════════════════════════════════════
def _gate():
    """يرجّع (response, code) لو مرفوض، وإلا None."""
    if not is_logged_in():
        return jsonify({"success": False, "message": "غير مسجّل دخول"}), 401
    if not _can_see_reconcile():
        return jsonify({"success": False, "message": "غير مصرّح"}), 403
    if not _DB_READY:
        return jsonify({"success": False, "message": "قاعدة البيانات غير متاحة"}), 503
    return None


@bp_reconcile.route("/api/reconcile/meta")
@limiter.exempt
def reconcile_meta():
    """قيم الـchecklists (المشاريع/الحالات) + عدّادات + آخر تحديث."""
    g = _gate()
    if g:
        return g
    try:
        rows, at = _get_rows()
    except Exception as e:
        logger.warning("reconcile meta failed: %s", e)
        return jsonify({"success": False, "message": "تعذّر قراءة المطابقة: " + str(e)[:200]}), 503
    projects = sorted({str(r["كود المشروع"]) for r in rows})
    statuses = sorted({r["الحالة"] for r in rows if r["الحالة"] is not None})
    red_total = sum(1 for r in rows if r["red"])
    return jsonify({"success": True, "projects": projects, "statuses": statuses,
                    "total": len(rows), "red_total": red_total,
                    "at": fmt_dt(datetime.datetime.fromisoformat(at)) if at else None,
                    "data_date": _state.get("data_date"),
                    "can_edit": _can_edit_notes(),
                    "red_threshold": RED_THRESHOLD}), 200


@bp_reconcile.route("/api/reconcile/query", methods=["POST"])
@limiter.exempt
def reconcile_query():
    """صفوف مفلترة/مفروزة/مرقّمة (كله على الكاش)."""
    g = _gate()
    if g:
        return g
    body = request.get_json(silent=True) or {}
    try:
        rows, at = _get_rows()
    except Exception as e:
        logger.warning("reconcile query failed: %s", e)
        return jsonify({"success": False, "message": "تعذّر قراءة المطابقة: " + str(e)[:200]}), 503
    filtered = _apply(rows, body)
    total = len(filtered)
    try:
        page = max(1, int(body.get("page") or 1))
        page_size = min(500, max(10, int(body.get("pageSize") or 100)))
    except (TypeError, ValueError):
        page, page_size = 1, 100
    start = (page - 1) * page_size
    page_rows = filtered[start:start + page_size]
    return jsonify({"success": True, "rows": page_rows, "total": total,
                    "page": page, "page_size": page_size,
                    "at": fmt_dt(datetime.datetime.fromisoformat(at)) if at else None,
                    "red_threshold": RED_THRESHOLD}), 200


@bp_reconcile.route("/api/reconcile/refresh", methods=["POST"])
@limiter.limit("12 per minute")
def reconcile_refresh():
    """تحديث يدوي — يعيد الحساب في الخلفية ويرجّع فورًا."""
    g = _gate()
    if g:
        return g
    invalidate("manual")
    return jsonify({"success": True, "message": "جارٍ التحديث في الخلفية"}), 200


def _patch_cached_note(qayd, project, note):
    """يحدّث الملاحظة في صفوف الكاش فورًا (من غير إعادة حساب كامل)."""
    key = _note_key(qayd, project)
    with _lock:
        rows = _state.get("rows")
        if not rows:
            return
        for r in rows:
            if _note_key(r["رقم القيد"], r["كود المشروع"]) == key:
                r["ملاحظة"] = note
                break


@bp_reconcile.route("/api/reconcile/note", methods=["POST"])
@limiter.limit("60 per minute")
def reconcile_note():
    """حفظ/تعديل/مسح ملاحظة لقيد (رقم القيد + كود المشروع). admin/editor فقط."""
    g = _gate()
    if g:
        return g
    if not _can_edit_notes():
        return jsonify({"success": False, "message": "غير مصرّح بتعديل الملاحظات"}), 403
    body = request.get_json(silent=True) or {}
    try:
        qayd = int(body.get("qayd"))
        project = int(body.get("project"))
    except (TypeError, ValueError):
        return jsonify({"success": False, "message": "رقم القيد/المشروع مطلوب"}), 400
    note = (body.get("note") or "").strip()
    if len(note) > NOTE_MAXLEN:
        return jsonify({"success": False, "message": "الملاحظة أطول من المسموح (%d حرف)" % NOTE_MAXLEN}), 400

    engine = _db.get_engine()
    if engine is None:
        return jsonify({"success": False, "message": "قاعدة البيانات غير متاحة"}), 503
    uid = session.get("user_id")
    try:
        with engine.begin() as conn:
            set_audit_actor(conn, session.get("username"), uid, request.remote_addr)
            if note == "":   # ملاحظة فاضية = مسح الصف (نفضّل جدول نضيف)
                conn.execute(text(
                    "DELETE FROM `" + NOTE_TABLE + "` WHERE `رقم القيد`=:q AND `كود المشروع`=:p"),
                    {"q": qayd, "p": project})
            else:
                conn.execute(text(
                    "INSERT INTO `" + NOTE_TABLE + "` "
                    "(`رقم القيد`,`كود المشروع`,`ملاحظة`,`created_by`,`updated_by`) "
                    "VALUES (:q,:p,:n,:u,:u) "
                    "ON DUPLICATE KEY UPDATE `ملاحظة`=VALUES(`ملاحظة`), `updated_by`=:u"),
                    {"q": qayd, "p": project, "n": note, "u": uid})
    except Exception as e:
        logger.warning("reconcile note save failed: %s", e)
        return jsonify({"success": False, "message": "تعذّر حفظ الملاحظة: " + str(e)[:200]}), 500

    _patch_cached_note(qayd, project, note)
    return jsonify({"success": True, "note": note}), 200


# عناوين أنظف في ملف الإكسل (بدل الـunderscore)
_XLSX_LABELS = {
    "رقم القيد": "رقم القيد", "كود المشروع": "كود المشروع", "الحالة": "الحالة",
    "مدين_المركز": "مدين المركز", "دائن_المركز": "دائن المركز", "صافي_المركز": "صافي المركز",
    "إجمالي_التحليل": "إجمالي التحليل", "الفرق": "الفرق", "ملاحظة": "ملاحظات",
}
_XLSX_COLS = COLS + ["ملاحظة"]   # الملاحظات آخر عمود في التصدير


@bp_reconcile.route("/api/reconcile/export", methods=["POST"])
@limiter.limit("12 per minute")
def reconcile_export():
    """تصدير كل الصفوف المفلترة (بلا ترقيم) لملف Excel (.xlsx) — نفس فلاتر الشاشة."""
    import io
    from flask import send_file
    g = _gate()
    if g:
        return g
    body = request.get_json(silent=True) or {}
    try:
        rows, _ = _get_rows()
    except Exception as e:
        logger.warning("reconcile export failed: %s", e)
        return jsonify({"success": False, "message": "تعذّر قراءة المطابقة: " + str(e)[:200]}), 503
    data = _apply(rows, body)   # كل المطابق، بلا صفحات
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
    except Exception:
        return jsonify({"success": False, "message": "مكتبة Excel غير متاحة على السيرفر"}), 500

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "مطابقة القيود"
    ws.sheet_view.rightToLeft = True
    hdr_fill = PatternFill("solid", fgColor=EXPORT_GREEN)
    hdr_font = Font(bold=True, color=EXPORT_GREEN_TEXT)
    red_fill = PatternFill("solid", fgColor=EXPORT_RED_FILL)
    red_font = Font(color=EXPORT_RED_TEXT, bold=True)
    center = Alignment(horizontal="center", vertical="center")
    left_wrap = Alignment(horizontal="right", vertical="center", wrap_text=True)
    # العناوين
    for ci, col in enumerate(_XLSX_COLS, start=1):
        c = ws.cell(row=1, column=ci, value=_XLSX_LABELS.get(col, col))
        c.fill = hdr_fill; c.font = hdr_font; c.alignment = center
    # الصفوف
    for ri, r in enumerate(data, start=2):
        for ci, col in enumerate(_XLSX_COLS, start=1):
            v = r.get(col)
            if col == "رقم القيد":
                v = int(v) if v is not None else 0
            c = ws.cell(row=ri, column=ci, value=v)
            c.alignment = left_wrap if col == "ملاحظة" else center
            if col in NUM_COLS and col != "رقم القيد":
                c.number_format = "#,##0.00"
            if col == "الفرق" and r.get("red"):
                c.fill = red_fill; c.font = red_font
    # عرض الأعمدة
    for ci, col in enumerate(_XLSX_COLS, start=1):
        ws.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = 40 if col == "ملاحظة" else 18
    ws.freeze_panes = "A2"

    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    fname = "مطابقة_القيود_" + datetime.datetime.now().strftime("%Y%m%d") + ".xlsx"
    logger.info("reconcile export rows=%s", len(data))
    return send_file(buf, mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                     as_attachment=True, download_name=fname)
