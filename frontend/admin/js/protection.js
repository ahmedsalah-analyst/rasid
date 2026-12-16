// protection.js — «حماية البيانات»: لكل جدول شغل، الحذف القابل للاسترجاع + سجل التعديلات.
// (classic script — بيشارك النطاق العام مع core.js: $, T, _esc, showNotif، وpzConfirm من pz-modal)

const PROT_I18N = {
    ar: { softOn: "مفعّل", softOff: "مش مفعّل", enable: "تفعيل", auditOn: "شغّال", auditOff: "متوقّف",
          confirmSoftTitle: "تفعيل الحذف القابل للاسترجاع",
          confirmSoft: (m, sql, w) => `${m}\n\nالأمر اللي هيتنفّذ:\n${sql}\n\n⚠️ ${w}`,
          softDone: "اتفعّل الحذف القابل للاسترجاع", auditStarted: "سجل التعديلات اشتغل", auditStopped: "سجل التعديلات وقف" },
    en: { softOn: "On", softOff: "Off", enable: "Enable", auditOn: "On", auditOff: "Off",
          confirmSoftTitle: "Enable recoverable delete",
          confirmSoft: (m, sql, w) => `${m}\n\nCommand to run:\n${sql}\n\n⚠️ ${w}`,
          softDone: "Recoverable delete enabled", auditStarted: "Change log started", auditStopped: "Change log stopped" },
};
const PT = k => pzI18n.t(PROT_I18N, k);

async function loadProtection() {
    const body = $("prot-tbody"), probs = $("prot-problems");
    try {
        const d = await (await fetch(`${location.pathname}api/protection`)).json();
        if (!d.success) { showNotif(d.message || T("connErr"), "error"); return; }
        probs.textContent = (d.audit_problems || []).join(" ");
        probs.classList.toggle("hidden", !(d.audit_problems || []).length);
        body.innerHTML = "";
        d.tables.forEach(t => {
            const tr = document.createElement("tr");
            const name = document.createElement("td"); name.textContent = t.table; tr.appendChild(name);

            const soft = document.createElement("td");
            if (t.soft_delete) {
                soft.innerHTML = `<span class="perm-badge perm-editor">${_esc(PT("softOn"))}</span>`;
            } else {
                soft.innerHTML = `<span class="perm-badge perm-viewer">${_esc(PT("softOff"))}</span> `;
                const b = document.createElement("button");
                b.className = "pz-btn sm"; b.textContent = PT("enable"); b.dataset.table = t.table;
                b.addEventListener("click", () => enableSoftDelete(t.table));
                soft.appendChild(b);
            }
            tr.appendChild(soft);

            const audit = document.createElement("td");
            const sw = document.createElement("input");
            sw.type = "checkbox"; sw.checked = !!t.audited; sw.disabled = !!(d.audit_problems || []).length && !t.audited;
            sw.addEventListener("change", () => setAudit(t.table, sw.checked, sw));
            const lbl = document.createElement("span"); lbl.textContent = " " + (t.audited ? PT("auditOn") : PT("auditOff"));
            audit.appendChild(sw); audit.appendChild(lbl);
            tr.appendChild(audit);
            body.appendChild(tr);
        });
    } catch (_) { showNotif(T("connErr"), "error"); }
}

async function enableSoftDelete(table) {
    try {
        const pre = await (await pzPostJSON(`${location.pathname}api/protection/soft-delete`, { table })).json();
        if (pre.already) { showNotif(pre.message, "ok"); return loadProtection(); }
        if (!pre.needs_confirmation) { showNotif(pre.message || T("updateFail"), "error"); return; }
        const ok = await pzConfirm({ danger: true, titleAr: PROT_I18N.ar.confirmSoftTitle, titleEn: PROT_I18N.en.confirmSoftTitle,
            messageAr: PROT_I18N.ar.confirmSoft(pre.message, pre.sql, pre.warning),
            messageEn: PROT_I18N.en.confirmSoft(pre.message, pre.sql, pre.warning) });
        if (!ok) return;
        const d = await (await pzPostJSON(`${location.pathname}api/protection/soft-delete`, { table, confirm: true })).json();
        showNotif(d.success ? (d.message || PT("softDone")) : (d.message || T("updateFail")), d.success ? "ok" : "error");
        loadProtection(); loadDeletedTables();
    } catch (_) { showNotif(T("connErr"), "error"); }
}

async function setAudit(table, enabled, sw) {
    sw.disabled = true;
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/protection/audit`, { table, enabled })).json();
        if (d.success) showNotif(enabled ? PT("auditStarted") : PT("auditStopped"), "ok");
        else { showNotif(d.message || T("updateFail"), "error"); sw.checked = !enabled; }
    } catch (_) { showNotif(T("connErr"), "error"); sw.checked = !enabled; }
    finally { loadProtection(); }
}
