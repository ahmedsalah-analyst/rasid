// account.js — قائمة الحساب (الأفاتار): بيانات المستخدم، تغيير كلمة المرور، سجل النشاط،
// الجلسات، الإشعارات، الملف الشخصي، عن النظام، الاختصارات، الدعم، ومؤقّت الجلسة.
import { $, S, t, AR, _esc, showNotif } from "./core.js";
import { _effectiveTheme } from "./theme.js";
import { doLogout } from "./auth.js";

export function updateMenuMeta() {
    const ar = S.lang === "ar";
    $("um-lang-label").textContent   = ar ? "اللغة" : "Language";
    $("um-theme-label").textContent  = ar ? "مظهر الموقع" : "Theme";
    $("um-help-label").textContent   = ar ? "المساعدة" : "Help";
    $("um-logout-label").textContent = ar ? "تسجيل الخروج" : "Sign out";
    $("um-changepw-label").textContent = ar ? "تغيير كلمة المرور" : "Change password";
    $("um-admin-label").textContent    = ar ? "لوحة الأدمن" : "Admin panel";
    $("um-notifs-label").textContent   = ar ? "الإشعارات" : "Notifications";
    $("um-activity-label").textContent = ar ? "سجل نشاطي" : "My activity";
    $("um-sessions-label").textContent = ar ? "الجلسات النشطة" : "Active sessions";
    $("um-profile-label").textContent  = ar ? "الملف الشخصي" : "My profile";
    $("um-shortcuts-label").textContent= ar ? "اختصارات لوحة المفاتيح" : "Keyboard shortcuts";
    $("um-about-label").textContent    = ar ? "عن النظام" : "About";
    $("um-support-label").textContent  = ar ? "الدعم الفني" : "IT support";
    $("um-lang-val").textContent = ar ? "عربي" : "EN";
    const cur = _effectiveTheme();
    const th = (window.pzTheme && window.pzTheme.themes.filter(t => t.id === cur)[0]);
    $("um-theme-val").textContent = th ? th.label : cur;
    const ti = document.querySelector("#um-theme > i");
    if (ti) ti.className = "fa-solid fa-palette";
}
export function applyUserMenu(d) {
    const authed = !!(d && d.name);
    if (authed) {
        $("um-name").textContent = d.name;
        $("um-role").textContent = d.permissions || "";
        const ll = $("um-lastlogin");
        if (d.last_login) {
            ll.textContent = (S.lang === "ar" ? "آخر دخول: " : "Last login: ")
                + d.last_login + (d.last_login_ip ? " · " + d.last_login_ip : "");
        } else {
            ll.textContent = S.lang === "ar" ? "أول تسجيل دخول 👋" : "First login 👋";
        }
        const adminLink = $("um-admin");
        if (d.admin_url) { adminLink.href = d.admin_url; adminLink.classList.remove("um-hidden"); }
        else adminLink.classList.add("um-hidden");
    } else {
        document.querySelectorAll(".um-admin-only").forEach(el => el.classList.add("um-hidden"));
    }
    document.querySelectorAll(".um-auth-only").forEach(el => el.classList.toggle("um-hidden", !authed));
    updateMenuMeta();
}
export async function refreshUserMenu() {
    try {
        const r = await fetch("/api/me");
        if (r.ok) { const d = await r.json(); applyUserMenu(d.logged_in ? d : null); return; }
    } catch (_) { /* تجاهل */ }
    applyUserMenu(null);
}
$("user-menu-btn").addEventListener("click", (e) => {
    e.stopPropagation();
    $("user-menu-dropdown").classList.toggle("hidden");
    updateMenuMeta();
});
document.addEventListener("click", (e) => {
    if (!$("user-menu").contains(e.target)) $("user-menu-dropdown").classList.add("hidden");
});
// النقر جوّه صفحة مفتوحة (iframe) = blur للشِل → اقفل القائمة
window.addEventListener("blur", () => $("user-menu-dropdown").classList.add("hidden"));
// عناصر القائمة بتشغّل الأزرار المخفية (نفس المنطق تمامًا)
$("um-lang").addEventListener("click", () => { $("lang-btn").click(); setTimeout(updateMenuMeta, 30); });
$("um-theme").addEventListener("click", () => { $("theme-btn").click(); setTimeout(updateMenuMeta, 80); });
$("um-help").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); $("help-btn").click(); });
$("um-logout").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); doLogout(); });
$("um-admin").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); });

