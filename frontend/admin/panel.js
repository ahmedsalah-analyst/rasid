// ── حماية CSRF: بنضيف توكن الحماية تلقائياً في هيدر أي طلب بيغيّر بيانات ──
(function () {
    const _origFetch = window.fetch;
    const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
    function _csrfToken() {
        const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
        return m ? decodeURIComponent(m[1]) : "";
    }
    window.fetch = function (input, init) {
        init = init || {};
        const method = (init.method
            || (input && typeof input === "object" && input.method)
            || "GET").toUpperCase();
        const url = (typeof input === "string") ? input : (input && input.url) || "";
        const sameOrigin = url.startsWith("/") || url.startsWith(window.location.origin);
        if (sameOrigin && UNSAFE.has(method)) {
            const headers = new Headers(
                init.headers || (input && typeof input === "object" && input.headers) || {}
            );
            if (!headers.has("X-CSRF-Token")) headers.set("X-CSRF-Token", _csrfToken());
            init.headers = headers;
        }
        return _origFetch.call(this, input, init);
    };
})();

const $ = id => document.getElementById(id);
let pwModalUserId = null;
let tablesModalUserId = null;
let availableTables = [];

// ── الترجمة (عربي/إنجليزي) ──
const ADMIN_I18N = {
    ar: {
        usersTitle: "إدارة المستخدمين", gateBtn: "دخول", pwToggle: "إظهار/إخفاء الباسورد",
        logout: "خروج", addUser: "إضافة مستخدم جديد",
        lblUsername: "اسم المستخدم", lblName: "الاسم", lblPassword: "كلمة المرور",
        lblPermissions: "الصلاحيات", lblAllowedTables: "الجداول المسموحة",
        allowedHint: "(فاضي = admin بس هيشوف كل الجداول تلقائي)",
        allowedPh: "مثال: المشاريع, مركز التكلفة, التحليل النهائي", addBtn: "إضافة",
        currentUsers: "المستخدمين الحاليين", noUsers: "مفيش مستخدمين لسه",
        auditTitle: "سجل التعديلات (Audit Log)", fltTable: "الجدول", optAll: "الكل",
        fltUser: "المستخدم", fltUserPh: "اسم المستخدم / direct", fltOperation: "العملية",
        fltFrom: "من تاريخ", fltTo: "إلى تاريخ", searchBtn: "بحث",
        thTime: "الوقت", thTable: "الجدول", thOperation: "العملية",
        thChanges: "التغييرات", thUser: "المستخدم", noAudit: "مفيش سجلات مطابقة",
        prev: "السابق", next: "التالي",
        pwModalTitle: "تغيير الباسورد لـ", newPwPh: "الباسورد الجديد", cancel: "إلغاء", save: "حفظ",
        tablesModalTitle: "الجداول المسموحة لـ", tablesPh: "مثال: المشاريع, مركز التكلفة",
        trashTitle: "سلة المحذوفات (استرجاع)", trashTable: "الجدول", trashKey: "المفتاح",
        trashDesc: "الوصف", trashEmpty: "مفيش صفوف محذوفة", restore: "استرجاع",
        restored: "تم الاسترجاع", restoreConfirm: "تأكيد استرجاع الصف ده؟", deletedCount: (n) => `${n} محذوف`,
        // ديناميكي
        allTablesAdmin: "الكل (admin)", dash: "—",
        tipTables: "الجداول المسموحة", tipPassword: "تغيير الباسورد", tipDelete: "حذف",
        availTables: "الجداول المتاحة: ", noAvailTables: "مفيش جداول متاحة دلوقتي (اتأكد إن الداتابيز متصلة)",
        pageInfo: (p, t, n) => `صفحة ${p} من ${t} (${n} سجل)`, noRecords: "مفيش سجلات", auditRows: "صف",
        usersLoadFail: "فشل تحميل قائمة المستخدمين", auditLoadFail: "فشل تحميل سجل التعديلات",
        deletedOk: (u) => `تم حذف "${u}"`, deleteFail: "فشل الحذف", connErr: "خطأ في الاتصال",
        pwMin: "الباسورد لازم يكون 8 حروف على الأقل", pwChanged: "تم تغيير الباسورد",
        pwChangeFail: "فشل تغيير الباسورد", tablesUpdated: "تم تحديث الجداول المسموحة",
        updateFail: "فشل التحديث", userAdded: "تم إضافة المستخدم بنجاح",
        addFail: "فشلت الإضافة", fillAll: "لازم تملأ اسم المستخدم والاسم والباسورد", wrongPw: "باسورد غلط",
        confirmDelTitle: "تأكيد الحذف", confirmDelMsg: (u) => `متأكد إنك عايز تحذف المستخدم «${u}»؟\nالإجراء ده لا يمكن التراجع عنه.`,
    },
    en: {
        usersTitle: "User Management", gateBtn: "Login", pwToggle: "Show/hide password",
        logout: "Logout", addUser: "Add New User",
        lblUsername: "Username", lblName: "Name", lblPassword: "Password",
        lblPermissions: "Permissions", lblAllowedTables: "Allowed Tables",
        allowedHint: "(empty = admin sees all tables automatically)",
        allowedPh: "e.g. Projects, Cost Center, Final Analysis", addBtn: "Add",
        currentUsers: "Current Users", noUsers: "No users yet",
        auditTitle: "Audit Log", fltTable: "Table", optAll: "All",
        fltUser: "User", fltUserPh: "username / direct", fltOperation: "Operation",
        fltFrom: "From date", fltTo: "To date", searchBtn: "Search",
        thTime: "Time", thTable: "Table", thOperation: "Operation",
        thChanges: "Changes", thUser: "User", noAudit: "No matching records",
        prev: "Previous", next: "Next",
        pwModalTitle: "Change password for", newPwPh: "New password", cancel: "Cancel", save: "Save",
        tablesModalTitle: "Allowed tables for", tablesPh: "e.g. Projects, Cost Center",
        trashTitle: "Trash (restore)", trashTable: "Table", trashKey: "Key",
        trashDesc: "Description", trashEmpty: "No deleted rows", restore: "Restore",
        restored: "Restored", restoreConfirm: "Restore this row?", deletedCount: (n) => `${n} deleted`,
        allTablesAdmin: "All (admin)", dash: "—",
        tipTables: "Allowed tables", tipPassword: "Change password", tipDelete: "Delete",
        availTables: "Available tables: ", noAvailTables: "No tables available right now (check the database connection)",
        pageInfo: (p, t, n) => `Page ${p} of ${t} (${n} records)`, noRecords: "No records", auditRows: "rows",
        usersLoadFail: "Failed to load users", auditLoadFail: "Failed to load audit log",
        deletedOk: (u) => `Deleted "${u}"`, deleteFail: "Delete failed", connErr: "Connection error",
        pwMin: "Password must be at least 8 characters", pwChanged: "Password changed",
        pwChangeFail: "Failed to change password", tablesUpdated: "Allowed tables updated",
        updateFail: "Update failed", userAdded: "User added successfully",
        addFail: "Add failed", fillAll: "Username, name and password are all required", wrongPw: "Wrong password",
        confirmDelTitle: "Confirm Delete", confirmDelMsg: (u) => `Delete user "${u}"?\nThis cannot be undone.`,
    },
};
const T = k => pzI18n.t(ADMIN_I18N, k);
const _adminI18n = pzI18n.init(ADMIN_I18N, { defaultLang: "ar", onChange: adminOnLangChange });
document.querySelectorAll(".admin-lang-btn").forEach(btn => btn.addEventListener("click", () => {
    pzI18n.setLang(pzI18n.getLang() === "ar" ? "en" : "ar");
    _adminI18n.run();
}));
function adminOnLangChange() {
    // نعيد رسم الأجزاء الديناميكية باللغة الجديدة (لو اللوحة ظاهرة)
    if ($("panel").style.display === "block") { loadUsers(); loadAvailableTables(); loadAudit(auditPage || 1); }
}

