// core.js — أساس لوحة الأدمن (سكربت كلاسيكي مشترك الـglobal scope مع باقي ملفات js/):
// $، الحالة العامة، الترجمة، أدوات مشتركة، وبوابة الدخول/الجلسة.
// (حماية CSRF في /shared/csrf.js — بيتحمّل في panel.html)
// ملاحظة: الملفات دي كلها classic scripts بتشارك نفس النطاق العام — الدوال والمتغيّرات
// معرّفة هنا مرئية في باقي الملفات (والعكس)، فالتقسيم ما بيكسرش أي مرجع.

const $ = id => document.getElementById(id);
let pwModalUserId = null;
let tablesModalUserId = null;
let _pwModal = null, _tablesModal = null;   // handles من pzModal
let availableTables = [];

// ── الترجمة (عربي/إنجليزي) ──
const ADMIN_I18N = {
    ar: {
        usersTitle: "لوحة الأدمن", gateBtn: "تأكيد",
        gateHint: "اكتب كلمة مرور حسابك للتأكيد — بتفضل صالحة ربع ساعة من آخر استخدام للوحة.", pwToggle: "إظهار/إخفاء الباسورد",
        logout: "خروج", addUser: "إضافة مستخدم جديد",
        lblUsername: "اسم المستخدم", lblName: "الاسم", lblPassword: "كلمة المرور",
        lblPermissions: "الصلاحيات", lblAllowedTables: "الجداول المسموحة",
        allowedHint: "(فاضي = admin بس هيشوف كل الجداول تلقائي)",
        allowedPh: "مثال: المنتجات, العملاء, الفواتير", addBtn: "إضافة",
        currentUsers: "المستخدمين الحاليين", noUsers: "مفيش مستخدمين لسه",
        auditTitle: "سجل التعديلات (Audit Log)", fltTable: "الجدول", optAll: "الكل",
        fltUser: "المستخدم", fltUserPh: "اسم المستخدم / direct", fltOperation: "العملية",
        fltFrom: "من تاريخ", fltTo: "إلى تاريخ", searchBtn: "بحث",
        thTime: "الوقت", thTable: "الجدول", thOperation: "العملية",
        thChanges: "التغييرات", thUser: "المستخدم", noAudit: "مفيش سجلات مطابقة",
        prev: "السابق", next: "التالي",
        pwModalTitle: "تغيير الباسورد لـ", newPwPh: "الباسورد الجديد", cancel: "إلغاء", save: "حفظ",
        tablesModalTitle: "الجداول المسموحة لـ", tablesPh: "مثال: المنتجات, العملاء",
        ntTitle: "جدول جديد من ملف Excel", ntHint: "ارفع ملف Excel، وراصد يعمل منه جدول جديد ويرفع صفوفه. أول صف في الشيت لازم يكون عناوين الأعمدة.",
        ntChoose: "اختار ملف Excel", ntSheet: "الشيت", ntTable: "اسم الجدول الجديد",
        ntTableHint: "حروف (عربي أو إنجليزي) وأرقام و _ — من غير مسافات", ntPk: "كل صف بيتعرف بإيه؟",
        ntPkHint: "لازم يكون حاجة مش بتتكرر، زي رقم الفاتورة أو كود الصنف",
        axTitle: "طريقة الوصول", axHint: "راصد بيتفتح منين؟ لو غيّرت الاختيار، راصد هيعيد تشغيل نفسه على العنوان الجديد خلال ثواني.",
        axSaved: "اتحفظ", axRestarting: (u) => `اتحفظ — راصد بيعيد تشغيل نفسه. افتحه بعد ثواني على: ${u}`,
        axRestartNeeded: "اتحفظ — شغّل راصد من جديد عشان التغيير يتطبّق.",
        bkTitle: "النسخ الاحتياطي", bkNow: "نسخة دلوقتي", bkAuto: "نسخة تلقائية كل يوم", bkKeep: "احتفظ بآخر",
        bkCopies: "نسخة", bkFile: "النسخة", bkSize: "الحجم", bkEmpty: "لسه مفيش نسخ", bkRows: "الصفوف", bkWhen: "الوقت",
        bkCopiesTitle: "نسخ الجداول قبل تفعيل الحذف القابل للاسترجاع", bkCopyOf: "نسخة من جدول",
        bkScopeRasid: "النسخ بيشمل جداول راصد بس (المستخدمين والإعدادات والسجل). قاعدة بيانات الشركة نفسها مسؤولية الـ IT عندكم.",
        bkScopeAll: "النسخ بيشمل قاعدة البيانات كلها.",
        bkDone: "اتعملت النسخة", bkRestore: "استرجاع", bkDownload: "تحميل", bkRestored: (n) => `اتسترجعت النسخة (${n} أمر). اتعملت نسخة من الوضع اللي قبلها كمان.`,
        bkDelConfirm: (n) => `تمسح «${n}»؟ مش هتقدر ترجعها.`, bkAutoTag: "تلقائية", bkSafetyTag: "قبل استرجاع",
        roleChanged: "اتغيّرت الصلاحية", idleExempt: "معفى من الخمول (اضغط للإلغاء)", idleNotExempt: "خاضع للخمول (اضغط للإعفاء)",
        rpTitle: "التقارير", rpName: "اسم التقرير", rpNameEn: "الاسم بالإنجليزي (اختياري)", rpUrl: "رابط التقرير (https://…)",
        rpIcon: "الأيقونة", rpWho: "مين يشوفه (غير الأدمن)", rpEditors: "كل المحررين", rpViewers: "كل المشاهدين",
        rpUsers: "أو مستخدمين بعينهم", rpSite: "الموقع", rpEmpty: "مفيش تقارير لسه", rpSaved: "اتحفظ التقرير",
        rpDelConfirm: (t) => `تمسح التقرير «${t}» من راصد؟ (التقرير نفسه في Power BI مش هيتأثر)`, rpAdminsOnly: "الأدمن بس",
        rpHint: "رابط «النشر على الويب» مكشوف: اللي يشوف التقرير يقدر ينسخ الرابط ويبعته لأي حد. للبيانات الحساسة استخدم رابط تضمين بيطلب حساب Microsoft.",
        brTitle: "هوية الشركة", brNameAr: "اسم الشركة (عربي)", brNameEn: "اسم الشركة (إنجليزي)",
        brEmail: "إيميل الدعم الفني", brLang: "لغة الواجهة الافتراضية", brPrimary: "اللون الأساسي",
        brTheme: "لون شريط التطبيق", brBg: "لون شاشة فتح التطبيق", brLogo: "اللوجو", brBackground: "خلفية صفحة الدخول",
        brLogoHint: "صورة PNG أو JPG أو WEBP — مربعة أحسن، لحد 2 ميجا.",
        brBgHint: "صورة، أو فيديو MP4/WEBM لحد 30 ميجا. على الموبايل ومع «تقليل الحركة» بتظهر الصورة البديلة.",
        brPoster: "صورة بديلة للفيديو:", brReset: "رجّع الافتراضي", brSaved: "اتحفظت الهوية", brUploaded: "اترفع الملف",
        protTitle: "حماية البيانات", protTable: "الجدول", protSoft: "الحذف القابل للاسترجاع", protAudit: "سجل التعديلات",
        protHint: "الحذف القابل للاسترجاع بيضيف عمود is_deleted للجدول بعد نسخة احتياطية كاملة. سجل التعديلات بيحفظ كل تغيير بقيمه القديمة والجديدة.",
        trashTitle: "سلة المحذوفات (استرجاع)", trashTable: "الجدول", trashKey: "المفتاح",
        trashDesc: "الوصف", trashEmpty: "مفيش صفوف محذوفة", restore: "استرجاع",
        restored: "تم الاسترجاع", restoreConfirm: "تأكيد استرجاع الصف ده؟", deletedCount: (n) => `${n} محذوف`,
        restoreSelected: "استرجاع المحدد", restoreSelConfirm: (n) => `استرجاع ${n} صف؟`,
        restoredMsg: (r, n) => (r < n ? `استرجع ${r} من ${n}` : `تم استرجاع ${r}`),
        // ديناميكي
        allTablesAdmin: "الكل (admin)", dash: "—",
        tipTables: "الجداول المسموحة", tipPassword: "تغيير الباسورد", tipDelete: "حذف",
        availTables: "الجداول المتاحة: ", noAvailTables: "مفيش جداول متاحة دلوقتي (اتأكد إن الداتابيز متصلة)",
        pageInfo: (p, t, n) => `صفحة ${p} من ${t} (${n} سجل)`, noRecords: "مفيش سجلات", auditRows: "صف",
        usersLoadFail: "فشل تحميل قائمة المستخدمين", auditLoadFail: "فشل تحميل سجل التعديلات",
        deletedOk: (u) => `تم حذف "${u}"`, deleteFail: "فشل الحذف", connErr: "خطأ في الاتصال",
        pwMin: "الباسورد لازم يكون 8 حروف على الأقل", pwChanged: "تم تغيير الباسورد",
        pwChangeFail: "فشل تغيير الباسورد", tablesUpdated: "تم تحديث الجداول المسموحة",
        updateFail: "فشل التحديث", userAdded: "تم إضافة المستخدم بنجاح",
        addFail: "فشلت الإضافة", fillAll: "لازم تملأ اسم المستخدم والاسم والباسورد", wrongPw: "باسورد غلط",
        confirmDelTitle: "تأكيد الحذف", confirmDelMsg: (u) => `متأكد إنك عايز تحذف المستخدم «${u}»؟\nالإجراء ده لا يمكن التراجع عنه.`,
    },
    en: {
        usersTitle: "Admin panel", gateBtn: "Confirm",
        gateHint: "Enter your account password to confirm — it stays valid for 15 minutes after your last action here.", pwToggle: "Show/hide password",
        logout: "Logout", addUser: "Add New User",
        lblUsername: "Username", lblName: "Name", lblPassword: "Password",
        lblPermissions: "Permissions", lblAllowedTables: "Allowed Tables",
        allowedHint: "(empty = admin sees all tables automatically)",
        allowedPh: "e.g. products, customers, invoices", addBtn: "Add",
        currentUsers: "Current Users", noUsers: "No users yet",
        auditTitle: "Audit Log", fltTable: "Table", optAll: "All",
        fltUser: "User", fltUserPh: "username / direct", fltOperation: "Operation",
        fltFrom: "From date", fltTo: "To date", searchBtn: "Search",
        thTime: "Time", thTable: "Table", thOperation: "Operation",
        thChanges: "Changes", thUser: "User", noAudit: "No matching records",
        prev: "Previous", next: "Next",
        pwModalTitle: "Change password for", newPwPh: "New password", cancel: "Cancel", save: "Save",
        tablesModalTitle: "Allowed tables for", tablesPh: "e.g. products, customers",
        ntTitle: "New table from an Excel file", ntHint: "Upload an Excel file and Rasid creates a new table from it and adds its rows. The first row of the sheet must hold the column titles.",
        ntChoose: "Choose an Excel file", ntSheet: "Sheet", ntTable: "New table name",
        ntTableHint: "Letters (Arabic or English), digits and _ — no spaces", ntPk: "What identifies each row?",
        ntPkHint: "Something that never repeats, like an invoice number or item code",
        axTitle: "Access", axHint: "Where is Rasid opened from? If you change it, Rasid restarts on the new address within seconds.",
        axSaved: "Saved", axRestarting: (u) => `Saved — Rasid is restarting. Open it in a few seconds at: ${u}`,
        axRestartNeeded: "Saved — restart Rasid for the change to take effect.",
        bkTitle: "Backups", bkNow: "Back up now", bkAuto: "Automatic daily backup", bkKeep: "Keep the last",
        bkCopies: "copies", bkFile: "Backup", bkSize: "Size", bkEmpty: "No backups yet", bkRows: "Rows", bkWhen: "When",
        bkCopiesTitle: "Table copies taken before enabling recoverable delete", bkCopyOf: "Copy of table",
        bkScopeRasid: "Backups cover Rasid's own tables (users, settings, change log). The company database itself is your IT team's responsibility.",
        bkScopeAll: "Backups cover the whole database.",
        bkDone: "Backup created", bkRestore: "Restore", bkDownload: "Download", bkRestored: (n) => `Backup restored (${n} statements). A copy of the previous state was saved too.`,
        bkDelConfirm: (n) => `Delete "${n}"? This cannot be undone.`, bkAutoTag: "automatic", bkSafetyTag: "before restore",
        roleChanged: "Role changed", idleExempt: "Exempt from idle sign-out (click to undo)", idleNotExempt: "Signed out when idle (click to exempt)",
        rpTitle: "Reports", rpName: "Report name", rpNameEn: "English name (optional)", rpUrl: "Report link (https://…)",
        rpIcon: "Icon", rpWho: "Who sees it (besides admins)", rpEditors: "All editors", rpViewers: "All viewers",
        rpUsers: "Or specific users", rpSite: "Site", rpEmpty: "No reports yet", rpSaved: "Report saved",
        rpDelConfirm: (t) => `Remove "${t}" from Rasid? (The report itself in Power BI is not affected)`, rpAdminsOnly: "Admins only",
        rpHint: "A \"Publish to web\" link is public: anyone who sees the report can copy and share the link. For sensitive data use an embed link that asks for a Microsoft account.",
        brTitle: "Company identity", brNameAr: "Company name (Arabic)", brNameEn: "Company name (English)",
        brEmail: "Support e-mail", brLang: "Default interface language", brPrimary: "Main colour",
        brTheme: "App bar colour", brBg: "App launch colour", brLogo: "Logo", brBackground: "Sign-in background",
        brLogoHint: "PNG, JPG or WEBP — square works best, up to 2 MB.",
        brBgHint: "An image, or an MP4/WEBM video up to 30 MB. Phones and reduced-motion users see the still image instead.",
        brPoster: "Still image for the video:", brReset: "Back to default", brSaved: "Identity saved", brUploaded: "File uploaded",
        protTitle: "Data protection", protTable: "Table", protSoft: "Recoverable delete", protAudit: "Change log",
        protHint: "Recoverable delete adds an is_deleted column to the table after a full backup copy. The change log keeps every change with its old and new values.",
        trashTitle: "Trash (restore)", trashTable: "Table", trashKey: "Key",
        trashDesc: "Description", trashEmpty: "No deleted rows", restore: "Restore",
        restored: "Restored", restoreConfirm: "Restore this row?", deletedCount: (n) => `${n} deleted`,
        restoreSelected: "Restore selected", restoreSelConfirm: (n) => `Restore ${n} rows?`,
        restoredMsg: (r, n) => (r < n ? `Restored ${r} of ${n}` : `Restored ${r}`),
        allTablesAdmin: "All (admin)", dash: "—",
        tipTables: "Allowed tables", tipPassword: "Change password", tipDelete: "Delete",
        availTables: "Available tables: ", noAvailTables: "No tables available right now (check the database connection)",
        pageInfo: (p, t, n) => `Page ${p} of ${t} (${n} records)`, noRecords: "No records", auditRows: "rows",
        usersLoadFail: "Failed to load users", auditLoadFail: "Failed to load audit log",
        deletedOk: (u) => `Deleted "${u}"`, deleteFail: "Delete failed", connErr: "Connection error",
        pwMin: "Password must be at least 8 characters", pwChanged: "Password changed",
        pwChangeFail: "Failed to change password", tablesUpdated: "Allowed tables updated",
        updateFail: "Update failed", userAdded: "User added successfully",
        addFail: "Add failed", fillAll: "Username, name and password are all required", wrongPw: "Wrong password",
        confirmDelTitle: "Confirm Delete", confirmDelMsg: (u) => `Delete user "${u}"?\nThis cannot be undone.`,
    },
};
const T = k => pzI18n.t(ADMIN_I18N, k);
const _adminI18n = pzI18n.init(ADMIN_I18N, { defaultLang: "ar", onChange: adminOnLangChange });
document.querySelectorAll(".admin-lang-btn").forEach(btn => btn.addEventListener("click", () => {
    pzI18n.setLang(pzI18n.getLang() === "ar" ? "en" : "ar");
    _adminI18n.run();
}));
function adminOnLangChange() {
    // نعيد رسم الأجزاء الديناميكية باللغة الجديدة (لو اللوحة ظاهرة)
    if ($("panel").style.display === "block") { loadUsers(); loadAvailableTables(); loadProtection(); loadAudit(auditPage || 1); accessSetLang(); newTableSetLang(); }
}

