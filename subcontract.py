# -*- coding: utf-8 -*-
"""تقرير مقاولات الباطن — endpoint واحد بيرجّع كل أقسام التقرير من جدول
مقاولات الباطن (+ القوائم) حسب الفلاتر: مشروع / مقاول / رقم المستخلص."""
from flask import Blueprint, jsonify, request
import core
from core import _db, pd, logger, limiter, login_required
from sqlalchemy import text

bp_subcontract = Blueprint("subcontract", __name__)

TBL = "جدول مقاولات الباطن"


def _load_df(filters):
    """يرجّع DataFrame للصفوف (بعد ضم الأسماء) حسب الفلاتر."""
    engine = _db.get_engine()
    if engine is None:
        return None
    sql = (
        "SELECT s.`كود المشروع` proj, p.`اسم المشروع` proj_name, "
        "s.`كود المقاول` con, m.`اسم المقاول` con_name, "
        "s.`كود النشاط` act, a.`النشاط` act_name, "
        "u.`الوحدة` unit_name, s.`رقم المستخلص` ext, s.`نطاق الأعمال` scope, "
        "s.`اسم العنصر` element, "
        "s.`السعر` price, s.`الكمية` qty, s.`الكمية الصافية` qty_net, "
        "s.`حجم الاعمال الحالي` work, s.`قيمة العقد` contract, "
        "s.`نسبة الانجاز` progress, s.`الصافي بعد الضريبة 1%` net_tax, "
        "s.`الاجمالي شامل ضريبة القيمة المضافة` total_vat "
        f"FROM `{TBL}` s "
        "LEFT JOIN `المقاولين` m ON m.`كود المقاول`=s.`كود المقاول` "
        "LEFT JOIN `النشاط` a ON a.id=s.`كود النشاط` "
        "LEFT JOIN `الوحدة` u ON u.id=s.`كود الوحدة` "
        "LEFT JOIN `المشاريع` p ON p.`كود المشروع`=s.`كود المشروع` "
        "WHERE s.`is_deleted`=0"
    )
    params = {}
    if filters.get("proj"):
        sql += " AND s.`كود المشروع`=:proj"; params["proj"] = filters["proj"]
    if filters.get("con"):
        sql += " AND s.`كود المقاول`=:con"; params["con"] = filters["con"]
    if filters.get("ext"):
        sql += " AND s.`رقم المستخلص`=:ext"; params["ext"] = filters["ext"]
    with engine.connect() as c:
        df = pd.read_sql(text(sql), c, params=params)
    for col in ["price", "qty", "qty_net", "work", "contract", "total_vat", "progress", "net_tax"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def _dedup_contract(df):
    """إجمالي قيمة العقد: قيمة واحدة (MAX) لكل مشروع+مقاول+مستخلص، ثم SUM."""
    if df.empty:
        return 0.0
    g = df.groupby(["proj", "con", "ext"])["contract"].max()
    return float(g.sum(skipna=True) or 0)


def _num(v):
    try:
        return float(v) if pd.notna(v) else 0.0
    except (ValueError, TypeError):
        return 0.0


@bp_subcontract.route("/api/subcontract/report")
@limiter.exempt
@login_required
def api_report():
    filters = {
        "proj": (request.args.get("proj") or "").strip(),
        "con": (request.args.get("con") or "").strip(),
        "ext": (request.args.get("ext") or "").strip(),
    }
    try:
        df = _load_df(filters)
        if df is None:
            return jsonify({"success": False, "message": "لا يوجد اتصال بقاعدة البيانات"}), 503

        # ── قوائم الفلاتر (تتالي) ──
        #   المقاولين: حسب المشروع.  المستخلصات: حسب المشروع + المقاول (ديناميكي).
        base_proj = _load_df({"proj": filters["proj"]})                        # للمقاولين
        base_pc = _load_df({"proj": filters["proj"], "con": filters["con"]})   # للمستخلصات
        projects = (_load_df({})[["proj", "proj_name"]].dropna().drop_duplicates()
                    .sort_values("proj_name").to_dict("records")) if not df.empty else []
        contractors = (base_proj[["con", "con_name"]].dropna().drop_duplicates()
                       .sort_values("con_name").to_dict("records"))
        extracts = sorted([int(x) for x in base_pc["ext"].dropna().unique()])

        # ── KPIs ──
        contract_total = _dedup_contract(df)
        work_total = _num(df["work"].sum())
        # نسبة الإنجاز الفعلية (من عمود «نسبة الانجاز») — متوسط مرجّح بحجم الأعمال
        w = df["work"].fillna(0)
        progress_pct = round(_num((df["progress"].fillna(0) * w).sum()) / w.sum() * 100, 1) if w.sum() else 0
        kpis = {
            "extracts": int(df["ext"].nunique()),
            "work": work_total,
            "contract": contract_total,
            "progress": progress_pct,                      # نسبة الإنجاز الفعلية %
            "net_after_tax": _num(df["net_tax"].sum()),     # الصافي بعد استقطاع الضريبة 1%
        }
        gauge = {"value": work_total, "max": contract_total,
                 "pct": round(work_total / contract_total * 100, 1) if contract_total else 0}

        # ── الماتريكس (3 مستويات): مستخلص ← نشاط ← مقاول ──
        #   عمود درل واحد + حجم الأعمال + الإجمالي شامل الضريبة. المقاول هو الورقة.
        matrix = []
        for ext_no, eg in df.groupby("ext", dropna=False):
            acts = []
            for act_name, ag in eg.groupby("act_name", dropna=False):
                cons = []
                for con_name, cg in ag.groupby("con_name", dropna=False):
                    cons.append({
                        "name": con_name or "—",
                        "work": _num(cg["work"].sum()),
                        "total_vat": _num(cg["total_vat"].sum()),
                    })
                cons.sort(key=lambda x: x["work"], reverse=True)
                acts.append({
                    "name": act_name or "—",
                    "work": _num(ag["work"].sum()),
                    "total_vat": _num(ag["total_vat"].sum()),
                    "cons": cons,
                })
            acts.sort(key=lambda x: x["work"], reverse=True)
            matrix.append({
                "ext": (int(ext_no) if pd.notna(ext_no) else None),
                "work": _num(eg["work"].sum()),
                "total_vat": _num(eg["total_vat"].sum()),
                "acts": acts,
            })
        matrix.sort(key=lambda x: (x["ext"] is None, x["ext"] or 0))   # مستخلص تصاعدي

        # ── جدول متوسط السعر حسب النشاط ──
        price_tbl = []
        for act_name, ag in df.groupby("act_name", dropna=False):
            price_tbl.append({
                "name": act_name or "—",
                "avg_price": _num(ag["price"].mean()),
                "unit": (ag["unit_name"].dropna().iloc[0] if ag["unit_name"].notna().any() else "—"),
            })
        price_tbl.sort(key=lambda x: x["avg_price"], reverse=True)

        # ── شجرة التحليل (3 مستويات): الإجمالي ← النشاط ← اسم العنصر ← نطاق الأعمال ──
        # كل مستوى مرتّب تنازلياً بالقيمة (الاجمالي شامل الضريبة).
        tree_root = _num(df["total_vat"].sum())
        tree = []
        for ac, ag in df.groupby("act_name", dropna=False):          # مستوى 1: النشاط
            elements = []
            for el, eg in ag.groupby("element", dropna=False):       # مستوى 2: اسم العنصر
                scopes = []
                for sc, sg in eg.groupby("scope", dropna=False):     # مستوى 3: نطاق الأعمال
                    scopes.append({"name": sc or "—", "value": _num(sg["total_vat"].sum())})
                scopes.sort(key=lambda x: x["value"], reverse=True)
                elements.append({"name": el or "—", "value": _num(eg["total_vat"].sum()), "scopes": scopes})
            elements.sort(key=lambda x: x["value"], reverse=True)
            tree.append({"name": ac or "—", "value": _num(ag["total_vat"].sum()), "elements": elements})
        tree.sort(key=lambda x: x["value"], reverse=True)

        return jsonify({
            "success": True,
            "filters_options": {"projects": projects, "contractors": contractors, "extracts": extracts},
            "kpis": kpis, "gauge": gauge, "matrix": matrix,
            "price": price_tbl, "tree": {"root": tree_root, "activities": tree},
        }), 200
    except Exception as e:
        logger.exception("subcontract report error")
        return jsonify({"success": False, "message": str(e)}), 500
