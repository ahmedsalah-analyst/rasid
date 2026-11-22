// core.js — أساس الشِل الرئيسي: منتقي العناصر ($)، الحالة المشتركة (S)،
// الترجمة (TRANSLATIONS/HOME_HELP + t/AR/wsLabel)، الهروب (_esc)، والتوست.
// كل الموديولات التانية بتستورد من هنا. (حماية CSRF في /shared/csrf.js — بيتحمّل في index.html)

export const $ = id => document.getElementById(id);

// الحالة المشتركة عبر الموديولات (كانت متغيّرات closure حرّة)
export const S = {
    lang: localStorage.getItem("pz_lang") || "en",   // كان currentLang
    userName: "",                                     // للتحية
    wsItems: [],                                      // عناصر الـ workspace (لإعادة البناء عند تغيير اللغة)
};

// ── الترجمة ──
export const TRANSLATIONS = {
    en: {
        subtitle:        "Cost Control System",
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
        hsProjects:"Projects", hsActive:"Active", hsContract:"Total Contracts",
        hsUnderReview:"Under Review", hsCustomers:"Customers", hsSubs:"Subcontractors",
        hsMillion:"M", hsRecent:"Recent Activity", hsStats:"Key Metrics",
        hsIns:"Insert", hsUpd:"Update", hsDel:"Delete", hsEdit:"Edit",
        langBtn:         "عربي",
    },
    ar: {
        subtitle:        "نظام التحكم في التكاليف",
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
        hsProjects:"المشاريع", hsActive:"نشطة", hsContract:"إجمالي العقود",
        hsUnderReview:"تحت الاعتماد", hsCustomers:"العملاء", hsSubs:"مقاولو الباطن",
        hsMillion:"م", hsRecent:"آخر النشاط", hsStats:"المؤشرات",
        hsIns:"إضافة", hsUpd:"تعديل", hsDel:"حذف", hsEdit:"تعديل ملف",
        langBtn:         "English",
    }
};

// نص المساعدة (❓) بتاع الصفحة الرئيسية — كل جملة في steps = نقطة في القائمة.
export const HOME_HELP = {
    ar: {
        title: "التعليمات",
        steps: [
            "هتلاقي أيقونات الأقسام — دوس على أي واحدة عشان تفتحها.",
            "\"التكاليف\": لوحة مؤشرات ومتابعة تكاليف المشاريع.",
            "\"إدخال التكاليف\": رفع وتعديل وحذف البيانات في قاعدة البيانات عن طريق رفع ملف الاكسيل.",
            "\"مقاولات الباطن\": لوحة مؤشرات ومتابعة المقاولين بالتفصيل.",
            "\"العملاء\": لوحة مؤشرات ومتابعة مستخلصات العملاء بالتفصيل.",
            "\"الكل\": لوحة مؤشرات ومتابعة العملاء و المقاولين و التكاليف معا في تقرير واحد.",
            "\"علاقات العملاء\": لوحة بحث عن تفاصيل مقاول او عميل محدد.",
        ],
    },
    en: {
        title: "Help",
        steps: [
            "You'll find the section icons — click any one to open it.",
            "\"Cost\": dashboard for monitoring project costs and KPIs.",
            "\"Cost Entry\": upload, update and delete database records via an Excel file.",
            "\"Sub Contract\": dashboard for monitoring subcontractors in detail.",
            "\"Customer\": dashboard for monitoring customer invoices in detail.",
            "\"All\": dashboard combining customers, contractors and costs in one report.",
            "\"CRM\": search panel for a specific contractor's or customer's details.",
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