function showNotif(msg, type = "ok") { pzToast(msg, type); }   // موحّد (pz-toast)

// ── أدوات هروب مشتركة ──
function _esc(s) { return String(s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c])); }
function _attr(s) { return String(s).replace(/"/g, "&quot;"); }

function permClass(p) {
    return p === "admin" ? "perm-admin" : p === "editor" ? "perm-editor" : "perm-viewer";
}

// فحص قوة الباسورد (نفس قواعد السيرفر) — يرجّع رسالة الخطأ أو "" لو تمام
function pwWeakMsg(pw) {
    pw = pw || "";
    if (pw.length < 8) return "كلمة المرور لازم تكون 8 أحرف على الأقل";
    if (!/[A-Z]/.test(pw)) return "لازم حرف إنجليزي كبير (A-Z)";
    if (!/[a-z]/.test(pw)) return "لازم حرف إنجليزي صغير (a-z)";
    if (!/[0-9]/.test(pw)) return "لازم رقم (0-9)";
    if (!/[^A-Za-z0-9]/.test(pw)) return "لازم رمز (مثل !@#$%)";
    return "";
}

// زرار أيقونة مبني بالكامل بـ DOM APIs — أي بيانات بتتحط كـ خصائص (dataset/textContent)
// مش كـ HTML، فمفيش أي احتمال لـ XSS ومفيش اعتماد على escape يدوي.
function makeIconButton(iconClass, extraClass, title, dataset) {
    const btn = document.createElement("button");
    btn.className = `btn-icon ${extraClass}`;
    btn.title = title;
    Object.entries(dataset).forEach(([k, v]) => { btn.dataset[k] = v; });
    const icon = document.createElement("i");
    icon.className = iconClass;
    btn.appendChild(icon);
    return btn;
}

// ── أي طلب للوحة رجّع reauth (التأكيد خلص) → نرجّع شاشة كلمة المرور ──
(function () {
    const _fetch = window.fetch.bind(window);
    window.fetch = async function (url, opts) {
        const res = await _fetch(url, opts);
        if (res.status === 401 && String(url).indexOf(location.pathname + "api/") === 0
                && String(url).indexOf("api/login") < 0) {
            try { const d = await res.clone().json(); if (d && d.reauth) showGate(); } catch (_) { /* مش JSON */ }
        }
        return res;
    };
})();

// ── فيه إصدار جديد من راصد؟ (السيرفر بيسأل GitHub مرة كل 12 ساعة) ──
async function checkUpdate() {
    try {
        const d = await (await fetch(`${location.pathname}api/update-check`)).json();
        const b = $("update-banner");
        if (!d.success || !d.newer) { b.hidden = true; return; }
        b.textContent = "";
        const ar = pzI18n.getLang() === "ar";
        b.appendChild(document.createTextNode(ar ? `فيه إصدار جديد من راصد: ${d.latest} (الشغّال دلوقتي ${d.current}). `
                                                 : `A new Rasid version is available: ${d.latest} (running ${d.current}). `));
        if (d.url && /^https:\/\//.test(d.url)) {
            const a = document.createElement("a"); a.href = d.url; a.target = "_blank"; a.rel = "noopener noreferrer";
            a.textContent = ar ? "تفاصيل الإصدار" : "Release notes"; b.appendChild(a);
        }
        b.hidden = false;
    } catch (_) { /* مش مهم */ }
}

// ── بوابة الدخول / الجلسة ──
function showPanel() {
    $("login-gate").style.display = "none";
    $("panel").style.display = "block";
    loadUsers();
    loadAvailableTables();
    loadDeletedTables();
    loadProtection();
    loadBranding();
    loadReports();
    loadBackups();
    loadAccess();
    checkUpdate();
    loadAuditMeta();
    loadAudit(1);
}
function showGate() {
    $("panel").style.display = "none";
    $("login-gate").style.display = "flex";
}
async function checkSession() {
    try {
        const res = await fetch(`${location.pathname}api/session`);
        const data = await res.json();
        if (data.authenticated) showPanel();
        else showGate();
    } catch (_) { showGate(); }
}

$("gate-pw-toggle").addEventListener("click", () => {
    const input = $("gate-password");
    const icon = $("gate-pw-toggle").querySelector("i");
    const showing = input.type === "text";
    input.type = showing ? "password" : "text";
    icon.className = showing ? "fa-solid fa-eye" : "fa-solid fa-eye-slash";
});

$("gate-btn").addEventListener("click", async () => {
    // trim() احتياطي — لصق الباسورد من مكان تاني ممكن يجيب معاه مسافة زيادة
    const password = $("gate-password").value.trim();
    $("gate-error").textContent = "";
    try {
        const res = await pzPostJSON(`${location.pathname}api/login`, { password });
        const data = await res.json();
        if (data.success) {
            $("gate-password").value = "";
            showPanel();
        } else {
            $("gate-error").textContent = data.message || T("wrongPw");
        }
    } catch (_) {
        $("gate-error").textContent = T("connErr");
    }
});
$("gate-password").addEventListener("keydown", (e) => {
    if (e.key === "Enter") $("gate-btn").click();
});

$("logout-btn").addEventListener("click", async () => {
    try { await fetch(`${location.pathname}api/logout`, { method: "POST" }); } catch (_) {}
    showGate();
});