function showNotif(msg, type = "ok") {
    const container = $("notif-container");
    const el = document.createElement("div");
    el.className = `notif notif-${type}`;
    el.textContent = msg;
    container.appendChild(el);
    requestAnimationFrame(() => el.classList.add("show"));
    setTimeout(() => {
        el.classList.remove("show");
        setTimeout(() => el.remove(), 350);
    }, 3500);
}

function showPanel() {
    $("login-gate").style.display = "none";
    $("panel").style.display = "block";
    loadUsers();
    loadAvailableTables();
    loadDeletedTables();
    loadAuditMeta();
    loadAudit(1);
}

// ── سلة المحذوفات ──
async function loadDeletedTables() {
    try {
        const res = await fetch(`${location.pathname}api/deleted-tables`);
        const data = await res.json();
        const sel = $("del-table");
        sel.innerHTML = (data.tables || []).map(t =>
            `<option value="${_attr(t.table)}">${_esc(t.table)}${t.deleted_count != null ? ` — ${T("deletedCount")(t.deleted_count)}` : ""}</option>`
        ).join("");
        if (sel.value) loadDeleted(sel.value);
    } catch (_) { /* تجاهل */ }
}
function _attr(s) { return String(s).replace(/"/g, "&quot;"); }
async function loadDeleted(table) {
    const tb = $("deleted-tbody"), empty = $("deleted-empty");
    tb.innerHTML = "";
    try {
        const res = await fetch(`${location.pathname}api/deleted?table=${encodeURIComponent(table)}`);
        const data = await res.json();
        const items = data.items || [];
        empty.classList.toggle("hidden", items.length > 0);
        tb.innerHTML = items.map(it => `<tr>
            <td>${_esc(it.pk)}</td>
            <td>${_esc(it.label || "")}</td>
            <td style="text-align:left;"><button class="btn-icon primary" data-restore="${_attr(String(it.pk))}" title="${T("restore")}"><i class="fa-solid fa-rotate-left"></i></button></td>
        </tr>`).join("");
    } catch (_) { empty.classList.remove("hidden"); }
}
$("del-table").addEventListener("change", (e) => loadDeleted(e.target.value));
$("deleted-tbody").addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-restore]");
    if (!btn) return;
    if (!confirm(T("restoreConfirm"))) return;
    const table = $("del-table").value, pk = btn.dataset.restore;
    btn.disabled = true;
    try {
        const res = await fetch(`${location.pathname}api/restore`, {
            method: "POST", headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ table, pk }),
        });
        const data = await res.json();
        if (data.success && data.restored) {
            showNotif(T("restored"), "ok");
            loadDeleted(table);
            loadDeletedTables();
        } else {
            showNotif(data.message || "فشل الاسترجاع", "error");
            btn.disabled = false;
        }
    } catch (_) { showNotif(T("connErr"), "error"); btn.disabled = false; }
});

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
function showGate() {
    $("panel").style.display = "none";
    $("login-gate").style.display = "flex";
}

