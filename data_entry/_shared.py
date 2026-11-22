"""data_entry/_shared.py — ثوابت + هيلبرز مشتركة بين موديولات الرفع/الصفوف/المراجعة/التعديل/التصدير."""
import io, json, os, tempfile, uuid
from flask import request, jsonify, session, g
from sqlalchemy import text
import core, reports
from core import (_db, limiter, logger, _ce_error,
    login_required, db_required, require_table_action, _filter_allowed_tables)

_NUMERIC_TYPES = {"int", "bigint", "smallint", "tinyint", "mediumint",
                  "decimal", "double", "float", "numeric"}


_DATE_TYPES = {"date", "datetime", "timestamp"}


LOOKUP_MAP = {
    "مركز التكلفة": [
        {"field": "نوع اليومية", "text": "نوع اليومية", "id": "كود نوع اليومية",
         "lk": "نوع اليومية", "lk_id": "id", "lk_label": "نوع اليومية"},
    ],
    "تحليل التكاليف": [
        {"field": "نوع اليومية", "text": "نوع اليومية", "id": "كود نوع اليومية",
         "lk": "نوع اليومية", "lk_id": "id", "lk_label": "نوع اليومية"},
    ],
    "جدول مقاولات الباطن": [
        {"field": "كود المقاول", "text": None, "id": "كود المقاول",
         "lk": "المقاولين", "lk_id": "كود المقاول", "lk_label": "اسم المقاول"},
        {"field": "كود النشاط", "text": None, "id": "كود النشاط",
         "lk": "النشاط", "lk_id": "id", "lk_label": "النشاط"},
        {"field": "كود الوحدة", "text": None, "id": "كود الوحدة",
         "lk": "الوحدة", "lk_id": "id", "lk_label": "الوحدة"},
    ],
    "المشاريع": [
        {"field": "Status", "text": "Status", "id": "id_project_Status",
         "lk": "حاله المشروع", "lk_id": "id", "lk_label": "حاله المشروع"},
        {"field": "Contract_Status", "text": "Contract_Status", "id": "id_Contract_Status",
         "lk": "حالة الاعتماد", "lk_id": "id", "lk_label": "حاله الاعتماد"},
        {"field": "Pzone_Role", "text": "Pzone_Role", "id": "id_Pzone_Role",
         "lk": "pzone_role", "lk_id": "id", "lk_label": "Pzone_Role"},
        {"field": "كود العملة", "text": None, "id": "كود العملة",
         "lk": "العملة", "lk_id": "id", "lk_label": "العملة"},
        {"field": "id_Project_Area", "text": None, "id": "id_Project_Area",
         "lk": "المناطق", "lk_id": "id", "lk_label": "المنطقة"},
    ],
}


def _lookup_specs(table):
    return LOOKUP_MAP.get(table, [])


def _apply_column_mapping(df, mapping):
    """يعيد تسمية أعمدة الإكسيل لأعمدة الجدول حسب mapping={excel_col: db_col}.
    الأعمدة اللي db_col فاضي (تجاهُل) أو مش في الـmapping بتتشال."""
    if not mapping:
        return df
    keep = {ex: db for ex, db in mapping.items() if db}   # تجاهُل = db فاضي
    cols = [c for c in df.columns if str(c) in keep]
    return df[cols].rename(columns={c: keep[str(c)] for c in cols})


