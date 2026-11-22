// main.js — نقطة الدخول (type="module"). بيستورد كل موديولات الشِل (عشان تسجّل مستمعاتها)،
// بيربط اختصارات لوحة المفاتيح، وبينفّذ تسلسل الإقلاع.
import { $ } from "./core.js";
import { applyLang } from "./lang.js";
import { checkSession } from "./workspace.js";
import { refreshUserMenu, updateMenuMeta } from "./account.js";
import { checkDbStatus } from "./auth.js";
import "./theme.js";   // يسجّل زر الثيم
import "./help.js";    // يسجّل أزرار المساعدة
import "./frame.js";   // يسجّل إغلاق الفريم + السايدبار

// ── اختصارات لوحة المفاتيح ──
document.addEventListener("keydown", e => {
    if (e.ctrlKey || e.altKey || e.metaKey) return;
    const tgt = e.target;
    if (tgt && (tgt.tagName === "INPUT" || tgt.tagName === "TEXTAREA" || tgt.tagName === "SELECT" || tgt.isContentEditable)) return;
    const k = e.key;
    if (k === "?") { const h = $("um-help"); if (h && !h.classList.contains("um-hidden")) $("help-btn").click(); }
    else if (k === "t" || k === "T") { $("theme-btn").click(); updateMenuMeta(); }
    else if (k === "l" || k === "L") { $("lang-btn").click(); }
    else if (k === "g" || k === "G") { const a = document.querySelector("#grid-container a[href]"); if (a) a.click(); }
});

// ── البدء ──
applyLang();
checkSession();
refreshUserMenu();
checkDbStatus();
setInterval(checkDbStatus, 30000);

// رقم الإصدار في الفوتر (مصدر واحد من السيرفر)
fetch("/api/version").then(r => r.json()).then(d => {
    if (d && d.version) $("app-version").textContent = "v" + d.version;
}).catch(() => {});
// سنة الحقوق تلقائية (مايتكتبش بإيد كل سنة)
(function () { const y = $("app-year"); if (y) y.textContent = new Date().getFullYear(); })();
