// review.js — كارت «مراجعة البيانات»: تبويبات المعاينة / سجل النشاط / سلة المحذوفات،
// بحث وفلترة وترتيب المعاينة، الاسترجاع من المحذوفات، وأزرار تحميل (الكل/المعروض).
import { $, edEsc, edAttr, showNotif, ceLog, ceDownload, searchQS, resetSearch, toggleDateRange } from "./core.js";
import { setActive } from "./state.js";

let revTab = "preview", revPage = 1, revPages = 1;
let revSort = "", revDir = "asc", revDateCols = new Set(), revColsReady = false;
export const revTable = () => $("ce-rev-table").value;

// شريط التبويبات يظهر بس لما يكون في جدول متختار — غير كده صندوق فاضي نضيف
export function revToolbar(show) {
    const tb = document.querySelector("#ce-review .rev-tabs");
    if (tb) tb.style.display = show ? "" : "none";
}
export function revBlank() { revToolbar(false); $("ce-rev-search").style.display = "none"; $("ce-rev-content").innerHTML = ""; }

// ── بحث المعاينة (المنطق المشترك مع تعديل الجدول في core.js) ──
function revSearchQS() { return searchQS("ce-rev", revDateCols, revSort, revDir); }
function revResetSearch() { resetSearch("ce-rev", revDateCols); }
function revToggleDateRange() { toggleDateRange("ce-rev", revDateCols); }
function revFillFcol(cols) {
    const sel = $("ce-rev-fcol"), cur = sel.value;
    sel.innerHTML = '<option value="">— كل الأعمدة —</option>' +
        cols.map(c => `<option value="${edAttr(c)}">${edEsc(c)}</option>`).join("");
    sel.value = cur;
}
let revTimer = null;
const revDebounced = () => { clearTimeout(revTimer); revTimer = setTimeout(() => { revPage = 1; revLoad(); }, 300); };
$("ce-rev-q").addEventListener("input", revDebounced);
["ce-rev-dfrom", "ce-rev-dto"].forEach(id => $(id).addEventListener("change", () => { revPage = 1; revLoad(); }));
$("ce-rev-fcol").addEventListener("change", () => { revToggleDateRange(); revPage = 1; revLoad(); });
$("ce-rev-clear").addEventListener("click", () => { revResetSearch(); revPage = 1; revLoad(); });
// ترتيب بالضغط على رأس عمود المعاينة
$("ce-rev-content").addEventListener("click", (e) => {
    const th = e.target.closest(".te-th"); if (!th) return;
    const c = th.dataset.col;
    if (revSort === c) revDir = (revDir === "asc" ? "desc" : "asc");
    else { revSort = c; revDir = "asc"; }
    revPage = 1; revLoad();
});

// اختيار الجدول جوّه كارت المراجعة: يرجّع للصفحة 1 وتبويب المعاينة + يفعّل اللوحة
$("ce-rev-table").addEventListener("change", () => {
    revPage = 1; revTab = "preview"; revSort = ""; revColsReady = false; revResetSearch();
    document.querySelectorAll("#ce-review .rev-tab").forEach(x => x.classList.toggle("active", x.dataset.tab === "preview"));
    setActive("review");
});
document.querySelectorAll("#ce-review .rev-tab").forEach(t => t.addEventListener("click", () => {
    revTab = t.dataset.tab; revPage = 1;
    document.querySelectorAll("#ce-review .rev-tab").forEach(x => x.classList.toggle("active", x === t));
    revLoad();
}));
$("ce-rev-prev").addEventListener("click", () => { if (revPage > 1) { revPage--; revLoad(); } });
$("ce-rev-next").addEventListener("click", () => { if (revPage < revPages) { revPage++; revLoad(); } });

