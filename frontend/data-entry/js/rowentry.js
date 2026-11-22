// rowentry.js — كارت «إدخال صف يدوي»: نموذج ديناميكي حسب schema الجدول،
// مع combobox للأعمدة اللي ليها قوائم (lookup)، وحفظ صف واحد بسرعة.
import { $, edEsc, edAttr, showNotif, ceLog } from "./core.js";
import { setActive } from "./state.js";

const ROWL = {
    ar: { open: "إدخال صف يدوي", saved: "تم إدخال الصف ✓", needtable: "اختار الجدول الأول",
          empty: "املأ حقل واحد على الأقل", loading: "جاري تحميل الحقول…",
          hint: "اختار الجدول من القائمة الجانبية عشان يظهر النموذج.", noneed: "الجدول ده مفيهوش حقول للإدخال اليدوي.",
          field: "حقل", pk: "مفتاح" },
    en: { open: "Row entry", saved: "Row inserted ✓", needtable: "Pick a table first",
          empty: "Fill at least one field", loading: "Loading fields…",
          hint: "Pick a table from the sidebar to show the form.", noneed: "This table has no manual-entry fields.",
          field: "field", pk: "key" }
};
export const rowL = () => ROWL[(pzI18n.getLang && pzI18n.getLang() === "en") ? "en" : "ar"];
let rowFields = [];

// النموذج يتزامن مع الجدول المختار: فيه جدول = أعمدة + أزرار؛ مفيش = تلميح فاضي
export function rowSyncForm() {
    if ($("ce-row-table").value) {
        $("ce-row-actions").classList.remove("hidden");
        $("ce-row-status").textContent = "";
        rowLoadSchema();
    } else {
        $("ce-row-actions").classList.add("hidden");
        $("ce-row-hint").textContent = rowL().hint;
        $("ce-row-form").innerHTML = "";
    }
}
// اختيار الجدول جوّه كارت الصف: يفعّل لوحة الصف ويحدّث النموذج
$("ce-row-table").addEventListener("change", () => setActive("row"));

