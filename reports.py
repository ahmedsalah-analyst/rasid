"""
reports.py (نسخة الجينيريك) — stub خفيف.

النسخة الجينيريك مفيهاش تقارير مخصّصة (اتشالت — التقارير بتتحدّد من العميل عبر
خانات config: Power BI embed أو HTML مخصّص). الموديول ده بيوفّر بس الدوال اللي
باقي الكود (data_entry) بيعتمد عليها: تحويل قيم آمنة + no-op لتحديث الكاش.
"""
import datetime
import decimal

import core

pd = core.pd


def _json_safe(value):
    if isinstance(value, decimal.Decimal):
        return float(value)
    if pd is not None and isinstance(value, (pd.Timestamp,)):
        return value.isoformat()
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return value


def _reports_refresh_after_write():
    """مفيش كاش تقارير في النسخة الجينيريك — no-op."""
    return None


def start_reports_jobs():
    """مفيش مهام تقارير خلفية — no-op."""
    return None