def _friendly_db_error(msg):
    """يحوّل رسائل MySQL الخام لرسالة عربي مفهومة."""
    m = str(msg or "")
    low = m.lower()
    if "unknown column" in low:
        return "فيه عمود في ملفك مش موجود في الجدول — استخدم زر «ربط الأعمدة» وطابقه أو تجاهله. (%s)" % m
    if "cannot be null" in low or "doesn't have a default value" in low:
        import re
        mc = re.search(r"(?:column|field)\s+'([^']+)'", m, re.IGNORECASE)
        col = mc.group(1) if mc else ""
        if col:
            return "عمود «%s» مطلوب وسايبه فاضي في بعض الصفوف. (%s)" % (col, m)
        return "فيه عمود مطلوب سايبه فاضي في بعض الصفوف. (%s)" % m
    if "foreign key constraint fails" in low:
        import re
        fk = re.search(r"FOREIGN KEY \(`([^`]+)`\) REFERENCES `([^`]+)`", m)
        if fk:
            return ("فيه قيمة في «%s» مش موجودة في جدول «%s» — ارفع/راجع «%s» الأول. (%s)"
                    % (fk.group(1), fk.group(2), fk.group(2), m))
        return "فيه قيمة بتشير لصف مش موجود في جدول مرتبط (Foreign Key). (%s)" % m
    if ("incorrect" in low and "value" in low) or "out of range" in low:
        return "فيه قيمة نوعها غلط (رقم/تاريخ) في عمود مش مطابق لنوعه. (%s)" % m
    if "duplicate entry" in low:
        import re
        mk = re.search(r"for key '([^']+)'", m)
        key = mk.group(1).split(".")[-1] if mk else ""
        if key and key.upper() != "PRIMARY":
            return ("فيه صفوف موجودة بالفعل (قيد فريد: %s) — لو عايز تعدّلها استخدم Update بدل Insert. (%s)" % (key, m))
        return "فيه صف بمفتاح (Primary Key) متكرر. (%s)" % m
    if "data too long" in low:
        return "فيه قيمة أطول من الطول المسموح للعمود. (%s)" % m
    return m


def _resolve_lookup_names(df, table):
    """للأعمدة المرتبطة بجداول lookup (كود النشاط/الوحدة/المقاول…): لو العمود جاله
    اسم بدل الكود، نحوّله للكود بمطابقة الاسم في جدول الـlookup. القيم اللي أصلاً
    أكواد صحيحة تفضل زيّها. الاسم اللي مش متطابق يفضل زيّه (هيبقى NULL في عمود رقمي
    ويتبلّغ عنه في تقرير الخلايا الفاضية)."""
    specs = _lookup_specs(table)
    if not specs:
        return df
    engine = _db.get_engine()
    if engine is None:
        return df
    _norm = lambda v: str(v).strip()
    try:
        with engine.connect() as conn:
            for s in specs:
                idcol   = s.get("id")
                textcol = s.get("text")
                if not idcol:
                    continue
                # مصدر الاسم: عمود الـtext (نمط اسم+كود زي المشاريع) وإلا عمود الـid
                # نفسه (نمط كود-فقط زي كود النشاط اللي اتربط باسم بعد الـmapping).
                src = textcol if (textcol and textcol in df.columns) else (idcol if idcol in df.columns else None)
                if src is None:
                    continue
                try:
                    rows = conn.execute(text(
                        f"SELECT `{s['lk_id']}`, `{s['lk_label']}` FROM `{s['lk']}`"
                    )).fetchall()
                except Exception:
                    continue
                label_to_id, valid_ids = {}, set()
                for _id, _lbl in rows:
                    valid_ids.add(_norm(_id))
                    if _lbl is not None:
                        label_to_id[_norm(_lbl)] = _id

                def _resolve(v):
                    if v is None or (isinstance(v, float) and core.pd.isna(v)):
                        return v
                    sv = _norm(v)
                    if sv in valid_ids:      # أصلاً كود صحيح
                        return v
                    return label_to_id.get(sv, v)   # اسم → كود، وإلا يفضل زيّه

                # نملّى عمود الكود من مصدر الاسم (بيضيفه لو مش موجود — زي المشاريع)
                df[idcol] = df[src].map(_resolve)
    except Exception as e:
        logger.warning("_resolve_lookup_names error (%s): %s", table, e)
    return df


def _lookup_issues(df, table):
    """{row_index: {col: reason}} للأسماء اللي مش بتتطابق مع جدول lookup — عشان
    تظهر في ملف الأخطاء (مثلاً اسم «نوع يومية» مكتوب غلط أو مش موجود في القائمة)."""
    specs = _lookup_specs(table)
    if not specs:
        return {}
    engine = _db.get_engine()
    if engine is None:
        return {}
    _norm = lambda v: str(v).strip()
    df_cols = {str(c).lower(): c for c in df.columns}
    issues = {}
    try:
        with engine.connect() as conn:
            for s in specs:
                # عمود المصدر في الملف: text أو id أو اسم القائمة (lk_label)
                src = None
                for cand in (s.get("text"), s.get("id"), s.get("lk_label")):
                    if cand and str(cand).lower() in df_cols:
                        src = df_cols[str(cand).lower()]; break
                if src is None:
                    continue
                try:
                    rows = conn.execute(text(
                        f"SELECT `{s['lk_id']}`, `{s['lk_label']}` FROM `{s['lk']}`")).fetchall()
                except Exception:
                    continue
                valid = set()
                for _id, _lbl in rows:
                    valid.add(_norm(_id))
                    if _lbl is not None:
                        valid.add(_norm(_lbl))
                for idx, val in df[src].items():
                    if val is None or (isinstance(val, float) and core.pd.isna(val)):
                        continue
                    if _norm(val) == "":
                        continue
                    if _norm(val) not in valid:
                        issues.setdefault(int(idx), {})[src] = (
                            f"«{_norm(val)}» مش موجود في قائمة {s['lk']}")
    except Exception as e:
        logger.warning("_lookup_issues error (%s): %s", table, e)
    return issues


