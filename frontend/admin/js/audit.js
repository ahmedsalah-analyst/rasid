// audit.js — سجل التعديلات (Audit Log): الفلاتر، رسم خلية التغييرات بأمان (DOM/textContent)،
// الصفحات، والكروت القابلة للطي. وأخيرًا يبدأ الجلسة (checkSession).
// (classic script — بيشارك النطاق العام مع باقي ملفات js/)

let auditPage = 1;
let auditSort = { col: "changed_at", dir: "desc" };   // فرز server-side (على كل الداتا)

async function loadAuditMeta() {
    try {
        const res = await fetch(`${location.pathname}api/audit/meta`);
        if (!res.ok) return;
        const data = await res.json();
        const tableSel = $("audit-table");
        // نمسح القديم ونسيب "الكل"
        tableSel.length = 1;
        (data.tables || []).forEach(t => {
            const o = document.createElement("option");
            o.value = t; o.textContent = t;
            tableSel.appendChild(o);
        });
        const dl = $("audit-users-list");
        dl.innerHTML = "";
        (data.users || []).forEach(u => {
            const o = document.createElement("option");
            o.value = u;
            dl.appendChild(o);
        });
    } catch (_) { /* الفلاتر مش أساسية */ }
}

function auditFmtVal(v) {
    if (v === null || v === undefined) return "∅";
    let s = String(v);
    if (s.length > 80) s = s.slice(0, 80) + "…";
    return s;
}

// خلية التغييرات مبنية بالكامل بـ DOM/textContent — مفيش innerHTML مع بيانات
function renderChangesCell(it) {
    const box = document.createElement("div");
    box.className = "audit-changes";
    // صف ملخّص عملية (source='app') — نعرض الحالة وعدد الصفوف والخطأ بدل الفروقات
    if (it.source === "app") {
        const line = document.createElement("div");
        line.className = "audit-change-line";
        if (it.rows_affected != null) {
            const rc = document.createElement("span");
            rc.className = "audit-col"; rc.textContent = it.rows_affected + " " + T("auditRows") + " · ";
            line.appendChild(rc);
        }
        const st = document.createElement("span");
        st.className = (it.status === "fail") ? "audit-old" : "audit-new";
        st.textContent = it.status || "";
        line.appendChild(st);
        box.appendChild(line);
        if (it.error_msg) {
            const err = document.createElement("div");
            err.className = "audit-change-line audit-old";
            err.textContent = it.error_msg;
            box.appendChild(err);
        }
        return box;
    }
    const changes = it.changes;
    if (!changes || typeof changes !== "object") { box.textContent = "—"; return box; }
    const entries = Object.entries(changes);
    if (!entries.length) { box.textContent = "—"; return box; }
    entries.forEach(([col, val]) => {
        const line = document.createElement("div");
        line.className = "audit-change-line";
        const c = document.createElement("span");
        c.className = "audit-col"; c.textContent = col + ": ";
        const oldS = document.createElement("span");
        oldS.className = "audit-old"; oldS.textContent = auditFmtVal(val && val.old);
        const arrow = document.createElement("span");
        arrow.className = "audit-arrow"; arrow.textContent = "→";
        const newS = document.createElement("span");
        newS.className = "audit-new"; newS.textContent = auditFmtVal(val && val.new);
        line.append(c, oldS, arrow, newS);
        box.appendChild(line);
    });
    return box;
}

