// core.js — أدوات مشتركة لكل موديولات إدارة البيانات:
// منتقي عناصر ($)، الترجمة (CE_I18N/RT)، التوست، سجل الكونسول،
// تصدير/تنزيل الملفات، ودوال الهروب (escape) للـHTML.
// كل الموديولات التانية بتستورد من هنا. (حماية CSRF في /shared/csrf.js — بيتحمّل في code.html)

export const $ = id => document.getElementById(id);

// ── الترجمة (عربي/إنجليزي) ──
export const CE_I18N = {
    ar: {
        title: "إدارة البيانات",
        subtitle: "رفع · مراجعة · تعديل البيانات",
        openExcel: "فتح ملف إكسيل", openExcelTip: "اختَر ملف إكسيل من جهازك لرفعه",
        dropExcel: "اسحب ملف إكسيل هنا أو اضغط للتصفّح",
        dropExcelTip: "اسحب ملف إكسيل (.xlsx/.xls) هنا، أو اضغط لاختيار ملف من جهازك",
        checkData: "فحص البيانات", checkTip: "فحص الملف والصفوف قبل الرفع (بدون أي تعديل على القاعدة)",
        removeFileTip: "إزالة الملف المختار",
        targetDb: "الجدول الهدف", selectTable: "اختر الجدول",
        tableTip: "اختر الجدول في قاعدة البيانات اللي هتتعامل معاه",
        downloadData: "تحميل بيانات الجدول",
        downloadTip: "تحميل كل بيانات الجدول المختار كملف إكسيل (نسخة احتياطية/مراجعة سريعة)",
        sourceSheet: "شيت المصدر", selectSheet: "اختر شيت الإكسيل",
        sheetTip: "اختر الشيت من ملف الإكسيل اللي رفعته",
        preview: "معاينة (تجريبي)",
        previewTip: "فحص الملف قبل الرفع من غير أي تعديل فعلي على القاعدة",
        operations: "العمليات", secDownload: "تحميل البيانات", secExcel: "رفع إكسيل", secRowEntry: "إدخال صف يدوي",
        step1Table: "1) اختر الجدول", step2File: "2) افتح الملف واختر الشيت", step3Ops: "3) العمليات",
        opsHint: "اختر الجدول والشيت الأول عشان الأزرار تشتغل.", step1RowTable: "اختر الجدول عشان يظهر نموذج الإدخال",
        dlTemplate: "حمّل قالب إكسيل", validateSheet: "فحص البيانات", undoLast: "تراجع عن آخر عملية",
        secMyOps: "سجل عملياتي / التراجع", undoNewest: "تراجع عن آخر عملية",
        widenTip: "توسيع / تضييق اللوحة",
        subExcel: "حمّل ملف وطابق الأعمدة", subRow: "أضف صف واحد بسرعة",
        secMyOpsShort: "التراجع", subMyOps: "سجل عملياتك في الجلسة", subReview: "معاينة · نشاط · محذوفات",
        subEdit: "عدّل أو امسح صفوف مباشرة",
        dlView: "تحميل المعروض", dlAll: "تحميل الكل",
        myOpsHint: "عملياتك في الجلسة الحالية بس — التراجع بيشتغل على آخر عملية بس (من الأحدث للأقدم).",
        secEditTable: "تعديل الجدول", step1EditTable: "اختر الجدول عشان تعدّل صفوفه",
        editTableHint: "عدّل الخلايا واضغط 💾 لحفظ الصف، أو امسح صف بزر 🗑.",
        secReference: "القوائم المرجعية", subReference: "الوحدة · نوع اليومية · العملة…",
        step1RefTable: "اختر القائمة اللي عايز تدير قيمها",
        refHint: "أضف · عدّل · احذف قيم القوائم. التعديل بيتصحّح تلقائياً في كل الصفوف المرتبطة.",
        mapColumns: "ربط الأعمدة", autoMatch: "مطابقة تلقائية",
        mapExcelSide: "عمود في ملف الإكسيل", mapDbSide: "عمود في الجدول (قاعدة البيانات)",
        secReview: "مراجعة البيانات", step1RevTable: "اختر الجدول للمراجعة", tabPreview: "معاينة",
        tabActivity: "سجل النشاط", tabTrash: "سلة المحذوفات", reviewShort: "مراجعة",
        saveRow: "حفظ الصف", clearRow: "تفريغ",
        insert: "إضافة", insertTip: "إضافة كل صفوف الشيت كسجلات جديدة في الجدول",
        update: "تحديث", updateTip: "تحديث السجلات الموجودة بناءً على المفتاح الأساسي",
        delete: "حذف", deleteTip: "حذف (إخفاء) السجلات المطابقة للمفتاح الأساسي — لا يمكن التراجع",
        totalRows: "إجمالي الصفوف", initialized: "جاهز",
        inserted: "أُضيفت", standby: "في الانتظار",
        updated: "حُدّثت", waiting: "منتظر",
        deleted: "حُذفت", idle: "خامل",
        console: "سجل العمليات", ready: "جاهز. افتح ملف إكسيل للبدء...",
    },
    en: {
        title: "Data Manager",
        subtitle: "Upload · Review · Edit data",
        openExcel: "Open Excel", openExcelTip: "Choose an Excel file from your device to upload",
        dropExcel: "Drag an Excel file here, or click to browse",
        dropExcelTip: "Drop an Excel file (.xlsx/.xls) here, or click to choose one from your device",
        checkData: "Check Data", checkTip: "Check the file and rows before upload (no changes to the database)",
        removeFileTip: "Remove selected file",
        targetDb: "Target Database", selectTable: "Select Table",
        tableTip: "Choose the database table you want to work with",
        downloadData: "Download Table Data",
        downloadTip: "Download all rows of the selected table as an Excel file (quick backup/review)",
        sourceSheet: "Source Sheet", selectSheet: "Select Excel Sheet",
        sheetTip: "Choose the sheet from the Excel file you uploaded",
        preview: "Preview (Dry-run)",
        previewTip: "Dry-run check before uploading — no actual changes to the database",
        operations: "Operations", secDownload: "Download data", secExcel: "Excel upload", secRowEntry: "Manual row entry",
        step1Table: "1) Choose the table", step2File: "2) Open file & pick sheet", step3Ops: "3) Operations",
        opsHint: "Pick a table and sheet first to enable the buttons.", step1RowTable: "Pick a table to show the entry form",
        dlTemplate: "Download Excel template", validateSheet: "Validate data", undoLast: "Undo last operation",
        secMyOps: "My operations / Undo", undoNewest: "Undo last operation",
        widenTip: "Widen / narrow the panel",
        subExcel: "Upload a file & map columns", subRow: "Add a single row quickly",
        secMyOpsShort: "Undo", subMyOps: "Your operations this session", subReview: "Preview · activity · trash",
        subEdit: "Edit or delete rows directly",
        dlView: "Download shown", dlAll: "Download all",
        myOpsHint: "Your operations in this session only — undo works on the latest operation only (newest first).",
        secEditTable: "Edit table", step1EditTable: "Pick a table to edit its rows",
        editTableHint: "Edit cells then 💾 to save the row, or 🗑 to delete a row.",
        secReference: "Reference lists", subReference: "Unit · journal type · currency…",
        step1RefTable: "Pick a list to manage its values",
        refHint: "Add · edit · delete list values. Edits cascade automatically to all linked rows.",
        mapColumns: "Map columns", autoMatch: "Auto match",
        mapExcelSide: "Excel file column", mapDbSide: "Table column (database)",
        secReview: "Data review", step1RevTable: "Pick a table to review", tabPreview: "Preview",
        tabActivity: "Activity log", tabTrash: "Trash", reviewShort: "Review",
        saveRow: "Save row", clearRow: "Clear",
        insert: "Insert", insertTip: "Insert all sheet rows as new records in the table",
        update: "Update", updateTip: "Update existing records based on the Primary Key",
        delete: "Delete", deleteTip: "Delete (hide) records matching the Primary Key — cannot be undone",
        totalRows: "Total Rows", initialized: "Initialized",
        inserted: "Inserted", standby: "Standby",
        updated: "Updated", waiting: "Waiting",
        deleted: "Deleted", idle: "Idle",
        console: "Operations Console", ready: "Ready. Open an Excel file to begin...",
    },
};
pzI18n.init(CE_I18N, {
    toggleBtn: "ce-lang-btn",
    onChange: (lang, t) => {
        const tbl = $("ce-table"); if (tbl && tbl.options.length) tbl.options[0].textContent = t.selectTable;
        const sht = $("ce-sheet"); if (sht && sht.options.length) sht.options[0].textContent = t.selectSheet;
    },
});
export const RT = (k) => pzI18n.t(CE_I18N, k);

