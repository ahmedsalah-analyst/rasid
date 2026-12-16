/*
 * theme.js — مدير ثيمات الموقع الموحّد (5 ثيمات).
 *   - المفتاح: localStorage "pz_theme" = "light" | "emerald" | "violet" | "sand" | "dark"
 *     ("light" = الأزرق الافتراضي). القيم القديمة "auto" بتتحوّل لـ "light".
 *   - بيحط data-theme على <html> و<body> دايمًا → الثيم المختار بيغلب نظام التشغيل.
 *   - متزامن عبر كل الصفحات/الإطارات (نفس الأصل: localStorage + حدث storage).
 *   - بيبعت CustomEvent("pztheme", {detail:{theme}}) عند أي تغيير.
 *   - wire(btn) بيحوّل الزر لقائمة منسدلة لاختيار الثيم (بدل زر القمر).
 *
 * الاستخدام:
 *   <script src="/shared/theme.js"></script>   (في <head> عشان مفيش وميض)
 *   pzTheme.wire("theme-btn");
 */
(function () {
    if (window.pzTheme) return;
    var KEY = "pz_theme";
    var DEFAULT = "light";
    // الثيمات: id + الاسم المعروض + لون العيّنة (المفتاح --primary-green لكل ثيم)
    var THEMES = [
        { id: "light",   ar: "الأزرق",    en: "Blue",   sw: "#0b3d6b" },
        { id: "emerald", ar: "الأخضر",    en: "Green",  sw: "#0b5c3b" },
        { id: "violet",  ar: "البنفسجي",  en: "Violet", sw: "#5b3b8c" },
        { id: "sand",    ar: "الكهرماني", en: "Amber",  sw: "#8a5a1a" },
        { id: "dark",    ar: "الداكن",    en: "Dark",   sw: "#0f172a" }
    ];
    // توافق قديم: .label = الاسم العربي
    THEMES.forEach(function (t) { t.label = t.ar; });
    var IDS = THEMES.map(function (t) { return t.id; });
    function lang() { try { return (localStorage.getItem("pz_lang") || "ar"); } catch (e) { return "ar"; } }

    var pz = {
        themes: THEMES,
        stored: function () {
            var v;
            // التخزين مقفول (إعدادات المتصفح) → نتبع وضع الجهاز (كان بيعمله بلوك @media في tokens.css)
            try { v = localStorage.getItem(KEY); }
            catch (e) { return (window.matchMedia && matchMedia("(prefers-color-scheme: dark)").matches) ? "dark" : DEFAULT; }
            if (v === "auto" || !v) return DEFAULT;   // ترحيل القديم
            return IDS.indexOf(v) >= 0 ? v : DEFAULT;
        },
        effective: function () { return this.stored(); },
        isDark: function () { var t = this.stored(); return t === "dark"; },
        apply: function () {
            var t = this.stored();
            document.documentElement.setAttribute("data-theme", t);
            if (document.body) document.body.setAttribute("data-theme", t);
            return t;
        },
        _emit: function (t) {
            try { window.dispatchEvent(new CustomEvent("pztheme", { detail: { theme: t } })); } catch (e) {}
        },
        set: function (id) {
            if (IDS.indexOf(id) < 0) id = DEFAULT;
            try { localStorage.setItem(KEY, id); } catch (e) {}
            var t = this.apply(); this._emit(t); return t;
        },
        // متوافق مع القديم: بيقلب بين الداكن وآخر ثيم فاتح
        toggle: function () { return this.set(this.isDark() ? DEFAULT : "dark"); },

        // ── قائمة اختيار الثيم ─────────────────────────────────────
        _menu: null,
        _buildMenu: function () {
            if (this._menu) return this._menu;
            var self = this;
            // ستايل مرة واحدة (style-src يسمح inline)
            if (!document.getElementById("pz-theme-menu-css")) {
                var st = document.createElement("style");
                st.id = "pz-theme-menu-css";
                // لون داكن (كحلي) زي قائمة الحساب — أزرار الثيم كلها في بارات داكنة
                st.textContent =
                  ".pz-theme-menu{position:fixed;z-index:100000;display:none;min-width:180px;padding:6px;" +
                  "background:rgba(18,20,34,.98);border:1px solid rgba(255,255,255,.14);border-radius:12px;" +
                  "box-shadow:0 14px 34px rgba(0,0,0,.55);font-family:'IBM Plex Sans Arabic',sans-serif}" +
                  ".pz-theme-menu.open{display:block}" +
                  ".pz-theme-menu .pz-tm-h{font-size:.72rem;font-weight:800;color:rgba(255,255,255,.55);padding:6px 9px 7px}" +
                  ".pz-theme-menu button{display:flex;align-items:center;gap:10px;width:100%;border:none;background:none;" +
                  "padding:9px 9px;border-radius:8px;cursor:pointer;font-family:inherit;font-size:.85rem;font-weight:700;" +
                  "color:#e8eaf2}" +
                  ".pz-theme-menu button:hover{background:rgba(255,255,255,.08)}" +
                  ".pz-theme-menu .pz-tm-lbl{flex:1;text-align:start}" +
                  ".pz-theme-menu .pz-tm-sw{width:18px;height:18px;border-radius:6px;flex-shrink:0;box-shadow:inset 0 0 0 1px rgba(255,255,255,.25)}" +
                  ".pz-theme-menu .pz-tm-ck{color:#00d2ff;font-weight:900;opacity:0}" +
                  ".pz-theme-menu button.on .pz-tm-ck{opacity:1}";
                document.head.appendChild(st);
            }
            var m = document.createElement("div");
            m.className = "pz-theme-menu";
            var html = '<div class="pz-tm-h" data-tm-h></div>';
            THEMES.forEach(function (t) {
                html += '<button type="button" data-theme-id="' + t.id + '">' +
                        '<span class="pz-tm-sw" style="background:' + t.sw + '"></span>' +
                        '<span class="pz-tm-lbl"></span>' +
                        '<span class="pz-tm-ck">✓</span></button>';
            });
            m.innerHTML = html;
            document.body.appendChild(m);
            m.addEventListener("click", function (e) {
                var b = e.target.closest("button[data-theme-id]");
                if (!b) return;
                self.set(b.getAttribute("data-theme-id"));
                self._closeMenu();
            });
            document.addEventListener("click", function () { if (self._opening) return; self._closeMenu(); });
            window.addEventListener("resize", function () { self._closeMenu(); });
            window.addEventListener("scroll", function () { self._closeMenu(); }, true);
            // النقر جوّه أي iframe بيدّي focus للإطار = blur للنافذة الحالية → اقفل
            window.addEventListener("blur", function () { self._closeMenu(); });
            this._menu = m;
            return m;
        },
        _markActive: function () {
            if (!this._menu) return;
            var cur = this.stored();
            this._menu.querySelectorAll("button[data-theme-id]").forEach(function (b) {
                b.classList.toggle("on", b.getAttribute("data-theme-id") === cur);
            });
        },
        _applyLang: function () {
            if (!this._menu) return;
            var ar = lang() === "ar";
            this._menu.setAttribute("dir", ar ? "rtl" : "ltr");
            var h = this._menu.querySelector("[data-tm-h]");
            if (h) h.textContent = ar ? "مظهر الموقع" : "Theme";
            this._menu.querySelectorAll("button[data-theme-id]").forEach(function (b) {
                var t = THEMES.filter(function (x) { return x.id === b.getAttribute("data-theme-id"); })[0];
                var lbl = b.querySelector(".pz-tm-lbl");
                if (t && lbl) lbl.textContent = ar ? t.ar : t.en;
            });
        },
        _closeMenu: function () { if (this._menu) this._menu.classList.remove("open"); },
        _openMenu: function (anchor) {
            var m = this._buildMenu();
            this._applyLang();
            this._markActive();
            m.classList.add("open");
            // تجاهُل نقرة الفتح نفسها وهي بتوصل لـ document (تفادي القفل الفوري)
            var self = this; this._opening = true;
            setTimeout(function () { self._opening = false; }, 0);
            var r = anchor.getBoundingClientRect();
            var mw = m.offsetWidth, mh = m.offsetHeight;
            // الزر الداخلي مخفي في الصفحات المؤطَّرة (الشِل بيوجّه النقر) → رست القائمة أعلى-يمين
            if (!r.width && !r.height) r = { top: 52, bottom: 52, right: window.innerWidth - 10, left: window.innerWidth - 10 };
            var top = r.bottom + 6;
            if (top + mh > window.innerHeight) top = Math.max(6, r.top - mh - 6);
            var left = r.right - mw;                 // محاذاة لليمين (RTL)
            if (left < 6) left = 6;
            if (left + mw > window.innerWidth - 6) left = window.innerWidth - mw - 6;
            m.style.top = top + "px";
            m.style.left = left + "px";
        },

        // بيربط الزر (يفتح القائمة) + يطبّق الثيم + يزامن
        wire: function (btn, onChange) {
            var self = this;
            self.apply();
            var el = (typeof btn === "string") ? document.getElementById(btn) : btn;
            if (el) {
                el.addEventListener("click", function (e) {
                    e.stopPropagation();
                    if (self._menu && self._menu.classList.contains("open")) self._closeMenu();
                    else self._openMenu(el);
                });
            }
            if (onChange) {
                window.addEventListener("pztheme", function (e) { onChange(e.detail.theme); });
                onChange(self.effective());
            }
        }
    };

    window.pzTheme = pz;
    pz.apply();  // على <html> فورًا (قبل الرسم) لتفادي الوميض
    document.addEventListener("DOMContentLoaded", function () { pz.apply(); });
    // مزامنة حيّة بين كل الصفحات/الإطارات (بمعزل عن wire — عشان صفحات زي cost تتحدّث كمان)
    window.addEventListener("storage", function (e) {
        if (e.key === KEY) { var t = pz.apply(); pz._markActive(); pz._emit(t); }
    });
})();
