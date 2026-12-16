// users.js — إدارة المستخدمين: العرض، إجراءات الصف (جداول/باسورد/إعفاء خمول/حذف)،
// تغيير الباسورد، وإضافة مستخدم جديد.
// (classic script — بيشارك النطاق العام: $, T, showNotif, makeIconButton, permClass,
//  pwWeakMsg, openTablesPicker, pwModalUserId, tablesModalUserId, _pwModal, _tablesModal)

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
            const roleSel = document.createElement("select");
            roleSel.className = "role-select";
            ["admin", "editor", "viewer"].forEach(r => {
                const o = document.createElement("option"); o.value = r; o.textContent = r;
                if (r === u.permissions) o.selected = true;
                roleSel.appendChild(o);
            });
            roleSel.addEventListener("change", () => changeRole(u.user_id, roleSel, u.permissions));
            tdPerm.appendChild(roleSel);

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
            // إعفاء الخمول — لأي مستخدم (الأدمن مش معفى تلقائياً)
            actions.appendChild(makeIconButton(
                "fa-solid fa-hourglass-half", u.idle_exempt ? "primary" : "",
                u.idle_exempt ? T("idleExempt") : T("idleNotExempt"),
                { action: "idle", id: u.user_id, username: u.username, exempt: u.idle_exempt ? "1" : "0" }));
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
        _pwModal = pzModal({ content: $("pw-modal-content"), width: 400 });
    } else if (btn.dataset.action === "tables") {
        tablesModalUserId = id;
        $("tables-modal-username").textContent = username;
        openTablesPicker(btn.dataset.tables || "");
        _tablesModal = pzModal({ content: $("tables-modal-content"), width: 400 });
    } else if (btn.dataset.action === "idle") {
        const willExempt = btn.dataset.exempt !== "1";   // نعكس الحالة الحالية
        try {
            const res = await pzPostJSON(`${location.pathname}api/users/${id}/idle-exempt`, { idle_exempt: willExempt });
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

$("pw-modal-cancel").addEventListener("click", () => _pwModal && _pwModal.close());
$("pw-modal-save").addEventListener("click", async () => {
    const password = $("pw-modal-input").value;
    const _w = pwWeakMsg(password);
    if (_w) { showNotif(_w, "error"); return; }
    try {
        const res = await pzPostJSON(`${location.pathname}api/users/${pwModalUserId}/password`, { password });
        const data = await res.json();
        if (data.success) {
            showNotif(T("pwChanged"), "ok");
            _pwModal && _pwModal.close();
        } else {
            showNotif(data.message || T("pwChangeFail"), "error");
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
        const res = await pzPostJSON(`${location.pathname}api/users`, { username, name, password, permissions, allowed_tables, idle_exempt });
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


// تغيير الدور مباشرة من الجدول (السيرفر بيرفض شيل آخر أدمن)
async function changeRole(userId, sel, oldRole) {
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/users/${userId}/role`, { role: sel.value })).json();
        if (d.success) { showNotif(T("roleChanged"), "ok"); loadUsers(); }
        else { showNotif(d.message || T("updateFail"), "error"); sel.value = oldRole; }
    } catch (_) { showNotif(T("connErr"), "error"); sel.value = oldRole; }
}
