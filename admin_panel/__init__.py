"""
admin_panel — حزمة صفحة إدارة اليوزرات (rasid_users).

رابط سرّي (url_prefix = ADMIN_PANEL_SLUG)، معزولة عن نظام تسجيل الدخول العادي،
ومحمية بباسورد خاص بيها (session key منفصل: admin_authenticated).

مقسّمة: _shared (helpers) + auth (بوابة/جلسة) + users (CRUD) + audit (السجل) + trash (المحذوفات).
"""
from flask import Blueprint

from core import ADMIN_PANEL_SLUG

bp_admin = Blueprint("admin", __name__, url_prefix=f"/{ADMIN_PANEL_SLUG}")

# استيراد الموديولات يسجّل الـroutes على bp_admin
from . import auth, users, audit, trash, protection  # noqa: E402,F401