// ── تغيير كلمة المرور (مودال pzModal) ──
let _pwModal = null;
$("um-changepw").addEventListener("click", () => {
    $("user-menu-dropdown").classList.add("hidden");
    $("pw-current").value = ""; $("pw-new").value = ""; $("pw-confirm").value = "";
    $("pw-msg").textContent = ""; $("pw-msg").className = "";
    _pwModal = pzModal({
        content: $("pw-modal-content"),
        title: S.lang === "ar" ? "تغيير كلمة المرور" : "Change password",
        width: 380,
    });
});
$("pw-cancel").addEventListener("click", () => _pwModal && _pwModal.close());
$("pw-save").addEventListener("click", async () => {
    const ar = S.lang === "ar";
    const cur = $("pw-current").value, nw = $("pw-new").value, cf = $("pw-confirm").value;
    const msg = $("pw-msg");
    if (!cur || !nw) { msg.className = "err"; msg.textContent = ar ? "املأ كل الحقول" : "Fill all fields"; return; }
    if (nw !== cf) { msg.className = "err"; msg.textContent = ar ? "كلمتا المرور غير متطابقتين" : "Passwords don't match"; return; }
    $("pw-save").disabled = true;
    try {
        const r = await pzPostJSON("/api/change-password", { current: cur, new: nw });
        const d = await r.json();
        if (d.success) {
            msg.className = "ok"; msg.textContent = d.message;
            setTimeout(() => _pwModal && _pwModal.close(), 1200);
        } else {
            msg.className = "err"; msg.textContent = d.message || (ar ? "فشل التغيير" : "Failed");
        }
    } catch (_) {
        msg.className = "err"; msg.textContent = ar ? "خطأ في الاتصال" : "Connection error";
    } finally {
        $("pw-save").disabled = false;
    }
});

// ── نافذة الحساب العامة (سجل/جلسات/إشعارات/ملف/عن/اختصارات) ──
export function openAcct(title, html) {
    $("acct-title").textContent = title;
    $("acct-body").innerHTML = html;
    $("acct-modal").classList.remove("hidden");
}
export function closeAcct() { $("acct-modal").classList.add("hidden"); }
$("acct-close").addEventListener("click", closeAcct);
$("acct-modal").addEventListener("click", e => { if (e.target === $("acct-modal")) closeAcct(); });
document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("acct-modal").classList.contains("hidden")) closeAcct(); });
function _hideMenu() { $("user-menu-dropdown").classList.add("hidden"); }