def _load_sheet_mapped(sheet):
    """يحمّل الشيت ويطبّق ربط الأعمدة (mapping) + تحويل أسماء الـlookup لأكواد."""
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return None, err
    data = request.get_json(silent=True) or {}
    mapping = data.get("mapping") or {}
    if mapping:
        try:
            df = _apply_column_mapping(df, mapping)
        except Exception as e:
            return None, f"فشل ربط الأعمدة: {e}"
    # تحويل أسماء أعمدة الـlookup لأكواد (بعد الربط)
    _tbl = getattr(g, "ce_table", None)
    if _tbl:
        df = _resolve_lookup_names(df, _tbl)
    return df, None


def _lookup_options(conn, spec):
    """[{id,label}] من جدول الـlookup — مرتّبة بالعرض."""
    rows = conn.execute(text(
        f"SELECT `{spec['lk_id']}` AS v, `{spec['lk_label']}` AS l "
        f"FROM `{spec['lk']}` ORDER BY l"
    )).fetchall()
    out = []
    for v, l in rows:
        if v is None:
            continue
        out.append({"id": v, "label": ("" if l is None else str(l))})
    return out


def _table_schema(table):
    """{col: {type, nullable, generated, auto, has_default}} من information_schema."""
    engine = _db.get_engine()
    schema = {}
    if engine is None:
        return schema
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, data_type, is_nullable, extra, column_default, column_type "
            "FROM information_schema.columns WHERE table_schema = DATABASE() AND table_name = :t"
        ), {"t": table}).fetchall()
    for cn, dt, nl, ex, dflt, ctype in rows:
        exu = (ex or "").upper()
        meta = {
            "type": (dt or "").lower(),
            "nullable": (nl == "YES"),
            "generated": "GENERATED" in exu,
            "auto": "AUTO_INCREMENT" in exu,
            "has_default": dflt is not None,
        }
        if (dt or "").lower() in ("enum", "set"):
            import re as _re
            meta["enum_vals"] = _re.findall(r"'((?:[^']|'')*)'", ctype or "")
        schema[cn] = meta
    return schema


def _normalize_enum_values(table, d):
    """ينضّف قيم أعمدة ENUM: يشيل التطويل العربي (ـ) والمسافات، ويطابق القيمة المسموحة
    مهما كان الشكل (usd / ـUSD / 'USD ' → USD). بيعدّل الديكشنري in-place."""
    if not d:
        return d
    schema = _table_schema(table)
    for k, v in list(d.items()):
        meta = schema.get(k)
        if not meta or meta.get("type") not in ("enum", "set") or not meta.get("enum_vals"):
            continue
        if v is None:
            continue
        cleaned = str(v).replace("ـ", "").strip()   # شيل التطويل + المسافات
        match = next((e for e in meta["enum_vals"] if e.lower() == cleaned.lower()), None)
        if match:
            d[k] = match
    return d


def _cell_issue(val, meta):
    """يرجّع سبب المشكلة في الخلية أو None لو سليمة."""
    empty = (val is None or (isinstance(val, str) and val.strip() == ""))
    if not empty:
        try:
            if core.pd.isna(val):   # يمسك NaN و NaT و pd.NA (أعمدة التاريخ بترجّع NaT)
                empty = True
        except (TypeError, ValueError):
            pass
    if empty:
        if not meta["nullable"] and not meta["generated"] and not meta["auto"] and not meta["has_default"]:
            return "مطلوب (لا يقبل فراغ)"
        return None
    dt = meta["type"]
    if dt in _NUMERIC_TYPES:
        if str(val).strip().lower() in ("true", "false"):
            return None   # منطقي — بيتحوّل 1/0 وقت الرفع (أعمدة tinyint(1))
        try:
            float(str(val).replace(",", "").strip())
        except (ValueError, TypeError):
            return "قيمة رقمية غير صالحة"
    elif dt in _DATE_TYPES:
        if core.pd.isna(core.pd.to_datetime(val, errors="coerce")):
            return "تاريخ غير صالح"
    elif dt in ("enum", "set") and meta.get("enum_vals"):
        cleaned = str(val).replace("ـ", "").strip().lower()   # يشيل التطويل العربي كمان
        if cleaned not in [e.lower() for e in meta["enum_vals"]]:
            return "قيمة مش من المسموح (%s)" % "، ".join(meta["enum_vals"])
    return None