export async function revLoad() {
    const table = revTable(); if (!table) { revBlank(); return; }
    revToolbar(true);
    $("ce-rev-search").style.display = (revTab === "preview") ? "" : "none";   // البحث في المعاينة بس
    $("ce-rev-status").textContent = "…";
    $("ce-rev-content").innerHTML = "";
    $("ce-rev-pager").style.display = (revTab === "preview") ? "" : "none";
    try {
        if (revTab === "preview") await revPreview(table);
        else if (revTab === "activity") await revActivity(table);
        else if (revTab === "trash") await revTrash(table);
    } catch (_) { $("ce-rev-content").innerHTML = `<div class="rev-empty">خطأ في الاتصال</div>`; }
    $("ce-rev-status").textContent = "";
}
async function revPreview(table) {
    const d = await (await fetch(`/api/table-rows?table=${encodeURIComponent(table)}&page=${revPage}&${revSearchQS()}`)).json();
    if (!d.success) { $("ce-rev-content").innerHTML = ""; return; }
    revPages = d.pages || 1;
    revDateCols = new Set(d.date_cols || []);
    if (!revColsReady) { revFillFcol(d.columns); revColsReady = true; }
    $("ce-rev-count").textContent = `${d.total} نتيجة`;
    if (!d.rows.length) { $("ce-rev-content").innerHTML = '<div class="rev-empty">مفيش نتائج للبحث</div>'; }
    else {
        const cols = d.columns;
        const arrow = c => revSort === c ? (revDir === "asc" ? " ▲" : " ▼") : "";
        const thead = "<thead><tr>" + cols.map(c => `<th class="te-th" data-col="${edAttr(c)}">${edEsc(c)}${arrow(c)}</th>`).join("") + "</tr></thead>";
        const tbody = "<tbody>" + d.rows.map(r => "<tr>" + cols.map(c => `<td>${edEsc(r[c] == null ? "" : r[c])}</td>`).join("") + "</tr>").join("") + "</tbody>";
        $("ce-rev-content").innerHTML = `<table class="rev-table pz-table pz-zebra">${thead}${tbody}</table>`;
    }
    $("ce-rev-pageinfo").textContent = `${d.page} / ${revPages}`;
    $("ce-rev-prev").disabled = d.page <= 1; $("ce-rev-next").disabled = d.page >= revPages;
}
async function revActivity(table) {
    const d = await (await fetch(`/api/table-activity?table=${encodeURIComponent(table)}`)).json();
    const opAr = { INSERT: "إضافة", UPDATE: "تعديل", DELETE: "حذف", EDIT: "تعديل ملف" };
    const rows = (d.items || []).map(it => {
        const op = (it.operation || "").toUpperCase();
        const cls = op === "DELETE" ? "op-delete" : op === "UPDATE" ? "op-update" : op === "INSERT" ? "op-insert" : "";
        const err = it.status && it.status !== "success" && it.status !== "ok";
        return `<div class="rev-row ${cls} ${err ? "is-error" : ""}">
            <div class="rr-main"><div>${edEsc(opAr[op] || op)}${it.rows ? ` · ${it.rows} صف` : ""} <span style="color:var(--text-muted)">(${edEsc(it.source || "")})</span></div>
            <div class="rr-sub">${edEsc(it.by || "—")} · ${edEsc(it.at || "")}${it.ip ? " · " + edEsc(it.ip) : ""}</div></div></div>`;
    }).join("");
    $("ce-rev-content").innerHTML = rows || "";
}
async function revTrash(table) {
    const d = await (await fetch(`/api/table-deleted?table=${encodeURIComponent(table)}`)).json();
    if (!d.supported) { $("ce-rev-content").innerHTML = `<div class="rev-empty">الجدول ده مبيدعمش الحذف/الاسترجاع</div>`; return; }
    const items = d.items || [];
    if (!items.length) { $("ce-rev-content").innerHTML = '<div class="rev-empty">سلة المحذوفات فاضية</div>'; return; }
    // جدول موحّد بـtickboxes (pz-table data-checkbox) + زر استرجاع المحدد — نفس نمط لوحة الأدمن
    const thead = `<thead><tr><th>المفتاح</th><th>الوصف</th></tr></thead>`;
    const tbody = "<tbody>" + items.map(it =>
        `<tr data-pk="${edAttr(JSON.stringify(it.pk))}"><td>${edEsc(keyLabel(it.pk))}</td><td>${edEsc(it.label || "")}</td></tr>`).join("") + "</tbody>";
    $("ce-rev-content").innerHTML =
        `<div class="rev-trash-bar"><button id="ce-restore-sel" class="pz-btn sm" disabled>` +
        `<i class="fa-solid fa-rotate-left"></i> استرجاع المحدد (<span id="ce-restore-n">0</span>)</button></div>` +
        `<table class="rev-table pz-table pz-zebra" data-checkbox>${thead}${tbody}</table>`;
}
function _revSelPks() {
    return [].slice.call(document.querySelectorAll("#ce-rev-content .pz-ck-row:checked"))
        .map(c => JSON.parse(c.closest("tr").dataset.pk));   // المفتاح الكامل (قيمة أو {عمود: قيمة})
}
// المفتاح للعرض: القيمة نفسها، أو قيم المفتاح المركّب مفصولة بـ /
function keyLabel(k) { return (k && typeof k === "object") ? Object.values(k).join(" / ") : String(k); }
function _revUpdSel() {
    const n = _revSelPks().length, btn = $("ce-restore-sel"), s = $("ce-restore-n");
    if (s) s.textContent = n;
    if (btn) btn.disabled = n === 0;
}
// تحديث عدّاد المحدد
$("ce-rev-content").addEventListener("change", (e) => {
    if (e.target.classList && e.target.classList.contains("pz-ck")) _revUpdSel();
});
// استرجاع المحدد (جماعي)
$("ce-rev-content").addEventListener("click", async (e) => {
    const btn = e.target.closest("#ce-restore-sel"); if (!btn) return;
    const pks = _revSelPks(); if (!pks.length) return;
    const ok = await pzConfirm({ titleAr: "استرجاع المحدد", titleEn: "Restore selected",
        messageAr: `تسترجع ${pks.length} صف من سلة المحذوفات؟`, messageEn: `Restore ${pks.length} rows from trash?`,
        confirmText: (pzI18n.getLang && pzI18n.getLang() === "en") ? "Restore" : "استرجاع" });
    if (!ok) return;
    btn.disabled = true;
    try {
        const d = await (await pzPostJSON("/api/table-restore", { table: revTable(), pks })).json();
        if (d.success) {
            const r = d.restored != null ? d.restored : pks.length;
            showNotif(r < pks.length ? `استرجع ${r} من ${pks.length}` : `تم استرجاع ${r}`, r > 0 ? "success" : "error");
            ceLog(`↩️ استرجاع ${r} صف — ${revTable()}`, "ok");
            revLoad();
        } else { showNotif(d.message || "فشل الاسترجاع", "error"); btn.disabled = false; }
    } catch (_) { showNotif("خطأ في الاتصال", "error"); btn.disabled = false; }
});

// ── التحميل من كارت «مراجعة البيانات» (تاب المعاينة): الكل + المعروض ──
$("ce-rev-dl-all").addEventListener("click", async () => {
    const t = revTable();
    if (!t) { showNotif("اختر الجدول الأول", "error"); return; }
    if (await ceDownload("/api/export-table?table=" + encodeURIComponent(t), `${t}.xlsx`))
        showNotif("تم تحميل الجدول كامل", "ok");
});
$("ce-rev-dl-view").addEventListener("click", async () => {
    const t = revTable();
    if (!t) { showNotif("اختر الجدول الأول", "error"); return; }
    if (await ceDownload(`/api/export-filtered?table=${encodeURIComponent(t)}&${revSearchQS()}`, `${t}_filtered.xlsx`))
        showNotif("تم تحميل النتيجة المعروضة", "ok");
});
