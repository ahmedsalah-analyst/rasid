"""جدول جديد من Excel: الاقتراحات (النوع، المفتاح، الربط بالاسم أو بالكود)، والإنشاء
بالكامل أو مفيش حاجة خالص — لو صف واحد فشل الجدول الجديد بيتشال."""
import datetime
import io

import pandas as pd
import pytest
from sqlalchemy import text

import db_conn
import lookups
import table_builder
from conftest import login_as

A = "/admin/api/new-table"


def _xlsx(sheets: dict) -> io.BytesIO:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for name, df in sheets.items():
            df.to_excel(w, sheet_name=name, index=False)
    buf.seek(0)
    return buf


def _orders(**changes):
    data = {
        "رقم الطلب": [101, 102, 103],
        "المنتج": [1, 2, 1],
        "الوحدة": ["قطعة", "كجم", "قطعة"],
        "الكمية": [3, 10, 1],
        "السعر": [25.5, 3.75, 25.5],
        "التاريخ": [datetime.datetime(2026, 5, 1), datetime.datetime(2026, 5, 2), datetime.datetime(2026, 5, 3)],
        "ملاحظات": ["عاجل", None, "x"],
        "تم الدفع": [True, False, True],
    }
    data.update(changes)
    return pd.DataFrame(data)


@pytest.fixture
def admin(app):
    c = login_as(app.test_client(), "nt.admin", "admin", reauth=True)
    made = []
    yield c, made
    with db_conn.get_engine().begin() as conn:
        for t in made:
            conn.execute(text(f"DROP TABLE IF EXISTS {db_conn.q(t)}"))
    db_conn.invalidate_table_info()
    lookups.invalidate()


def _analyze(c, sheets, filename="orders.xlsx"):
    res = c.post(f"{A}/analyze", data={"file": (_xlsx(sheets), filename)}, content_type="multipart/form-data")
    return res.get_json()


def _spec(d, table, **over):
    cols = [{"index": col["index"], "name": col["name"], "kind": col["kind"], "required": col["required"],
             "link": col["link"]} for col in d["columns"]]
    spec = {"token": d["token"], "sheet": d["sheet"], "table": table, "pk": d["pk"], "columns": cols}
    spec.update(over)
    return spec


def _col(d, header):
    return next(c for c in d["columns"] if c["header"] == header)


def test_suggestions(admin):
    c, _ = admin
    d = _analyze(c, {"الطلبات": _orders(), "فاضي": pd.DataFrame()})
    assert d["success"] and d["rows"] == 3 and d["sheets"] == ["الطلبات", "فاضي"] and d["table"] == "الطلبات"
    kinds = {col["header"]: col["kind"] for col in d["columns"]}
    assert kinds == {"رقم الطلب": "int", "المنتج": "int", "الوحدة": "text", "الكمية": "int", "السعر": "decimal",
                     "التاريخ": "date", "ملاحظات": "text", "تم الدفع": "bool"}
    assert _col(d, "رقم الطلب")["name"] == "رقم_الطلب" and d["pk"] == _col(d, "رقم الطلب")["index"]
    unit = _col(d, "الوحدة")
    assert unit["link"] == {"table": "units", "by": "label"}                      # أسماء → ربط مؤكد
    assert unit["links"][0]["sure"] and unit["links"][0]["coverage"] == 1
    product = _col(d, "المنتج")
    assert product["link"] is None                                                # أرقام صغيرة: احتمال بس
    assert {"products", "units", "categories"} <= {l["table"] for l in product["links"]}
    assert _col(d, "ملاحظات")["blanks"] == 1 and _col(d, "ملاحظات")["links"] == []
    assert c.post(f"{A}/analyze", json={"token": d["token"], "sheet": "فاضي"}).status_code == 400


def test_create_with_links(admin):
    c, made = admin
    d = _analyze(c, {"الطلبات": _orders()})
    spec = _spec(d, "طلبات_مايو")
    for col in spec["columns"]:
        if col["name"] == "المنتج":
            col["link"] = {"table": "products", "by": "key"}
    made.append("طلبات_مايو")
    res = c.post(f"{A}/create", json=spec).get_json()
    assert res["success"] and res["rows"] == 3 and res["pk"] == "رقم_الطلب"
    with db_conn.get_engine().connect() as conn:
        ddl = conn.execute(text("SHOW CREATE TABLE `طلبات_مايو`")).fetchone()[1]
        rows = conn.execute(text("SELECT `رقم_الطلب`, `المنتج`, `الوحدة`, `السعر`, `تم_الدفع`, `ملاحظات` "
                                 "FROM `طلبات_مايو` ORDER BY 1")).fetchall()
    assert "REFERENCES `units`" in ddl and "REFERENCES `products`" in ddl and "PRIMARY KEY (`رقم_الطلب`)" in ddl
    assert [tuple(r) for r in rows] == [(101, 1, 1, pytest.approx(25.5), 1, "عاجل"), (102, 2, 2, pytest.approx(3.75), 0, None),
                                        (103, 1, 1, pytest.approx(25.5), 1, "x")]
    lk = {s["field"]: s["lk"] for s in lookups.specs("طلبات_مايو")}
    assert lk == {"المنتج": "products", "الوحدة": "units"}          # شاشة البيانات هتعرضهم كقوايم
    with db_conn.get_engine().connect() as conn:
        log = conn.execute(text("SELECT operation, status, rows_affected FROM rasid_audit_log "
                                "WHERE table_name = 'طلبات_مايو' AND operation = 'CREATE'")).fetchone()
    assert tuple(log) == ("CREATE", "success", 3)


