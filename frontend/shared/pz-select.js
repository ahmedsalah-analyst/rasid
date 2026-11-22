/* pz-select : يحوّل أي <select> لفلتر بالبحث بهوية التقارير.
   - بيحتفظ بالـ<select> الأصلي (قيمته + حدث change) → كود الصفحات يفضل شغّال.
   - القايمة بتتعمل portal في <body> عشان متتقصّش جوّه أي كارت (overflow/transform).
   - استثناء: [multiple] و [data-no-pz]. */
(function () {
  "use strict";
  var DARK = ".app-header,.head,.topbar,.filters,.header-filters,.head-filters,.fbox,.pz-dark,[data-pz-dark]";
  var openMenus = [];   // القوائم المفتوحة حالياً

  // كشف تلقائي: هل الفلتر على خلفية داكنة؟ (يمشي لفوق لأقرب خلفية غير شفافة)
  function onDarkBg(el) {
    var n = el;
    while (n && n !== document.documentElement) {
      var bg = getComputedStyle(n).backgroundColor;
      var m = bg && bg.match(/rgba?\((\d+),\s*(\d+),\s*(\d+)(?:,\s*([\d.]+))?\)/);
      if (m) {
        var a = m[4] === undefined ? 1 : parseFloat(m[4]);
        if (a > 0.3) {
          var lum = (0.299 * +m[1] + 0.587 * +m[2] + 0.114 * +m[3]) / 255;
          return lum < 0.5;   // داكن
        }
      }
      n = n.parentElement;
    }
    return false;
  }

  function closeAll(except) {
    for (var i = openMenus.length - 1; i >= 0; i--)
      if (openMenus[i] !== except) openMenus[i].__close();
  }

  function enhance(sel) {
    if (!sel || sel.__pz || sel.multiple || sel.hasAttribute("data-no-pz")) return;
    if (sel.tagName !== "SELECT") return;
    sel.__pz = true;

    var dark = sel.closest(DARK) || onDarkBg(sel.parentElement);
    var wrap = document.createElement("div");
    wrap.className = "pz-select" + (dark ? " pz-on-dark" : "");
    sel.parentNode.insertBefore(wrap, sel);
    wrap.appendChild(sel);
    sel.classList.add("pz-native-hidden");

    var btn = document.createElement("button");
    btn.type = "button"; btn.className = "pz-sel-btn";
    var val = document.createElement("span"); val.className = "pz-val";
    btn.appendChild(val);
    wrap.appendChild(btn);

    // القايمة في body (portal)
    var menu = document.createElement("div"); menu.className = "pz-menu";
    var sb = document.createElement("div"); sb.className = "pz-sel-search";
    var inp = document.createElement("input"); inp.type = "text"; inp.placeholder = "بحث…";
    sb.appendChild(inp); menu.appendChild(sb);
    var list = document.createElement("div"); list.className = "pz-list"; menu.appendChild(list);
    var empty = document.createElement("div"); empty.className = "pz-sel-empty"; empty.textContent = "مفيش نتائج"; menu.appendChild(empty);
    document.body.appendChild(menu);
    menu.addEventListener("click", function (e) { e.stopPropagation(); });

    function syncVal() {
      var o = sel.options[sel.selectedIndex];
      val.textContent = o ? o.textContent : "";
    }
    function mark() {
      var kids = list.children;
      for (var i = 0; i < kids.length; i++)
        kids[i].classList.toggle("sel", +kids[i].dataset.i === sel.selectedIndex);
    }
    function build() {
      list.innerHTML = "";
      for (var i = 0; i < sel.options.length; i++) {
        (function (i, o) {
          var it = document.createElement("div");
          it.className = "pz-opt" + (i === sel.selectedIndex ? " sel" : "");
          it.textContent = o.textContent; it.dataset.i = i;
          it.addEventListener("click", function () {
            if (sel.selectedIndex !== i) {
              sel.selectedIndex = i;
              sel.dispatchEvent(new Event("change", { bubbles: true }));
            }
            syncVal(); mark(); close();
          });
          list.appendChild(it);
        })(i, sel.options[i]);
      }
    }
    function filter() {
      var q = inp.value.trim().toLowerCase(), n = 0, kids = list.children;
      for (var i = 0; i < kids.length; i++) {
        var m = kids[i].textContent.toLowerCase().indexOf(q) !== -1;
        kids[i].classList.toggle("hide", !m); if (m) n++;
      }
      empty.style.display = n ? "none" : "block";
    }
    function place() {
      var r = btn.getBoundingClientRect();
      var w = Math.max(r.width, 200), left = r.left;
      if (left + w > window.innerWidth - 8) left = window.innerWidth - 8 - w;
      if (left < 8) left = 8;
      menu.style.left = left + "px";
      menu.style.width = w + "px";
      var below = window.innerHeight - r.bottom;
      if (below < 240 && r.top > below) {
        menu.style.top = "auto"; menu.style.bottom = (window.innerHeight - r.top + 6) + "px";
      } else {
        menu.style.bottom = "auto"; menu.style.top = (r.bottom + 6) + "px";
      }
    }
    function reposition() { if (menu.classList.contains("pz-open")) place(); }

    function open() {
      closeAll(menu);
      wrap.classList.add("open"); menu.classList.add("pz-open");
      inp.value = ""; filter(); place();
      openMenus.push(menu);
      window.addEventListener("scroll", reposition, true);
      window.addEventListener("resize", reposition);
      setTimeout(function () { try { inp.focus({ preventScroll: true }); } catch (e) { inp.focus(); } }, 30);
    }
    function close() {
      wrap.classList.remove("open"); menu.classList.remove("pz-open");
      var k = openMenus.indexOf(menu); if (k > -1) openMenus.splice(k, 1);
      window.removeEventListener("scroll", reposition, true);
      window.removeEventListener("resize", reposition);
    }
    menu.__close = close;

    btn.addEventListener("click", function (e) {
      e.stopPropagation();
      menu.classList.contains("pz-open") ? close() : open();
    });
    inp.addEventListener("input", filter);
    inp.addEventListener("click", function (e) { e.stopPropagation(); });
    sel.addEventListener("change", function () { syncVal(); mark(); });
    new MutationObserver(function () { build(); syncVal(); }).observe(sel, { childList: true });

    build(); syncVal();
  }

  function run(root) {
    var els = (root || document).querySelectorAll("select");
    for (var i = 0; i < els.length; i++) enhance(els[i]);
  }

  document.addEventListener("click", function () { closeAll(); });
  document.addEventListener("keydown", function (e) { if (e.key === "Escape") closeAll(); });

  if (document.readyState !== "loading") run();
  else document.addEventListener("DOMContentLoaded", function () { run(); });

  new MutationObserver(function (muts) {
    for (var i = 0; i < muts.length; i++)
      for (var j = 0; j < muts[i].addedNodes.length; j++) {
        var n = muts[i].addedNodes[j];
        if (n.nodeType === 1) { if (n.tagName === "SELECT") enhance(n); else if (n.querySelectorAll) run(n); }
      }
  }).observe(document.documentElement, { childList: true, subtree: true });

  window.PZSelect = { enhance: enhance, run: run };
})();
