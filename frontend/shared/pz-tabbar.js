/*
 * pz-tabbar.js — ربط تلقائي لشريط التبويبات.
 *   كليك على .pz-tab[data-tab] → يفعّل الزر ويظهر البان اللي id بتاعه = data-tab،
 *   ويشيل active من باقي أزرار نفس الشريط وبناتها.
 *   بعد كده بيبعت event 'pz-tab:change' على الشريط (bubbles) بـ detail:{tab, btn}
 *   عشان الصفحة تعلّق أي side-effect (خريطة، رسم، إلخ).
 *
 *   window.pzTab.select(tabId) — تفعيل تاب برمجيًا.
 */
(function () {
    if (window.pzTab) return;

    function activate(btn) {
        var bar = btn.closest(".pz-tabbar");
        if (!bar) return;
        var btns = bar.querySelectorAll(".pz-tab[data-tab]");
        for (var i = 0; i < btns.length; i++) {
            btns[i].classList.remove("active");
            var p = document.getElementById(btns[i].dataset.tab);
            if (p) p.classList.remove("active");
        }
        btn.classList.add("active");
        var pane = document.getElementById(btn.dataset.tab);
        if (pane) pane.classList.add("active");
        bar.dispatchEvent(new CustomEvent("pz-tab:change", {
            bubbles: true, detail: { tab: btn.dataset.tab, btn: btn }
        }));
    }

    document.addEventListener("click", function (e) {
        var t = e.target.closest && e.target.closest(".pz-tab[data-tab]");
        if (t) activate(t);
    });

    window.pzTab = {
        select: function (tabId) {
            var btn = document.querySelector('.pz-tab[data-tab="' + tabId + '"]');
            if (btn) activate(btn);
        }
    };
})();
