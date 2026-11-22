// help.js — لوحة التعليمات (❓): على الهوم بتفتح لوحة الشِل؛ وهو داخل صفحة مفتوحة
// بتفتح مساعدة الصفحة نفسها ملاصقة لزر المساعدة.
import { $, S, HOME_HELP } from "./core.js";
import { _frameControl, _frameDoc } from "./frame.js";

// بناء نص المساعدة حسب اللغة الحالية من HOME_HELP (بتتنادى من applyLang)
export function applyHelpText() {
    const h = HOME_HELP[S.lang] || HOME_HELP.en;
    const titleEl = $("help-title");
    if (titleEl) titleEl.textContent = h.title;
    const list = $("help-list");
    if (list) {
        list.innerHTML = "";
        h.steps.forEach(s => {
            const li = document.createElement("li");
            li.textContent = s;           // textContent — آمن ضد أي HTML
            list.appendChild(li);
        });
    }
}

$("help-btn").addEventListener("click", () => {
    // وهو في صفحة مفتوحة، زر المساعدة العلوي يفتح مساعدة الصفحة دي
    if (document.body.classList.contains("framed")) {
        const btn = _frameControl("helpToggleBtn");
        if (btn) {
            btn.click();
            _anchorFrameHelpUnderButton();   // تطلع ملاصقة للزر تحت البار مباشرة
        }
        return;
    }
    $("help-panel").classList.toggle("hidden");
});

// نخلّي لوحة مساعدة الصفحة المفتوحة تظهر ملاصقة لزر المساعدة (نفس عمود الزر،
// تحت البار العلوي مباشرة). الـ iframe نفس الأصل فنقدر نظبط ستايلها.
function _anchorFrameHelpUnderButton() {
    const doc = _frameDoc();
    if (!doc) return;
    const panel = doc.getElementById("helpPanel");
    if (!panel) return;
    const r = $("user-menu-btn").getBoundingClientRect();
    panel.style.position = "fixed";
    panel.style.top = "6px";                                   // تحت البار مباشرة
    panel.style.left = Math.max(8, Math.round(r.left)) + "px"; // نفس عمود الزر
    panel.style.right = "auto";
}
$("help-close-btn").addEventListener("click", () => {
    $("help-panel").classList.add("hidden");
});
