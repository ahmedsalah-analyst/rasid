// core.js — أساس الشِل الرئيسي: منتقي العناصر ($)، الحالة المشتركة (S)،
// الترجمة (TRANSLATIONS/HOME_HELP + t/AR/wsLabel)، الهروب (_esc)، والتوست.
// كل الموديولات التانية بتستورد من هنا. (حماية CSRF في /shared/csrf.js — بيتحمّل في index.html)

export const $ = id => document.getElementById(id);

// الحالة المشتركة عبر الموديولات (كانت متغيّرات closure حرّة)
export const S = {
    lang: localStorage.getItem("pz_lang") || "ar",   // brand.js بيحط لغة الشركة الافتراضية
    userName: "",                                     // للتحية
    wsItems: [],                                      // عناصر الـ workspace (لإعادة البناء عند تغيير اللغة)
};

// ── الترجمة ──
export const TRANSLATIONS = {
    en: {
        subtitle:        "Company data & reports",
        userPlaceholder: "Username",
        passPlaceholder: "Password",
        rememberMe:      "Remember me",
        signIn:          "Sign In",
        signingIn:       "Signing in…",
        welcome:         "Welcome, ",
        signOut:         "Sign Out",
        connectionErr:   "Connection error. Please try again.",
        failedWS:        "Failed to load workspace",
        signedOut:       "Signed out successfully",
        comingSoon:      "is coming soon",
        greetMorning:    "Good morning",
        greetAfternoon:  "Good afternoon",
        greetEvening:    "Good evening",
        soonBadge:       "Soon",
        myTables:"My tables", myOps:"My recent operations", noTables:"No tables assigned to you yet",
        noOps:"No operations yet", moreTables:(n) => `+${n} more`,
        hsUsers:"Users", hsTables:"Tables", hsOps7:"Operations (7 days)",
        hsFailed7:"Failed (7 days)", hsRecent:"Recent Activity", hsStats:"Key Metrics",
        hsIns:"Insert", hsUpd:"Update", hsDel:"Delete", hsEdit:"Edit", hsCreate:"New table", hsAlter:"Structure change",
        langBtn:         "عربي",
    },
    ar: {
        subtitle:        "بيانات الشركة وتقاريرها",
        userPlaceholder: "اسم المستخدم",
        passPlaceholder: "كلمة المرور",
        rememberMe:      "تذكرني",
        signIn:          "تسجيل الدخول",
        signingIn:       "جاري الدخول…",
        welcome:         "أهلاً، ",
        signOut:         "تسجيل الخروج",
        connectionErr:   "خطأ في الاتصال. حاول مرة أخرى.",
        failedWS:        "فشل تحميل مساحة العمل",
        signedOut:       "تم تسجيل الخروج بنجاح",
        comingSoon:      "قريباً",
        greetMorning:    "صباح الخير",
        greetAfternoon:  "طاب يومك",
        greetEvening:    "مساء الخير",
        soonBadge:       "قريباً",
        myTables:"جداولي", myOps:"آخر عملياتي", noTables:"لسه مفيش جداول مسموحة لك",
        noOps:"لسه مفيش عمليات", moreTables:(n) => `و${n} كمان`,
        hsUsers:"المستخدمين", hsTables:"الجداول", hsOps7:"العمليات (7 أيام)",
        hsFailed7:"فشلت (7 أيام)", hsRecent:"آخر النشاط", hsStats:"المؤشرات",
        hsIns:"إضافة", hsUpd:"تعديل", hsDel:"حذف", hsEdit:"تعديل ملف", hsCreate:"جدول جديد", hsAlter:"تعديل بنية الجدول",
        langBtn:         "English",
    }
};

// نص المساعدة (❓) بتاع الصفحة الرئيسية — كل جملة في steps = نقطة في القائمة.
export const HOME_HELP = {
    ar: {
        title: "التعليمات",
        steps: [
            "هتلاقي أيقونات الأقسام — دوس على أي واحدة عشان تفتحها.",
            "\"إدارة البيانات\": رفع ملفات Excel، وإضافة وتعديل وحذف الصفوف في الجداول المسموحة لك، والتراجع عن عملياتك.",
            "أيقونات التقارير بيضيفها الأدمن، وكل واحد بيشوف التقارير المسموحة له بس.",
        ],
    },
    en: {
        title: "Help",
        steps: [
            "You'll find the section icons — click any one to open it.",
            "\"Data Manager\": upload Excel files, add, edit and delete rows in the tables you are allowed to use, and undo your own operations.",
            "Report icons are added by the admin; everyone sees only the reports they are allowed to.",
        ],
    },
};

export function t(key) {
    return TRANSLATIONS[S.lang][key];
}
export const AR = () => S.lang === "ar";
export const _esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

// ترجمة تسمية أيقونة الـ workspace حسب اللغة الحالية
export function wsLabel(item) {
    return S.lang === "ar" ? (item.label_ar || item.label) : item.label;
}

export function showNotif(msg, type = "info") { pzToast(msg, type); }   // موحّد (pz-toast)