async function checkSession() {
    try {
        const res = await fetch(`${location.pathname}api/session`);
        const data = await res.json();
        if (data.authenticated) showPanel();
        else showGate();
    } catch (_) { showGate(); }
}

$("gate-pw-toggle").addEventListener("click", () => {
    const input = $("gate-password");
    const icon = $("gate-pw-toggle").querySelector("i");
    const showing = input.type === "text";
    input.type = showing ? "password" : "text";
    icon.className = showing ? "fa-solid fa-eye" : "fa-solid fa-eye-slash";
});

$("gate-btn").addEventListener("click", async () => {
    // trim() احتياطي — لصق الباسورد من مكان تاني ممكن يجيب معاه مسافة
    // زيادة في الأول أو الآخر من غير ما تلاحظ
    const password = $("gate-password").value.trim();
    $("gate-error").textContent = "";
    try {
        const res = await fetch(`${location.pathname}api/login`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ password }),
        });
        const data = await res.json();
        if (data.success) {
            $("gate-password").value = "";
            showPanel();
        } else {
            $("gate-error").textContent = data.message || T("wrongPw");
        }
    } catch (_) {
        $("gate-error").textContent = T("connErr");
    }
});
$("gate-password").addEventListener("keydown", (e) => {
    if (e.key === "Enter") $("gate-btn").click();
});

$("logout-btn").addEventListener("click", async () => {
    try { await fetch(`${location.pathname}api/logout`, { method: "POST" }); } catch (_) {}
    showGate();
});

function permClass(p) {
    return p === "admin" ? "perm-admin" : p === "editor" ? "perm-editor" : "perm-viewer";
}