_VALIDATE_SKIP = {"created_at", "updated_at", "created_by", "updated_by", "مسلسل"}


def _validate_slice(page_df, schema):
    """{row_index: {col: reason}} للصفوف المعروضة فقط."""
    issues = {}
    lower_map = {c.lower(): c for c in schema}
    for idx, row in page_df.iterrows():
        row_issues = {}
        for col, val in row.items():
            if str(col).lower() in _VALIDATE_SKIP:
                continue  # عمود نظامي بيتملّى تلقائي — الرفع بيتجاهله
            meta_key = lower_map.get(str(col).lower())
            if not meta_key:
                continue  # عمود مش في الجدول — بيتعالج كـ extra على مستوى الأعمدة
            reason = _cell_issue(val, schema[meta_key])
            if reason:
                row_issues[col] = reason
        if row_issues:
            issues[int(idx)] = row_issues
    return issues


def _table_pk_and_label(conn, table):
    pk = _db.get_primary_key(table)
    meta = conn.execute(text(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
    ), {"t": table}).fetchall()
    label = None
    for cn, dt in meta:
        if cn != pk and (dt or "").lower() in ("varchar", "text", "char"):
            label = cn
            break
    return pk, (label or pk)


def _log_sheet_edit(table, sheet, records):
    """يسجّل تعديلات المحرّر inline في audit_log كـ source='sheet_edit' (best-effort)."""
    engine = _db.get_engine()
    if engine is None or not records:
        return
    payload = {
        "sheet": sheet,
        "total": len(records),
        "edits": records[:500],   # سقف عشان الـ JSON ميكبرش
    }
    distinct_rows = len({r["row"] for r in records})
    try:
        with engine.begin() as conn:
            conn.execute(text(
                "INSERT INTO audit_log (table_name, operation, pk_value, changes, rows_affected, "
                "status, changed_by, ip_address, changed_at, user_id, source, batch_id) "
                "VALUES (:t, 'EDIT', :pk, :ch, :ra, 'success', :by, :ip, NOW(), :uid, 'sheet_edit', :bid)"
            ), {
                "t": table, "pk": sheet,
                "ch": json.dumps(payload, ensure_ascii=False),
                "ra": distinct_rows,
                "by": session.get("username"),
                "ip": request.remote_addr,
                "uid": session.get("user_id"),
                "bid": str(uuid.uuid4()),
            })
    except Exception as e:
        logger.warning("sheet edit audit failed: %s", e)


def _save_sheet_back(username, sheet, df):
    """يعيد كتابة الشيت المعدّل في ملف الإكسيل المؤقت مع الحفاظ على باقي الشيتات."""
    path = core._excel_cache[username]["path"]
    xf = core.pd.ExcelFile(path)
    names = xf.sheet_names
    data = {}
    for n in names:
        data[n] = df if n == sheet else xf.parse(n)
    xf.close()
    with core.pd.ExcelWriter(path, engine="openpyxl") as writer:
        for n, d in data.items():
            d.to_excel(writer, sheet_name=n, index=False)


