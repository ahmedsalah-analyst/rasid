// myops.js — كارت «سجل عملياتي / التراجع»: عرض عمليات الجلسة على الجدول + زر التراجع.
import { $, showNotif, ceLog, edEsc } from "./core.js";
import { setActive } from "./state.js";

export async function uoLoad() {
    const t = $("ce-uo-table").value;
    const list = $("ce-uo-list"), btn = $("ce-uo-undo");
    const cnt = $("ce-uo-count"); const setCnt = n => { if (cnt) cnt.textContent = n == null ? "" : (n + " عملية"); };
    if (!t) { list.innerHTML = ""; btn.disabled = true; setCnt(null); return; }
    list.innerHTML = '<div class="ce-hint">جارٍ التحميل…</div>';
    try {
        const d = await (await fetch(`/api/my-operations?table=${encodeURIComponent(t)}`)).json();
        if (!d.success) { list.innerHTML = `<div class="ce-hint">${edEsc(d.message || "خطأ")}</div>`; btn.disabled = true; setCnt(null); return; }
        if (!d.items.length) { list.innerHTML = '<div class="ce-hint">مفيش عمليات في جلستك على الجدول ده.</div>'; btn.disabled = true; setCnt(0); return; }
        btn.disabled = !d.can_undo;
        setCnt(d.items.length);
        const ico = { INSERT: "add_box", UPDATE: "published_with_changes", DELETE: "delete_sweep", UNDO: "undo", RESTORE: "restore" };
        const rows = d.items.map((it, i) => {
            const op = (it.op || "").toUpperCase();
            const top = (i === 0 && d.can_undo) ? " uo-top" : "";
            const badge = (i === 0 && d.can_undo) ? ' <span class="uo-badge">الأحدث</span>' : "";
            return `<tr class="uo-tr${top}">
                <td class="uo-ic-td"><span class="material-symbols-outlined uo-ic">${ico[op] || "history"}</span></td>
                <td class="uo-op">${edEsc(it.op_ar || it.op || "")}${badge}</td>
                <td class="num">${it.rows != null ? edEsc(it.rows) : ""}</td>
                <td class="uo-meta">${edEsc(it.at || "")}</td>
                <td class="uo-st">${it.status === "success" ? "✓" : edEsc(it.status || "")}</td>
            </tr>`;
        }).join("");
        list.innerHTML = `<table class="uo-table pz-table pz-zebra">
            <thead><tr><th></th><th>العملية</th><th>الصفوف</th><th>الوقت</th><th>الحالة</th></tr></thead>
            <tbody>${rows}</tbody></table>`;
    } catch (_) { list.innerHTML = '<div class="ce-hint">خطأ في الاتصال</div>'; btn.disabled = true; setCnt(null); }
}
$("ce-uo-table").addEventListener("change", () => { setActive("myops"); uoLoad(); });
$("ce-uo-undo").addEventListener("click", async () => {
    const t = $("ce-uo-table").value;
    if (!t) { showNotif("اختر الجدول الأول", "error"); return; }
    const ok = await pzConfirm({ danger: true, titleAr: "تراجع", titleEn: "Undo",
        messageAr: `تتراجع عن آخر عملية على «${t}»؟`, messageEn: `Undo last operation on "${t}"?` });
    if (!ok) return;
    $("ce-uo-undo").disabled = true;
    try {
        const d = await (await pzPostJSON("/api/undo-last", { table: t })).json();
        if (d.success) { showNotif(d.message || "تم التراجع", "success"); ceLog(`↩️ ${d.message}`, "ok"); }
        else { showNotif(d.message || "مفيش تراجع", "error"); ceLog(`⚠️ ${d.message}`, "dim"); }
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    finally { uoLoad(); }   // يعيد التحميل ويظبط الزر تلقائي
});
