// reports.js — «التقارير»: روابط التقارير ومين يشوف كل واحد.
// (classic script — بيشارك النطاق العام مع core.js: $, T, _esc, showNotif، وpzConfirm من pz-modal)

let _rpData = { reports: [], users: [], icons: [] };
const RP_ICON_CLASS = {
    "chart-column": "fa-chart-column", "chart-pie": "fa-chart-pie", "chart-line": "fa-chart-line",
    "table": "fa-table", "gauge": "fa-gauge-high", "file": "fa-file-lines",
};

async function loadReports() {
    try {
        const d = await (await fetch(`${location.pathname}api/reports`)).json();
        if (!d.success) return;
        _rpData = d;
        const ar = pzI18n.getLang() === "ar";
        const ICON_NAMES = { "chart-column": ar ? "أعمدة" : "Columns", "chart-pie": ar ? "دائري" : "Pie",
            "chart-line": ar ? "خطّي" : "Line", "table": ar ? "جدول" : "Table", "gauge": ar ? "عدّاد" : "Gauge",
            "file": ar ? "مستند" : "Document" };
        $("rp-icon").innerHTML = d.icons.map(i => `<option value="${_esc(i)}">${_esc(ICON_NAMES[i] || i)}</option>`).join("");
        $("rp-users").innerHTML = d.users.map(u => `<option value="${_esc(u)}">${_esc(u)}</option>`).join("");
        renderReports();
    } catch (_) { /* الكارت اختياري */ }
}

function rpWho(r) {
    const parts = [];
    if ((r.roles || []).includes("editor")) parts.push(T("rpEditors"));
    if ((r.roles || []).includes("viewer")) parts.push(T("rpViewers"));
    if ((r.users || []).length) parts.push(r.users.join("، "));
    return parts.length ? parts.join(" + ") : T("rpAdminsOnly");
}

function renderReports() {
    const tb = $("rp-tbody"); tb.innerHTML = "";
    $("rp-empty").classList.toggle("hidden", _rpData.reports.length > 0);
    _rpData.reports.forEach(r => {
        const tr = document.createElement("tr");
        const name = document.createElement("td");
        const ic = document.createElement("i"); ic.className = "fa-solid " + (RP_ICON_CLASS[r.icon] || "fa-chart-column");
        name.appendChild(ic); name.appendChild(document.createTextNode(" " + r.title));
        const site = document.createElement("td"); site.dir = "ltr";
        try { site.textContent = new URL(r.url).host; } catch (_) { site.textContent = r.url; }
        const who = document.createElement("td"); who.textContent = rpWho(r);
        const act = document.createElement("td");
        act.appendChild(makeIconButton("fa-solid fa-pen", "rp-edit", T("save"), { id: r.id }));
        act.appendChild(makeIconButton("fa-solid fa-trash", "rp-del", T("tipDelete"), { id: r.id }));
        tr.append(name, site, who, act);
        tb.appendChild(tr);
    });
}

function rpClearForm() {
    $("rp-id").value = ""; $("rp-title-ar").value = ""; $("rp-title-en").value = ""; $("rp-url").value = "";
    $("rp-icon").value = "chart-column"; $("rp-role-editor").checked = false; $("rp-role-viewer").checked = false;
    [...$("rp-users").options].forEach(o => { o.selected = false; });
}

$("rp-tbody").addEventListener("click", async (e) => {
    const b = e.target.closest("button"); if (!b) return;
    const r = _rpData.reports.find(x => x.id === b.dataset.id); if (!r) return;
    if (b.classList.contains("rp-edit")) {
        $("rp-id").value = r.id; $("rp-title-ar").value = r.title; $("rp-title-en").value = r.title_en || "";
        $("rp-url").value = r.url; $("rp-icon").value = r.icon;
        $("rp-role-editor").checked = (r.roles || []).includes("editor");
        $("rp-role-viewer").checked = (r.roles || []).includes("viewer");
        [...$("rp-users").options].forEach(o => { o.selected = (r.users || []).includes(o.value); });
        $("rp-title-ar").focus();
    } else if (b.classList.contains("rp-del")) {
        const msg = T("rpDelConfirm")(r.title);
        if (!(await pzConfirm({ danger: true, titleAr: "حذف تقرير", titleEn: "Remove report", messageAr: msg, messageEn: msg }))) return;
        const d = await (await pzPostJSON(`${location.pathname}api/reports/delete`, { id: r.id })).json();
        if (d.success) loadReports(); else showNotif(d.message || T("deleteFail"), "error");
    }
});

$("rp-save").addEventListener("click", async () => {
    const body = {
        id: $("rp-id").value || undefined, title: $("rp-title-ar").value.trim(), title_en: $("rp-title-en").value.trim(),
        url: $("rp-url").value.trim(), icon: $("rp-icon").value,
        roles: ["editor", "viewer"].filter(r => $("rp-role-" + r).checked),
        users: [...$("rp-users").selectedOptions].map(o => o.value),
    };
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/reports`, body)).json();
        if (d.success) { showNotif(T("rpSaved"), "ok"); rpClearForm(); loadReports(); }
        else showNotif(d.message || T("updateFail"), "error");
    } catch (_) { showNotif(T("connErr"), "error"); }
});
$("rp-cancel").addEventListener("click", rpClearForm);