// ── سجل نشاطي ──
let _actOffset = 0;
async function loadActivity(reset) {
    if (reset) { _actOffset = 0; openAcct(AR() ? "سجل نشاطي" : "My activity", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`); }
    try {
        const r = await fetch(`/api/my-activity?limit=30&offset=${_actOffset}`);
        const d = await r.json();
        if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
        const opAr = { insert: "إضافة", update: "تعديل", delete: "حذف", create: "جدول جديد", alter: "تعديل بنية الجدول" };
        const rows = d.items.map(it => {
            const op = (it.operation || "").toLowerCase();
            const opLabel = AR() ? (opAr[op] || op) : op;
            const err = it.status && it.status !== "ok" && it.status !== "success";
            return `<div class="acct-row op-${op} ${err ? "is-error" : ""}">
                <i class="ar-icon fa-solid ${op === "delete" ? "fa-trash" : op === "update" ? "fa-pen" : "fa-plus"}"></i>
                <div class="ar-main"><div>${_esc(opLabel)} · <b>${_esc(it.table || "")}</b>${it.rows ? ` (${it.rows})` : ""}</div>
                ${err ? `<div class="ar-sub" style="color:#ff8a8a">${AR() ? "فشل" : "failed"}</div>` : ""}</div>
                <div class="ar-time">${_esc(it.at || "")}</div></div>`;
        }).join("");
        const list = rows || `<div class="acct-empty">${AR() ? "لا يوجد نشاط بعد" : "No activity yet"}</div>`;
        const more = (_actOffset + d.items.length < d.total)
            ? `<div class="acct-more"><button id="act-more">${AR() ? "عرض المزيد" : "Load more"}</button></div>` : "";
        if (_actOffset === 0) $("acct-body").innerHTML = `<div class="acct-body-list">${list}</div>${more}`;
        else {
            document.querySelector("#acct-body .acct-body-list").insertAdjacentHTML("beforeend", rows);
            const mb = document.querySelector(".acct-more"); if (mb) mb.remove();
            $("acct-body").insertAdjacentHTML("beforeend", more);
        }
        const mbtn = $("act-more"); if (mbtn) mbtn.addEventListener("click", () => { _actOffset += 30; loadActivity(false); });
    } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
}
$("um-activity").addEventListener("click", () => { _hideMenu(); loadActivity(true); });

// ── الجلسات النشطة ──
async function loadSessions() {
    _hideMenu();
    openAcct(AR() ? "الجلسات النشطة" : "Active sessions", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
    try {
        const r = await fetch("/api/sessions"); const d = await r.json();
        if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
        const rows = d.items.map(s => `<div class="acct-row ${s.current ? "is-current" : ""}">
            <i class="ar-icon fa-solid fa-desktop"></i>
            <div class="ar-main"><div>${_esc(s.device)} ${s.current ? `<span class="acct-badge-cur">${AR() ? "هذا الجهاز" : "This device"}</span>` : ""}</div>
            <div class="ar-sub">${_esc(s.ip || "")} · ${AR() ? "آخر ظهور" : "last seen"} ${_esc(s.last_seen || "")}</div></div></div>`).join("");
        const btn = `<button class="acct-danger-btn" id="act-logout-all"><i class="fa-solid fa-right-from-bracket"></i> ${AR() ? "تسجيل الخروج من كل الأجهزة الأخرى" : "Sign out all other devices"}</button>`;
        $("acct-body").innerHTML = `<div class="acct-body-list">${rows}</div>${btn}`;
        $("act-logout-all").addEventListener("click", async () => {
            if (!confirm(AR() ? "هيتم إنهاء جلستك على كل الأجهزة الأخرى. متأكد؟" : "This ends your sessions on all other devices. Continue?")) return;
            try {
                const dd = await (await fetch("/api/logout-all", { method: "POST" })).json();
                showNotif(dd.message || "", dd.success ? "success" : "error");
                if (dd.success) loadSessions();
            } catch (_) { showNotif(AR() ? "خطأ في الاتصال" : "Connection error", "error"); }
        });
    } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
}
$("um-sessions").addEventListener("click", loadSessions);

// ── الإشعارات: قسمين — «رسائل» (توستات من localStorage) + «تنبيهات» (سيرفر) ──
const _MSG_IC = { ok: "fa-circle-check", success: "fa-circle-check", error: "fa-circle-xmark",
                  warning: "fa-triangle-exclamation", info: "fa-circle-info", dim: "fa-circle-info" };
function _msgTime(ms) {
    if (window.PZFmt) { try { return PZFmt.dateTime(new Date(ms)); } catch (e) { return ""; } }
    try { return new Date(ms).toLocaleString(AR() ? "ar-EG" : "en-US",
        { hour: "2-digit", minute: "2-digit", day: "2-digit", month: "2-digit" }); }
    catch (e) { return ""; }
}
async function loadNotifs() {
    _hideMenu();
    openAcct(AR() ? "الإشعارات" : "Notifications", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
    // (1) رسائل (توستات) — من مركز الرسائل المشترك
    const msgs = window.pzMsg ? pzMsg.list() : [];
    const msgRows = msgs.map(m => `<div class="acct-row ${m.type === "error" ? "is-error" : ""}">
        <i class="ar-icon fa-solid ${_MSG_IC[m.type] || "fa-circle-info"}"></i>
        <div class="ar-main"><div>${_esc(m.t)}</div></div>
        <div class="ar-time">${_esc(_msgTime(m.at))}</div></div>`).join("");
    const clearBtn = msgs.length ? `<button id="pz-msg-clear" class="acct-clear-btn">${AR() ? "مسح الرسائل" : "Clear messages"}</button>` : "";
    // (2) تنبيهات السيرفر
    let srvRows = "";
    try {
        const d = await (await fetch("/api/notifications")).json();
        srvRows = (d.items || []).map(n => `<div class="acct-row ${n.type === "error" ? "is-error" : ""}">
            <i class="ar-icon fa-solid ${_esc(n.icon || "fa-bell")}"></i>
            <div class="ar-main"><div>${_esc(n.text)}</div></div>
            <div class="ar-time">${_esc(n.at || "")}</div></div>`).join("");
    } catch (_) { /* تجاهل */ }
    const sec = (title, rows, empty, extra) => `<div class="acct-sec-title">${title}</div>` +
        (rows ? `<div class="acct-body-list">${rows}</div>${extra || ""}`
              : `<div class="acct-empty">${empty}</div>`);
    $("acct-body").innerHTML =
        sec(AR() ? "رسائل" : "Messages", msgRows, AR() ? "لا توجد رسائل" : "No messages", clearBtn) +
        sec(AR() ? "تنبيهات" : "Alerts", srvRows, AR() ? "لا توجد تنبيهات 🎉" : "No alerts 🎉");
    const cb = $("pz-msg-clear"); if (cb) cb.addEventListener("click", () => { pzMsg.clear(); loadNotifs(); });
    if (window.pzMsg) pzMsg.markRead();   // اتقروا → صفّر العدّاد
    refreshNotifBadge();
}
$("um-notifs").addEventListener("click", loadNotifs);

let _notifTimer = null;
export async function refreshNotifBadge() {
    let srv = 0;
    try { const r = await fetch("/api/notifications"); if (r.ok) srv = (await r.json()).count || 0; } catch (_) {}
    const unread = window.pzMsg ? pzMsg.unread() : 0;
    const n = srv + unread;
    const b = $("um-avatar-badge"), c = $("um-notifs-count");
    if (n > 0) { b.textContent = n; b.classList.remove("hidden"); c.textContent = n; c.classList.remove("hidden"); }
    else { b.classList.add("hidden"); c.classList.add("hidden"); }
}
// تحديث لحظي للعدّاد: storage (رسالة من iframe) + pz-msg (رسالة من نفس الإطار)
window.addEventListener("storage", (e) => {
    if (!e.key || e.key === "pz_messages" || e.key === "pz_messages_read") refreshNotifBadge();
});
window.addEventListener("pz-msg", refreshNotifBadge);
export function startNotifPolling() { refreshNotifBadge(); if (_notifTimer) clearInterval(_notifTimer); _notifTimer = setInterval(refreshNotifBadge, 60000); }
export function stopNotifPolling() { if (_notifTimer) { clearInterval(_notifTimer); _notifTimer = null; } $("um-avatar-badge").classList.add("hidden"); $("um-notifs-count").classList.add("hidden"); }
window._startNotifPolling = startNotifPolling;
window._stopNotifPolling = stopNotifPolling;

// ── الملف الشخصي ──
async function loadProfile() {
    _hideMenu();
    openAcct(AR() ? "الملف الشخصي" : "My profile", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
    try {
        const d = await (await fetch("/api/profile")).json();
        if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
        $("acct-body").innerHTML = `<div class="acct-form">
            <label>${AR() ? "اسم المستخدم" : "Username"}</label><input value="${_esc(d.username)}" disabled>
            <label>${AR() ? "الاسم" : "Name"}</label><input id="pf-name" value="${_esc(d.name)}" maxlength="100">
            <label>${AR() ? "الإيميل" : "Email"}</label><input id="pf-email" value="${_esc(d.email)}" maxlength="150" placeholder="name@company.com">
            <label>${AR() ? "الموبايل" : "Phone"}</label><input id="pf-phone" value="${_esc(d.phone)}" maxlength="30" placeholder="01xxxxxxxxx">
            <p class="acct-msg" id="pf-msg"></p>
            <div class="acct-actions"><button class="acct-btn-outline" id="pf-cancel">${AR() ? "إلغاء" : "Cancel"}</button>
            <button class="acct-btn-primary" id="pf-save">${AR() ? "حفظ" : "Save"}</button></div></div>`;
        $("pf-cancel").addEventListener("click", closeAcct);
        $("pf-save").addEventListener("click", async () => {
            const msg = $("pf-msg"); const name = $("pf-name").value.trim();
            if (!name) { msg.className = "acct-msg err"; msg.textContent = AR() ? "الاسم مطلوب" : "Name required"; return; }
            $("pf-save").disabled = true;
            try {
                const dd = await (await pzPostJSON("/api/profile", { name, email: $("pf-email").value.trim(), phone: $("pf-phone").value.trim() })).json();
                msg.className = "acct-msg " + (dd.success ? "ok" : "err"); msg.textContent = dd.message || "";
                if (dd.success) { $("um-name").textContent = dd.name; setTimeout(closeAcct, 1000); }
            } catch (_) { msg.className = "acct-msg err"; msg.textContent = AR() ? "خطأ في الاتصال" : "Connection error"; }
            finally { $("pf-save").disabled = false; }
        });
    } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
}
$("um-profile").addEventListener("click", loadProfile);

// ── عن النظام ──
async function loadAbout() {
    _hideMenu();
    openAcct(AR() ? "عن النظام" : "About", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
    try {
        const d = await (await fetch("/api/about")).json();
        const kv = (k, v) => `<div class="acct-kv"><span>${k}</span><span>${_esc(v || "—")}</span></div>`;
        $("acct-body").innerHTML =
            kv(AR() ? "النظام" : "System", window.PZ_APP_NAME || "راصد") +
            kv(AR() ? "الإصدار" : "Version", "v" + d.version) +
            kv(AR() ? "تاريخ البناء" : "Build date", d.build_date) +
            kv(AR() ? "وقت الخادم" : "Server time", d.server_time) +
            kv(AR() ? "مهلة الخمول" : "Idle timeout", (AR() ? d.idle_minutes + " دقيقة" : d.idle_minutes + " min"));
    } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
}
$("um-about").addEventListener("click", loadAbout);

// ── اختصارات لوحة المفاتيح (القائمة المعروضة؛ الاختصارات الفعلية في main.js) ──
const SHORTCUTS = [
    { k: "G", ar: "فتح أول تقرير", en: "Open first report" },
    { k: "T", ar: "تبديل الوضع الداكن", en: "Toggle dark mode" },
    { k: "L", ar: "تبديل اللغة", en: "Toggle language" },
    { k: "?", ar: "المساعدة", en: "Help" },
    { k: "Esc", ar: "إغلاق النوافذ", en: "Close dialogs" },
];
$("um-shortcuts").addEventListener("click", () => {
    _hideMenu();
    const rows = SHORTCUTS.map(s => `<div class="acct-kbd"><span>${AR() ? s.ar : s.en}</span><kbd>${s.k}</kbd></div>`).join("");
    openAcct(AR() ? "اختصارات لوحة المفاتيح" : "Keyboard shortcuts", rows);
});

// ── الدعم الفني (mailto جاهز) ──
$("um-support").addEventListener("click", async e => {
    e.preventDefault(); _hideMenu();
    let email = "", ver = "1.0.0";
    try { const d = await (await fetch("/api/about")).json(); email = d.support_email || ""; ver = d.version || ver; } catch (_) { /* تجاهل */ }
    if (!email) {
        openAcct(AR() ? "الدعم الفني" : "Support", `<div class="acct-empty">${AR()
            ? "الأدمن لسه ما حددش إيميل للدعم الفني. كلّم مسؤول النظام في شركتك."
            : "No support email has been set yet. Please contact your system administrator."}</div>`);
        return;
    }
    const subj = encodeURIComponent(`مشكلة في ${window.PZ_APP_NAME || "راصد"} — ${$("um-name").textContent || ""}`);
    const body = encodeURIComponent(`الصفحة: ${location.href}\nالإصدار: v${ver}\n\nوصف المشكلة:\n`);
    window.location.href = `mailto:${email}?subject=${subj}&body=${body}`;
});

// ── مؤقّت الجلسة (عرض داخل القائمة + تمديد) ──
(function () {
    const IDLE_MS = 30 * 60 * 1000; let last = Date.now();
    ["mousemove", "keydown", "click", "scroll"].forEach(ev => document.addEventListener(ev, () => { last = Date.now(); }, { passive: true }));
    function fmt() {
        const rem = Math.max(0, IDLE_MS - (Date.now() - last));
        const m = Math.floor(rem / 60000), s = Math.floor((rem % 60000) / 1000);
        return `${m}:${String(s).padStart(2, "0")}`;
    }
    setInterval(() => {
        const el = $("um-sessiontimer");
        if (!el || $("user-menu-dropdown").classList.contains("hidden")) return;
        el.innerHTML = `${AR() ? "مهلة الجلسة" : "Session"}: <b style="color:#00d2ff">${fmt()}</b> · <a href="#" id="um-extend" style="color:#00d2ff">${AR() ? "تمديد" : "extend"}</a>`;
        const ex = $("um-extend"); if (ex) ex.onclick = ev => { ev.preventDefault(); last = Date.now(); fetch("/api/me"); showNotif(AR() ? "تم تمديد الجلسة" : "Session extended", "success"); };
    }, 1000);
})();
