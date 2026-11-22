// theme.js — زر مظهر الموقع في البار العلوي.
//   بيفتح قائمة اختيار الثيم (pzTheme) من الشِل مباشرة. الصفحات المؤطَّرة
//   بتتزامن تلقائيًا عبر localStorage (حدث storage) — مفيش داعي نوجّه النقر للـ iframe.
import { $ } from "./core.js";

export function _effectiveTheme() {
    return window.pzTheme ? window.pzTheme.stored() : (localStorage.getItem("pz_theme") || "light");
}
export function updateThemeIcon() {
    const b = $("theme-btn");
    if (b) b.innerHTML = '<i class="fa-solid fa-palette"></i>';   // أيقونة موحّدة (قائمة ثيمات)
}
$("theme-btn").addEventListener("click", (e) => {
    if (!window.pzTheme) return;
    e.stopPropagation();
    // نقرة تانية على "مظهر الموقع" تقفل القائمة (toggle)
    if (window.pzTheme._menu && window.pzTheme._menu.classList.contains("open")) {
        window.pzTheme._closeMenu();
        return;
    }
    // نرسي القائمة على أقرب عنصر ظاهر: صف الثيم في قائمة الحساب، وإلا الزر، وإلا زر الحساب
    const um = $("um-theme");
    const anchor = (um && um.offsetParent) ? um
                 : ($("theme-btn").offsetParent ? $("theme-btn") : $("user-menu-btn"));
    window.pzTheme._openMenu(anchor);
});
updateThemeIcon();
