// frame.js — فتح/قفل الصفحات جوّه الـ iframe (Cost / Cost Entry / تقارير)، إدارة
// «كروم» الشِل فوق الصفحة المفتوحة (إخفاء أزرارها المكررة)، وإظهار/إخفاء السايدبار.
import { $, S } from "./core.js";
import { updateThemeIcon } from "./theme.js";
import { updateMenuMeta } from "./account.js";
import { applyLang } from "./lang.js";

export function openFrame(url) {
    $("content-frame").src = url;
    document.body.classList.add("framed");
    document.documentElement.style.overflow = "hidden"; // يقفل scroll الشِل داخل التقرير (بديل مضمون لـ :has)
    document.body.classList.remove("sidebar-open"); // اقفل السايدبار بعد اختيار صفحة
    // علّم الأيقونة المفتوحة كـ "نشطة" في السايدبار
    document.querySelectorAll("#grid-container .grid-item").forEach(el => el.classList.remove("active"));
    const _activeLink = document.querySelector('#grid-container a[href="' + url + '"]');
    if (_activeLink) _activeLink.closest(".grid-item").classList.add("active");
    $("frame-container").classList.remove("hidden");
    // ننقل زرار اللغة والـ Help يقعدوا جنب زرار "الرئيسية"
    $("frame-topbar").appendChild($("top-controls"));
    $("frame-topbar").appendChild($("help-panel"));
    // نستنى فريم واحد عشان الـ hidden تتشال فعلياً قبل ما نبدأ الـ transition
    requestAnimationFrame(() => {
        requestAnimationFrame(() => $("frame-container").classList.add("visible"));
    });
    _startFrameChromePolling();
    const video = $("bg-video");
    if (video) video.pause();
}

export function closeFrame() {
    document.body.classList.remove("framed");
    document.documentElement.style.overflow = ""; // رجّع scroll الشِل للرئيسية
    document.body.classList.remove("sidebar-open");
    document.querySelectorAll("#grid-container .grid-item.active").forEach(el => el.classList.remove("active"));
    if (_frameChromeTimer) { clearInterval(_frameChromeTimer); _frameChromeTimer = null; }
    $("frame-container").classList.remove("visible");
    $("content-frame").src = "about:blank";
    // نرجّع زرار اللغة والـ Help لمكانهم الأصلي جوه الكارت
    const glassCard = document.querySelector("#app-container .glass-card");
    $("app-container").insertBefore($("top-controls"), glassCard);
    $("app-container").insertBefore($("help-panel"), glassCard);
    // رجعنا للـ workspace: زر المساعدة متاح تاني، وبنزامن لغة الـ shell مع أي تبديل حصل جوّه الصفحة
    $("help-btn").classList.remove("hidden");
    $("theme-btn").classList.add("hidden");
    // نزامن لغة الشِل مع اللي اتخزّن (ممكن الصفحة المفتوحة تكون بدّلتها)
    S.lang = localStorage.getItem("pz_lang") || S.lang;
    applyLang();
    // نستنى الحركة تخلص قبل ما نشيل الفريم من الـ layout خالص
    setTimeout(() => $("frame-container").classList.add("hidden"), 350);
    const video = $("bg-video");
    if (video) video.play().catch(() => {});
}

$("frame-close-btn").addEventListener("click", closeFrame);

// ── الوصول لعناصر الصفحة المفتوحة جوّه الـ iframe (نفس الأصل → مسموح) ──
export function _frameDoc() {
    try { return $("content-frame").contentDocument; } catch (_) { return null; }
}
export function _frameControl(...ids) {
    const doc = _frameDoc();
    if (!doc) return null;
    for (const id of ids) {
        const el = doc.getElementById(id);
        if (el) return el;
    }
    return null;
}

// نخفي أزرار اللغة/المساعدة المكررة اللي جوّه الصفحة، ونظهر زر المساعدة العلوي بس لو
// الصفحة فيها مساعدة. بنعملها بمجرد ما DOM الفريم يجهز (polling) بدل انتظار حدث load.
let _frameChromeTimer = null;
export function applyFrameChrome() {
    if (!document.body.classList.contains("framed")) return true;   // مفيش فريم → وقّف
    const doc = _frameDoc();
    if (!doc || !doc.body) return false;                            // لسه بيحمّل → كمّل
    if (!doc.getElementById("pz-shell-hidden-controls")) {
        const st = doc.createElement("style");
        st.id = "pz-shell-hidden-controls";
        st.textContent =
            "#langToggleBtn,#helpToggleBtn,#ce-lang-btn,#themeToggleBtn,#ce-theme-btn{display:none !important;}";
        (doc.head || doc.documentElement).appendChild(st);
    }
    const hasHelp = !!doc.getElementById("helpToggleBtn");
    $("help-btn").classList.toggle("hidden", !hasHelp);
    $("help-panel").classList.add("hidden");
    // زر الوضع الداكن في البار العلوي: يظهر لو الصفحة فيها ثيم، ويشغّل زرها الداخلي
    const hasTheme = !!(doc.getElementById("themeToggleBtn") || doc.getElementById("ce-theme-btn"));
    $("theme-btn").classList.toggle("hidden", !hasTheme);
    updateThemeIcon();
    updateMenuMeta();
    return doc.readyState === "complete";                           // وقّف لما الصفحة تكمل
}
function _startFrameChromePolling() {
    if (_frameChromeTimer) clearInterval(_frameChromeTimer);
    let tries = 0;
    _frameChromeTimer = setInterval(() => {
        if (applyFrameChrome() || ++tries > 150 ||
            !document.body.classList.contains("framed")) {
            clearInterval(_frameChromeTimer);
            _frameChromeTimer = null;
        }
    }, 40);
}
$("content-frame").addEventListener("load", applyFrameChrome);      // أمان إضافي

// ── إظهار/إخفاء السايدبار: ديسكتوب بمرور الماوس على الحافة، موبايل بالزر ──
(function () {
    const edge    = $("sidebar-edge");
    const handle  = $("sidebar-handle");
    const sidebar = document.querySelector(".app-container");
    const canHover = window.matchMedia("(hover: hover)");
    const open  = () => document.body.classList.add("sidebar-open");
    const close = () => document.body.classList.remove("sidebar-open");

    if (edge) edge.addEventListener("mouseenter", () => {
        if (document.body.classList.contains("framed")) open();
    });
    // اقفل لما الماوس يسيب السايدبار (ديسكتوب بس)
    if (sidebar) sidebar.addEventListener("mouseleave", () => {
        if (canHover.matches) close();
    });
    // لو دخلنا الحافة وطلعنا من غير ما نوصل السايدبار → اقفل
    if (edge) edge.addEventListener("mouseleave", () => {
        setTimeout(() => {
            if (sidebar && !sidebar.matches(":hover")) close();
        }, 140);
    });
    // زر الموبايل: تبديل الفتح/القفل
    if (handle) handle.addEventListener("click", () => {
        document.body.classList.toggle("sidebar-open");
    });
})();
