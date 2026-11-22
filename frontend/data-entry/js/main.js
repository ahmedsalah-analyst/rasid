// main.js — نقطة الدخول (type="module"). بيستورد كل الموديولات (عشان تسجّل مستمعاتها)
// وبينفّذ تسلسل الإقلاع: التأكد من تسجيل الدخول، نقل عناصر الفوتر، وأول عرض للّوحة.
import { ceLoadTables } from "./upload.js";
import { renderPanels, ceMountFooter } from "./panels.js";
import { refInit } from "./reference.js";
import "./operations.js";   // بيسجّل مستمعات أزرار العمليات (فحص/إضافة/تحديث/حذف)
// (review/tableedit/myops/rowentry بيتحمّلوا تلقائياً كتبعية لـpanels)

// ── التأكد إن المستخدم مسجّل دخول قبل ما نحمّل أي حاجة ──
(async function ceInit() {
    try {
        const res = await fetch("/api/me");
        if (!res.ok) { window.location.href = "/"; return; }
        const me = await res.json().catch(() => ({}));
        refInit(me.permissions);   // يظهر كارت القوائم المرجعية للأدمن/المحرّر
    } catch (_) {
        window.location.href = "/";
        return;
    }
    ceLoadTables();
})();

ceMountFooter();  // انقل عناصر الأزرار/البيجرز جوّه الفوتر السياقي
renderPanels();   // البداية: كله مقفول = صندوق فاضي نضيف
