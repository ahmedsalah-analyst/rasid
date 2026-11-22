// workspace.js — التحقق من الجلسة، تسجيل الدخول، بناء شبكة الأقسام (الأيقونات)،
// مؤشرات الأدمن (KPIs + آخر نشاط)، والانتقال من اللوجين لمساحة العمل.
import { $, S, t, showNotif, wsLabel, _esc } from "./core.js";
import { openFrame } from "./frame.js";
import { startNotifPolling, refreshUserMenu } from "./account.js";

// ── التحقق من الجلسة عند تحميل الصفحة ──
export async function checkSession() {
    try {
        const res = await fetch("/api/me");
        if (res.ok) {
            const data = await res.json();
            if (data.logged_in) {
                await loadWorkspace(data.name);
                return;
            }
        }
    } catch (_) { /* الاتصال فاشل، نعرض اللوجين */ }

    // محاولة استعادة username من localStorage (remember me)
    const saved = localStorage.getItem("saved_username");
    if (saved) $("username").value = saved;
}

// ── تسجيل الدخول ──
$("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const btn = $("login-btn");
    const errEl = $("login-error");
    errEl.textContent = "";
    btn.disabled = true;
    btn.textContent = t("signingIn");

    const username = $("username").value.trim();
    const password = $("password").value;

    try {
        const res = await pzPostJSON("/api/login", { username, password });
        const data = await res.json();

        if (data.success) {
            if ($("remember-me").checked) {
                localStorage.setItem("saved_username", username);
            } else {
                localStorage.removeItem("saved_username");
            }
            showNotif(data.message, "info");
            await loadWorkspace(data.name);
            refreshUserMenu();
        } else {
            errEl.textContent = data.message;
            showNotif(data.message, "error");
        }
    } catch (_) {
        errEl.textContent = t("connectionErr");
        showNotif(t("connectionErr"), "error");
    } finally {
        btn.disabled = false;
        btn.textContent = t("signIn");
    }
});

// ── تحميل الـ Workspace ──
export async function loadWorkspace(name) {
    try {
        const res = await fetch("/api/workspace");
        if (!res.ok) throw new Error();
        const data = await res.json();
        renderWorkspace(name, data.items);
        startNotifPolling();
    } catch (_) {
        showNotif(t("failedWS"), "error");
    }
}

// ── بناء شبكة الـ workspace (الأصل: أيقونة + اسم) ──
function buildGrid(items) {
    const grid = $("grid-container");
    grid.innerHTML = "";
    items.forEach(item => {
        const div = document.createElement("div");
        div.className = "grid-item" + (item.ready ? "" : " coming-soon");
        if (item.ready && item.url) {
            div.innerHTML = `<div class="icon-box"><i class="${item.icon}"></i></div>
                <a href="${item.url}" data-label-en="${item.label}" data-label-ar="${item.label_ar || item.label}">${wsLabel(item)}</a>`;
            div.addEventListener("click", (e) => { e.preventDefault(); openFrame(item.url); });
        } else {
            div.innerHTML = `<div class="icon-box"><i class="${item.icon}"></i></div>
                <span data-label-en="${item.label}" data-label-ar="${item.label_ar || item.label}">${wsLabel(item)}</span>`;
            div.addEventListener("click", () => showNotif(`"${wsLabel(item)}" ${t("comingSoon")}`, "info"));
        }
        grid.appendChild(div);
    });
}

