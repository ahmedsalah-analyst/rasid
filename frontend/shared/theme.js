/*
 * theme.js — مدير الوضع الفاتح/الداكن الموحّد لكل الصفحات.
 *   - المفتاح: localStorage "pz_theme" = "auto" | "light" | "dark"  (افتراضي auto)
 *   - "auto" بيتبع إعداد النظام (prefers-color-scheme) ويتحدّث لو النظام اتغيّر.
 *   - بيحط data-theme على <html> و<body> عشان الـ CSS يقلب.
 *   - متزامن عبر كل الصفحات/الإطارات (نفس الأصل → نفس localStorage + حدث storage).
 *   - بيبعت CustomEvent("pztheme", {detail:{theme}}) عند أي تغيير.
 *
 * الاستخدام:
 *   <script src="/shared/theme.js"></script>   (في <head> عشان مفيش وميض)
 *   pzTheme.wire("theme-btn", (t) => {  ...حدّث أيقونة الزر... });
 */
(function () {
    if (window.pzTheme) return;
    var KEY = "pz_theme";
    var mq = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;

    var pz = {
        stored: function () { return localStorage.getItem(KEY) || "auto"; },
        system: function () { return (mq && mq.matches) ? "dark" : "light"; },
        effective: function () { var s = this.stored(); return s === "auto" ? this.system() : s; },
        apply: function () {
            var t = this.effective();
            document.documentElement.setAttribute("data-theme", t);
            if (document.body) document.body.setAttribute("data-theme", t);
            return t;
        },
        _emit: function (t) {
            try { window.dispatchEvent(new CustomEvent("pztheme", { detail: { theme: t } })); } catch (e) {}
        },
        set: function (mode) { localStorage.setItem(KEY, mode); var t = this.apply(); this._emit(t); return t; },
        toggle: function () { return this.set(this.effective() === "dark" ? "light" : "dark"); },

        // بيربط زر التبديل + يطبّق الثيم + يزامن مع النظام/الصفحات التانية
        wire: function (btn, onChange) {
            var self = this;
            self.apply();
            var el = (typeof btn === "string") ? document.getElementById(btn) : btn;
            if (el) el.addEventListener("click", function () { self.toggle(); });
            if (mq) {
                var sysHandler = function () { if (self.stored() === "auto") { var t = self.apply(); self._emit(t); } };
                if (mq.addEventListener) mq.addEventListener("change", sysHandler);
                else if (mq.addListener) mq.addListener(sysHandler);
            }
            window.addEventListener("storage", function (e) {
                if (e.key === KEY) { var t = self.apply(); self._emit(t); }
            });
            if (onChange) {
                window.addEventListener("pztheme", function (e) { onChange(e.detail.theme); });
                onChange(self.effective());
            }
        }
    };

    window.pzTheme = pz;
    pz.apply();  // طبّق على <html> فورًا (قبل الرسم) لتفادي الوميض
    document.addEventListener("DOMContentLoaded", function () { pz.apply(); });  // وعلى <body> لما يجهز
})();
