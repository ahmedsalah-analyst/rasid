// access.js — «طريقة الوصول»: نفس اختيارات معالج الإعداد (shared/access-choice.js).
// (classic script — بيشارك النطاق العام مع core.js: $, T, showNotif)

let _ax = null;

async function loadAccess() {
    try {
        const d = await (await fetch(`${location.pathname}api/access`)).json();
        if (!d.success) return;
        if (!_ax) _ax = RasidAccess.mount($("ax-root"), { lang: pzI18n.getLang(), info: d });
        else _ax.setInfo(d);
    } catch (_) { /* الكارت اختياري */ }
}

function accessSetLang() { if (_ax) _ax.setLang(pzI18n.getLang()); }

$("ax-save").addEventListener("click", async () => {
    if (!_ax) return;
    const btn = $("ax-save"); btn.disabled = true; $("ax-msg").textContent = "";
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/access`,
            { mode: _ax.mode(), tls_cert_file: _ax.cert(), tls_key_file: _ax.key() })).json();
        if (!d.success) { showNotif(d.message, "error"); return; }
        const msg = d.restarting ? T("axRestarting")(d.next_url) : d.restart_needed ? T("axRestartNeeded") : T("axSaved");
        $("ax-msg").textContent = msg; showNotif(d.restarting || d.restart_needed ? msg : T("axSaved"));
    } catch (_) {
        showNotif("Connection error", "error");
    } finally { btn.disabled = false; }
});
