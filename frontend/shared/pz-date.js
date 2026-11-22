/* pz-date.js — خانة إدخال تاريخ موحّدة (global، مش module).
   الاستخدام: <input class="pz-date"> أو أي عنصر بـ data-pz-date.
   بيظبطها type=date (المتصفح يعرض يوم/شهر/سنة حسب اللغة، والقيمة دايمًا ISO).
   مفيش parsing نصّي هش — صفر لبس بين اليوم والشهر.

   API:
     PZDate.init(root?)      يفعّل كل .pz-date جوّه root (افتراضي document). آمن يتكرّر.
     PZDate.value(el)        يرجّع القيمة ISO "YYYY-MM-DD" أو "".
     PZDate.set(el, v)       يحط قيمة (يقبل ISO/Date/dd/mm/yyyy، يخزّن ISO).
   بيراقب DOM (MutationObserver) فأي خانة تتضاف بعدين تتفعّل لوحدها. */
(function () {
  function upgrade(el) {
    if (!el || el.dataset.pzDateReady === "1") return;
    if (el.tagName === "INPUT") {
      // لو فيه قيمة أولية غير-ISO (dd/mm/yyyy مثلاً) نحوّلها قبل ما نبدّل النوع
      var v = el.getAttribute("value") || el.value || "";
      el.type = "date";
      if (v) { var iso = (window.PZFmt && PZFmt.toISO(v)) || ""; if (iso) el.value = iso; }
    }
    el.dataset.pzDateReady = "1";
  }

  function init(root) {
    (root || document).querySelectorAll(".pz-date,[data-pz-date]").forEach(upgrade);
  }

  function value(el) { return (el && el.value) ? el.value : ""; }  // type=date دايمًا ISO

  function set(el, v) {
    if (!el) return;
    var iso = (window.PZFmt && PZFmt.toISO(v)) || (v || "");
    el.value = iso || "";
  }

  // تفعيل تلقائي + مراقبة الإضافات اللاحقة
  function boot() {
    init(document);
    if (window.MutationObserver) {
      new MutationObserver(function (muts) {
        for (var i = 0; i < muts.length; i++) {
          var added = muts[i].addedNodes;
          for (var j = 0; j < added.length; j++) {
            var n = added[j];
            if (n.nodeType !== 1) continue;
            if (n.matches && n.matches(".pz-date,[data-pz-date]")) upgrade(n);
            if (n.querySelectorAll) init(n);
          }
        }
      }).observe(document.body, { childList: true, subtree: true });
    }
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", boot);
  else boot();

  window.PZDate = { init: init, value: value, set: set };
})();
