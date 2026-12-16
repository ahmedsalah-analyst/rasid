// branding.js — «هوية الشركة»: الاسم والألوان والإيميل واللغة، ورفع اللوجو والخلفية.
// (classic script — بيشارك النطاق العام مع core.js: $, T, showNotif)

async function loadBranding() {
    try {
        const d = await (await fetch(`${location.pathname}api/branding`)).json();
        if (!d.success) return;
        const s = d.settings;
        $("br-name-ar").value = s.brand_name_ar || ""; $("br-name-en").value = s.brand_name_en || "";
        $("br-email").value = s.support_email || ""; $("br-lang").value = s.default_lang || "ar";
        $("br-primary").value = s.color_primary || "#1F5FD6"; $("br-theme").value = s.color_theme || "#0F2A5C";
        $("br-bgcolor").value = s.color_background || "#0D121C";
        $("br-logo-preview").src = s.logo_file ? `/branding/${s.logo_file}` : "/img/logo.png";
        renderBgPreview(s);
    } catch (_) { /* الكارت اختياري */ }
}

function renderBgPreview(s) {
    const box = $("br-bg-preview");
    box.textContent = ""; box.style.backgroundImage = ""; box.classList.remove("rasid-default-bg");
    if (s.background_kind === "video" && s.background_file) {
        const v = document.createElement("video");
        v.src = `/branding/${s.background_file}`; v.muted = true; v.loop = true; v.autoplay = true; v.playsInline = true;
        if (s.background_poster) v.poster = `/branding/${s.background_poster}`;
        box.appendChild(v);
    } else if (s.background_kind === "image" && s.background_file) {
        box.style.backgroundImage = `url("/branding/${s.background_file}")`;
    } else {
        box.classList.add("rasid-default-bg");
    }
}

$("br-save").addEventListener("click", async () => {
    const body = {
        brand_name_ar: $("br-name-ar").value.trim(), brand_name_en: $("br-name-en").value.trim(),
        support_email: $("br-email").value.trim(), default_lang: $("br-lang").value,
        color_primary: $("br-primary").value.toUpperCase(), color_theme: $("br-theme").value.toUpperCase(),
        color_background: $("br-bgcolor").value.toUpperCase(),
    };
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/branding`, body)).json();
        showNotif(d.success ? T("brSaved") : (d.message || T("updateFail")), d.success ? "ok" : "error");
    } catch (_) { showNotif(T("connErr"), "error"); }
});

async function uploadBranding(kind, input) {
    const f = input.files && input.files[0]; if (!f) return;
    const fd = new FormData(); fd.append("kind", kind); fd.append("file", f);
    try {
        const d = await (await fetch(`${location.pathname}api/branding/upload`, { method: "POST", body: fd })).json();
        showNotif(d.success ? T("brUploaded") : (d.message || T("updateFail")), d.success ? "ok" : "error");
        if (d.success) loadBranding();
    } catch (_) { showNotif(T("connErr"), "error"); }
    finally { input.value = ""; }
}
$("br-logo-file").addEventListener("change", e => uploadBranding("logo", e.target));
$("br-bg-file").addEventListener("change", e => uploadBranding("background", e.target));
$("br-poster-file").addEventListener("change", e => uploadBranding("poster", e.target));

async function resetBranding(what) {
    try {
        const d = await (await pzPostJSON(`${location.pathname}api/branding/reset`, { what })).json();
        if (d.success) loadBranding(); else showNotif(d.message || T("updateFail"), "error");
    } catch (_) { showNotif(T("connErr"), "error"); }
}
$("br-logo-reset").addEventListener("click", () => resetBranding("logo"));
$("br-bg-reset").addEventListener("click", () => resetBranding("background"));