def _insertable_columns(table):
    """أسماء الأعمدة اللي اليوزر بيملاها يدوي (بعد استبعاد النظام/المحسوب/التلقائي
    وإخفاء العمود الرقمي للـlookup — بنسيب العمود الودود بس)."""
    # is_deleted مش هنا — عايزينه يظهر في قايمة الربط ويترفع (تحكّم يدوي في الحذف الناعم)
    # مسلسل = مفتاح داخلي بيتولّد تلقائي والرفع بيتجاهله دايماً → نخبّيه.
    SKIP = {"created_at", "created_by", "updated_at", "updated_by", "مسلسل"}
    specs = _lookup_specs(table)
    hide = {s["id"] for s in specs if s.get("text") and s.get("id")}
    engine = _db.get_engine()
    cols = []
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, extra FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
        ), {"t": table}).fetchall()
    for cn, extra in rows:
        exu = (extra or "").upper()
        # ملاحظة: أعمدة AUTO_INCREMENT بتظهر عشان اليوزر يقدر يحط الكود بنفسه (اختياري)
        # أو يسيبها فاضية والسيستم يولّدها. الـGENERATED بس اللي بنخبّيها (مينفعش تتكتب).
        if cn.lower() in SKIP or "GENERATED" in exu or cn in hide:
            continue
        cols.append(cn)
    return cols


def _sheet_issue_rows(table, sheet):
    """(df, schema, {row_index: {col: reason}}, missing_cols, extra_cols, err) لكل الشيت."""
    df, err = core._load_sheet(session["username"], sheet)
    if df is None:
        return None, None, None, None, None, err
    schema = _table_schema(table)
    extra_cols, missing_cols = _sheet_col_diff(df, schema)
    issues = _validate_slice(df, schema)   # بيشتغل على أي df — هنا الشيت كامل
    # كشف أسماء الـlookup اللي مش بتتطابق (اسم غلط/ناقص حرف) ودمجها في نفس البلاغ
    for ridx, cols in _lookup_issues(df, table).items():
        issues.setdefault(ridx, {}).update(cols)
    return df, schema, issues, missing_cols, extra_cols, None


_TABLEEDIT_SKIP = {"created_at", "created_by", "updated_at", "updated_by"}


def _editable_columns(table):
    """أعمدة قابلة للتعديل اليدوي (استبعاد النظام/المحسوب/التلقائي)، مع الاحتفاظ بـpk للعرض."""
    engine = _db.get_engine()
    editable, auto = [], set()
    with engine.connect() as conn:
        rows = conn.execute(text(
            "SELECT column_name, extra FROM information_schema.columns "
            "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
        ), {"t": table}).fetchall()
    for cn, extra in rows:
        exu = (extra or "").upper()
        if "GENERATED" in exu or "AUTO_INCREMENT" in exu:
            auto.add(cn)
            continue
        if cn.lower() in _TABLEEDIT_SKIP or cn.lower() == "is_deleted":
            continue
        editable.append(cn)
    return editable, auto


def _has_audit_triggers(table):
    """هل الجدول عليه audit triggers؟ (الجداول الأساسية آه، جداول lookup غالباً لأ)."""
    engine = _db.get_engine()
    with engine.connect() as conn:
        n = conn.execute(text(
            "SELECT COUNT(*) FROM information_schema.TRIGGERS "
            "WHERE TRIGGER_SCHEMA = DATABASE() AND EVENT_OBJECT_TABLE = :t"
        ), {"t": table}).scalar()
    return bool(n)


def _fetch_row(conn, table, pk, pkval):
    row = conn.execute(text(f"SELECT * FROM `{table}` WHERE `{pk}` = :v"), {"v": pkval}).mappings().fetchone()
    return dict(row) if row else None


def _set_audit_session(conn, batch=None):
    """فاعل العملية في الأوديت = اليوزر الحالي (best-effort)."""
    core.set_audit_actor(conn, session.get("username"), session.get("user_id"), request.remote_addr, batch)


def _run_df_write(fn, df, table, by_kw):
    """ينفّذ عملية من محرك الرفع (إضافة/تعديل/حذف) — نفس الرد واللوجات وتحديث الكاش للكل.
    by_kw: اسم باراميتر الفاعل (created_by للإضافة، updated_by للتعديل/الحذف)."""
    logs = []
    try:
        result = fn(
            df, table,
            **{by_kw: session.get("user_id")},
            username=session.get("username"),
            ip=request.remote_addr,
            log_callback=logs.append,
            progress_callback=lambda _: None,
        )
        result["logs"] = logs
        if result.get("success"):
            reports._reports_refresh_after_write()
        return jsonify(result), 200
    except _db.InvalidTableError as e:
        return jsonify({"success": False, "message": str(e), "logs": logs}), 400
    except Exception as e:
        return jsonify({"success": False, "message": _friendly_db_error(e), "logs": logs}), 500