export function showNotif(msg, type = "info") { pzToast(msg, type); }   // موحّد (pz-toast)

export function ceNow() { return new Date().toTimeString().slice(0, 8); }

export function ceLog(text, type = "dim") {
    const log = $("ce-log");
    const line = document.createElement("div");
    line.className = "log-line";
    const colorMap = { ok: "#27AE60", error: "#E74C3C", info: "#00d2ff", dim: "#b0b0d0" };
    const timeSpan = document.createElement("span");
    timeSpan.className = "log-time";
    timeSpan.textContent = ceNow();
    const msgSpan = document.createElement("span");
    msgSpan.style.color = colorMap[type] || colorMap.dim;
    msgSpan.textContent = text;
    line.appendChild(timeSpan);
    line.appendChild(msgSpan);
    log.appendChild(line);
    log.scrollTop = log.scrollHeight;
}

export function ceClearLog() { $("ce-log").innerHTML = ""; }

// helper: تصدير array of objects كـCSV (بـBOM عشان العربي يتقرا في إكسيل)
export function ceExportRows(rows, name) {
    if (!rows || !rows.length) return;
    const cols = Object.keys(rows[0]);
    const esc = v => { const s = (v == null ? "" : String(v)); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
    const csv = [cols.join(",")].concat(rows.map(r => cols.map(c => esc(r[c])).join(","))).join("\r\n");
    const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8;" });
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = name; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
}

// helper: تحميل ملف من endpoint كـblob
export async function ceDownload(url, fallbackName) {
    const res = await fetch(url);
    if (res.status === 401) { window.location.href = "/"; return false; }
    if (!res.ok) { const d = await res.json().catch(() => ({})); showNotif(d.message || "فشل التحميل", "error"); return false; }
    const blob = await res.blob();
    const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = fallbackName; document.body.appendChild(a); a.click(); a.remove();
    URL.revokeObjectURL(a.href); return true;
}

// دوال الهروب للـHTML (مشتركة بين المحرّر/المراجعة/تعديل الجدول/الربط)
export const edEsc = (s) => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
export const edAttr = (s) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

// ── بحث/فلترة/ترتيب مشترك لكارتي «مراجعة البيانات» و«تعديل الجدول» ──
// prefix = بادئة عناصر الكارت ("ce-rev" | "ce-te")، dateCols = أعمدة التاريخ (Set)
export function searchQS(prefix, dateCols, sort, dir) {
    const p = new URLSearchParams();
    const fcol = $(prefix + "-fcol").value;
    const val = $(prefix + "-q").value.trim();
    if (fcol) {
        if (dateCols.has(fcol)) {
            const df = $(prefix + "-dfrom").value, dt = $(prefix + "-dto").value;
            if (df || dt) { p.set("fcol", fcol); if (df) p.set("dfrom", df); if (dt) p.set("dto", dt); }
        } else if (val) {
            p.set("fcol", fcol); p.set("fval", val);   // فلتر بالعمود المختار
        }
    } else if (val) {
        p.set("q", val);   // مفيش عمود → بحث عام في الكل
    }
    if (sort) { p.set("sort", sort); p.set("sdir", dir); }
    return p.toString();
}
export function toggleDateRange(prefix, dateCols) {
    const fcol = $(prefix + "-fcol").value;
    const isDate = dateCols.has(fcol);
    $(prefix + "-daterange").classList.toggle("hidden", !isDate);
    // خانة البحث الواحدة: تختفي لو العمود تاريخ (بنستخدم مدى التاريخ بدلها)
    $(prefix + "-q").classList.toggle("hidden", isDate);
    $(prefix + "-q").placeholder = fcol ? `🔎 فلتر في «${fcol}»…` : "🔎 بحث عام في كل الأعمدة…";
}
export function resetSearch(prefix, dateCols) {
    [prefix + "-q", prefix + "-dfrom", prefix + "-dto"].forEach(id => { const e = $(id); if (e) e.value = ""; });
    $(prefix + "-fcol").value = ""; toggleDateRange(prefix, dateCols);
}