async function rowLoadSchema() {
    const table = $("ce-row-table").value;
    $("ce-row-hint").textContent = rowL().loading;
    $("ce-row-form").innerHTML = "";
    try {
        const d = await (await fetch(`/api/table-schema?table=${encodeURIComponent(table)}`)).json();
        if (!d.success) { $("ce-row-hint").textContent = d.message || "خطأ"; return; }
        rowFields = d.fields || [];
        if (!rowFields.length) { $("ce-row-hint").textContent = rowL().noneed; return; }
        $("ce-row-hint").textContent = `${table} — ${rowFields.length} ${rowL().field}`;
        $("ce-row-form").innerHTML = rowFields.map((f, i) => {
            const req = f.required ? '<span class="req">*</span>' : "";
            const pk = f.is_pk ? `<span class="pk-badge">${rowL().pk}</span>` : "";
            let input;
            if (f.lookup) {
                // combobox ثنائي: بحث بالاسم/الكود؛ الاختيار بيملأ العمود النصّي و/أو الرقمي معًا
                const hidText = f.lookup.text_col ? `<input type="hidden" data-col="${edAttr(f.lookup.text_col)}">` : "";
                const hidId = f.lookup.id_col ? `<input type="hidden" data-col="${edAttr(f.lookup.id_col)}">` : "";
                input = `<div class="lk-combo" data-lk="${i}">
                    <input class="lk-input" type="text" autocomplete="off" placeholder="اكتب اسم أو كود…">
                    <div class="lk-list" hidden></div>${hidText}${hidId}</div>`;
            } else if (f.is_long) {
                input = `<textarea data-col="${edAttr(f.name)}"></textarea>`;
            } else {
                input = `<input data-col="${edAttr(f.name)}" type="${f.category === "date" ? "date" : "text"}"` +
                  `${f.category === "date" ? ' class="pz-date"' : ""}` +
                  `${f.category === "number" ? ' inputmode="decimal"' : ""}${f.maxlen ? ` maxlength="${f.maxlen}"` : ""}>`;
            }
            return `<div class="rf-field"><label>${edEsc(f.name)}${req}${pk}</label>${input}</div>`;
        }).join("");
        // ربط سلوك الـcombobox لكل حقل lookup
        $("ce-row-form").querySelectorAll(".lk-combo").forEach(el => rowBindCombo(el, rowFields[+el.dataset.lk].lookup));
    } catch (_) { $("ce-row-hint").textContent = "خطأ في الاتصال"; }
}
// combobox: بحث بالاسم أو الكود؛ الاختيار يملأ (النص + الـid) المخفيين
function rowBindCombo(root, lk) {
    const inp = root.querySelector(".lk-input");
    const list = root.querySelector(".lk-list");
    const hidText = root.querySelector('input[type=hidden][data-col="' + (lk.text_col || "\0") + '"]');
    const hidId = root.querySelector('input[type=hidden][data-col="' + (lk.id_col || "\0") + '"]');
    const opts = lk.options || [];
    function setSel(o) {
        inp.value = o ? o.label : "";
        if (hidText) hidText.value = o ? o.label : "";
        if (hidId) hidId.value = o ? o.id : "";
        inp.classList.toggle("lk-ok", !!o);
    }
    function render(q) {
        q = (q || "").trim().toLowerCase();
        const m = opts.filter(o => !q || o.label.toLowerCase().includes(q) || String(o.id).includes(q)).slice(0, 50);
        list.innerHTML = m.map(o => `<div class="lk-opt" data-id="${edAttr(String(o.id))}">${edEsc(o.label)} <span class="lk-id">#${edEsc(String(o.id))}</span></div>`).join("")
            || `<div class="lk-none">مفيش نتيجة</div>`;
        list.hidden = false;
    }
    inp.addEventListener("focus", () => render(inp.value));
    inp.addEventListener("input", () => { root._touched = true; render(inp.value); });
    inp.addEventListener("blur", () => setTimeout(() => {
        list.hidden = true;
        // لو اللي اتكتب مطابق تمامًا لاسم أو كود → اختاره؛ غير كده صفّي
        const v = inp.value.trim().toLowerCase();
        const exact = opts.find(o => o.label.toLowerCase() === v || String(o.id) === inp.value.trim());
        setSel(exact || null);
    }, 180));
    list.addEventListener("mousedown", (e) => {
        const d = e.target.closest(".lk-opt"); if (!d) return;
        e.preventDefault();
        setSel(opts.find(o => String(o.id) === d.dataset.id) || null);
        list.hidden = true;
    });
}
function rowClear() { $("ce-row-form").querySelectorAll("input,textarea").forEach(x => x.value = ""); }
async function rowSave() {
    if ($("ce-row-save").disabled) return;
    const table = $("ce-row-table").value, values = {};
    $("ce-row-form").querySelectorAll("[data-col]").forEach(x => { const v = x.value.trim(); if (v !== "") values[x.dataset.col] = v; });
    const st = $("ce-row-status");
    if (!Object.keys(values).length) { showNotif(rowL().empty, "error"); st.className = "ce-hint err"; st.textContent = rowL().empty; return; }
    $("ce-row-save").disabled = true;
    st.className = "ce-hint"; st.textContent = "…";
    try {
        const d = await (await pzPostJSON("/api/insert-row", { table, values })).json();
        if (d.success) {
            showNotif(rowL().saved, "success");
            st.className = "ce-hint ok"; st.textContent = rowL().saved;
            ceLog(`➕ ${rowL().saved} — ${table}`, "ok");
            (d.logs || []).forEach(l => ceLog(l, "dim"));
            rowClear();
        } else {
            showNotif(d.message || "فشل الإدخال", "error");
            st.className = "ce-hint err"; st.textContent = d.message || "فشل الإدخال";
            (d.logs || []).forEach(l => ceLog(l, "err"));
        }
    } catch (_) { showNotif("خطأ في الاتصال", "error"); st.className = "ce-hint err"; st.textContent = "خطأ في الاتصال"; }
    finally { $("ce-row-save").disabled = false; }
}
$("ce-row-clear").addEventListener("click", rowClear);
$("ce-row-save").addEventListener("click", rowSave);
// اختصارات: Enter في حقل input يحفظ · Ctrl+Enter في أي مكان (بما فيه textarea) يحفظ · Esc يفرّغ
$("ce-row-form").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); rowSave(); }
    else if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); rowSave(); }
    else if (e.key === "Escape") { e.preventDefault(); rowClear(); }
});
