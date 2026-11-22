/* pz-table : خصائص موحّدة للجداول (client-side) عبر attributes:
   data-sortable  → ترتيب بالضغط على الهيدر
   data-search    → صندوق بحث فوق الجدول يفلتر الصفوف
   data-checkbox  → عمود تحديد (checkbox) + تحديد الكل
   الجداول اللي بترتيب/بحث من السيرفر متحطّش الـattributes دي — بتاخد الشكل بس.
   الأعمدة/الجداول المتداخلة (pz-grp) بتتخطّى في الترتيب. */
(function () {
  "use strict";

  function cellVal(td) {
    var raw = td ? td.textContent.trim() : "";
    var t = raw.replace(/,/g, "").replace("%", "").replace(/[^\d.\-]/g, "");
    var n = parseFloat(t);
    if (raw !== "" && t !== "" && !isNaN(n) && /^-?\d*\.?\d+$/.test(t)) return { n: n };
    return { s: raw };
  }
  function dataRows(tbl) {
    var tb = tbl.tBodies[0]; if (!tb) return [];
    return [].slice.call(tb.rows).filter(function (r) {
      return !r.classList.contains("pz-empty") && !r.classList.contains("pz-sub");
    });
  }

  // ---------- ترتيب ----------
  function addSort(tbl) {
    if (tbl.querySelector(".pz-grp")) return;   // متداخل → يرتّب نفسه
    tbl.querySelectorAll("thead th").forEach(function (th, ci) {
      if (th.hasAttribute("data-nosort") || th.__pzs) return;
      th.__pzs = true;
      if (!th.querySelector(".pz-sort-ar")) {
        var s = document.createElement("span"); s.className = "pz-sort-ar"; th.appendChild(s);
      }
      th.addEventListener("click", function () {
        var dir = th.__dir === 1 ? -1 : 1;
        tbl.querySelectorAll("thead th").forEach(function (o) {
          if (o !== th) { o.__dir = 0; var a = o.querySelector(".pz-sort-ar"); if (a) a.textContent = ""; }
        });
        th.__dir = dir;
        var ar = th.querySelector(".pz-sort-ar"); if (ar) ar.textContent = dir === 1 ? "▲" : "▼";
        var tb = tbl.tBodies[0]; if (!tb) return;
        var rows = dataRows(tbl);
        rows.sort(function (x, y) {
          var vx = cellVal(x.cells[ci]), vy = cellVal(y.cells[ci]);
          if ("n" in vx && "n" in vy) return (vx.n - vy.n) * dir;
          return String("s" in vx ? vx.s : vx.n).localeCompare(String("s" in vy ? vy.s : vy.n), "ar") * dir;
        });
        rows.forEach(function (r) { tb.appendChild(r); });
      });
    });
  }

  // ---------- بحث ----------
  function addSearch(tbl) {
    var host = tbl.closest(".pz-table-scroll") || tbl;
    var bar = document.createElement("div"); bar.className = "pz-tbar";
    bar.innerHTML = '<div class="pz-search-box"><input class="pz-search" type="text" placeholder="بحث في الجدول…"></div><span class="pz-count"></span>';
    host.parentNode.insertBefore(bar, host);
    var inp = bar.querySelector("input"), cnt = bar.querySelector(".pz-count");
    function apply() {
      var q = inp.value.trim().toLowerCase(), n = 0, rows = dataRows(tbl);
      rows.forEach(function (r) {
        var hit = r.textContent.toLowerCase().indexOf(q) !== -1;
        r.style.display = hit ? "" : "none"; if (hit) n++;
      });
      cnt.textContent = n + " نتيجة";
    }
    inp.addEventListener("input", apply);
    tbl.__pzSearchApply = apply;
    apply();
  }

  // ---------- تحديد (checkbox) ----------
  function addCheckbox(tbl) {
    var thr = tbl.querySelector("thead tr");
    if (thr && !thr.__pzck) {
      thr.__pzck = true;
      var th = document.createElement("th"); th.style.width = "34px";
      th.innerHTML = '<input type="checkbox" class="pz-ck pz-ck-all">';
      thr.insertBefore(th, thr.firstChild);
      th.querySelector("input").addEventListener("click", function (e) {
        e.stopPropagation();
        var on = this.checked;
        dataRows(tbl).forEach(function (r) {
          var ck = r.querySelector(".pz-ck-row"); if (ck) { ck.checked = on; r.classList.toggle("pz-sel", on); }
        });
      });
    }
    dataRows(tbl).forEach(function (r) {
      if (r.__pzck) return; r.__pzck = true;
      var td = document.createElement("td");
      td.innerHTML = '<input type="checkbox" class="pz-ck pz-ck-row">';
      r.insertBefore(td, r.firstChild);
      td.querySelector("input").addEventListener("click", function (e) {
        e.stopPropagation(); r.classList.toggle("pz-sel", this.checked);
      });
    });
  }

  // ---------- فلاتر أعمدة (زي إكسل): checklist للنصّي + رقمي للأرقام ----------
  // data-colfilter على الجدول = تفعيل. data-colfilter="manual" = مايفلترش الـDOM،
  //   بس يطلّع event pz-colfilter:change (الصفحة تتصرّف — مثلاً query سيرفر).
  // كل عمود: <th data-filter="list"> أو <th data-filter="num">.
  // قيم الـchecklist: من الخلايا تلقائيًا، أو الصفحة تدّي tbl.pzColValues=fn(colId).
  var _cfPop = null;
  function cfPop() {
    if (_cfPop) return _cfPop;
    _cfPop = document.createElement("div"); _cfPop.className = "pzt-pop";
    document.body.appendChild(_cfPop);
    _cfPop.addEventListener("click", function (e) { e.stopPropagation(); });
    document.addEventListener("click", function () { _cfPop.classList.remove("open"); _cfPop.__col = null; });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") { _cfPop.classList.remove("open"); _cfPop.__col = null; } });
    window.addEventListener("resize", function () { _cfPop.classList.remove("open"); _cfPop.__col = null; });
    return _cfPop;
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }
  function colId(th) { return th.getAttribute("data-col") || th.textContent.trim(); }
  function distinctVals(tbl, ci) {
    var seen = {}, out = [];
    dataRows(tbl).forEach(function (r) { var c = r.cells[ci]; if (!c) return; var v = c.textContent.trim(); if (v !== "" && !seen[v]) { seen[v] = 1; out.push(v); } });
    return out.sort(function (a, b) { return String(a).localeCompare(String(b), "ar"); });
  }
  function placePop(pop, btn) {
    pop.style.visibility = "hidden"; pop.classList.add("open");
    var r = btn.getBoundingClientRect(), w = pop.offsetWidth, h = pop.offsetHeight;
    var left = Math.min(r.right - w, window.innerWidth - w - 8); if (left < 8) left = 8;
    var top = r.bottom + 4; if (top + h > window.innerHeight - 8) top = Math.max(8, r.top - h - 4);
    pop.style.left = left + "px"; pop.style.top = top + "px"; pop.style.visibility = "";
  }
  function numOk(val, f) {
    var v1 = f.v1 === "" || f.v1 == null ? null : parseFloat(f.v1);
    var v2 = f.v2 === "" || f.v2 == null ? null : parseFloat(f.v2);
    if (f.op === "gt") return v1 == null || val > v1;
    if (f.op === "lt") return v1 == null || val < v1;
    if (f.op === "eq") return v1 == null || val === v1;
    if (f.op === "between") return (v1 == null || val >= v1) && (v2 == null || val <= v2);
    return true;
  }
  function markCol(tbl) {
    tbl.querySelectorAll("thead th[data-filter]").forEach(function (th) {
      var f = tbl.__colFilters[colId(th)];
      var on = !!(f && ((f.type === "list" && f.values && f.values.length) || (f.type === "num" && ((f.v1 !== "" && f.v1 != null) || f.check))));
      th.classList.toggle("pzt-filtered", on);
    });
  }
  function applyColClient(tbl) {
    var filters = tbl.__colFilters, ids = Object.keys(filters);
    dataRows(tbl).forEach(function (r) {
      var show = true;
      for (var i = 0; i < ids.length; i++) {
        var th = tbl.__cfTh[ids[i]]; if (!th) continue;
        var cell = r.cells[th.cellIndex]; if (!cell) continue;
        var f = filters[ids[i]];
        if (f.type === "list") { if (f.values.length && f.values.indexOf(cell.textContent.trim()) === -1) { show = false; break; } }
        else { var cv = cellVal(cell); if (!("n" in cv) || !numOk(cv.n, f)) { show = false; break; } }
      }
      r.style.display = show ? "" : "none";
    });
  }
  function commitCol(tbl) {
    markCol(tbl);
    if (tbl.__cfManual) tbl.dispatchEvent(new CustomEvent("pz-colfilter:change", { detail: { filters: tbl.__colFilters } }));
    else applyColClient(tbl);
  }
  function openColPop(tbl, th, ftype, btn) {
    var pop = cfPop(), id = colId(th);
    if (pop.__col === id && pop.classList.contains("open")) { pop.classList.remove("open"); pop.__col = null; return; }
    pop.__col = id;
    var title = (th.querySelector(".th-lbl") ? th.querySelector(".th-lbl").textContent : th.textContent).trim();
    if (ftype === "list") {
      var all = (tbl.pzColValues && tbl.pzColValues(id)) || distinctVals(tbl, th.cellIndex);
      var cur = (tbl.__colFilters[id] && tbl.__colFilters[id].values) || null;
      var sel = {}; (cur || all).forEach(function (v) { sel[v] = 1; });
      pop.innerHTML = '<h4>' + esc(title) + '</h4><input class="pzt-pop-search" type="text" placeholder="بحث…">' +
        '<div class="pzt-pop-list"><label class="pzt-pop-all"><input type="checkbox" class="pzt-all"> (تحديد الكل)</label>' +
        all.map(function (v) { return '<label data-v="' + esc(v) + '"><input type="checkbox" class="pzt-v" value="' + esc(v) + '"' + (sel[v] ? " checked" : "") + '> ' + esc(v) + "</label>"; }).join("") +
        '</div><div class="pzt-pop-foot"><button class="pz-btn ghost sm pzt-clear">مسح</button><button class="pz-btn sm pzt-apply">تطبيق</button></div>';
      var syncAll = function () { var vs = pop.querySelectorAll(".pzt-v"), on = 0; vs.forEach(function (c) { if (c.checked) on++; }); pop.querySelector(".pzt-all").checked = (on === vs.length && vs.length > 0); pop.querySelector(".pzt-all").indeterminate = (on > 0 && on < vs.length); };
      syncAll();
      pop.querySelector(".pzt-all").addEventListener("change", function () { var on = this.checked; pop.querySelectorAll(".pzt-v").forEach(function (c) { if (c.closest("label").style.display !== "none") c.checked = on; }); });
      pop.querySelectorAll(".pzt-v").forEach(function (c) { c.addEventListener("change", syncAll); });
      pop.querySelector(".pzt-pop-search").addEventListener("input", function () { var q = this.value.trim().toLowerCase(); pop.querySelectorAll(".pzt-pop-list label[data-v]").forEach(function (l) { l.style.display = l.getAttribute("data-v").toLowerCase().indexOf(q) !== -1 ? "" : "none"; }); });
      pop.querySelector(".pzt-clear").addEventListener("click", function () { delete tbl.__colFilters[id]; pop.classList.remove("open"); pop.__col = null; commitCol(tbl); });
      pop.querySelector(".pzt-apply").addEventListener("click", function () {
        var chosen = []; pop.querySelectorAll(".pzt-v:checked").forEach(function (c) { chosen.push(c.value); });
        if (chosen.length === 0 || chosen.length === all.length) delete tbl.__colFilters[id];
        else tbl.__colFilters[id] = { type: "list", values: chosen };
        pop.classList.remove("open"); pop.__col = null; commitCol(tbl);
      });
    } else {
      var f = tbl.__colFilters[id] || { op: "gt", v1: "", v2: "" };
      var chkLabel = th.getAttribute("data-filter-check");   // اختياري: checkbox إضافي فوق الفلتر الرقمي
      pop.innerHTML = '<h4>' + esc(title) + '</h4>' +
        (chkLabel ? '<label class="pzt-pop-check"><input type="checkbox" class="pzt-check"' + (f.check ? " checked" : "") + '> ' + esc(chkLabel) + '</label>' : '') +
        '<div class="pzt-pop-num">' +
        '<select class="pzt-op"><option value="gt">أكبر من</option><option value="lt">أصغر من</option><option value="eq">يساوي</option><option value="between">بين</option></select>' +
        '<input class="pzt-v1" type="number" step="any" placeholder="قيمة"><input class="pzt-v2" type="number" step="any" placeholder="إلى" style="display:none">' +
        '</div><div class="pzt-pop-foot"><button class="pz-btn ghost sm pzt-clear">مسح</button><button class="pz-btn sm pzt-apply">تطبيق</button></div>';
      var opS = pop.querySelector(".pzt-op"), v1 = pop.querySelector(".pzt-v1"), v2 = pop.querySelector(".pzt-v2"), chk = pop.querySelector(".pzt-check");
      opS.value = f.op || "gt"; v1.value = f.v1 == null ? "" : f.v1; v2.value = f.v2 == null ? "" : f.v2;
      var syncV2 = function () { v2.style.display = opS.value === "between" ? "" : "none"; }; syncV2(); opS.addEventListener("change", syncV2);
      pop.querySelector(".pzt-clear").addEventListener("click", function () { delete tbl.__colFilters[id]; pop.classList.remove("open"); pop.__col = null; commitCol(tbl); });
      pop.querySelector(".pzt-apply").addEventListener("click", function () {
        var checked = chk ? chk.checked : false;
        var hasNum = v1.value !== "" || (opS.value === "between" && v2.value !== "");
        if (!hasNum && !checked) delete tbl.__colFilters[id];
        else tbl.__colFilters[id] = { type: "num", op: opS.value, v1: v1.value, v2: v2.value, check: checked };
        pop.classList.remove("open"); pop.__col = null; commitCol(tbl);
      });
    }
    placePop(pop, btn);
  }
  var _FUNNEL = '<svg viewBox="0 0 16 16" width="11" height="11" aria-hidden="true"><path fill="currentColor" d="M1 2h14l-5.5 6.5V14l-3 1.5V8.5z"/></svg>';
  function addColFilter(tbl) {
    tbl.__colFilters = tbl.__colFilters || {};
    tbl.__cfTh = tbl.__cfTh || {};
    tbl.__cfManual = tbl.getAttribute("data-colfilter") === "manual";
    tbl.querySelectorAll("thead th[data-filter]").forEach(function (th) {
      if (th.__pzcf) return; th.__pzcf = true;
      var ftype = th.getAttribute("data-filter");
      tbl.__cfTh[colId(th)] = th;
      var btn = document.createElement("button"); btn.type = "button"; btn.className = "pzt-filter"; btn.title = "تصفية"; btn.innerHTML = _FUNNEL;
      th.appendChild(btn);
      btn.addEventListener("click", function (e) { e.stopPropagation(); openColPop(tbl, th, ftype, btn); });
    });
  }
  function clearColFilters(tbl) {
    if (!tbl.__colFilters) return;
    tbl.__colFilters = {};
    commitCol(tbl);
  }

  // ---------- شريط مقارنة داخل الخلايا (data-bar على الـth) ----------
  // العمود اللي رأسه فيه data-bar → كل خلية أرقام فيه بتاخد شريط خلفي بنسبة قيمتها لأكبر قيمة في العمود.
  function _barCols(tbl) {
    var out = [];
    tbl.querySelectorAll("thead th").forEach(function (th, i) { if (th.hasAttribute("data-bar")) out.push(i); });
    return out;
  }
  function applyBars(tbl) {
    var cols = _barCols(tbl); if (!cols.length) return;
    var rows = dataRows(tbl);
    cols.forEach(function (ci) {
      var max = 0;
      rows.forEach(function (r) { var c = r.cells[ci]; if (!c) return; var v = cellVal(c); if ("n" in v) max = Math.max(max, Math.abs(v.n)); });
      rows.forEach(function (r) {
        var c = r.cells[ci]; if (!c || c.__pzbar) return;
        var v = cellVal(c); if (!("n" in v)) return;
        c.__pzbar = 1; c.classList.add("pzt-barcell");
        var txt = c.textContent;
        // القيم الصفرية مفيهاش شريط (مايبانش stub غريب)
        var bar = (max > 0 && Math.abs(v.n) > 0)
          ? '<span class="pzt-bar" style="width:' + Math.max(2, Math.abs(v.n) / max * 100) + '%"></span>' : "";
        c.innerHTML = bar + '<span class="pzt-barval">' + esc(txt) + "</span>";
      });
    });
  }

  // ---------- تظليل الصف/العمود عند الـhover + تثبيت بالنقر (data-cross) ----------
  function addCross(tbl) {
    tbl.classList.add("pz-cross");
    function clear() { tbl.querySelectorAll(".pzt-rowhi,.pzt-colhi").forEach(function (x) { x.classList.remove("pzt-rowhi", "pzt-colhi"); }); }
    tbl.addEventListener("mouseover", function (e) {
      var td = e.target.closest("tbody td"); if (!td) return;
      clear();
      td.parentElement.classList.add("pzt-rowhi");
      var idx = td.cellIndex;
      tbl.querySelectorAll("tbody tr").forEach(function (r) { var c = r.cells[idx]; if (c) c.classList.add("pzt-colhi"); });
    });
    tbl.addEventListener("mouseleave", clear);
    tbl.addEventListener("click", function (e) {
      var td = e.target.closest("tbody td"); if (!td) return;
      td.parentElement.classList.toggle("pzt-pin");
    });
  }

  function enhance(tbl) {
    if (tbl.tagName !== "TABLE" || !tbl.classList.contains("pz-table")) return;
    if (tbl.hasAttribute("data-checkbox") && !tbl.__pzCk) { tbl.__pzCk = 1; addCheckbox(tbl); }
    if (tbl.hasAttribute("data-sortable") && !tbl.__pzSo) { tbl.__pzSo = 1; addSort(tbl); }
    if (tbl.hasAttribute("data-search") && !tbl.__pzSe) { tbl.__pzSe = 1; addSearch(tbl); }
    if (tbl.hasAttribute("data-colfilter") && !tbl.__pzCf) { tbl.__pzCf = 1; addColFilter(tbl); }
    if (tbl.hasAttribute("data-cross") && !tbl.__pzCr) { tbl.__pzCr = 1; addCross(tbl); }
    applyBars(tbl);   // بيتعامل مع صفوف جديدة تلقائيًا (بيتخطى المعالَجة)
  }
  function run(root) { (root || document).querySelectorAll("table.pz-table").forEach(enhance); }

  if (document.readyState !== "loading") run();
  else document.addEventListener("DOMContentLoaded", function () { run(); });

  new MutationObserver(function (muts) {
    for (var i = 0; i < muts.length; i++)
      for (var j = 0; j < muts[i].addedNodes.length; j++) {
        var n = muts[i].addedNodes[j];
        if (n.nodeType === 1) {
          if (n.tagName === "TABLE") enhance(n);
          else if (n.querySelectorAll) run(n);
          // لو اتضافت صفوف لجدول فيه بحث/تحديد — أعِد التطبيق
          var t = n.closest && n.closest("table.pz-table");
          if (t) {
            if (t.hasAttribute("data-checkbox")) addCheckbox(t);
            if (t.__pzSearchApply) t.__pzSearchApply();
            if (t.__colFilters && !t.__cfManual && Object.keys(t.__colFilters).length) applyColClient(t);
            applyBars(t);
          }
        }
      }
  }).observe(document.documentElement, { childList: true, subtree: true });

  window.PZTable = { enhance: enhance, run: run, clearFilters: clearColFilters };
})();
