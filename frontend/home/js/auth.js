// auth.js — تسجيل الخروج (تصفير الرسائل + إيقاف البولينج + رجوع لواجهة اللوجين)،
// وحالة الاتصال بقاعدة البيانات (بادج ظاهر في كل الصفحات).
import { $, t, showNotif } from "./core.js";
import { closeFrame } from "./frame.js";
import { stopNotifPolling, applyUserMenu } from "./account.js";

// ── حالة الاتصال بالداتابيز — ظاهرة في كل الصفحات ──
export async function checkDbStatus() {
    const badge = $("ce-status-badge");
    const text  = $("ce-status-text");
    try {
        const res  = await fetch("/api/db-status");
        const data = await res.json();
        if (data.connected) {
            badge.classList.remove("offline");
            text.textContent = "DB Connected";
        } else {
            badge.classList.add("offline");
            text.textContent = "DB Offline";
        }
    } catch (_) {
        badge.classList.add("offline");
        text.textContent = "DB Offline";
    }
}

// ── تسجيل الخروج ──
export async function doLogout() {
    try {
        await fetch("/api/logout", { method: "POST" });
    } catch (_) { /* تجاهل الأخطاء */ }

    if (window.pzMsg) pzMsg.clear();   // مركز الرسائل يتصفّر مع الخروج
    stopNotifPolling();
    closeFrame();

    // إعادة الصفحة لوضع اللوجين
    const loginSec = $("login-section");
    const workSec  = $("workspace-section");
    const container = $("app-container");

    workSec.classList.remove("fade-in");
    setTimeout(() => {
        workSec.classList.add("hidden");
        loginSec.classList.remove("hidden", "fade-out");
        container.classList.remove("expanded");
        $("password").value = "";
        $("login-error").textContent = "";
        $("help-btn").classList.add("hidden");
        $("help-panel").classList.add("hidden");
        applyUserMenu(null);
    }, 400);

    showNotif(t("signedOut"), "info");
}
