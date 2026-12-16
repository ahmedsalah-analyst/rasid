// tableedit.js — كارت «تعديل الجدول»: تعديل/حذف صفوف موجودة مباشرة،
// بحث وفلترة وترتيب، وحفظ الخلايا القابلة للتعديل حسب صلاحيات الأعمدة.
import { $, edEsc, edAttr, showNotif, ceLog, searchQS, resetSearch, toggleDateRange } from "./core.js";
import { setActive } from "./state.js";

let tedPage = 1, tedPages = 1, tedPkCols = [], tedEditable = new Set(), tedSoft = true;
// القيم الأصلية لكل صف معروض (بالمفتاح) — بتتبعت مع التعديل عشان السيرفر يرفض لو حد عدّل الصف قبلنا
const tedOriginal = new Map();
let tedSort = "", tedDir = "asc", tedDateCols = new Set(), tedColsReady = false;
const tedTable = () => $("ce-edit-table").value;
$("ce-edit-table").addEventListener("change", () => { teResetSearch(); tedSort = ""; tedColsReady = false; setActive("edittable"); });
$("ce-te-prev").addEventListener("click", () => { if (tedPage > 1) { tedPage--; teLoad(tedPage); } });
$("ce-te-next").addEventListener("click", () => { if (tedPage < tedPages) { tedPage++; teLoad(tedPage); } });

// بحث/فلترة/ترتيب (المنطق المشترك مع المراجعة في core.js)
function teSearchQS() { return searchQS("ce-te", tedDateCols, tedSort, tedDir); }
function teResetSearch() { resetSearch("ce-te", tedDateCols); }
function teToggleDateRange() { toggleDateRange("ce-te", tedDateCols); }

export async function teLoad(page) {
    const table = tedTable(); if (!table) { $("ce-te-content").innerHTML = ""; return; }
    tedPage = page || 1;
    $("ce-te-status").textContent = "…"; $("ce-te-content").innerHTML = "";
    try {
        // الأعمدة القابلة للتعديل + الـpk (مرة واحدة لكل جدول)
        if (!tedColsReady) {
            const meta = await (await fetch(`/api/table-editcols?table=${encodeURIComponent(table)}`)).json();
            if (!meta.success) { $("ce-te-status").textContent = meta.message || "خطأ"; return; }
            tedPkCols = meta.pk_cols || []; tedEditable = new Set(meta.editable || []); tedSoft = meta.soft_delete !== false;
        }
        const d = await (await fetch(`/api/table-rows?table=${encodeURIComponent(table)}&page=${tedPage}&${teSearchQS()}`)).json();
        if (!d.success) { $("ce-te-status").textContent = d.message || "خطأ"; return; }
        tedPages = d.pages || 1;
        if (!tedPkCols.length) tedPkCols = d.pk_cols || [];
        tedDateCols = new Set(d.date_cols || []);
        if (!tedColsReady) { teFillFcol(d.columns); tedColsReady = true; }
        teRender(d.columns, d.rows);
        $("ce-te-pageinfo").textContent = `${d.page} / ${tedPages}`;
        $("ce-te-count").textContent = `${d.total} نتيجة`;
        $("ce-te-prev").disabled = d.page <= 1; $("ce-te-next").disabled = d.page >= tedPages;
        $("ce-te-status").textContent = "";
    } catch (_) { $("ce-te-status").textContent = "خطأ في الاتصال"; }
}

function teFillFcol(cols) {
    const sel = $("ce-te-fcol"), cur = sel.value;
    sel.innerHTML = '<option value="">— كل الأعمدة —</option>' +
        cols.map(c => `<option value="${edAttr(c)}">${edEsc(c)}</option>`).join("");
    sel.value = cur;
}

// مستمعو البحث (debounce)
let teTimer = null;
const teDebounced = () => { clearTimeout(teTimer); teTimer = setTimeout(() => teLoad(1), 300); };
$("ce-te-q").addEventListener("input", teDebounced);
["ce-te-dfrom", "ce-te-dto"].forEach(id => $(id).addEventListener("change", () => teLoad(1)));
$("ce-te-fcol").addEventListener("change", () => { teToggleDateRange(); teLoad(1); });
$("ce-te-clear").addEventListener("click", () => { teResetSearch(); teLoad(1); });