// ── مؤشرات + آخر نشاط (أدمن فقط) — أيقونتان أعلى شمال الكارت + popover ──
function hsMoney(v) {
    const n = Number(v) || 0;
    if (Math.abs(n) >= 1e6) return (n / 1e6).toLocaleString(S.lang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 1 }) + t("hsMillion");
    return n.toLocaleString(S.lang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 0 });
}
export async function loadHomeStats() {
    const corner = $("ws-corner"); if (!corner) return;
    let d;
    try {
        const res = await fetch("/api/home-stats");
        if (!res.ok) { corner.classList.add("hidden"); return; }   // مش أدمن
        d = await res.json();
        if (!d.success) { corner.classList.add("hidden"); return; }
    } catch (_) { corner.classList.add("hidden"); return; }
    corner.classList.remove("hidden");
    const s = d.stats;
    const kpi = (icon, lbl, val, cls) => `<div class="hs-kpi ${cls || ""}">
        <div class="hs-ic">${icon}</div><div><div class="hs-val">${val}</div><div class="hs-lbl">${lbl}</div></div></div>`;
    const kpis = [
        kpi("🏗️", t("hsProjects"), s.projects.toLocaleString()),
        kpi("⚙️", t("hsActive"), s.active.toLocaleString(), "ok"),
        kpi("💰", t("hsContract"), hsMoney(s.contract), "accent"),
        kpi("🧾", t("hsUnderReview"), hsMoney(s.underReview), "accent"),
        kpi("👤", t("hsCustomers"), s.customers.toLocaleString()),
        kpi("👷", t("hsSubs"), s.subs.toLocaleString()),
    ].join("");
    $("ws-stats-pop").innerHTML = `<div class="pop-title">📊 ${t("hsStats")}</div><div class="hs-kpis">${kpis}</div>`;
    const opAr = { INSERT: t("hsIns"), UPDATE: t("hsUpd"), DELETE: t("hsDel"), EDIT: t("hsEdit") };
    const recent = (d.recent || []).map(r => `<li>
        <span class="hr-op hr-${_esc((r.op || '').toLowerCase())}">${_esc(opAr[(r.op || '').toUpperCase()] || r.op || '')}</span>
        <span class="hr-tbl">${_esc(r.table || '')}</span>
        <span class="hr-meta">${_esc(r.by || '')} · ${_esc(r.at || '')}</span></li>`).join("");
    $("ws-recent-pop").innerHTML = `<div class="pop-title">🕒 ${t("hsRecent")}</div>` +
        (recent ? `<ul class="hs-recent-ul">${recent}</ul>` : `<div class="pop-empty">—</div>`);
}
// بدّل بين شبكة الأيقونات والداتا (المؤشرات/آخر النشاط) جوّه الكارت نفسه
function wsToggleView(popId, btn) {
    const pop = $(popId); if (!pop) return;
    const grid = $("grid-container");
    const welcome = document.querySelector(".welcome-msg");
    const wasShowing = !pop.hasAttribute("hidden");
    // اخفي أي عرض شغّال + شيل التمييز
    document.querySelectorAll(".ws-pop").forEach(p => p.setAttribute("hidden", ""));
    document.querySelectorAll(".ws-cbtn").forEach(b => b.classList.remove("active"));
    if (wasShowing) {
        // نفس الأيقونة تاني → رجوع للشبكة
        if (grid) grid.style.display = "";
        if (welcome) welcome.style.display = "";
    } else {
        // اعرض الداتا مكان الشبكة (والترحيب يختفي)
        pop.removeAttribute("hidden");
        if (btn) btn.classList.add("active");
        if (grid) grid.style.display = "none";
        if (welcome) welcome.style.display = "none";
    }
}
(function wsViewInit() {
    const sb = $("ws-stats-btn"), rb = $("ws-recent-btn");
    if (sb) sb.addEventListener("click", (e) => { e.stopPropagation(); wsToggleView("ws-stats-pop", sb); });
    if (rb) rb.addEventListener("click", (e) => { e.stopPropagation(); wsToggleView("ws-recent-pop", rb); });
})();

export function renderWorkspace(name, items) {
    S.userName = name || "User";
    S.wsItems = items || [];
    $("user-name").textContent = name || "User";
    buildGrid(S.wsItems);
    loadHomeStats();

    // الانتقال من لوجين → workspace
    const loginSec = $("login-section");
    const workSec  = $("workspace-section");
    const container = $("app-container");

    loginSec.classList.add("fade-out");
    setTimeout(() => {
        loginSec.classList.add("hidden");
        workSec.classList.remove("hidden");
        container.classList.add("expanded");
        $("help-btn").classList.remove("hidden");

        requestAnimationFrame(() => {
            requestAnimationFrame(() => workSec.classList.add("fade-in"));
        });
    }, 400);
}
