"""
admin_panel — لوحة الأدمن على /admin/.

الدخول: حساب بدور admin + إعادة كتابة كلمة مرور الحساب نفسه (تأكيد صالح ربع ساعة ويتجدّد
مع الاستخدام). مفيش رابط سري ولا كلمة مرور منفصلة للوحة.

مقسّمة: _shared (helpers) + auth (التأكيد/الجلسة) + users + audit + trash + protection.
"""
from flask import Blueprint

from core import ADMIN_URL_PREFIX

bp_admin = Blueprint("admin", __name__, url_prefix=ADMIN_URL_PREFIX)

# استيراد الموديولات يسجّل الـroutes على bp_admin
from . import auth, users, audit, trash, protection, branding, reports, backups, access_mode, new_table  # noqa: E402,F401
