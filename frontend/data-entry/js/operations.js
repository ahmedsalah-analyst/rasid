// operations.js — تشغيل العمليات على الجدول (Insert / Update / Delete / Preview)،
// التحقّق قبل التشغيل، كروت الإحصائيات، قفل/فتح الأزرار، وشريط التقدّم.
import { $, ceLog, ceClearLog, showNotif, ceExportRows, ceDownload } from "./core.js";
import { S, setActive } from "./state.js";

function ceUpdateCards(r) {
    if (r.total    !== undefined) $("ce-total").textContent    = r.total;
    if (r.inserted !== undefined) $("ce-inserted").textContent = r.inserted;
    if (r.updated  !== undefined) $("ce-updated").textContent  = r.updated;
    if (r.deleted  !== undefined) $("ce-deleted").textContent  = r.deleted;
}
function ceResetCards() {
    ["ce-total", "ce-inserted", "ce-updated", "ce-deleted"].forEach(id => $(id).textContent = "0");
}

const CE_BTNS = ["ce-check-btn", "ce-insert-btn", "ce-update-btn", "ce-delete-btn"];
function ceLock()   { CE_BTNS.forEach(id => { const e = $(id); if (e) e.disabled = true;  }); }
function ceUnlock() { CE_BTNS.forEach(id => { const e = $(id); if (e) e.disabled = false; }); }

function ceValidate() {
    if (!S.excelLoaded)        { showNotif("افتح ملف إكسيل الأول", "error"); return false; }
    if (!$("ce-table").value)  { showNotif("اختر الجدول الأول",   "error"); return false; }
    if (!$("ce-sheet").value)  { showNotif("اختر الشيت الأول",    "error"); return false; }
    return true;
}

// ── شريط التقدّم ──
function ceProgShow(txt) {
    const p = $("ce-progress"); p.classList.remove("hidden"); p.classList.add("indet");
    $("ce-progress-fill").style.width = ""; $("ce-progress-text").textContent = txt || "";
}
function ceProgDone(txt) {
    const p = $("ce-progress"); p.classList.remove("indet");
    $("ce-progress-fill").style.width = "100%"; $("ce-progress-text").textContent = txt || "";
    setTimeout(() => p.classList.add("hidden"), 1400);
}

// ── تشغيل عملية (Insert / Update / Delete / Preview) ──
async function ceRun(endpoint, opts) {
    opts = opts || {};
    const preview = !!opts.preview;   // معاينة (dry-run) جوه زر الفحص — مايمسحش نتيجة الفحص
    if (!ceValidate()) return;
    setActive("excel");   // اظهر الكونسول عشان اليوزر يتابع الـlog
    if (preview) { ceLog("——————", "dim"); }
    else { ceClearLog(); ceResetCards(); ceLog("⏳ Starting operation...", "info"); }
    ceLock();
    ceProgShow(preview ? "جاري المعاينة…" : "جاري المعالجة…");

    try {
        const res = await pzPostJSON(endpoint, { table: $("ce-table").value, sheet: $("ce-sheet").value,
                                                 mapping: S.mapping, mode: opts.mode || "all" });
        if (res.status === 401) { window.location.href = "/"; return; }
        const data = await res.json();
        if (!preview) ceClearLog();

        (data.logs || []).forEach(m => ceLog(m, "dim"));
        if (data.message) ceLog((preview ? "👁️ معاينة: " : "") + data.message, data.success ? "ok" : "error");

        // الصفوف اللي فشلت → زر تنزيل Excel بأسبابها
        if (Array.isArray(data.failed_rows) && data.failed_rows.length) {
            ceLog(`⚠️ ${data.failed_rows.length} صف فشل — بنزّلهم بأسبابهم دلوقتي`, "error");
            ceExportRows(data.failed_rows, `failed_${$("ce-table").value}.csv`);
        }

        if (!preview) ceUpdateCards(data);
        const n = (data.inserted || data.updated || data.deleted || 0);
        ceProgDone(preview ? "انتهت المعاينة" : (data.success ? `تم · ${n} صف` : "فشل"));
        // في المعاينة: مفيش توست نجاح (عشان مايتلغبطش مع نتيجة الفحص). الخطأ بس يظهر.
        if (preview) { if (!data.success) showNotif(data.message || "المعاينة لقت مشكلة", "error"); }
        else showNotif(data.message || (data.success ? "تمت العملية بنجاح" : "فشلت العملية"), data.success ? "ok" : "error");
        // «الكل أو لا شيء» رفض الملف بسبب صفوف فيها مشاكل → نسأل صراحةً لو عايز يحفظ السليم بس
        if (!preview && (opts.mode || "all") === "all" && !data.success && n === 0
                && Array.isArray(data.failed_rows) && data.failed_rows.length && data.total > data.failed_rows.length) {
            ceUnlock();
            const good = data.total - data.failed_rows.length;
            const again = await pzConfirm({ titleAr: "الصفوف السليمة بس؟", titleEn: "Valid rows only?",
                messageAr: `مفيش حاجة اتحفظت. ${data.failed_rows.length} صف فيهم مشاكل (اتنزّلوا في ملف بأسبابهم).
تحب تحفظ الـ ${good} صف السليمين بس، وتصلّح الباقي وترفعه بعدين؟`,
                messageEn: `Nothing was saved. ${data.failed_rows.length} rows have problems (downloaded with reasons).
Save only the ${good} valid rows and fix the rest later?`,
                confirmText: (window.pzI18n && pzI18n.getLang && pzI18n.getLang() === "en") ? "Save valid rows" : "احفظ السليم بس" });
            if (again) { await ceRun(endpoint, { mode: "valid_only" }); return; }
        }
    } catch (err) {
        ceLog("❌ Connection error: " + err.message, "error");
        ceProgDone("خطأ");
    } finally {
        ceUnlock();
    }
}