// فحص قوة الباسورد (نفس قواعد السيرفر) — يرجّع رسالة الخطأ أو "" لو تمام
function pwWeakMsg(pw) {
    pw = pw || "";
    if (pw.length < 8) return "كلمة المرور لازم تكون 8 أحرف على الأقل";
    if (!/[A-Z]/.test(pw)) return "لازم حرف إنجليزي كبير (A-Z)";
    if (!/[a-z]/.test(pw)) return "لازم حرف إنجليزي صغير (a-z)";
    if (!/[0-9]/.test(pw)) return "لازم رقم (0-9)";
    if (!/[^A-Za-z0-9]/.test(pw)) return "لازم رمز (مثل !@#$%)";
    return "";
}

// زرار أيقونة مبني بالكامل بـ DOM APIs — أي بيانات بتتحط كـ خصائص (dataset/textContent)
// مش كـ HTML، فمفيش أي احتمال لـ XSS ومفيش اعتماد على escape يدوي.
function makeIconButton(iconClass, extraClass, title, dataset) {
    const btn = document.createElement("button");
    btn.className = `btn-icon ${extraClass}`;
    btn.title = title;
    Object.entries(dataset).forEach(([k, v]) => { btn.dataset[k] = v; });
    const icon = document.createElement("i");
    icon.className = iconClass;
    btn.appendChild(icon);
    return btn;
}

async function loadUsers() {
    try {
        const res = await fetch(`${location.pathname}api/users`);
        if (res.status === 401) { showGate(); return; }
        const data = await res.json();
        const tbody = $("users-tbody");
        tbody.innerHTML = "";
        const users = data.users || [];
        $("users-empty").classList.toggle("hidden", users.length > 0);
        users.forEach(u => {
            const tablesLabel = u.permissions === "admin"
                ? T("allTablesAdmin")
                : (u.allowed_tables ? u.allowed_tables : T("dash"));

            const tr = document.createElement("tr");

            const tdUser = document.createElement("td");
            tdUser.textContent = u.username;

            const tdName = document.createElement("td");
            tdName.textContent = u.name;

            const tdPerm = document.createElement("td");
            tdPerm.className = permClass(u.permissions);
            tdPerm.textContent = u.permissions;

            const tdTables = document.createElement("td");
            tdTables.style.fontSize = "0.78rem";
            tdTables.style.color = "var(--text-muted)";
            tdTables.style.maxWidth = "220px";
            tdTables.textContent = tablesLabel;

            const tdActions = document.createElement("td");
            const actions = document.createElement("div");
            actions.className = "row-actions";
            actions.appendChild(makeIconButton("fa-solid fa-table-list", "primary", T("tipTables"),
                { action: "tables", id: u.user_id, username: u.username, tables: u.allowed_tables || "" }));
            actions.appendChild(makeIconButton("fa-solid fa-key", "primary", T("tipPassword"),
                { action: "pw", id: u.user_id, username: u.username }));
            // إعفاء الخمول — للأدمن دايمًا معفى (مفيش زر)
            if (u.permissions !== "admin") {
                actions.appendChild(makeIconButton(
                    "fa-solid fa-hourglass-half", u.idle_exempt ? "primary" : "",
                    u.idle_exempt ? "معفى من الخمول (اضغط للإلغاء)" : "خاضع للخمول (اضغط للإعفاء)",
                    { action: "idle", id: u.user_id, username: u.username, exempt: u.idle_exempt ? "1" : "0" }));
            }
            actions.appendChild(makeIconButton("fa-solid fa-trash", "danger", T("tipDelete"),
                { action: "del", id: u.user_id, username: u.username }));
            tdActions.appendChild(actions);

            tr.append(tdUser, tdName, tdPerm, tdTables, tdActions);
            tbody.appendChild(tr);
        });
    } catch (e) {
        showNotif(T("usersLoadFail"), "error");
    }
}

