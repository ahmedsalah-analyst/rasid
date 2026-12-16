// backups.js — «النسخ الاحتياطي»: نسخة دلوقتي، تلقائي يومي، تحميل، استرجاع، مسح،
// ونسخ الجداول اللي اتاخدت قبل تفعيل الحذف القابل للاسترجاع.
// (classic script — بيشارك النطاق العام مع core.js: $, T, showNotif, makeIconButton، وpzConfirm)

function _bkSize(n) { return n > 1048576 ? (n / 1048576).toFixed(1) + " MB" : Math.max(1, Math.round(n / 1024)) + " KB"; }

async function loadBackups() {
    try {
        const d = await (await fetch(`${location.pathname}api/backups`)).json();
        if (!d.success) return;
        $("bk-scope-hint").textContent = d.scope === "all" ? T("bkScopeAll") : T("bkScopeRasid");
        $("bk-auto").checked = !!d.auto; $("bk-keep").value = d.keep;
        const tb = $("bk-tbody"); tb.textContent = "";
        $("bk-empty").classList.toggle("hidden", d.backups.length > 0);
        d.backups.forEach(b => {
            const tr = document.createElement("tr");
            const name = document.createElement("td");
            name.textContent = b.created + (b.auto ? ` · ${T("bkAutoTag")}` : "") + (b.name.indexOf("-safety") > 0 ? ` · ${T("bkSafetyTag")}` : "");
            name.title = b.name;
            const size = document.createElement("td"); size.textContent = _bkSize(b.size);
            const act = document.createElement("td");
            act.appendChild(makeIconButton("fa-solid fa-download", "primary", T("bkDownload"), { act: "dl", name: b.name }));
            act.appendChild(makeIconButton("fa-solid fa-rotate-left", "", T("bkRestore"), { act: "restore", name: b.name }));
            act.appendChild(makeIconButton("fa-solid fa-trash", "danger", T("tipDelete"), { act: "del", name: b.name }));
            tr.append(name, size, act); tb.appendChild(tr);
        });
        const ct = $("bk-copies-tbody"); ct.textContent = "";
        d.table_copies.forEach(c => {
            const tr = document.createElement("tr");
            [c.source || c.name, String(c.rows), c.created || ""].forEach(v => { const td = document.createElement("td"); td.textContent = v; tr.appendChild(td); });
            const act = document.createElement("td");
            act.appendChild(makeIconButton("fa-solid fa-trash", "danger", T("tipDelete"), { act: "del", name: c.name }));
            tr.appendChild(act); ct.appendChild(tr);
        });
    } catch (_) { /* الكارت اختياري */ }
}

$("bk-now").addEventListener("click", async () => {
    $("bk-now").disabled = true;
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/backups`, {})).json();
        showNotif(d.success ? T("bkDone") : (d.message || T("updateFail")), d.success ? "ok" : "error");
        loadBackups();
    } catch (_) { showNotif(T("connErr"), "error"); }
    finally { $("bk-now").disabled = false; }
});

async function _bkSaveSettings() {
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/backups/settings`,
            { auto: $("bk-auto").checked, keep: Number($("bk-keep").value) })).json();
        if (!d.success) showNotif(d.message || T("updateFail"), "error");
    } catch (_) { showNotif(T("connErr"), "error"); }
}
$("bk-auto").addEventListener("change", _bkSaveSettings);
$("bk-keep").addEventListener("change", _bkSaveSettings);

["bk-tbody", "bk-copies-tbody"].forEach(id => $(id).addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    const name = b.dataset.name;
    if (b.dataset.act === "dl") { window.location.href = `${location.pathname}api/backups/download/${encodeURIComponent(name)}`; return; }
    if (b.dataset.act === "del") {
        const msg = T("bkDelConfirm")(name);
        if (!(await pzConfirm({ danger: true, titleAr: "مسح", titleEn: "Delete", messageAr: msg, messageEn: msg }))) return;
        const d = await (await pzPostJSON(`${location.pathname}api/backups/delete`, { name })).json();
        if (!d.success) showNotif(d.message || T("deleteFail"), "error");
        loadBackups(); return;
    }
    if (b.dataset.act === "restore") {
        const pre = await (await pzPostJSON(`${location.pathname}api/backups/restore`, { name })).json();
        if (!pre.needs_confirmation) { showNotif(pre.message || T("updateFail"), "error"); return; }
        if (!(await pzConfirm({ danger: true, titleAr: "استرجاع نسخة", titleEn: "Restore backup",
                                messageAr: pre.message, messageEn: pre.message }))) return;
        b.disabled = true;
        const d = await (await pzPostJSON(`${location.pathname}api/backups/restore`, { name, confirm: true })).json();
        showNotif(d.success ? T("bkRestored")(d.statements) : (d.message || T("updateFail")), d.success ? "ok" : "error");
        loadBackups();
    }
}));
