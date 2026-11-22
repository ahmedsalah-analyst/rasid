// tables.js — الجداول المتاحة، ومنتقي الجداول المسموحة للمستخدم (chips + قائمة checkboxes).
// (classic script — بيشارك النطاق العام: $, T, _esc, availableTables, tablesModalUserId, _tablesModal, showNotif, loadUsers)

async function loadAvailableTables() {
    try {
        const res = await fetch(`${location.pathname}api/available-tables`);
        const data = await res.json();
        availableTables = data.tables || [];
        const hint = availableTables.length
            ? T("availTables") + availableTables.join(", ")
            : T("noAvailTables");
        $("available-tables-hint").textContent = hint;
        $("tables-modal-hint").textContent = hint;
    } catch (_) { /* الـ hint مش أساسي، نتجاهل لو فشل */ }
}

// ── منتقي الجداول: chips مختارة + قائمة كل الجداول بـ checkboxes ──
let tablesSelected = new Set();
function openTablesPicker(csv) {
    tablesSelected = new Set((csv || "").split(",").map(s => s.trim()).filter(Boolean));
    $("tables-modal-search").value = "";
    renderTablesPicker();
}
function renderTablesPicker() {
    const q = ($("tables-modal-search").value || "").trim().toLowerCase();
    // كل الخيارات = المتاحة + أي مختار قديم مش في المتاحة (عشان مايتمسحش)
    const all = Array.from(new Set([...availableTables, ...tablesSelected])).sort((a, b) => a.localeCompare(b, "ar"));
    // chips المختارة
    $("tables-modal-chips").innerHTML = tablesSelected.size
        ? Array.from(tablesSelected).map(t =>
            `<span class="tm-chip">${_esc(t)}<button type="button" data-rm="${_esc(t)}" aria-label="remove">&times;</button></span>`).join("")
        : `<span class="tm-empty">${T2("noneSelected")}</span>`;
    // قائمة الجداول
    const shown = all.filter(t => !q || t.toLowerCase().includes(q));
    $("tables-modal-list").innerHTML = shown.length
        ? shown.map(t => `<label class="tm-row"><input type="checkbox" data-tbl="${_esc(t)}" ${tablesSelected.has(t) ? "checked" : ""}><span>${_esc(t)}</span></label>`).join("")
        : `<div class="tm-empty" style="padding:10px">${T2("noMatch")}</div>`;
    $("tables-modal-hint").textContent = T2("selectedCount")(tablesSelected.size);
}
function T2(k) {
    const ar = (typeof pzI18n !== "undefined" ? pzI18n.getLang() : "ar") === "ar";
    const M = {
        noneSelected: ar ? "مفيش جداول مختارة" : "No tables selected",
        noMatch: ar ? "لا يوجد جدول مطابق" : "No matching table",
        selectedCount: n => ar ? `المختار: ${n} جدول` : `Selected: ${n}`,
    };
    return M[k];
}
$("tables-modal-list").addEventListener("change", e => {
    const cb = e.target.closest("input[data-tbl]"); if (!cb) return;
    if (cb.checked) tablesSelected.add(cb.dataset.tbl); else tablesSelected.delete(cb.dataset.tbl);
    renderTablesPicker();
});
$("tables-modal-chips").addEventListener("click", e => {
    const b = e.target.closest("button[data-rm]"); if (!b) return;
    tablesSelected.delete(b.dataset.rm); renderTablesPicker();
});
$("tables-modal-search").addEventListener("input", renderTablesPicker);

$("tables-modal-cancel").addEventListener("click", () => _tablesModal && _tablesModal.close());
$("tables-modal-save").addEventListener("click", async () => {
    const allowed_tables = Array.from(tablesSelected).join(", ");
    try {
        const res = await pzPostJSON(`${location.pathname}api/users/${tablesModalUserId}/tables`, { allowed_tables });
        const data = await res.json();
        if (data.success) {
            showNotif(T("tablesUpdated"), "ok");
            _tablesModal && _tablesModal.close();
            loadUsers();
        } else {
            showNotif(data.message || T("updateFail"), "error");
        }
    } catch (_) { showNotif(T("connErr"), "error"); }
});
