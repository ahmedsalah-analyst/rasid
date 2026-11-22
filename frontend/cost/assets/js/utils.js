// ====== utils.js — دوال مساعدة خالصة (بدون side effects) ======

// تهريب HTML لمنع XSS من بيانات Excel
export function escapeHtml(s) {
    return String(s == null ? '' : s)
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

// Toast خفيفة بدل alert()
export function showToast(msg, type = 'info') { window.pzToast(msg, type); }   // موحّد (pz-toast)

// تحويل DD/MM/YYYY → Date
export function parseDMY(str) {
    if (!str || str === '-') return null;
    const p = str.split('/');
    if (p.length !== 3) return null;
    const d = new Date(parseInt(p[2]), parseInt(p[1]) - 1, parseInt(p[0]));
    return isNaN(d.getTime()) ? null : d;
}

// تحويل serial number من Excel إلى Date
export function excelDateToJS(serial) {
    return new Date(Math.round((serial - 25569) * 86400000));
}

// تنسيق التاريخ DD/MM/YYYY — المصدر الموحّد window.PZFmt (pz-format.js). fallback محلي لو مش متحمّل.
export function fmtDate(val) {
    if (window.PZFmt) return window.PZFmt.date(val);
    if (!val) return '-';
    const d = typeof val === 'number' ? excelDateToJS(val)
            : (val instanceof Date ? val : new Date(String(val)));
    if (isNaN(d.getTime())) return String(val);
    return `${String(d.getDate()).padStart(2,'0')}/${String(d.getMonth()+1).padStart(2,'0')}/${d.getFullYear()}`;
}

// تنسيق رقم بكوما آلاف + عدد خانات عشرية ثابت (لسهولة القراءة)
export function fmtNum(n, dec = 0) {
    return (Number(n) || 0).toLocaleString('en-US', { minimumFractionDigits: dec, maximumFractionDigits: dec });
}

// اختصار التكلفة: النص بعد أول "-"
export function shortCatLabel(fullName) {
    const idx = fullName.indexOf('-');
    return idx !== -1 ? fullName.slice(idx + 1).trim() : fullName.trim();
}

// توليد ألوان ديناميكية لـ N فئة
export function generateColors(count) {
    // لوحة موحّدة تبدأ بالألوان الأساسية (أحمر/أصفر/أزرق) ثم ألوان واضحة متباينة للفئات الزيادة
    const palette = [
        '#E63946',  // أحمر
        '#F4C20D',  // أصفر
        '#1E63D6',  // أزرق
        '#2E9E5B',  // أخضر
        '#7B2FBF',  // بنفسجي
        '#EE7A00',  // برتقالي
        '#00A7B5',  // تركوازي
        '#C11A5B',  // ماجنتا
        '#8B5E3C',  // بني
        '#546E7A',  // رمادي مزرق
        '#16A34A',  // أخضر فاتح
        '#D81B60',  // وردي غامق
        '#0288D1',  // أزرق سماوي
        '#6D4C41',  // بني غامق
        '#455A64'   // رمادي غامق
    ];
    return Array.from({ length: count }, (_, i) =>
        palette[i] || `hsl(${(i * 37) % 360}, 60%, 45%)`
    );
}

// تحويل اسم نوع التكلفة إلى index (0-4)
export function mapCostToIndex(typeName) {
    if (typeName === 'مواد مدنية')   return 0;
    if (typeName === 'مواد ميكانيكا') return 1;
    if (['مقاولين مدني','مقاولين كهرباء','مقاولين ميكانيكا'].includes(typeName)) return 3;
    if (typeName === 'مواد كهربائية') return 4;
    return 2; // عمومية (default)
}
