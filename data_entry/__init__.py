"""data_entry — package (كان ملف واحد 1600 سطر؛ اتقسّم لموديولات بنفس الـURLs).
app.py لسه بيعمل: from data_entry import bp_data
"""
from flask import Blueprint

bp_data = Blueprint("data_entry", __name__)

# استيراد الموديولات بيسجّل الـroutes على bp_data
from . import _shared          # noqa: E402,F401
from . import upload, export, rows, review, tableedit, reference   # noqa: E402,F401
