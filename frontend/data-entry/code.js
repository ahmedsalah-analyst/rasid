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

        // ── الترجمة (عربي/إنجليزي) ──
        const CE_I18N = {
            ar: {
                title: "إدارة البيانات",
                subtitle: "النظام يعمل — تم إنشاء الرابط المباشر",
                openExcel: "فتح ملف إكسيل", openExcelTip: "اختَر ملف إكسيل من جهازك لرفعه",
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
                secEditTable: "تعديل الجدول", step1EditTable: "اختر الجدول عشان تعدّل صفوفه",
                editTableHint: "عدّل الخلايا واضغط 💾 لحفظ الصف، أو امسح صف بزر 🗑.",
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
                subtitle: "System Operational — Deep Link Established",
                openExcel: "Open Excel", openExcelTip: "Choose an Excel file from your device to upload",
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
                secEditTable: "Edit table", step1EditTable: "Pick a table to edit its rows",
                editTableHint: "Edit cells then 💾 to save the row, or 🗑 to delete a row.",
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

        const NOTIF_MAX = 2; // أقصى عدد إشعارات ظاهرة في نفس الوقت عشان ميتراكبوش مع كارت Deleted

        function showNotif(msg, type = "info") {
            const container = $("notif-container");
            while (container.children.length >= NOTIF_MAX) {
                container.removeChild(container.firstElementChild);
            }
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

        function ceNow() { return new Date().toTimeString().slice(0, 8); }

        function ceLog(text, type = "dim") {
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

        function ceClearLog() { $("ce-log").innerHTML = ""; }

        const CE_BTNS = ["ce-open-btn", "ce-preview-btn", "ce-insert-btn", "ce-update-btn", "ce-delete-btn"];
        function ceLock()   { CE_BTNS.forEach(id => { const e = $(id); if (e) e.disabled = true;  }); }
        function ceUnlock() { CE_BTNS.forEach(id => { const e = $(id); if (e) e.disabled = false; }); }

        function ceUpdateCards(r) {
            if (r.total    !== undefined) $("ce-total").textContent    = r.total;
            if (r.inserted !== undefined) $("ce-inserted").textContent = r.inserted;
            if (r.updated  !== undefined) $("ce-updated").textContent  = r.updated;
            if (r.deleted  !== undefined) $("ce-deleted").textContent  = r.deleted;
        }
        function ceResetCards() {
            ["ce-total", "ce-inserted", "ce-updated", "ce-deleted"].forEach(id => $(id).textContent = "0");
        }

        let ceExcelLoaded = false;

        function ceValidate() {
            if (!ceExcelLoaded)        { showNotif("افتح ملف إكسيل الأول", "error"); return false; }
            if (!$("ce-table").value)  { showNotif("اختر الجدول الأول",   "error"); return false; }
            if (!$("ce-sheet").value)  { showNotif("اختر الشيت الأول",    "error"); return false; }
            return true;
        }

        // ── تشغيل عملية (Insert / Update / Delete / Preview) ──
        async function ceRun(endpoint) {
            if (!ceValidate()) return;
            if (typeof setActive === "function") setActive("excel");   // اظهر الكونسول عشان اليوزر يتابع الـlog
            ceClearLog();
            ceResetCards();
            ceLog("⏳ Starting operation...", "info");
            ceLock();
            if (window._ceProgShow) window._ceProgShow("جاري المعالجة…");

            try {
                const res = await fetch(endpoint, {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table: $("ce-table").value, sheet: $("ce-sheet").value, mapping: ceMapping }),
                });
                if (res.status === 401) { window.location.href = "/"; return; }
                const data = await res.json();
                ceClearLog();

                (data.logs || []).forEach(m => ceLog(m, "dim"));
                if (data.message) ceLog(data.message, data.success ? "ok" : "error");

                // الصفوف اللي فشلت → زر تنزيل Excel بأسبابها
                if (Array.isArray(data.failed_rows) && data.failed_rows.length) {
                    ceLog(`⚠️ ${data.failed_rows.length} صف فشل — بنزّلهم بأسبابهم دلوقتي`, "error");
                    ceExportRows(data.failed_rows, `failed_${$("ce-table").value}.csv`);
                }

                ceUpdateCards(data);
                const n = (data.inserted || data.updated || data.deleted || 0);
                if (window._ceProgDone) window._ceProgDone(data.success ? `تم · ${n} صف` : "فشل");
                showNotif(data.message || (data.success ? "تمت العملية بنجاح" : "فشلت العملية"), data.success ? "ok" : "error");
            } catch (err) {
                ceLog("❌ Connection error: " + err.message, "error");
                if (window._ceProgDone) window._ceProgDone("خطأ");
            } finally {
                ceUnlock();
            }
        }

        // ── تحميل الجداول + فحص حالة الاتصال بالداتابيز ──
        async function ceLoadTables() {
            try {
                const res  = await fetch("/api/tables");
                if (res.status === 401) { window.location.href = "/"; return; }
                const data = await res.json();
                const placeholder = pzI18n.t(CE_I18N, "selectTable");
                [$("ce-table"), $("ce-dl-table"), $("ce-row-table"), $("ce-rev-table"), $("ce-edit-table")].forEach(sel => {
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
            } catch (e) {
                ceLog("❌ Failed to load tables", "error");
            }
        }

        // ── رفع ملف Excel ──
        $("ce-open-btn").addEventListener("click", () => $("ce-file-input").click());

        $("ce-file-input").addEventListener("change", async (e) => {
            const file = e.target.files[0];
            if (!file) return;

            const label = $("ce-open-label");
            label.textContent = "Uploading...";
            $("ce-open-btn").disabled = true;

            const fd = new FormData();
            fd.append("file", file);

            try {
                const res  = await fetch("/api/upload-excel", { method: "POST", body: fd });
                if (res.status === 401) { window.location.href = "/"; return; }
                const data = await res.json();

                if (data.success) {
                    ceClearLog();
                    ceLog(`✅ File loaded: ${data.filename}`, "ok");
                    ceLog("Select a sheet to begin...", "dim");

                    const name = data.filename.length > 22 ? data.filename.slice(0, 20) + "…" : data.filename;
                    label.textContent = name;

                    const sheetSel = $("ce-sheet");
                    sheetSel.innerHTML = '<option value=""></option>';
                    sheetSel.options[0].textContent = pzI18n.t(CE_I18N, "selectSheet");
                    data.sheets.forEach(s => {
                        const opt = document.createElement("option");
                        opt.value = s; opt.textContent = s;
                        sheetSel.appendChild(opt);
                    });
                    ceExcelLoaded = true;
                    if (window._ceUpdateGuards) window._ceUpdateGuards();
                    showNotif("تم رفع الملف بنجاح", "ok");
                } else {
                    ceLog("❌ " + data.message, "error");
                    label.textContent = "Open Excel";
                    showNotif(data.message, "error");
                }
            } catch (err) {
                ceLog("❌ Upload error: " + err.message, "error");
                label.textContent = "Open Excel";
            } finally {
                $("ce-open-btn").disabled = false;
                e.target.value = "";
            }
        });

        // ── فحص الأعمدة والـ PK (تلقائي عند تغيير الجدول/الشيت، أو يدوي من زرار العدسة) ──
        async function ceDbCheck() {
            if (!ceExcelLoaded || !$("ce-table").value || !$("ce-sheet").value) return;
            ceClearLog();
            ceLog("⏳ Checking columns and primary keys...", "info");
            try {
                const res  = await fetch("/api/db-check", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table: $("ce-table").value, sheet: $("ce-sheet").value }),
                });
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
            const ready = hasTable && !!$("ce-sheet").value;   // insert/update/delete/preview/validate محتاجين الاتنين
            ["ce-preview-btn", "ce-insert-btn", "ce-update-btn", "ce-delete-btn", "ce-validate-btn"].forEach(id => {
                const b = $(id); if (b) b.disabled = !ready;
            });
            // قالب + تراجع محتاجين الجدول بس
            ["ce-template-btn", "ce-undo-btn"].forEach(id => { const b = $(id); if (b) b.disabled = !hasTable; });
            const hint = $("ce-ops-hint"); if (hint) hint.style.display = ready ? "none" : "";
        }
        $("ce-table").addEventListener("change", ceUpdateGuards);
        $("ce-sheet").addEventListener("change", ceUpdateGuards);
        window._ceUpdateGuards = ceUpdateGuards;   // يتنادى بعد تحميل الشيتات كمان
        // كارت التحميل مستقل بجدوله الخاص
        $("ce-dl-table").addEventListener("change", () => { $("ce-download-btn").disabled = !$("ce-dl-table").value; });

        // ── تحميل كل بيانات الجدول المختار كملف إكسيل (من كارت التحميل المستقل) ──
        $("ce-download-btn").addEventListener("click", async () => {
            const table = $("ce-dl-table").value;
            if (!table) { showNotif("اختر الجدول الأول", "error"); return; }
            $("ce-download-btn").disabled = true;
            try {
                const res = await fetch("/api/export-table?table=" + encodeURIComponent(table));
                if (res.status === 401) { window.location.href = "/"; return; }
                if (!res.ok) {
                    const data = await res.json().catch(() => ({}));
                    showNotif(data.message || "فشل تحميل بيانات الجدول", "error");
                    return;
                }
                const blob = await res.blob();
                const url  = URL.createObjectURL(blob);
                const a    = document.createElement("a");
                a.href = url;
                a.download = `${table}.xlsx`;
                document.body.appendChild(a);
                a.click();
                a.remove();
                URL.revokeObjectURL(url);
                showNotif("تم تحميل بيانات الجدول بنجاح", "ok");
            } catch (err) {
                showNotif("خطأ في الاتصال: " + err.message, "error");
            } finally {
                $("ce-download-btn").disabled = false;
            }
        });

        // ── Operations ── (Preview من غير تأكيد لأنه dry-run مش بيغيّر حاجة)
        $("ce-preview-btn").addEventListener("click", () => ceRun("/api/preview"));

        // helper: تصدير array of objects كـCSV (بـBOM عشان العربي يتقرا في إكسيل)
        function ceExportRows(rows, name) {
            if (!rows || !rows.length) return;
            const cols = Object.keys(rows[0]);
            const esc = v => { const s = (v == null ? "" : String(v)); return /[",\n]/.test(s) ? '"' + s.replace(/"/g, '""') + '"' : s; };
            const csv = [cols.join(",")].concat(rows.map(r => cols.map(c => esc(r[c])).join(","))).join("\r\n");
            const blob = new Blob(["﻿" + csv], { type: "text/csv;charset=utf-8;" });
            const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
            a.download = name; document.body.appendChild(a); a.click(); a.remove(); URL.revokeObjectURL(a.href);
        }

        // helper: تحميل ملف من endpoint كـblob
        async function ceDownload(url, fallbackName) {
            const res = await fetch(url);
            if (res.status === 401) { window.location.href = "/"; return false; }
            if (!res.ok) { const d = await res.json().catch(() => ({})); showNotif(d.message || "فشل التحميل", "error"); return false; }
            const blob = await res.blob();
            const a = document.createElement("a"); a.href = URL.createObjectURL(blob);
            a.download = fallbackName; document.body.appendChild(a); a.click(); a.remove();
            URL.revokeObjectURL(a.href); return true;
        }

        // (1) قالب Excel — دالة مشتركة (كارت الإكسيل + كارت الصف)
        async function ceTemplateFor(table, btn) {
            if (!table) { showNotif("اختر الجدول الأول", "error"); return; }
            if (btn) btn.disabled = true;
            try { if (await ceDownload(`/api/table-template?table=${encodeURIComponent(table)}`, `template_${table}.xlsx`)) showNotif("تم تحميل القالب", "ok"); }
            finally { if (btn) btn.disabled = false; }
        }
        // (4) تراجع — دالة مشتركة
        async function ceUndoFor(table, btn) {
            if (!table) { showNotif("اختر الجدول الأول", "error"); return; }
            const ok = await pzConfirm({ danger: true, titleAr: "تراجع", titleEn: "Undo",
                messageAr: `تتراجع عن آخر عملية على «${table}»؟`, messageEn: `Undo last operation on "${table}"?` });
            if (!ok) return;
            if (btn) btn.disabled = true;
            try {
                const d = await (await fetch("/api/undo-last", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table })
                })).json();
                if (d.success) { showNotif(d.message || "تم التراجع", "success"); ceLog(`↩️ ${d.message}`, "ok"); }
                else { showNotif(d.message || "مفيش تراجع", "error"); ceLog(`⚠️ ${d.message}`, "dim"); }
            } catch (_) { showNotif("خطأ في الاتصال", "error"); }
            finally { if (btn) btn.disabled = false; }
        }
        $("ce-template-btn").addEventListener("click", () => ceTemplateFor($("ce-table").value, $("ce-template-btn")));
        $("ce-row-template").addEventListener("click", () => ceTemplateFor($("ce-row-table").value, $("ce-row-template")));
        $("ce-row-undo").addEventListener("click", () => ceUndoFor($("ce-row-table").value, $("ce-row-undo")));

        // (2) فحص البيانات قبل الرفع + تصدير الصفوف الغلط
        $("ce-validate-btn").addEventListener("click", async () => {
            const t = $("ce-table").value, s = $("ce-sheet").value;
            if (!t || !s) { showNotif("اختر الجدول والشيت", "error"); return; }
            if (typeof setActive === "function") setActive("excel");
            ceLog("🔎 جاري فحص الشيت كامل…", "info");
            $("ce-validate-btn").disabled = true;
            try {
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
            } catch (_) { showNotif("خطأ في الاتصال", "error"); }
            finally { $("ce-validate-btn").disabled = false; }
        });

        // (4) تراجع عن آخر عملية (كارت الإكسيل)
        $("ce-undo-btn").addEventListener("click", () => ceUndoFor($("ce-table").value, $("ce-undo-btn")));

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

        // ══════════ محرّر البيانات inline ══════════
        const EDT_STR = {
            ar: { editor: "محرّر البيانات", console: "سجل العمليات", page: (p, t) => `صفحة ${p} من ${t}`,
                  saved: (n) => `تم حفظ ${n} خلية`, missing: "أعمدة مطلوبة ناقصة", extra: "أعمدة زيادة (مش في الجدول)",
                  loading: "جاري التحميل…", noedits: "مفيش تعديلات للحفظ", needfile: "افتح ملف واختر الجدول والشيت الأول",
                  errs: (n) => `${n} خلية فيها مشكلة`, ok: "مفيش أخطاء ظاهرة" },
            en: { editor: "Data editor", console: "Operations Console", page: (p, t) => `Page ${p} of ${t}`,
                  saved: (n) => `Saved ${n} cells`, missing: "Missing required columns", extra: "Extra columns (not in table)",
                  loading: "Loading…", noedits: "No edits to save", needfile: "Open a file and pick table + sheet first",
                  errs: (n) => `${n} cell(s) with issues`, ok: "No visible errors" }
        };
        const edt = () => EDT_STR[(pzI18n.getLang && pzI18n.getLang() === "en") ? "en" : "ar"];
        const _edEsc = (s) => String(s).replace(/[&<>]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));
        const _edAttr = (s) => String(s).replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");

        let edOn = false, edPage = 1, edPages = 1, edSize = 100, edEdits = {};
        let mapOn = false, ceMapping = {};   // ربط الأعمدة: {excelCol: dbCol|""}

        // ══════════ إدارة اللوحة الرئيسية — الكروت هي المتحكّم ══════════
        // activeSec = الكارت اللي لوحته ظاهرة. آخر كارت اتفتح هو النشِط. null = صندوق فاضي.
        let activeSec = null;   // 'download' | 'excel' | 'row' | 'review' | null
        function _panelHideAll() {
            document.querySelector(".console-box").classList.add("hidden");
            $("ce-empty").classList.add("hidden");
            $("ce-editor").classList.add("hidden");
            $("ce-rowentry").classList.add("hidden");
            $("ce-review").classList.add("hidden");
            $("ce-tableedit").classList.add("hidden");
            $("ce-mapping").classList.add("hidden");
        }
        function renderPanels() {
            _panelHideAll();
            // الكروت الإحصائية تختفي في «تعديل الجدول» و«مراجعة البيانات» (ملهاش لازمة هناك)
            const sg = document.querySelector(".stat-grid");
            if (sg) sg.classList.toggle("hidden", activeSec === "edittable" || activeSec === "review");
            const foot = $("ce-editor-footer");
            if (foot) { foot.classList.toggle("is-on", edOn || mapOn); $("ce-editor-fab-label").textContent = edOn ? edt().console : edt().editor; }
            if (mapOn) {   // ربط الأعمدة (فوتر) يطغى على الكل
                $("ce-mapping").classList.remove("hidden");
                $("ce-view-icon").textContent = "swap_horiz"; $("ce-view-title").textContent = RT("mapColumns");
                ceMarkActiveCard(null); return;
            }
            if (edOn) {   // محرّر البيانات (فوتر) يطغى على أي كارت
                $("ce-editor").classList.remove("hidden");
                $("ce-view-icon").textContent = "edit_note"; $("ce-view-title").textContent = edt().editor;
                ceMarkActiveCard(null); return;
            }
            if (activeSec === "download" || activeSec === "excel") {
                document.querySelector(".console-box").classList.remove("hidden");
                $("ce-view-icon").textContent = "terminal"; $("ce-view-title").textContent = edt().console;
            } else if (activeSec === "row") {
                $("ce-rowentry").classList.remove("hidden");
                $("ce-view-icon").textContent = "note_add"; $("ce-view-title").textContent = rowL().open;
                rowSyncForm();
            } else if (activeSec === "review") {
                $("ce-review").classList.remove("hidden");
                $("ce-view-icon").textContent = "fact_check"; $("ce-view-title").textContent = RT("secReview");
                if (revTable()) { revToolbar(true); revLoad(); } else { revBlank(); }
            } else if (activeSec === "edittable") {
                $("ce-tableedit").classList.remove("hidden");
                $("ce-view-icon").textContent = "edit_square"; $("ce-view-title").textContent = RT("secEditTable");
                if ($("ce-edit-table").value) teLoad(1); else { $("ce-te-content").innerHTML = ""; $("ce-te-status").textContent = ""; }
            } else {
                $("ce-empty").classList.remove("hidden");
                $("ce-view-icon").textContent = ""; $("ce-view-title").textContent = "";
            }
            ceMarkActiveCard(activeSec);
        }
        function setActive(sec) { activeSec = sec; mapOn = false; renderPanels(); }
        // علامة بصرية على الكارت النشِط (عشان اليوزر يعرف مين فاتح اللوحة)
        function ceMarkActiveCard(sec) {
            const map = { download: '.ce-card[data-sec="download"]', excel: '.ce-card[data-sec="excel"]',
                          row: "#ce-rowcard", review: "#ce-revcard", edittable: "#ce-editcard" };
            document.querySelectorAll(".ce-card").forEach(c => c.classList.remove("is-active"));
            if (sec && map[sec]) { const el = document.querySelector(map[sec]); if (el) el.classList.add("is-active"); }
        }

        function edOpen() {
            if (!$("ce-table").value || !$("ce-sheet").value) { showNotif(edt().needfile, "error"); return; }
            edOn = true;
            renderPanels();
            edLoad(1);
        }
        function edClose() {
            edOn = false;
            $("ce-editor").classList.remove("fs");
            $("ce-fullscreen").querySelector(".material-symbols-outlined").textContent = "fullscreen";
            renderPanels();
        }
        // تغيير الجدول/الشيت = ربط أعمدة جديد (نصفّر الـmapping القديم)
        $("ce-table").addEventListener("change", () => { ceMapping = {}; if (edOn) edClose(); if (mapOn) mapClose(); });
        $("ce-sheet").addEventListener("change", () => { ceMapping = {}; if (edOn) edClose(); if (mapOn) mapClose(); });
        // فوتر محرّر البيانات — شغّال دايمًا؛ لو مفيش شيت يقول «حمّل شيت الأول»
        $("ce-editor-fab").addEventListener("click", () => {
            if (edOn) edClose();
            else edOpen();   // edOpen يطلّع «حمّل شيت الأول» لو مفيش شيت
        });

        // ══════════ ربط الأعمدة (Column Mapping) ══════════
        function mapOpen() {
            if (!$("ce-table").value || !$("ce-sheet").value) { showNotif(edt().needfile, "error"); return; }
            if (edOn) edClose();
            mapOn = true; renderPanels(); mapLoad();
        }
        function mapClose() { mapOn = false; renderPanels(); }
        $("ce-mapping-fab").addEventListener("click", () => (mapOn ? mapClose() : mapOpen()));
        $("ce-map-auto").addEventListener("click", () => { ceMapping = {}; mapLoad(true); });

        async function mapLoad(reAuto) {
            const t = $("ce-table").value, s = $("ce-sheet").value;
            $("ce-map-status").textContent = "…"; $("ce-map-content").innerHTML = "";
            try {
                const d = await (await fetch(`/api/mapping-suggest?table=${encodeURIComponent(t)}&sheet=${encodeURIComponent(s)}`)).json();
                if (!d.success) { $("ce-map-status").textContent = d.message || "خطأ"; return; }
                // لو أول مرة أو مطابقة تلقائية → ابدأ من الـauto
                if (reAuto || !Object.keys(ceMapping).length) {
                    ceMapping = {};
                    d.excel_cols.forEach(ec => { ceMapping[ec] = d.auto[ec] || ""; });
                }
                const opt = (sel) => `<option value=""${!sel ? " selected" : ""}>— تجاهل —</option>` +
                    d.db_cols.map(c => `<option value="${_edAttr(c)}"${c === sel ? " selected" : ""}>${_edEsc(c)}</option>`).join("");
                const rows = d.excel_cols.map(ec => {
                    const sel = ceMapping[ec] || "";
                    const warn = sel ? "" : ' class="map-skip"';
                    return `<div class="map-row"${warn}>
                        <div class="map-ex">${_edEsc(ec)}</div>
                        <span class="material-symbols-outlined map-arrow">arrow_back</span>
                        <select class="map-sel" data-ex="${_edAttr(ec)}">${opt(sel)}</select></div>`;
                }).join("");
                // تنبيه للأعمدة المطلوبة اللي مفيش حاجة متربوطة بيها
                const mapped = new Set(Object.values(ceMapping).filter(Boolean));
                const unmatched = d.db_cols.filter(c => !mapped.has(c));
                const note = unmatched.length ? `<p class="ce-hint map-note">أعمدة الجدول من غير مصدر: ${unmatched.map(_edEsc).join("، ")}</p>` : "";
                const head = `<div class="map-head">
                        <div class="map-ex"><span class="material-symbols-outlined">table_view</span> ${RT("mapExcelSide")}</div>
                        <span class="map-arrow"></span>
                        <div class="map-sel-h"><span class="material-symbols-outlined">database</span> ${RT("mapDbSide")}</div></div>`;
                $("ce-map-content").innerHTML = note + head + rows;
                $("ce-map-status").textContent = "";
            } catch (_) { $("ce-map-status").textContent = "خطأ في الاتصال"; }
        }
        $("ce-map-content").addEventListener("change", (e) => {
            const sel = e.target.closest(".map-sel"); if (!sel) return;
            ceMapping[sel.dataset.ex] = sel.value;
            sel.closest(".map-row").classList.toggle("map-skip", !sel.value);
        });

        async function edLoad(page) {
            edEdits = {};
            $("ce-editor-status").textContent = edt().loading;
            const table = $("ce-table").value, sheet = $("ce-sheet").value;
            try {
                const res = await fetch(`/api/sheet-data?table=${encodeURIComponent(table)}&sheet=${encodeURIComponent(sheet)}&page=${page}&page_size=${edSize}`);
                const d = await res.json();
                if (!d.success) { showNotif(d.message || "فشل التحميل", "error"); return; }
                edPage = d.page; edPages = d.pages || 1;
                edRender(d);
            } catch (_) { showNotif("خطأ في تحميل البيانات", "error"); }
        }
        function edRender(d) {
            const cols = d.columns, extra = new Set(d.extra_cols || []), issues = d.issues || {};
            const thead = `<thead><tr><th class="rownum">#</th>` +
                cols.map(c => `<th class="${extra.has(c) ? "col-extra" : ""}" title="${extra.has(c) ? _edEsc(edt().extra) : ""}">${_edEsc(c)}</th>`).join("") +
                `</tr></thead>`;
            const tbody = "<tbody>" + d.rows.map(r => {
                const i = r.__i, ri = issues[String(i)] || {};
                const tds = cols.map(c => {
                    const val = r[c] == null ? "" : r[c], err = ri[c];
                    return `<td class="${err ? "cell-err" : ""}"${err ? ` title="${_edAttr(err)}"` : ""}>` +
                           `<input class="cell-input" data-i="${i}" data-col="${_edAttr(c)}" value="${_edAttr(String(val))}"></td>`;
                }).join("");
                return `<tr><td class="rownum">${i + 1}</td>${tds}</tr>`;
            }).join("") + "</tbody>";
            $("ce-grid").innerHTML = thead + tbody;
            $("ce-page-info").textContent = edt().page(edPage, edPages);
            $("ce-page-prev").disabled = edPage <= 1;
            $("ce-page-next").disabled = edPage >= edPages;
            const warns = [];
            if ((d.missing_cols || []).length) warns.push(`${edt().missing}: ${d.missing_cols.join("، ")}`);
            if ((d.extra_cols || []).length) warns.push(`${edt().extra}: ${d.extra_cols.join("، ")}`);
            const w = $("ce-editor-warn");
            if (warns.length) { w.innerHTML = warns.map(_edEsc).join("<br>"); w.classList.remove("hidden"); }
            else w.classList.add("hidden");
            const errCount = Object.values(issues).reduce((a, o) => a + Object.keys(o).length, 0);
            $("ce-editor-status").textContent = errCount ? edt().errs(errCount) : edt().ok;
        }
        $("ce-grid").addEventListener("input", (e) => {
            const inp = e.target.closest(".cell-input"); if (!inp) return;
            edEdits[inp.dataset.i + "||" + inp.dataset.col] = { i: parseInt(inp.dataset.i, 10), col: inp.dataset.col, value: inp.value };
            inp.closest("td").classList.add("cell-dirty");
        });
        $("ce-editor-save").addEventListener("click", async () => {
            const edits = Object.values(edEdits);
            if (!edits.length) { showNotif(edt().noedits, "info"); return; }
            const table = $("ce-table").value, sheet = $("ce-sheet").value;
            $("ce-editor-save").disabled = true;
            try {
                const res = await fetch("/api/sheet-save", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table, sheet, edits }),
                });
                const d = await res.json();
                if (d.success) { showNotif(edt().saved(d.saved), "success"); ceLog(`✏️ ${edt().saved(d.saved)} — ${table}/${sheet}`, "ok"); edLoad(edPage); }
                else showNotif(d.message || "فشل الحفظ", "error");
            } catch (_) { showNotif("خطأ في الاتصال", "error"); }
            finally { $("ce-editor-save").disabled = false; }
        });
        $("ce-page-prev").addEventListener("click", () => { if (edPage > 1) edLoad(edPage - 1); });
        $("ce-page-next").addEventListener("click", () => { if (edPage < edPages) edLoad(edPage + 1); });

        function edSetFsIcon(on) {
            $("ce-fullscreen").querySelector(".material-symbols-outlined").textContent = on ? "fullscreen_exit" : "fullscreen";
        }
        $("ce-fullscreen").addEventListener("click", () => edSetFsIcon($("ce-editor").classList.toggle("fs")));
        document.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && $("ce-editor").classList.contains("fs")) {
                $("ce-editor").classList.remove("fs"); edSetFsIcon(false);
            }
        });

        // ══════════ إدخال صف يدوي (نموذج ديناميكي حسب الجدول) ══════════
        const ROWL = {
            ar: { open: "إدخال صف يدوي", saved: "تم إدخال الصف ✓", needtable: "اختار الجدول الأول",
                  empty: "املأ حقل واحد على الأقل", loading: "جاري تحميل الحقول…",
                  hint: "اختار الجدول من القائمة الجانبية عشان يظهر النموذج.", noneed: "الجدول ده مفيهوش حقول للإدخال اليدوي.",
                  field: "حقل", pk: "مفتاح" },
            en: { open: "Row entry", saved: "Row inserted ✓", needtable: "Pick a table first",
                  empty: "Fill at least one field", loading: "Loading fields…",
                  hint: "Pick a table from the sidebar to show the form.", noneed: "This table has no manual-entry fields.",
                  field: "field", pk: "key" }
        };
        const rowL = () => ROWL[(pzI18n.getLang && pzI18n.getLang() === "en") ? "en" : "ar"];
        let rowFields = [];

        // النموذج يتزامن مع الجدول المختار: فيه جدول = أعمدة + أزرار؛ مفيش = تلميح فاضي
        function rowSyncForm() {
            if ($("ce-row-table").value) {
                $("ce-row-actions").classList.remove("hidden");
                $("ce-row-status").textContent = "";
                rowLoadSchema();
            } else {
                $("ce-row-actions").classList.add("hidden");
                $("ce-row-hint").textContent = rowL().hint;
                $("ce-row-form").innerHTML = "";
            }
        }
        // اختيار الجدول جوّه كارت الصف: يفعّل لوحة الصف ويحدّث النموذج
        $("ce-row-table").addEventListener("change", () => setActive("row"));

        // ══════════ الكروت هي المتحكّم: دوسة الكارت تفتح لوحته ══════════
        // كل كارت له data-sec؛ فتح الكارت = تفعيل لوحته (آخر واحد مفتوح هو النشط).
        // قفل الكارت النشط = نرجع لآخر كارت لسه مفتوح أو الصندوق الفاضي.
        function ceSecOf(card) {
            if (card.id === "ce-rowcard") return "row";
            if (card.id === "ce-revcard") return "review";
            if (card.id === "ce-editcard") return "edittable";
            return card.getAttribute("data-sec");   // download | excel
        }
        // أكورديون: كارت واحد بس مفتوح — فتح كارت يقفل الباقي
        document.querySelectorAll(".ce-card > .ce-card-head").forEach((h) => {
            h.addEventListener("click", () => {
                const card = h.parentElement;
                const willOpen = !card.classList.contains("open");
                document.querySelectorAll(".ce-card.open").forEach(c => { if (c !== card) c.classList.remove("open"); });
                card.classList.toggle("open", willOpen);
                if (edOn) edClose();
                setActive(willOpen ? ceSecOf(card) : null);
            });
        });

        // ══════════ مراجعة البيانات (معاينة / نشاط / سلة محذوفات) ══════════
        const RT = (k) => pzI18n.t(CE_I18N, k);
        let revTab = "preview", revPage = 1, revPages = 1;
        let revSort = "", revDir = "asc", revDateCols = new Set(), revColsReady = false;
        const revTable = () => $("ce-rev-table").value;

        // شريط التبويبات يظهر بس لما يكون في جدول متختار — غير كده صندوق فاضي نضيف
        function revToolbar(show) {
            const tb = document.querySelector("#ce-review .rev-tabs");
            if (tb) tb.style.display = show ? "" : "none";
        }
        function revBlank() { revToolbar(false); $("ce-rev-search").style.display = "none"; $("ce-rev-content").innerHTML = ""; }

        // ── بحث المعاينة (نفس منطق تعديل الجدول) ──
        function revSearchQS() {
            const p = new URLSearchParams();
            const q = $("ce-rev-q").value.trim(); if (q) p.set("q", q);
            const fcol = $("ce-rev-fcol").value;
            if (fcol) {
                if (revDateCols.has(fcol)) {
                    const df = $("ce-rev-dfrom").value, dt = $("ce-rev-dto").value;
                    if (df || dt) { p.set("fcol", fcol); if (df) p.set("dfrom", df); if (dt) p.set("dto", dt); }
                } else {
                    const fv = $("ce-rev-fval").value.trim();
                    if (fv) { p.set("fcol", fcol); p.set("fval", fv); }
                }
            }
            if (revSort) { p.set("sort", revSort); p.set("sdir", revDir); }
            return p.toString();
        }
        function revResetSearch() {
            ["ce-rev-q", "ce-rev-fval", "ce-rev-dfrom", "ce-rev-dto"].forEach(id => { const e = $(id); if (e) e.value = ""; });
            $("ce-rev-fcol").value = ""; revToggleDateRange();
        }
        function revToggleDateRange() {
            const isDate = revDateCols.has($("ce-rev-fcol").value);
            $("ce-rev-daterange").classList.toggle("hidden", !isDate);
            $("ce-rev-fval").classList.toggle("hidden", isDate || !$("ce-rev-fcol").value);
        }
        function revFillFcol(cols) {
            const sel = $("ce-rev-fcol"), cur = sel.value;
            sel.innerHTML = '<option value="">— بحث بعمود —</option>' +
                cols.map(c => `<option value="${_edAttr(c)}">${_edEsc(c)}</option>`).join("");
            sel.value = cur;
        }
        let revTimer = null;
        const revDebounced = () => { clearTimeout(revTimer); revTimer = setTimeout(() => { revPage = 1; revLoad(); }, 300); };
        ["ce-rev-q", "ce-rev-fval"].forEach(id => $(id).addEventListener("input", revDebounced));
        ["ce-rev-dfrom", "ce-rev-dto"].forEach(id => $(id).addEventListener("change", () => { revPage = 1; revLoad(); }));
        $("ce-rev-fcol").addEventListener("change", () => { revToggleDateRange(); revPage = 1; revLoad(); });
        $("ce-rev-clear").addEventListener("click", () => { revResetSearch(); revPage = 1; revLoad(); });
        // ترتيب بالضغط على رأس عمود المعاينة
        $("ce-rev-content").addEventListener("click", (e) => {
            const th = e.target.closest(".te-th"); if (!th) return;
            const c = th.dataset.col;
            if (revSort === c) revDir = (revDir === "asc" ? "desc" : "asc");
            else { revSort = c; revDir = "asc"; }
            revPage = 1; revLoad();
        });

        // اختيار الجدول جوّه كارت المراجعة: يرجّع للصفحة 1 وتبويب المعاينة + يفعّل اللوحة
        $("ce-rev-table").addEventListener("change", () => {
            revPage = 1; revTab = "preview"; revSort = ""; revColsReady = false; revResetSearch();
            document.querySelectorAll("#ce-review .rev-tab").forEach(x => x.classList.toggle("active", x.dataset.tab === "preview"));
            setActive("review");
        });
        document.querySelectorAll("#ce-review .rev-tab").forEach(t => t.addEventListener("click", () => {
            revTab = t.dataset.tab; revPage = 1;
            document.querySelectorAll("#ce-review .rev-tab").forEach(x => x.classList.toggle("active", x === t));
            revLoad();
        }));
        $("ce-rev-prev").addEventListener("click", () => { if (revPage > 1) { revPage--; revLoad(); } });
        $("ce-rev-next").addEventListener("click", () => { if (revPage < revPages) { revPage++; revLoad(); } });

        async function revLoad() {
            const table = revTable(); if (!table) { revBlank(); return; }
            revToolbar(true);
            $("ce-rev-search").style.display = (revTab === "preview") ? "" : "none";   // البحث في المعاينة بس
            $("ce-rev-status").textContent = "…";
            $("ce-rev-content").innerHTML = "";
            $("ce-rev-pager").style.display = (revTab === "preview") ? "" : "none";
            try {
                if (revTab === "preview") await revPreview(table);
                else if (revTab === "activity") await revActivity(table);
                else if (revTab === "trash") await revTrash(table);
            } catch (_) { $("ce-rev-content").innerHTML = `<div class="rev-empty">خطأ في الاتصال</div>`; }
            $("ce-rev-status").textContent = "";
        }
        async function revPreview(table) {
            const d = await (await fetch(`/api/table-rows?table=${encodeURIComponent(table)}&page=${revPage}&${revSearchQS()}`)).json();
            if (!d.success) { $("ce-rev-content").innerHTML = ""; return; }
            revPages = d.pages || 1;
            revDateCols = new Set(d.date_cols || []);
            if (!revColsReady) { revFillFcol(d.columns); revColsReady = true; }
            $("ce-rev-count").textContent = `${d.total} نتيجة`;
            if (!d.rows.length) { $("ce-rev-content").innerHTML = '<div class="rev-empty">مفيش نتائج للبحث</div>'; }
            else {
                const cols = d.columns;
                const arrow = c => revSort === c ? (revDir === "asc" ? " ▲" : " ▼") : "";
                const thead = "<thead><tr>" + cols.map(c => `<th class="te-th" data-col="${_edAttr(c)}">${_edEsc(c)}${arrow(c)}</th>`).join("") + "</tr></thead>";
                const tbody = "<tbody>" + d.rows.map(r => "<tr>" + cols.map(c => `<td>${_edEsc(r[c] == null ? "" : r[c])}</td>`).join("") + "</tr>").join("") + "</tbody>";
                $("ce-rev-content").innerHTML = `<table class="rev-table">${thead}${tbody}</table>`;
            }
            $("ce-rev-pageinfo").textContent = `${d.page} / ${revPages}`;
            $("ce-rev-prev").disabled = d.page <= 1; $("ce-rev-next").disabled = d.page >= revPages;
        }
        async function revActivity(table) {
            const d = await (await fetch(`/api/table-activity?table=${encodeURIComponent(table)}`)).json();
            const opAr = { INSERT: "إضافة", UPDATE: "تعديل", DELETE: "حذف", EDIT: "تعديل ملف" };
            const rows = (d.items || []).map(it => {
                const op = (it.operation || "").toUpperCase();
                const cls = op === "DELETE" ? "op-delete" : op === "UPDATE" ? "op-update" : op === "INSERT" ? "op-insert" : "";
                const err = it.status && it.status !== "success" && it.status !== "ok";
                return `<div class="rev-row ${cls} ${err ? "is-error" : ""}">
                    <div class="rr-main"><div>${_edEsc(opAr[op] || op)}${it.rows ? ` · ${it.rows} صف` : ""} <span style="color:var(--text-muted)">(${_edEsc(it.source || "")})</span></div>
                    <div class="rr-sub">${_edEsc(it.by || "—")} · ${_edEsc(it.at || "")}${it.ip ? " · " + _edEsc(it.ip) : ""}</div></div></div>`;
            }).join("");
            $("ce-rev-content").innerHTML = rows || "";
        }
        async function revTrash(table) {
            const d = await (await fetch(`/api/table-deleted?table=${encodeURIComponent(table)}`)).json();
            if (!d.supported) { $("ce-rev-content").innerHTML = `<div class="rev-empty">الجدول ده مبيدعمش الحذف/الاسترجاع</div>`; return; }
            const rows = (d.items || []).map(it => `<div class="rev-row op-delete">
                <div class="rr-main"><div>${_edEsc(it.label || "")}</div><div class="rr-sub">${_edEsc(d.pk)}: ${_edEsc(String(it.pk))}</div></div>
                <button class="rr-restore" data-pk="${_edAttr(String(it.pk))}">استرجاع</button></div>`).join("");
            $("ce-rev-content").innerHTML = rows || "";
        }
        $("ce-rev-content").addEventListener("click", async (e) => {
            const b = e.target.closest(".rr-restore"); if (!b) return;
            const ok = await pzConfirm({ titleAr: "استرجاع صف", titleEn: "Restore row",
                messageAr: "تسترجع الصف ده من سلة المحذوفات؟", messageEn: "Restore this row from trash?",
                confirmText: pzI18n.getLang && pzI18n.getLang() === "en" ? "Restore" : "استرجاع" });
            if (!ok) return;
            b.disabled = true;
            try {
                const d = await (await fetch("/api/table-restore", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table: revTable(), pk: b.dataset.pk })
                })).json();
                if (d.success && d.restored) { showNotif("تم الاسترجاع", "success"); ceLog(`↩️ استرجاع صف — ${revTable()}`, "ok"); revLoad(); }
                else { showNotif(d.message || "فشل الاسترجاع", "error"); b.disabled = false; }
            } catch (_) { showNotif("خطأ في الاتصال", "error"); b.disabled = false; }
        });

        // ══════════ تعديل الجدول المباشر (تعديل/حذف صفوف موجودة) ══════════
        let tedPage = 1, tedPages = 1, tedPk = null, tedEditable = new Set();
        let tedSort = "", tedDir = "asc", tedDateCols = new Set(), tedColsReady = false;
        const tedTable = () => $("ce-edit-table").value;
        $("ce-edit-table").addEventListener("change", () => { teResetSearch(); tedSort = ""; tedColsReady = false; setActive("edittable"); });
        $("ce-te-prev").addEventListener("click", () => { if (tedPage > 1) { tedPage--; teLoad(tedPage); } });
        $("ce-te-next").addEventListener("click", () => { if (tedPage < tedPages) { tedPage++; teLoad(tedPage); } });

        function teSearchQS() {
            const p = new URLSearchParams();
            const q = $("ce-te-q").value.trim(); if (q) p.set("q", q);
            const fcol = $("ce-te-fcol").value;
            if (fcol) {
                if (tedDateCols.has(fcol)) {
                    const df = $("ce-te-dfrom").value, dt = $("ce-te-dto").value;
                    if (df || dt) { p.set("fcol", fcol); if (df) p.set("dfrom", df); if (dt) p.set("dto", dt); }
                } else {
                    const fv = $("ce-te-fval").value.trim();
                    if (fv) { p.set("fcol", fcol); p.set("fval", fv); }
                }
            }
            if (tedSort) { p.set("sort", tedSort); p.set("sdir", tedDir); }
            return p.toString();
        }
        function teResetSearch() {
            ["ce-te-q", "ce-te-fval", "ce-te-dfrom", "ce-te-dto"].forEach(id => { const e = $(id); if (e) e.value = ""; });
            $("ce-te-fcol").value = ""; teToggleDateRange();
        }
        function teToggleDateRange() {
            const isDate = tedDateCols.has($("ce-te-fcol").value);
            $("ce-te-daterange").classList.toggle("hidden", !isDate);
            $("ce-te-fval").classList.toggle("hidden", isDate || !$("ce-te-fcol").value);
        }

        async function teLoad(page) {
            const table = tedTable(); if (!table) { $("ce-te-content").innerHTML = ""; return; }
            tedPage = page || 1;
            $("ce-te-status").textContent = "…"; $("ce-te-content").innerHTML = "";
            try {
                // الأعمدة القابلة للتعديل + الـpk (مرة واحدة لكل جدول)
                if (!tedColsReady) {
                    const meta = await (await fetch(`/api/table-editcols?table=${encodeURIComponent(table)}`)).json();
                    if (!meta.success) { $("ce-te-status").textContent = meta.message || "خطأ"; return; }
                    tedPk = meta.pk; tedEditable = new Set(meta.editable || []);
                }
                const d = await (await fetch(`/api/table-rows?table=${encodeURIComponent(table)}&page=${tedPage}&${teSearchQS()}`)).json();
                if (!d.success) { $("ce-te-status").textContent = d.message || "خطأ"; return; }
                tedPages = d.pages || 1;
                if (!tedPk) tedPk = d.pk;
                tedDateCols = new Set(d.date_cols || []);
                if (!tedColsReady) { teFillFcol(d.columns); tedColsReady = true; }
                teRender(d.columns, d.rows);
                $("ce-te-pageinfo").textContent = `${d.page} / ${tedPages}`;
                $("ce-te-count").textContent = `${d.total} نتيجة`;
                $("ce-te-prev").disabled = d.page <= 1; $("ce-te-next").disabled = d.page >= tedPages;
                $("ce-te-status").textContent = "";
            } catch (_) { $("ce-te-status").textContent = "خطأ في الاتصال"; }
        }

        function teFillFcol(cols) {
            const sel = $("ce-te-fcol"), cur = sel.value;
            sel.innerHTML = '<option value="">— بحث بعمود —</option>' +
                cols.map(c => `<option value="${_edAttr(c)}">${_edEsc(c)}</option>`).join("");
            sel.value = cur;
        }

        // مستمعو البحث (debounce)
        let teTimer = null;
        const teDebounced = () => { clearTimeout(teTimer); teTimer = setTimeout(() => teLoad(1), 300); };
        ["ce-te-q", "ce-te-fval"].forEach(id => $(id).addEventListener("input", teDebounced));
        ["ce-te-dfrom", "ce-te-dto"].forEach(id => $(id).addEventListener("change", () => teLoad(1)));
        $("ce-te-fcol").addEventListener("change", () => { teToggleDateRange(); teLoad(1); });
        $("ce-te-clear").addEventListener("click", () => { teResetSearch(); teLoad(1); });

        function teRender(cols, rows) {
            if (!rows.length) { $("ce-te-content").innerHTML = '<div class="rev-empty">مفيش نتائج للبحث</div>'; return; }
            const arrow = c => tedSort === c ? (tedDir === "asc" ? " ▲" : " ▼") : "";
            const thead = "<thead><tr>" + cols.map(c => `<th class="te-th" data-col="${_edAttr(c)}">${_edEsc(c)}${arrow(c)}</th>`).join("") + "<th></th></tr></thead>";
            const body = rows.map(r => {
                const pkv = r[tedPk];
                const tds = cols.map(c => {
                    const v = r[c] == null ? "" : r[c];
                    const editable = tedEditable.has(c) && c !== tedPk;
                    if (!editable) return `<td class="te-ro">${_edEsc(v)}</td>`;
                    return `<td><input class="te-cell" data-col="${_edAttr(c)}" value="${_edAttr(String(v))}"></td>`;
                }).join("");
                return `<tr data-pk="${_edAttr(String(pkv))}">${tds}
                    <td class="te-actions">
                        <button class="te-save" title="حفظ الصف">💾</button>
                        <button class="te-del" title="حذف الصف">🗑</button>
                    </td></tr>`;
            }).join("");
            $("ce-te-content").innerHTML = `<table class="rev-table te-table">${thead}<tbody>${body}</tbody></table>`;
        }

        // ترتيب بالضغط على رأس العمود
        $("ce-te-content").addEventListener("click", (e) => {
            const th = e.target.closest(".te-th"); if (!th) return;
            const c = th.dataset.col;
            if (tedSort === c) tedDir = (tedDir === "asc" ? "desc" : "asc");
            else { tedSort = c; tedDir = "asc"; }
            teLoad(1);
        });

        $("ce-te-content").addEventListener("click", async (e) => {
            const tr = e.target.closest("tr[data-pk]"); if (!tr) return;
            const pk = tr.dataset.pk, table = tedTable();
            if (e.target.closest(".te-save")) {
                const values = {};
                tr.querySelectorAll(".te-cell").forEach(x => { values[x.dataset.col] = x.value; });
                e.target.closest(".te-save").disabled = true;
                try {
                    const d = await (await fetch("/api/update-row", {
                        method: "POST", headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ table, pk, values })
                    })).json();
                    if (d.success) { showNotif(`تم التعديل (${d.updated})`, "success"); ceLog(`✏️ تعديل صف ${pk} — ${table}`, "ok"); }
                    else showNotif(d.message || "فشل التعديل", "error");
                } catch (_) { showNotif("خطأ في الاتصال", "error"); }
                finally { const b = tr.querySelector(".te-save"); if (b) b.disabled = false; }
            } else if (e.target.closest(".te-del")) {
                const ok = await pzConfirm({ danger: true, titleAr: "حذف صف", titleEn: "Delete row",
                    messageAr: `تمسح الصف ده من «${table}»؟`, messageEn: `Delete this row from "${table}"?` });
                if (!ok) return;
                try {
                    const d = await (await fetch("/api/delete-row", {
                        method: "POST", headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ table, pk })
                    })).json();
                    if (d.success && d.deleted) {
                        showNotif(d.soft ? "تم الحذف (قابل للاسترجاع)" : "تم الحذف", "success");
                        ceLog(`🗑 حذف صف ${pk} — ${table}`, "ok"); tr.remove();
                    } else showNotif(d.message || "فشل الحذف", "error");
                } catch (_) { showNotif("خطأ في الاتصال", "error"); }
            }
        });

        // ══════════ شريط التقدّم ══════════
        function ceProgShow(txt) {
            const p = $("ce-progress"); p.classList.remove("hidden"); p.classList.add("indet");
            $("ce-progress-fill").style.width = ""; $("ce-progress-text").textContent = txt || "";
        }
        function ceProgDone(txt) {
            const p = $("ce-progress"); p.classList.remove("indet");
            $("ce-progress-fill").style.width = "100%"; $("ce-progress-text").textContent = txt || "";
            setTimeout(() => p.classList.add("hidden"), 1400);
        }
        window._ceProgShow = ceProgShow; window._ceProgDone = ceProgDone;

        async function rowLoadSchema() {
            const table = $("ce-row-table").value;
            $("ce-row-hint").textContent = rowL().loading;
            $("ce-row-form").innerHTML = "";
            try {
                const d = await (await fetch(`/api/table-schema?table=${encodeURIComponent(table)}`)).json();
                if (!d.success) { $("ce-row-hint").textContent = d.message || "خطأ"; return; }
                rowFields = d.fields || [];
                if (!rowFields.length) { $("ce-row-hint").textContent = rowL().noneed; return; }
                $("ce-row-hint").textContent = `${table} — ${rowFields.length} ${rowL().field}`;
                $("ce-row-form").innerHTML = rowFields.map((f, i) => {
                    const req = f.required ? '<span class="req">*</span>' : "";
                    const pk = f.is_pk ? `<span class="pk-badge">${rowL().pk}</span>` : "";
                    let input;
                    if (f.lookup) {
                        // combobox ثنائي: بحث بالاسم/الكود؛ الاختيار بيملأ العمود النصّي و/أو الرقمي معًا
                        const hidText = f.lookup.text_col ? `<input type="hidden" data-col="${_edAttr(f.lookup.text_col)}">` : "";
                        const hidId = f.lookup.id_col ? `<input type="hidden" data-col="${_edAttr(f.lookup.id_col)}">` : "";
                        input = `<div class="lk-combo" data-lk="${i}">
                            <input class="lk-input" type="text" autocomplete="off" placeholder="اكتب اسم أو كود…">
                            <div class="lk-list" hidden></div>${hidText}${hidId}</div>`;
                    } else if (f.is_long) {
                        input = `<textarea data-col="${_edAttr(f.name)}"></textarea>`;
                    } else {
                        input = `<input data-col="${_edAttr(f.name)}" type="${f.category === "date" ? "date" : "text"}"` +
                          `${f.category === "number" ? ' inputmode="decimal"' : ""}${f.maxlen ? ` maxlength="${f.maxlen}"` : ""}>`;
                    }
                    return `<div class="rf-field"><label>${_edEsc(f.name)}${req}${pk}</label>${input}</div>`;
                }).join("");
                // ربط سلوك الـcombobox لكل حقل lookup
                $("ce-row-form").querySelectorAll(".lk-combo").forEach(el => rowBindCombo(el, rowFields[+el.dataset.lk].lookup));
            } catch (_) { $("ce-row-hint").textContent = "خطأ في الاتصال"; }
        }
        // combobox: بحث بالاسم أو الكود؛ الاختيار يملأ (النص + الـid) المخفيين
        function rowBindCombo(root, lk) {
            const inp = root.querySelector(".lk-input");
            const list = root.querySelector(".lk-list");
            const hidText = root.querySelector('input[type=hidden][data-col="' + (lk.text_col || "\0") + '"]');
            const hidId = root.querySelector('input[type=hidden][data-col="' + (lk.id_col || "\0") + '"]');
            const opts = lk.options || [];
            function setSel(o) {
                inp.value = o ? o.label : "";
                if (hidText) hidText.value = o ? o.label : "";
                if (hidId) hidId.value = o ? o.id : "";
                inp.classList.toggle("lk-ok", !!o);
            }
            function render(q) {
                q = (q || "").trim().toLowerCase();
                const m = opts.filter(o => !q || o.label.toLowerCase().includes(q) || String(o.id).includes(q)).slice(0, 50);
                list.innerHTML = m.map(o => `<div class="lk-opt" data-id="${_edAttr(String(o.id))}">${_edEsc(o.label)} <span class="lk-id">#${_edEsc(String(o.id))}</span></div>`).join("")
                    || `<div class="lk-none">مفيش نتيجة</div>`;
                list.hidden = false;
            }
            inp.addEventListener("focus", () => render(inp.value));
            inp.addEventListener("input", () => { root._touched = true; render(inp.value); });
            inp.addEventListener("blur", () => setTimeout(() => {
                list.hidden = true;
                // لو اللي اتكتب مطابق تمامًا لاسم أو كود → اختاره؛ غير كده صفّي
                const v = inp.value.trim().toLowerCase();
                const exact = opts.find(o => o.label.toLowerCase() === v || String(o.id) === inp.value.trim());
                setSel(exact || null);
            }, 180));
            list.addEventListener("mousedown", (e) => {
                const d = e.target.closest(".lk-opt"); if (!d) return;
                e.preventDefault();
                setSel(opts.find(o => String(o.id) === d.dataset.id) || null);
                list.hidden = true;
            });
        }
        function rowClear() { $("ce-row-form").querySelectorAll("input,textarea").forEach(x => x.value = ""); }
        async function rowSave() {
            if ($("ce-row-save").disabled) return;
            const table = $("ce-row-table").value, values = {};
            $("ce-row-form").querySelectorAll("[data-col]").forEach(x => { const v = x.value.trim(); if (v !== "") values[x.dataset.col] = v; });
            const st = $("ce-row-status");
            if (!Object.keys(values).length) { showNotif(rowL().empty, "error"); st.className = "ce-hint err"; st.textContent = rowL().empty; return; }
            $("ce-row-save").disabled = true;
            st.className = "ce-hint"; st.textContent = "…";
            try {
                const d = await (await fetch("/api/insert-row", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ table, values })
                })).json();
                if (d.success) {
                    showNotif(rowL().saved, "success");
                    st.className = "ce-hint ok"; st.textContent = rowL().saved;
                    ceLog(`➕ ${rowL().saved} — ${table}`, "ok");
                    (d.logs || []).forEach(l => ceLog(l, "dim"));
                    rowClear();
                } else {
                    showNotif(d.message || "فشل الإدخال", "error");
                    st.className = "ce-hint err"; st.textContent = d.message || "فشل الإدخال";
                    (d.logs || []).forEach(l => ceLog(l, "err"));
                }
            } catch (_) { showNotif("خطأ في الاتصال", "error"); st.className = "ce-hint err"; st.textContent = "خطأ في الاتصال"; }
            finally { $("ce-row-save").disabled = false; }
        }
        $("ce-row-clear").addEventListener("click", rowClear);
        $("ce-row-save").addEventListener("click", rowSave);
        // اختصارات: Enter في حقل input يحفظ · Ctrl+Enter في أي مكان (بما فيه textarea) يحفظ · Esc يفرّغ
        $("ce-row-form").addEventListener("keydown", (e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) { e.preventDefault(); rowSave(); }
            else if (e.key === "Enter" && e.target.tagName === "INPUT") { e.preventDefault(); rowSave(); }
            else if (e.key === "Escape") { e.preventDefault(); rowClear(); }
        });

        // ── التأكد إن المستخدم مسجّل دخول قبل ما نحمّل أي حاجة ──
        (async function ceInit() {
            try {
                const res = await fetch("/api/me");
                if (!res.ok) { window.location.href = "/"; return; }
            } catch (_) {
                window.location.href = "/";
                return;
            }
            ceLoadTables();
        })();

        renderPanels();   // البداية: كله مقفول = صندوق فاضي نضيف
