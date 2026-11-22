/* pz-header.js — طي الهيدر الأخضر على الموبايل (الهاتف فقط).
   المشكلة: على الموبايل الفلاتر بتتراص فوق بعض فالهيدر بياخد ثلث الشاشة ويغطّي التقرير.
   الحل:
     - زر عائم (سهم لأسفل ▾) يظهر لما الهيدر مطوي  → يفتح الهيدر.
     - لسان سحب (سهم لأعلى ▴) معلّق أسفل الهيدر     → يطوي الهيدر.
   افتراضي: مطوي على الموبايل (يفتكر اختيار المستخدم في localStorage).
   موبايل فقط (≤768px)؛ الديسكتوب دايمًا مفتوح والزرّين مخفيين (من CSS).
   شكل الطي نفسه في pz-header.css (body.pzh-collapsed .pz-header{display:none}). */
(function () {
  "use strict";
  var header = document.querySelector(".pz-header");
  if (!header) return;

  var mq  = window.matchMedia("(max-width: 768px)");
  var KEY = "pzh_collapsed";

  // زر الإظهار العائم — سهم لأسفل، يظهر بس لما الهيدر مطوي
  var show = document.createElement("button");
  show.type = "button"; show.className = "pzh-show";
  show.setAttribute("aria-label", "إظهار الفلاتر");
  show.innerHTML = "&#9662;";                 // ▾
  document.body.appendChild(show);

  // لسان الإخفاء — معلّق أسفل الهيدر، سهم لأعلى (يختفي مع الهيدر لما يتطوى)
  var hide = document.createElement("button");
  hide.type = "button"; hide.className = "pzh-hide";
  hide.setAttribute("aria-label", "إخفاء الفلاتر");
  hide.innerHTML = "&#9652;";                 // ▴
  header.appendChild(hide);

  // يطبّق حالة الطي + يفتكرها + يبلّغ الصفحة تعيد حساب الـlayout
  function set(collapsed) {
    document.body.classList.toggle("pzh-collapsed", collapsed);
    try { localStorage.setItem(KEY, collapsed ? "1" : "0"); } catch (e) {}
    window.dispatchEvent(new Event("resize"));   // عشان الجداول/الشجرة/الرسوم تعيد الحساب
  }

  // على الموبايل: مطوي افتراضي (أو آخر اختيار محفوظ). على الديسكتوب: دايمًا مفتوح.
  function apply() {
    if (mq.matches) {
      var saved = null; try { saved = localStorage.getItem(KEY); } catch (e) {}
      document.body.classList.toggle("pzh-collapsed", saved === null ? true : saved === "1");
    } else {
      document.body.classList.remove("pzh-collapsed");
    }
  }

  show.addEventListener("click", function () { set(false); });
  hide.addEventListener("click", function () { set(true); });
  if (mq.addEventListener) mq.addEventListener("change", apply); else mq.addListener(apply);
  apply();
})();
