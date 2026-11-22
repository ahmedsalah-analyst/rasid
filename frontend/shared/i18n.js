/*
 * i18n.js — مساعد ترجمة مشترك خفيف (عربي/إنجليزي) بمفتاح تخزين موحّد pz_lang.
 *
 * الاستخدام في الصفحة:
 *   <script src="/shared/i18n.js"></script>
 *   pzI18n.init(DICT, { toggleBtn: 'lang-btn', onChange: (lang, t) => {...} });
 *
 * العناصر الثابتة بتتترجم عن طريق attributes:
 *   data-i18n="key"        -> textContent
 *   data-i18n-title="key"  -> title
 *   data-i18n-ph="key"     -> placeholder
 *
 * DICT شكلها: { ar: { key: "..." }, en: { key: "..." } }
 */
(function () {
    if (window.pzI18n) return;
    var KEY = "pz_lang";

    function getLang() {
        var l = localStorage.getItem(KEY) || localStorage.getItem("lang")
             || document.documentElement.lang || "en";
        return String(l).toLowerCase().indexOf("ar") === 0 ? "ar" : "en";
    }
    function setLang(l) { localStorage.setItem(KEY, l); }

    function apply(root, dict) {
        var lang = getLang();
        var d = dict[lang] || {};
        root = root || document;
        root.querySelectorAll("[data-i18n]").forEach(function (el) {
            var k = el.getAttribute("data-i18n");
            if (d[k] != null) el.textContent = d[k];
        });
        root.querySelectorAll("[data-i18n-title]").forEach(function (el) {
            var k = el.getAttribute("data-i18n-title");
            if (d[k] != null) el.title = d[k];
        });
        root.querySelectorAll("[data-i18n-ph]").forEach(function (el) {
            var k = el.getAttribute("data-i18n-ph");
            if (d[k] != null) el.placeholder = d[k];
        });
        document.documentElement.lang = lang;
        // الاتجاه ثابت RTL — مايتقلبش مع اللغة (مرحلة 1). النص يتبع لغته عبر dir=auto.
        return lang;
    }

    window.pzI18n = {
        getLang: getLang,
        setLang: setLang,
        apply: apply,
        t: function (dict, key) { return (dict[getLang()] || {})[key]; },

        // بيطبّق الترجمة + بيربط زرار التبديل + بينفّذ onChange (للنصوص الديناميكية)
        init: function (dict, opts) {
            opts = opts || {};
            // لو مفيش لغة محفوظة خالص، نستخدم اللغة الافتراضية للصفحة (لو محددة)
            if (opts.defaultLang && !localStorage.getItem(KEY) && !localStorage.getItem("lang")) {
                setLang(opts.defaultLang);
            }
            function run() {
                var lang = apply(document, dict);
                if (opts.onChange) opts.onChange(lang, dict[lang] || {});
            }
            run();
            if (opts.toggleBtn) {
                var btn = (typeof opts.toggleBtn === "string")
                    ? document.getElementById(opts.toggleBtn) : opts.toggleBtn;
                if (btn) btn.addEventListener("click", function () {
                    setLang(getLang() === "ar" ? "en" : "ar");
                    run();
                });
            }
            return { run: run };
        },
    };
})();
