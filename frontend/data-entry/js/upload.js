// upload.js — تحميل قائمة الجداول، منطقة السحب-والإفلات، رفع ملف الإكسيل،
// فحص الأعمدة/المفاتيح تلقائياً، دليل الجدول، وحُرّاس تفعيل الأزرار.
import { $, RT, ceLog, ceClearLog, showNotif } from "./core.js";
import { S } from "./state.js";

// ── تحميل الجداول + ملء كل قوائم اختيار الجداول ──
export async function ceLoadTables() {
    try {
        const res = await fetch("/api/tables");
        if (res.status === 401) { window.location.href = "/"; return; }
        const data = await res.json();
        const placeholder = RT("selectTable");
        [$("ce-table"), $("ce-row-table"), $("ce-rev-table"), $("ce-edit-table"), $("ce-uo-table")].forEach(sel => {
            if (!sel) return;
            sel.innerHTML = '<option value=""></option>';
            sel.options[0].textContent = placeholder;
            (data.tables || []).forEach(t => {
                const opt = document.createElement("option");
                opt.value = t; opt.textContent = t;
                sel.appendChild(opt);
            });
        });
        if (!data.success && data.message) ceLog("⚠️ " + data.message, "dim");
        // /data/?table=X (مثلاً بعد «جدول جديد من Excel»): افتح الجدول ده على طول
        const want = new URLSearchParams(location.search).get("table");
        const sel = $("ce-edit-table");
        if (want && sel && (data.tables || []).includes(want)) {
            sel.value = want;
            sel.dispatchEvent(new Event("change"));
        }
    } catch (e) {
        ceLog("❌ Failed to load tables", "error");
    }
}

// ── منطقة السحب-والإفلات (اسحب ملف إكسيل هنا أو اضغط للتصفّح) ──
const _ceDrop = $("ce-drop");
function _ceDropLabel() { return RT("dropExcel"); }

async function ceUploadFile(file) {
    if (!file) return;
    const ext = (file.name.split(".").pop() || "").toLowerCase();
    if (ext !== "xlsx" && ext !== "xls") {
        showNotif("الملف لازم يكون .xlsx أو .xls", "error"); return;
    }
    const label = $("ce-open-label");
    label.textContent = "Uploading...";
    _ceDrop.classList.add("busy");

    // شريط التقدّم الحقيقي (بايتات الرفع) — XHR لأن fetch مبيدّيش upload progress
    const _pb = $("ce-progress"), _pf = $("ce-progress-fill"), _pt = $("ce-progress-text");
    const _prog = (pct) => { _pb.classList.remove("hidden", "indet"); _pf.style.width = pct + "%"; _pt.textContent = "جاري الرفع… " + pct + "%"; };
    const _processing = () => { _pb.classList.add("indet"); _pf.style.width = ""; _pt.textContent = "جاري المعالجة…"; };
    const _progHide = () => { _pb.classList.add("hidden"); _pb.classList.remove("indet"); _pf.style.width = ""; _pt.textContent = ""; };
    const _csrf = () => { const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/); return m ? decodeURIComponent(m[1]) : ""; };

    _prog(0);
    try {
        const data = await new Promise((resolve, reject) => {
            const xhr = new XMLHttpRequest();
            xhr.open("POST", "/api/upload-excel");
            xhr.setRequestHeader("X-CSRF-Token", _csrf());   // XHR بيتخطّى wrapper الـfetch → نضيفه يدوي
            xhr.upload.addEventListener("progress", (e) => { if (e.lengthComputable) _prog(Math.min(99, Math.round(e.loaded / e.total * 100))); });
            xhr.upload.addEventListener("load", () => _processing());   // الرفع خلص → السيرفر بيعالج
            xhr.addEventListener("load", () => {
                if (xhr.status === 401) { window.location.href = "/"; return; }
                try { resolve(JSON.parse(xhr.responseText)); } catch (_) { reject(new Error("bad response")); }
            });
            xhr.addEventListener("error", () => reject(new Error("network")));
            const fd = new FormData(); fd.append("file", file);
            xhr.send(fd);
        });
        if (data.success) {
            ceClearLog();
            ceLog(`✅ File loaded: ${data.filename}`, "ok");
            ceLog("Select a sheet to begin...", "dim");
            const name = data.filename.length > 22 ? data.filename.slice(0, 20) + "…" : data.filename;
            label.textContent = name;
            _ceDrop.classList.add("has-file");

            const sheetSel = $("ce-sheet");
            sheetSel.innerHTML = '<option value=""></option>';
            sheetSel.options[0].textContent = RT("selectSheet");
            data.sheets.forEach(s => {
                const opt = document.createElement("option");
                opt.value = s; opt.textContent = s;
                sheetSel.appendChild(opt);
            });
            S.excelLoaded = true;
            ceUpdateGuards();
            showNotif("تم رفع الملف بنجاح", "ok");
        } else {
            ceLog("❌ " + data.message, "error");
            label.textContent = _ceDropLabel();
            _ceDrop.classList.remove("has-file");
            showNotif(data.message, "error");
        }
    } catch (err) {
        ceLog("❌ Upload error: " + err.message, "error");
        label.textContent = _ceDropLabel();
        _ceDrop.classList.remove("has-file");
    } finally {
        _progHide();
        _ceDrop.classList.remove("busy");
    }
}

