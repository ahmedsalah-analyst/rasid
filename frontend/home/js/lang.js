// lang.js — تبديل اللغة (عربي/إنجليزي) وتطبيقها على الشِل، وترجمة تسميات السايدبار.
// وهو داخل صفحة مفتوحة (frame) زر اللغة العلوي يترجم الصفحة الداخلية بالكامل.
import { $, S, t } from "./core.js";
import { applyHelpText } from "./help.js";
import { updateMenuMeta } from "./account.js";
import { _frameControl } from "./frame.js";
import { loadHomeStats, loadMine } from "./workspace.js";

export function applyLang() {
    document.documentElement.lang = S.lang;
    // الاتجاه ثابت RTL — التخطيط مايتقلبش مع اللغة (النص يتبع لغته عبر dir=auto). مرحلة 1.

    const _sub = $("subtitle"); if (_sub) _sub.textContent = t("subtitle");
    $("username").placeholder        = t("userPlaceholder");
    $("password").placeholder        = t("passPlaceholder");
    $("remember-label").textContent  = t("rememberMe");
    $("lang-btn").innerHTML          = `<i class="fa-solid fa-globe"></i>`;
    $("lang-btn").title              = `Switch to ${t("langBtn")}`;
    $("welcome-text").textContent    = t("welcome");

    const loginBtn = $("login-btn");
    if (!loginBtn.disabled) loginBtn.textContent = t("signIn");

    localStorage.setItem("pz_lang", S.lang);
    applyWorkspaceLang();
    applyHelpText();
    updateMenuMeta();
}

// ترجمة تسميات أيقونات الـ workspace حسب اللغة الحالية
// (ملاحظة: بادج "DB Connected" مالوش دعوة بالترجمة — بيفضل إنجليزي دايماً)
export function applyWorkspaceLang() {
    document.querySelectorAll("#grid-container [data-label-en]").forEach(el => {
        el.textContent = S.lang === "ar"
            ? el.getAttribute("data-label-ar")
            : el.getAttribute("data-label-en");
    });
    // تحديث محتوى الـ popover باللغة (لو ظاهر للأدمن)
    const corner = $("ws-corner"); if (corner && !corner.classList.contains("hidden")) loadHomeStats();
    const mine = $("ws-mine"); if (mine && !mine.hidden) loadMine();
}

$("lang-btn").addEventListener("click", () => {
    // لو في صفحة مفتوحة جوّه الـ frame (تقرير / Cost Entry) → زر البار العلوي
    // هو اللي يترجم الصفحة دي بالكامل (بيشغّل زر الترجمة الداخلي بتاعها)
    if (document.body.classList.contains("framed")) {
        const btn = _frameControl("langToggleBtn", "ce-lang-btn");
        if (btn) btn.click();
        S.lang = localStorage.getItem("pz_lang") || S.lang; // زامن لغة الـ shell
        applyWorkspaceLang();   // كمان نترجم تسميات السايدبار مع تغيير اللغة
        return;
    }
    S.lang = S.lang === "en" ? "ar" : "en";
    applyLang();
});
