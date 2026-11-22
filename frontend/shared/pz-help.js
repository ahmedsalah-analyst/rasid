/*
 * pz-help.js — لوحة تعليمات موحّدة.
 *   pzHelp.wire(btnId, contentFn)
 *     contentFn() ترجّع { title, items:[html...] } للّغة الحالية (بتتنده عند كل فتح + عند تغيير اللغة وهي مفتوحة).
 *   pzHelp.lang() — 'ar' | 'en'  ·  pzHelp.close()
 * القشرة بتتبني مرة واحدة في <body> (portal) — الصفحة مش محتاجة أي markup أو CSS للّوحة.
 */
(function () {
    if (window.pzHelp) return;
    var panel, back, titleEl, ul, curFn, isOpen = false;

    function build() {
        if (panel) return;
        back = document.createElement("div");
        back.className = "pz-help-back";
        panel = document.createElement("aside");
        panel.className = "pz-help";
        panel.setAttribute("aria-hidden", "true");
        panel.innerHTML = '<div class="pz-help-head"><h3></h3>' +
            '<button class="pz-help-close" type="button" aria-label="إغلاق">&times;</button></div><ul></ul>';
        document.body.appendChild(back);
        document.body.appendChild(panel);
        titleEl = panel.querySelector("h3");
        ul = panel.querySelector("ul");
        panel.querySelector(".pz-help-close").addEventListener("click", close);
        back.addEventListener("click", close);
        document.addEventListener("keydown", function (e) { if (e.key === "Escape" && isOpen) close(); });
        new MutationObserver(function () { if (isOpen) fill(); })
            .observe(document.documentElement, { attributes: true, attributeFilter: ["lang"] });
    }
    function fill() {
        if (!curFn) return;
        var c = curFn() || {};
        titleEl.textContent = c.title || "";
        ul.innerHTML = "";
        (c.items || []).forEach(function (s) {
            var li = document.createElement("li");
            li.innerHTML = s;   // محتوى ثابت من الصفحة (يسمح بـ<b>)
            ul.appendChild(li);
        });
    }
    function open() { build(); fill(); isOpen = true; back.classList.add("open"); panel.classList.add("open"); panel.setAttribute("aria-hidden", "false"); }
    function close() { if (!panel) return; isOpen = false; back.classList.remove("open"); panel.classList.remove("open"); panel.setAttribute("aria-hidden", "true"); }

    window.pzHelp = {
        lang: function () {
            var l = document.documentElement.lang || localStorage.getItem("pz_lang") || "ar";
            return String(l).toLowerCase().indexOf("ar") === 0 ? "ar" : "en";
        },
        wire: function (btnId, contentFn) {
            build();
            var b = document.getElementById(btnId);
            if (!b) return;
            b.addEventListener("click", function () { curFn = contentFn; isOpen ? close() : open(); });
        },
        close: close
    };
})();