def _filter_where(conn, table):
    """أعمدة الجدول + أنواعها (whitelist ضد الحقن) وشرط WHERE من فلاتر الطلب
    (q بحث عام، fcol+fval بعمود، fcol+dfrom/dto مدى تاريخ) — بيفلتر is_deleted.
    يرجّع (real_cols, col_type, where, params)."""
    meta = conn.execute(text(
        "SELECT column_name, data_type FROM information_schema.columns "
        "WHERE table_schema = DATABASE() AND table_name = :t ORDER BY ordinal_position"
    ), {"t": table}).fetchall()
    real_cols = [m[0] for m in meta]
    col_type = {m[0]: (m[1] or "").lower() for m in meta}

    q     = (request.args.get("q") or "").strip()
    fcol  = (request.args.get("fcol") or "").strip()
    fval  = (request.args.get("fval") or "").strip()
    dfrom = (request.args.get("dfrom") or "").strip()
    dto   = (request.args.get("dto") or "").strip()

    clauses, params = [], {}
    if "is_deleted" in {c.lower() for c in real_cols}:
        clauses.append("`is_deleted` = 0")
    # بحث عام — بنتجنّب أعمدة blob/binary/json الثقيلة (بتكبّر الـ scan بلا فايدة)
    if q:
        _skip = {"blob", "mediumblob", "longblob", "tinyblob", "binary", "varbinary", "json"}
        searchable = [c for c in real_cols if col_type.get(c) not in _skip]
        if searchable:
            clauses.append("(" + " OR ".join(f"CAST(`{c}` AS CHAR) LIKE :q" for c in searchable) + ")")
            params["q"] = f"%{q}%"
    # بحث/فلتر بعمود محدّد
    if fcol in real_cols:
        if col_type[fcol] in _DATE_TYPES:
            if dfrom: clauses.append(f"`{fcol}` >= :dfrom"); params["dfrom"] = dfrom
            if dto:   clauses.append(f"`{fcol}` <= :dto");   params["dto"] = dto
        elif fval:
            clauses.append(f"CAST(`{fcol}` AS CHAR) LIKE :fval"); params["fval"] = f"%{fval}%"
    where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
    return real_cols, col_type, where, params


def _sheet_col_diff(df, schema):
    """(extra_cols, missing_cols): أعمدة في الشيت مش في الجدول، وأعمدة مطلوبة في الجدول ناقصة من الشيت."""
    cols = [str(c) for c in df.columns]
    lower_schema = {c.lower() for c in schema}
    extra_cols = [c for c in cols if c.lower() not in lower_schema]
    file_lower = {c.lower() for c in cols}
    missing_cols = [c for c, m in schema.items()
                    if (not m["nullable"] and not m["generated"] and not m["auto"]
                        and not m["has_default"] and c.lower() not in file_lower)]
    return extra_cols, missing_cols


def _write_app_audit(conn, table, operation, pkval, changes, rows, bid):
    """يكتب صف audit على مستوى التطبيق (source='app'). pk_value=None = صف ملخّص فقط."""
    conn.execute(text(
        "INSERT INTO audit_log (table_name, operation, pk_value, changes, source, batch_id, "
        "rows_affected, status, changed_by, user_id, ip_address, changed_at) "
        "VALUES (:t, :op, :pk, :ch, 'app', :b, :ra, 'success', :by, :uid, :ip, NOW())"
    ), {"t": table, "op": operation, "pk": (str(pkval) if pkval is not None else None),
        "ch": (json.dumps(changes, ensure_ascii=False, default=str) if changes else None),
        "b": bid, "ra": rows, "by": session.get("username"),
        "uid": session.get("user_id"), "ip": request.remote_addr})


__all__ = ['LOOKUP_MAP', '_DATE_TYPES', '_NUMERIC_TYPES', '_TABLEEDIT_SKIP', '_VALIDATE_SKIP', '_apply_column_mapping', '_cell_issue', '_editable_columns', '_fetch_row', '_filter_where', '_friendly_db_error', '_has_audit_triggers', '_insertable_columns', '_load_sheet_mapped', '_log_sheet_edit', '_lookup_issues', '_lookup_options', '_lookup_specs', '_normalize_enum_values', '_resolve_lookup_names', '_run_df_write', '_save_sheet_back', '_set_audit_session', '_sheet_col_diff', '_sheet_issue_rows', '_table_pk_and_label', '_table_schema', '_validate_slice', '_write_app_audit']