// (2) فحص موحّد: فحص صفوف الشيت + معاينة dry-run (بدون أي تعديل)
$("ce-check-btn").addEventListener("click", async () => {
    const t = $("ce-table").value, s = $("ce-sheet").value;
    if (!t || !s) { showNotif("اختر الجدول والشيت", "error"); return; }
    setActive("excel");
    ceLog("🔎 جاري الفحص…", "info");
    $("ce-check-btn").disabled = true;
    try {
        // (أ) فحص الصفوف + تصدير الغلط
        const d = await (await fetch(`/api/validate-sheet?table=${encodeURIComponent(t)}&sheet=${encodeURIComponent(s)}`)).json();
        if (!d.success) { showNotif(d.message || "فشل الفحص", "error"); ceLog("❌ " + (d.message || ""), "err"); return; }
        (d.missing_cols || []).forEach(c => ceLog(`⚠️ عمود مطلوب ناقص: ${c}`, "err"));
        (d.extra_cols || []).forEach(c => ceLog(`ℹ️ عمود زيادة هيتجاهل: ${c}`, "dim"));
        if (d.bad_rows === 0 && !(d.missing_cols || []).length) {
            ceLog(`✅ سليم — ${d.total} صف، مفيش مشاكل`, "ok"); showNotif("البيانات سليمة ✓", "success");
        } else {
            ceLog(`⚠️ ${d.bad_rows} صف فيهم مشاكل (${d.bad_cells} خلية) من ${d.total}`, "err");
            (d.sample || []).slice(0, 15).forEach(x => ceLog(`   • سطر ${x.row} — ${x.col}: ${x.reason}`, "dim"));
            showNotif(`${d.bad_rows} صف فيهم مشاكل — حمّل الصفوف الغلط`, "error");
            if (d.bad_rows > 0) {
                await ceDownload(`/api/failed-rows-export?table=${encodeURIComponent(t)}&sheet=${encodeURIComponent(s)}`, `failed_${t}.xlsx`);
                ceLog("⬇️ تم تنزيل ملف الصفوف الغلط بالأسباب", "info");
            }
        }
        // (ب) معاينة dry-run (شكل الرفع بدون تعديل فعلي) — مايمسحش نتيجة الفحص فوق
        ceLog("👁️ معاينة (Dry-run — بدون تعديل على القاعدة):", "info");
        await ceRun("/api/preview", { preview: true });
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    finally { $("ce-check-btn").disabled = false; }
});

async function ceConfirmRun(op, endpoint) {
    if (!ceValidate()) return;
    const table = $("ce-table").value;
    const sheet = $("ce-sheet").value;
    const ok = await pzConfirm({ op, table, sheet });
    if (!ok) { ceLog("🚫 " + op + " cancelled.", "dim"); return; }
    await ceRun(endpoint);
}
$("ce-insert-btn").addEventListener("click", () => ceConfirmRun("insert", "/api/insert"));
$("ce-update-btn").addEventListener("click", () => ceConfirmRun("update", "/api/update"));
$("ce-delete-btn").addEventListener("click", () => ceConfirmRun("delete", "/api/delete"));
