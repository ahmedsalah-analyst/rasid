// reference.js — كارت «القوائم المرجعية»: إدارة قيم جداول الـlookup الصغيرة.
// إضافة/تعديل/حذف قيمة. التعديل (rename) بيتصحّح تلقائياً (cascade) في كل الصفوف
// المرتبطة بعد تحذير بعددها. الحذف ممنوع لو القيمة مستخدمة (مع تصدير xlsx بيها).
import { $, edEsc, edAttr, showNotif, ceLog } from "./core.js";
import { setActive } from "./state.js";

let refIdCol = null, refLabelCol = null, refEditable = new Set();
const refTable = () => $("ce-reftable").value;

// يظهر الكارت للأدمن/المحرّر بس، ويملا قائمة الجداول المرجعية
export async function refInit(perms) {
    if (perms !== "admin" && perms !== "editor") return;
    try {
        const d = await (await fetch("/api/reference/tables")).json();
        if (!d.success) return;
        const sel = $("ce-reftable");
        (d.tables || []).forEach(t => {
            const o = document.createElement("option");
            o.value = t.name; o.textContent = `${t.name} (${t.count})`;
            sel.appendChild(o);
        });
        $("ce-refcard").style.display = "";   // أظهر الكارت
    } catch (_) { /* لو فشل، الكارت يفضل مخفي */ }
}

$("ce-reftable").addEventListener("change", () => { refIdCol = null; setActive("reference"); });

export async function refLoad() {
    const table = refTable();
    if (!table) { $("ce-ref-content").innerHTML = ""; $("ce-ref-count").textContent = ""; return; }
    $("ce-ref-status").textContent = "…"; $("ce-ref-content").innerHTML = "";
    try {
        const d = await (await fetch(`/api/reference/rows?table=${encodeURIComponent(table)}`)).json();
        if (!d.success) { $("ce-ref-status").textContent = d.message || "خطأ"; return; }
        refIdCol = d.id_col; refLabelCol = d.label_col; refEditable = new Set(d.editable || []);
        refRender(d.rows || []);
        $("ce-ref-count").textContent = `${(d.rows || []).length} قيمة`;
        $("ce-ref-status").textContent = "";
    } catch (_) { $("ce-ref-status").textContent = "خطأ في الاتصال"; }
}

function refRender(rows) {
    if (!refLabelCol) { $("ce-ref-content").innerHTML = '<div class="rev-empty">مفيش عمود اسم معروف للقائمة دي</div>'; return; }
    if (!rows.length) { $("ce-ref-content").innerHTML = '<div class="rev-empty">القائمة فاضية — أضف قيمة من فوق</div>'; return; }
    const head = `<thead><tr><th>#</th><th>${edEsc(refLabelCol)}</th><th></th></tr></thead>`;
    const body = rows.map(r => {
        const idv = r[refIdCol], lbl = r[refLabelCol] == null ? "" : r[refLabelCol];
        return `<tr data-id="${edAttr(String(idv))}">
            <td class="te-ro">${edEsc(String(idv))}</td>
            <td><input class="te-cell ref-lbl" value="${edAttr(String(lbl))}"></td>
            <td class="te-actions">
                <button class="ref-save" title="حفظ (بيصحّح كل الصفوف المرتبطة)">💾</button>
                <button class="ref-del" title="حذف">🗑</button>
            </td></tr>`;
    }).join("");
    $("ce-ref-content").innerHTML = `<table class="rev-table te-table pz-table pz-zebra">${head}<tbody>${body}</tbody></table>`;
}