function teRender(cols, rows) {
    if (!rows.length) { $("ce-te-content").innerHTML = '<div class="rev-empty">مفيش نتائج للبحث</div>'; return; }
    const arrow = c => tedSort === c ? (tedDir === "asc" ? " ▲" : " ▼") : "";
    const thead = "<thead><tr>" + cols.map(c => `<th class="te-th" data-col="${edAttr(c)}">${edEsc(c)}${arrow(c)}</th>`).join("") + "<th></th></tr></thead>";
    const body = rows.map(r => {
        const keyText = JSON.stringify(r._key);
        tedOriginal.set(keyText, r);
        const tds = cols.map(c => {
            const v = r[c] == null ? "" : r[c];
            const isDate = tedDateCols.has(c);
            const editable = tedEditable.has(c) && !tedPkCols.includes(c);
            if (!editable) {
                const disp = (isDate && v !== "" && window.PZFmt) ? window.PZFmt.date(v) : v;
                return `<td class="te-ro">${edEsc(disp)}</td>`;
            }
            if (isDate) {
                // خانة تاريخ موحّدة (pz-date) — القيمة ISO للحفظ، والعرض يوم/شهر/سنة من المتصفح
                const iso = (v !== "" && window.PZFmt) ? (window.PZFmt.toISO(v) || "") : "";
                return `<td><input class="te-cell pz-date sm" data-col="${edAttr(c)}" value="${edAttr(iso)}"></td>`;
            }
            return `<td><input class="te-cell" data-col="${edAttr(c)}" value="${edAttr(String(v))}"></td>`;
        }).join("");
        return `<tr data-pk="${edAttr(keyText)}">${tds}
            <td class="te-actions">
                <button class="te-save" title="حفظ الصف">💾</button>
                <button class="te-del" title="حذف الصف">🗑</button>
            </td></tr>`;
    }).join("");
    $("ce-te-content").innerHTML = `<table class="rev-table te-table pz-table pz-zebra">${thead}<tbody>${body}</tbody></table>`;
}

// ترتيب بالضغط على رأس العمود
$("ce-te-content").addEventListener("click", (e) => {
    const th = e.target.closest(".te-th"); if (!th) return;
    const c = th.dataset.col;
    if (tedSort === c) tedDir = (tedDir === "asc" ? "desc" : "asc");
    else { tedSort = c; tedDir = "asc"; }
    teLoad(1);
});

$("ce-te-content").addEventListener("click", async (e) => {
    const tr = e.target.closest("tr[data-pk]"); if (!tr) return;
    const keyText = tr.dataset.pk, key = JSON.parse(keyText), table = tedTable();
    const keyLabel = (key && typeof key === "object") ? Object.values(key).join(" / ") : String(key);
    if (e.target.closest(".te-save")) {
        const values = {};
        tr.querySelectorAll(".te-cell").forEach(x => { values[x.dataset.col] = x.value; });
        const original = tedOriginal.get(keyText) || null;
        e.target.closest(".te-save").disabled = true;
        try {
            const res = await pzPostJSON("/api/update-row", { table, pk: key, values, original });
            const d = await res.json();
            if (d.success) {
                showNotif(`تم التعديل (${d.updated})`, "success"); ceLog(`✏️ تعديل صف ${keyLabel} — ${table}`, "ok");
                if (original) Object.assign(original, values);   // التعديل الجاي يتقارن بالقيم الجديدة
            } else if (d.conflict) {
                showNotif(d.message, "error"); ceLog(`⚠️ ${d.message}`, "error");
                tr.classList.add("te-conflict");
            } else showNotif(d.message || "فشل التعديل", "error");
        } catch (_) { showNotif("خطأ في الاتصال", "error"); }
        finally { const b = tr.querySelector(".te-save"); if (b) b.disabled = false; }
    } else if (e.target.closest(".te-del")) {
        const ok = await pzConfirm({ danger: true,
            titleAr: tedSoft ? "حذف صف" : "حذف نهائي",
            titleEn: tedSoft ? "Delete row" : "Permanent delete",
            messageAr: tedSoft ? `تمسح الصف ده من «${table}»؟ تقدر ترجّعه من سلة المحذوفات.`
                               : `الجدول «${table}» مفيهوش حذف قابل للاسترجاع — الصف هيتمسح نهائياً. متأكد؟`,
            messageEn: tedSoft ? `Delete this row from "${table}"? You can restore it from the recycle bin.`
                               : `"${table}" has no recoverable delete — the row will be removed for good. Are you sure?` });
        if (!ok) return;
        try {
            const d = await (await pzPostJSON("/api/delete-row", { table, pk: key, permanent: !tedSoft })).json();
            if (d.success && d.deleted) {
                showNotif(d.soft ? "تم الحذف (قابل للاسترجاع)" : "تم الحذف النهائي", "success");
                ceLog(`🗑 حذف صف ${keyLabel} — ${table}`, "ok"); tr.remove(); tedOriginal.delete(keyText);
            } else showNotif(d.message || "فشل الحذف", "error");
        } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    }
});