def test_auto_key_when_no_column_identifies_rows(admin):
    c, made = admin
    d = _analyze(c, {"s": pd.DataFrame({"الاسم": ["أ", "ب", "أ"], "المبلغ": [1.5, 2, 3]})})
    assert d["pk"] == "auto"
    made.append("مصروفات")
    assert c.post(f"{A}/create", json=_spec(d, "مصروفات")).get_json()["success"]
    assert db_conn.get_primary_key_columns("مصروفات") == ["id"]


def test_one_bad_row_leaves_nothing_behind(admin):
    c, made = admin
    d = _analyze(c, {"الطلبات": _orders()})
    spec = _spec(d, "طلبات_فاشلة")
    for col in spec["columns"]:
        if col["name"] == "السعر":
            col["kind"] = "int"                                   # 25.5 مش رقم صحيح
    made.append("طلبات_فاشلة")
    res = c.post(f"{A}/create", json=spec)
    body = res.get_json()
    assert res.status_code == 422 and not body["success"] and body["failed_rows"]
    assert "طلبات_فاشلة" not in db_conn.get_all_tables()


def test_missing_names_block_the_link(admin):
    c, _ = admin
    d = _analyze(c, {"الطلبات": _orders(**{"الوحدة": ["قطعة", "لتر", "قطعة"]})})
    unit = _col(d, "الوحدة")
    assert unit["link"] is None and unit["links"][0]["missing"] == ["لتر"]
    spec = _spec(d, "طلبات_لتر")
    for col in spec["columns"]:
        if col["name"] == "الوحدة":
            col["link"] = {"table": "units", "by": "label"}
    res = c.post(f"{A}/create", json=spec)
    assert res.status_code == 400 and "لتر" in res.get_json()["message"]
    assert "طلبات_لتر" not in db_conn.get_all_tables()


@pytest.mark.parametrize("table, word", [("my table", "مش اسم صالح"), ("rasid_x", "محجوز"),
                                         ("products", "بالفعل"), ("", "فاضي")])
def test_table_names_are_checked(admin, table, word):
    c, _ = admin
    d = _analyze(c, {"الطلبات": _orders()})
    res = c.post(f"{A}/create", json=_spec(d, table))
    assert res.status_code == 400 and word in res.get_json()["message"]


def test_duplicate_key_and_blank_required(admin):
    c, _ = admin
    d = _analyze(c, {"الطلبات": _orders(**{"رقم الطلب": [101, 101, 103]})})
    spec = _spec(d, "مكرر", pk=0)
    for col in spec["columns"]:
        col["required"] = col["index"] == 0
    res = c.post(f"{A}/create", json=spec)
    assert res.status_code == 400 and "متكررة" in res.get_json()["message"]
    spec = _spec(d, "مكرر", pk="auto")
    for col in spec["columns"]:
        col["required"] = col["name"] == "ملاحظات"
    res = c.post(f"{A}/create", json=spec)
    assert res.status_code == 400 and "فاضية" in res.get_json()["message"]


def test_reserved_column_names_and_names_cleanup():
    assert table_builder.clean_name("سعر الوحدة (جنيه)") == "سعر_الوحدة_جنيه"
    assert table_builder.clean_name("2024 sales") == "c_2024_sales"
    assert "محجوز" in table_builder.name_problem("created_at")
    assert table_builder.name_problem("كمية_مايو") is None


def test_only_admins_and_only_their_own_file(app, admin):
    c, _ = admin
    d = _analyze(c, {"الطلبات": _orders()})
    viewer = login_as(app.test_client(), "nt.viewer", "viewer")
    assert viewer.post(f"{A}/create", json=_spec(d, "x")).status_code in (401, 403)
    other = login_as(app.test_client(), "nt.admin2", "admin", reauth=True)
    assert other.post(f"{A}/create", json=_spec(d, "x")).status_code == 404       # ملف أدمن تاني