// إضافة قيمة جديدة
async function refAdd() {
    const table = refTable(), val = $("ce-ref-new").value.trim();
    if (!table) { showNotif("اختار القائمة الأول", "error"); return; }
    if (!val) { showNotif("اكتب القيمة", "error"); return; }
    if (!refLabelCol) { showNotif("حمّل القائمة الأول", "error"); return; }
    $("ce-ref-add").disabled = true;
    try {
        const values = {}; values[refLabelCol] = val;
        const d = await (await pzPostJSON("/api/reference/insert", { table, values })).json();
        if (d.success) {
            showNotif("تمت الإضافة ✓", "success"); ceLog(`➕ ${table}: «${val}»`, "ok");
            $("ce-ref-new").value = ""; refLoad();
        } else showNotif(d.message || "فشل الإضافة", "error");
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    finally { $("ce-ref-add").disabled = false; }
}

// حفظ تعديل (rename) — بتحذير cascade لو مستخدمة
async function refSave(tr) {
    const table = refTable(), id = tr.dataset.id;
    const newLabel = tr.querySelector(".ref-lbl").value.trim();
    if (!newLabel) { showNotif("الاسم مينفعش يكون فاضي", "error"); return; }
    // اعرف الاستخدام الأول عشان نحذّر
    let usage = { count: 0, breakdown: [], label: "" };
    try {
        usage = await (await pzPostJSON("/api/reference/usage", { table, id })).json();
    } catch (_) { /* نكمّل من غير تحذير لو فشل الفحص */ }
    if (usage && usage.count > 0 && String(usage.label) !== newLabel) {
        const where = (usage.breakdown || []).map(b => `${b.main} (${b.count})`).join("، ");
        const ok = await pzConfirm({
            titleAr: "تأكيد التعديل", titleEn: "Confirm edit",
            messageAr: `القيمة «${usage.label}» مستخدمة في ${usage.count} صف.\nالتعديل لـ«${newLabel}» هيتصحّح تلقائياً في:\n${where}\n\nتمام؟`,
            messageEn: `"${usage.label}" is used in ${usage.count} rows.\nRenaming to "${newLabel}" will cascade to:\n${where}\n\nProceed?`
        });
        if (!ok) return;
    }
    const b = tr.querySelector(".ref-save"); if (b) b.disabled = true;
    try {
        const values = {}; values[refLabelCol] = newLabel;
        const d = await (await pzPostJSON("/api/reference/update", { table, id, values })).json();
        if (d.success) {
            const casc = Object.entries(d.cascaded || {});
            const extra = casc.length ? ` — اتصحّح ${casc.reduce((a, [, n]) => a + n, 0)} صف` : "";
            showNotif("تم التعديل ✓" + extra, "success");
            ceLog(`✏️ ${table}: «${newLabel}»${extra}`, "ok");
            refLoad();
        } else showNotif(d.message || "فشل التعديل", "error");
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    finally { const x = tr.querySelector(".ref-save"); if (x) x.disabled = false; }
}

// حذف — ممنوع لو مستخدمة؛ بيعرض تصدير xlsx بالصفوف
async function refDel(tr) {
    const table = refTable(), id = tr.dataset.id;
    const lbl = tr.querySelector(".ref-lbl").value.trim();
    const ok = await pzConfirm({
        danger: true, titleAr: "حذف قيمة", titleEn: "Delete value",
        messageAr: `تمسح «${lbl}» من «${table}»؟`, messageEn: `Delete "${lbl}" from "${table}"?`
    });
    if (!ok) return;
    try {
        const d = await (await pzPostJSON("/api/reference/delete", { table, id })).json();
        if (d.success && d.deleted) {
            showNotif("تم الحذف ✓", "success"); ceLog(`🗑 ${table}: «${lbl}»`, "ok"); tr.remove();
        } else if (d.blocked) {
            const where = (d.breakdown || []).map(b => `${b.main} (${b.count})`).join("، ");
            const exp = await pzConfirm({
                titleAr: "مينفعش الحذف", titleEn: "Cannot delete",
                messageAr: `«${lbl}» مستخدمة في ${d.count} صف:\n${where}\n\nتحمّل ملف إكسيل بالصفوف دي عشان تصحّحها؟`,
                messageEn: `"${lbl}" is used in ${d.count} rows:\n${where}\n\nDownload an Excel of these rows to fix them?`,
                okAr: "تحميل", okEn: "Download"
            });
            if (exp) window.location.href = `/api/reference/usage-export?table=${encodeURIComponent(table)}&id=${encodeURIComponent(id)}`;
        } else showNotif(d.message || "فشل الحذف", "error");
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
}

$("ce-ref-add").addEventListener("click", refAdd);
$("ce-ref-new").addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); refAdd(); } });
$("ce-ref-content").addEventListener("click", (e) => {
    const tr = e.target.closest("tr[data-id]"); if (!tr) return;
    if (e.target.closest(".ref-save")) refSave(tr);
    else if (e.target.closest(".ref-del")) refDel(tr);
});