$("users-tbody").addEventListener("click", async (e) => {
    const btn = e.target.closest("button[data-action]");
    if (!btn) return;
    const id = btn.dataset.id;
    const username = btn.dataset.username;
    if (btn.dataset.action === "del") {
        const ok = await pzConfirm({
            danger: true,
            titleAr: "تأكيد الحذف", titleEn: "Confirm Delete",
            messageAr: `متأكد إنك عايز تحذف المستخدم «${username}»؟\nالإجراء ده لا يمكن التراجع عنه.`,
            messageEn: `Delete user "${username}"?\nThis cannot be undone.`,
        });
        if (!ok) return;
        deleteUser(id, username);
    } else if (btn.dataset.action === "pw") {
        pwModalUserId = id;
        $("pw-modal-username").textContent = username;
        $("pw-modal-input").value = "";
        $("pw-modal").classList.add("show");
    } else if (btn.dataset.action === "tables") {
        tablesModalUserId = id;
        $("tables-modal-username").textContent = username;
        openTablesPicker(btn.dataset.tables || "");
        $("tables-modal").classList.add("show");
    } else if (btn.dataset.action === "idle") {
        const willExempt = btn.dataset.exempt !== "1";   // نعكس الحالة الحالية
        try {
            const res = await fetch(`${location.pathname}api/users/${id}/idle-exempt`, {
                method: "POST", headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ idle_exempt: willExempt }),
            });
            const data = await res.json();
            if (data.success) {
                showNotif(willExempt ? "تم إعفاء المستخدم من الخمول" : "تم إخضاع المستخدم للخمول", "ok");
                loadUsers();
            } else { showNotif(data.message || T("connErr"), "error"); }
        } catch (_) { showNotif(T("connErr"), "error"); }
    }
});

async function deleteUser(id, username) {
    try {
        const res = await fetch(`${location.pathname}api/users/${id}`, { method: "DELETE" });
        const data = await res.json();
        if (data.success) {
            showNotif(T("deletedOk")(username), "ok");
            loadUsers();
        } else {
            showNotif(data.message || T("deleteFail"), "error");
        }
    } catch (_) { showNotif(T("connErr"), "error"); }
}

$("pw-modal-cancel").addEventListener("click", () => $("pw-modal").classList.remove("show"));
$("pw-modal-save").addEventListener("click", async () => {
    const password = $("pw-modal-input").value;
    const _w = pwWeakMsg(password);
    if (_w) { showNotif(_w, "error"); return; }
    try {
        const res = await fetch(`${location.pathname}api/users/${pwModalUserId}/password`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ password }),
        });
        const data = await res.json();
        if (data.success) {
            showNotif(T("pwChanged"), "ok");
            $("pw-modal").classList.remove("show");
        } else {
            showNotif(data.message || T("pwChangeFail"), "error");
        }
    } catch (_) { showNotif(T("connErr"), "error"); }
});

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
function _esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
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

$("tables-modal-cancel").addEventListener("click", () => $("tables-modal").classList.remove("show"));
$("tables-modal-save").addEventListener("click", async () => {
    const allowed_tables = Array.from(tablesSelected).join(", ");
    try {
        const res = await fetch(`${location.pathname}api/users/${tablesModalUserId}/tables`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ allowed_tables }),
        });
        const data = await res.json();
        if (data.success) {
            showNotif(T("tablesUpdated"), "ok");
            $("tables-modal").classList.remove("show");
            loadUsers();
        } else {
            showNotif(data.message || T("updateFail"), "error");
        }
    } catch (_) { showNotif(T("connErr"), "error"); }
});

$("add-user-btn").addEventListener("click", async () => {
    const username       = $("new-username").value.trim();
    const name            = $("new-name").value.trim();
    const password        = $("new-password").value;
    const permissions     = $("new-permissions").value;
    const allowed_tables  = $("new-allowed-tables").value.trim();
    if (!username || !name || !password) {
        showNotif(T("fillAll"), "error");
        return;
    }
    const _w = pwWeakMsg(password);
    if (_w) { showNotif(_w, "error"); return; }
    const idle_exempt = !!($("new-idle-exempt") && $("new-idle-exempt").checked);
    try {
        const res = await fetch(`${location.pathname}api/users`, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ username, name, password, permissions, allowed_tables, idle_exempt }),
        });
        const data = await res.json();
        if (data.success) {
            showNotif(T("userAdded"), "ok");
            $("new-username").value = "";
            $("new-name").value = "";
            $("new-password").value = "";
            $("new-permissions").value = "viewer";
            $("new-allowed-tables").value = "";
            loadUsers();
        } else {
            showNotif(data.message || T("addFail"), "error");
        }
    } catch (_) { showNotif(T("connErr"), "error"); }
});

// ════════════════════════════════════════
//   سجل التعديلات (Audit Log)
// ════════════════════════════════════════
let auditPage = 1;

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
    } catch (_) { showNotif(T("auditLoadFail"), "error"); }
}

$("audit-search-btn").addEventListener("click", () => loadAudit(1));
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

checkSession();