async function loadAudit(page) {
    auditPage = page || 1;
    const params = new URLSearchParams();
    const t  = $("audit-table").value;         if (t)  params.set("table", t);
    const u  = $("audit-user").value.trim();   if (u)  params.set("user", u);
    const op = $("audit-operation").value;     if (op) params.set("operation", op);
    const df = $("audit-from").value;          if (df) params.set("date_from", df);
    const dt = $("audit-to").value;            if (dt) params.set("date_to", dt);
    const qEl = $("audit-q"); const qv = qEl ? qEl.value.trim() : ""; if (qv) params.set("q", qv);
    params.set("sort", auditSort.col);
    params.set("dir", auditSort.dir);
    params.set("page", auditPage);
    try {
        const res = await fetch(`${location.pathname}api/audit?` + params.toString());
        if (res.status === 401) { showGate(); return; }
        const data = await res.json();
        const tbody = $("audit-tbody");
        tbody.innerHTML = "";
        const items = data.items || [];
        $("audit-empty").classList.toggle("hidden", items.length > 0);
        items.forEach(it => {
            const tr = document.createElement("tr");

            const tdTime = document.createElement("td");
            tdTime.className = "audit-time"; tdTime.textContent = it.changed_at ? String(it.changed_at).slice(0, 16) : "";

            const tdTable = document.createElement("td");
            tdTable.textContent = it.table_name;

            const tdOp = document.createElement("td");
            const op = document.createElement("span");
            op.className = "audit-op audit-op-" + it.operation;
            op.textContent = it.operation;
            tdOp.appendChild(op);
            if (it.source) {
                const src = document.createElement("span");
                src.className = "audit-source audit-source-" + it.source;
                src.textContent = it.source;
                tdOp.appendChild(src);
            }

            const tdPk = document.createElement("td");
            tdPk.className = "audit-pk";
            tdPk.textContent = (it.pk_value === null || it.pk_value === undefined) ? "—" : it.pk_value;

            const tdChanges = document.createElement("td");
            tdChanges.appendChild(renderChangesCell(it));

            const tdUser = document.createElement("td");
            tdUser.className = "audit-user-cell";
            tdUser.textContent = it.changed_by || "";
            if (it.ip_address) {
                const ipEl = document.createElement("div");
                ipEl.className = "audit-ip";
                ipEl.textContent = it.ip_address;
                tdUser.appendChild(ipEl);
            }

            tr.append(tdTime, tdTable, tdOp, tdPk, tdChanges, tdUser);
            tbody.appendChild(tr);
        });
        const pages = data.pages || 0;
        $("audit-pageinfo").textContent = pages
            ? T("pageInfo")(data.page, pages, data.total)
            : T("noRecords");
        $("audit-prev").disabled = data.page <= 1;
        $("audit-next").disabled = data.page >= pages;
        _auditSortArrows();
    } catch (_) { showNotif(T("auditLoadFail"), "error"); }
}

// أسهم الفرز على رؤوس الأعمدة القابلة للفرز
function _auditSortArrows() {
    document.querySelectorAll("#audit-table-el thead th[data-sortk]").forEach(th => {
        let a = th.querySelector(".pz-sort-ar");
        if (!a) { a = document.createElement("span"); a.className = "pz-sort-ar"; th.appendChild(a); }
        a.textContent = (th.getAttribute("data-sortk") === auditSort.col) ? (auditSort.dir === "asc" ? "▲" : "▼") : "";
    });
}

// ربط الضغط على الرؤوس القابلة للفرز (server-side)
document.querySelectorAll("#audit-table-el thead th[data-sortk]").forEach(th => {
    th.style.cursor = "pointer";
    th.addEventListener("click", () => {
        const col = th.getAttribute("data-sortk");
        if (auditSort.col === col) auditSort.dir = (auditSort.dir === "asc" ? "desc" : "asc");
        else { auditSort.col = col; auditSort.dir = "asc"; }
        loadAudit(1);
    });
});

$("audit-search-btn").addEventListener("click", () => loadAudit(1));
(function () { const q = $("audit-q"); if (q) q.addEventListener("keydown", e => { if (e.key === "Enter") loadAudit(1); }); })();
$("audit-prev").addEventListener("click", () => { if (auditPage > 1) loadAudit(auditPage - 1); });
$("audit-next").addEventListener("click", () => loadAudit(auditPage + 1));

// ── كروت قابلة للطي: أيقونة + chevron، الضغط على العنوان يفتح/يقفل ──
(function initCollapsibles() {
    document.querySelectorAll(".card.collapsible").forEach((card) => {
        const h2 = card.querySelector(":scope > h2");
        if (!h2 || h2.classList.contains("card-h")) return;
        const ico = h2.getAttribute("data-icon") || "fa-square";
        const key = h2.getAttribute("data-i18n");
        const txt = h2.textContent.trim();
        // نقل كل ما بعد العنوان لجسم قابل للإخفاء
        const body = document.createElement("div");
        body.className = "card-body";
        let node = h2.nextSibling;
        while (node) { const nxt = node.nextSibling; body.appendChild(node); node = nxt; }
        card.appendChild(body);
        // إعادة بناء العنوان: أيقونة + عنوان (data-i18n جوّه span عشان الترجمة ما تمسحش الأيقونة) + سهم
        h2.removeAttribute("data-i18n");
        h2.classList.add("card-h");
        h2.innerHTML =
            `<i class="fa-solid ${ico} card-ico"></i>` +
            `<span class="card-title"${key ? ` data-i18n="${key}"` : ""}>${txt}</span>` +
            `<i class="fa-solid fa-chevron-down card-chev"></i>`;
        h2.addEventListener("click", () => card.classList.toggle("open"));
    });
})();

// ── البدء (آخر ملف يتحمّل → كل الدوال جاهزة) ──
checkSession();