_ceDrop.addEventListener("click", () => $("ce-file-input").click());
_ceDrop.addEventListener("keydown", (e) => {
    if (e.key === "Enter" || e.key === " ") { e.preventDefault(); $("ce-file-input").click(); }
});
["dragenter", "dragover"].forEach(ev => _ceDrop.addEventListener(ev, (e) => {
    e.preventDefault(); e.stopPropagation(); _ceDrop.classList.add("dragover");
}));
["dragleave", "dragend", "drop"].forEach(ev => _ceDrop.addEventListener(ev, (e) => {
    e.preventDefault(); e.stopPropagation(); _ceDrop.classList.remove("dragover");
}));
_ceDrop.addEventListener("drop", (e) => {
    const f = e.dataTransfer && e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) ceUploadFile(f);
});
$("ce-file-input").addEventListener("change", (e) => {
    const f = e.target.files[0];
    ceUploadFile(f);
    e.target.value = "";
});

// ── إزالة الملف المختار (زر X) — يرجّع المنطقة فاضية (الجدول يفضل مختار) ──
function ceClearFile() {
    _ceDrop.classList.remove("has-file", "dragover", "busy");
    $("ce-open-label").textContent = _ceDropLabel();
    const sheetSel = $("ce-sheet");
    sheetSel.innerHTML = '<option value=""></option>';
    sheetSel.options[0].textContent = RT("selectSheet");
    $("ce-file-input").value = "";
    S.excelLoaded = false;
    ceUpdateGuards();
    ceLog("🗑️ اتشال الملف — اختر ملف تاني", "dim");
}
$("ce-drop-clear").addEventListener("click", (e) => {
    e.preventDefault(); e.stopPropagation();   // ما يفتحش نافذة اختيار الملف
    ceClearFile();
});

// ── فحص الأعمدة والـ PK (تلقائي عند تغيير الجدول/الشيت، أو يدوي من زرار العدسة) ──
async function ceDbCheck() {
    if (!S.excelLoaded || !$("ce-table").value || !$("ce-sheet").value) return;
    ceClearLog();
    ceLog("⏳ Checking columns and primary keys...", "info");
    try {
        const res = await pzPostJSON("/api/db-check", { table: $("ce-table").value, sheet: $("ce-sheet").value });
        if (res.status === 401) { window.location.href = "/"; return; }
        const data = await res.json();
        ceClearLog();
        (data.messages || []).forEach(m => ceLog(m, "dim"));
        ceLog(data.match ? "✅ Match Success for Insertion!" : "⚠️ Column Mismatch (normal for Delete/Update if PK exists)", data.match ? "ok" : "dim");
        if (data.pk) ceLog(data.pk_found ? `🔑 Key [${data.pk}] found! Delete/Update enabled.` : `❌ Key [${data.pk}] NOT found in Excel.`, data.pk_found ? "ok" : "error");
    } catch (err) {
        ceLog("❌ Check error: " + err.message, "error");
    }
}
$("ce-table").addEventListener("change", ceDbCheck);
$("ce-sheet").addEventListener("change", ceDbCheck);

// ── دليل الجدول (تعليمات تلقائية من الـschema) — يظهر في الكونسول عند اختيار الجدول ──
async function ceShowGuide(table) {
    if (!table) return;
    try {
        const d = await (await fetch(`/api/table-guide?table=${encodeURIComponent(table)}`)).json();
        if (!d.success) return;
        ceClearLog();
        ceLog(`📋 دليل رفع جدول «${table}»:`, "info");
        if (d.pk) ceLog(`   🔑 المفتاح: ${d.pk}${d.pk_auto ? " (تلقائي — سيبه فاضي/متحطهوش في الملف)" : " (لازم يبقى في الملف للتحديث/الحذف)"}`, "dim");
        if ((d.required || []).length) ceLog(`   ⭐ أعمدة مطلوبة (ماينفعش تبقى فاضية): ${d.required.join("، ")}`, "dim");
        if ((d.dates || []).length) ceLog(`   📅 أعمدة تواريخ: ${d.dates.join("، ")} — استخدم خانة تاريخ فعلية، وسيبها فاضية لو مفيش (ماتحطش 0)`, "dim");
        if ((d.lookups || []).length) ceLog(`   🔗 أعمدة بقائمة: ${d.lookups.join("، ")} — اكتب القيمة زي ما هي في القائمة بالظبط`, "dim");
        (d.unique || []).forEach(cols => ceLog(`   🔒 ممنوع تكرار: (${cols.join(" + ")}) — كل توليفة مرة واحدة`, "dim"));
        if (d.numeric_count) ceLog(`   🔢 ${d.numeric_count} عمود رقمي — أرقام بس بدون وحدات (الفواصل بتتشال تلقائي)`, "dim");
        ceLog(`   💡 تلميح: استخدم «حمّل قالب إكسيل» + «فحص البيانات» قبل الرفع.`, "dim");
    } catch (_) { /* تجاهل */ }
}
$("ce-table").addEventListener("change", () => ceShowGuide($("ce-table").value));

// ── حماية دفاعية: الأزرار الخطيرة تتقفل لحد ما يختار جدول + شيت ──
function ceUpdateGuards() {
    const hasTable = !!$("ce-table").value;
    const ready = hasTable && !!$("ce-sheet").value;   // فحص/insert/update/delete محتاجين الاتنين
    ["ce-check-btn", "ce-insert-btn", "ce-update-btn", "ce-delete-btn"].forEach(id => {
        const b = $(id); if (b) b.disabled = !ready;
    });
    // تراجع محتاج الجدول بس
    const hint = $("ce-ops-hint"); if (hint) hint.style.display = ready ? "none" : "";
}
$("ce-table").addEventListener("change", ceUpdateGuards);
$("ce-sheet").addEventListener("change", ceUpdateGuards);
