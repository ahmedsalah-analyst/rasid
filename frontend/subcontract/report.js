"use strict";
// ============ تقرير مقاولات الباطن — داتا حقيقية ============
// الوضع الفاتح/الداكن (موحّد عبر الصفحات من pzTheme؛ زر الشِل بيتحكّم فيه كمان)
if (window.pzTheme) pzTheme.wire("themeToggleBtn");

var $ = function (id) { return document.getElementById(id); };
var fmt = function (n) { return Number(n || 0).toLocaleString("en-US", { maximumFractionDigits: 0 }); };
function money(n) {                       // أرقام كبيرة بالمليون
  n = Number(n || 0);
  if (Math.abs(n) >= 1e6) return (n / 1e6).toFixed(1) + " م.ج";
  return fmt(n) + " ج";
}
function colFor(p) { return p >= 85 ? "#1a9d6d" : p >= 65 ? "#d99700" : "#d9534f"; }

var TREE = [], TREE_ROOT = 0;   // بيتحدّثوا من الـAPI

var esc = function (s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); };

// ---------- شاشة التحميل / الخطأ ----------
function showLoading(show, msg, isError) {
  var ov = $("loadingOverlay"); if (!ov) return;
  var card = ov.querySelector(".loading-card");
  ov.classList.toggle("hidden", !show);
  if (card) card.classList.toggle("error", !!isError);
  if (msg) $("loadingMsg").textContent = msg;
}

// ---------- جلب + رسم ----------
var _firstLoad = true;
function fetchReport() {
  if (_firstLoad) showLoading(true, "جاري تحميل البيانات...", false);   // overlay على أول تحميل بس
  var qs = "proj=" + encodeURIComponent($("fProj").value) +
           "&con=" + encodeURIComponent($("fCon").value) +
           "&ext=" + encodeURIComponent($("fExt").value);
  fetch("/api/subcontract/report?" + qs)
    .then(function (r) { return r.json(); })
    .then(function (d) {
      if (d && d.success) { render(d); showLoading(false); _firstLoad = false; }
      else { showLoading(true, (d && d.message) || "تعذّر تحميل التقرير", true); }
    })
    .catch(function () { showLoading(true, "تعذّر تحميل التقرير — تأكد من الاتصال بالخادم", true); });
}

var _optsReady = false;
function fillSelect(sel, items, allLabel, keep) {
  var cur = keep ? sel.value : "";
  var html = '<option value="">' + allLabel + "</option>";
  items.forEach(function (it) { html += '<option value="' + esc(it.v) + '">' + esc(it.t) + "</option>"; });
  sel.innerHTML = html;
  sel.value = cur;   // حافظ على الاختيار لو لسه موجود
}

function render(d) {
  // فلاتر (المشروع مرة واحدة؛ المقاول/المستخلص بيتحدّثوا مع المشروع)
  var o = d.filters_options;
  if (!_optsReady) {
    fillSelect($("fProj"), o.projects.map(function (p) { return { v: p.proj, t: p.proj_name }; }), "كل المشاريع", true);
    _optsReady = true;
  }
  fillSelect($("fCon"), o.contractors.map(function (m) { return { v: m.con, t: m.con_name }; }), "كل المقاولين", true);
  fillSelect($("fExt"), o.extracts.map(function (e) { return { v: e, t: e }; }), "الكل", true);

  // العنوان الفرعي = اسم المشروع المختار (أو نص عام لما «كل المشاريع»)
  var ps = $("fProj"), pn = (ps && ps.value && ps.options[ps.selectedIndex]) ? ps.options[ps.selectedIndex].text : "";
  if ($("proj-sub")) $("proj-sub").textContent = pn || "متابعة مستخلصات وأعمال مقاولي الباطن";

  // KPIs
  var k = d.kpis;
  setKpi(0, fmt(k.extracts));
  setKpi(1, money(k.work));
  setKpi(2, money(k.contract));
  setKpi(3, fmt(k.progress) + "%");   // نسبة الإنجاز الفعلية (من عمود نسبة الانجاز)
  // كرتين تاب التحليل: عدد المستخلصات + الصافي بعد الضريبة 1%
  if ($("an-extracts")) $("an-extracts").textContent = fmt(k.extracts);
  if ($("an-remain")) $("an-remain").textContent = money(k.net_after_tax);

  // Gauge
  var g = d.gauge;
  $("arc").setAttribute("stroke-dasharray", Math.min(g.pct, 100) + " 100");   // القوس = نسبة الإنجاز
  document.querySelector(".gauge-pct .gp-pct").textContent = Math.round(g.pct) + "%";   // النص الكبير = النسبة
  document.querySelector(".gauge-pct .gp-val").textContent = money(g.value);            // سطر صغير = القيمة
  document.querySelector(".gauge-ends .hi").textContent = money(g.max);

  renderMatrix(d.matrix);
  renderPrice(d.price);
  TREE = d.tree.activities; TREE_ROOT = d.tree.root;
  resetTree();
}

function setKpi(i, v) {
  // مقصور على كروت تاب البيانات عشان كروت تاب التحليل ماتزحزحش الترتيب
  var el = document.querySelectorAll("#tab-data .kpi .v")[i];
  if (el) el.innerHTML = v;
}

// ---------- الماتريكس (3 مستويات: مستخلص ← نشاط ← مقاول) ----------
function mxRow(key, parent, lvl, expandable, nameCol, work, vat) {
  var pad = 8 + lvl * 20;
  var tri = expandable ? '<span class="mx-tri">▸</span> ' : '';
  return '<tr class="mx-r lvl' + lvl + (expandable ? ' expandable' : '') + (parent ? ' hide' : '') + '"' +
    ' data-key="' + key + '"' + (parent ? ' data-parent="' + parent + '"' : '') + (expandable ? ' tabindex="0" role="button"' : '') + '>' +
    '<td style="padding-inline-start:' + pad + 'px">' + tri + esc(nameCol) + "</td>" +
    '<td class="num">' + fmt(work) + "</td>" +
    '<td class="num">' + fmt(vat) + "</td></tr>";
}
function renderMatrix(matrix) {
  var html = "";
  (matrix || []).forEach(function (e, ei) {
    var ek = "e" + ei;
    html += mxRow(ek, "", 0, true, "مستخلص " + (e.ext != null ? e.ext : "—"), e.work, e.total_vat);   // مستخلص
    e.acts.forEach(function (a, ai) {
      var ak = ek + "-a" + ai;
      html += mxRow(ak, ek, 1, true, a.name, a.work, a.total_vat);                                    // نشاط
      a.cons.forEach(function (c, ci) {
        html += mxRow(ak + "-c" + ci, ak, 2, false, c.name, c.work, c.total_vat);                     // مقاول (ورقة)
      });
    });
  });
  $("mx").innerHTML = html || '<tr class="pz-empty"><td colspan="3">مفيش بيانات</td></tr>';
  // إجمالي آخر الجدول (مجموع مستوى المستخلص = كل الداتا المعروضة، بلا تكرار)
  var totW = 0, totV = 0;
  (matrix || []).forEach(function (e) { totW += Number(e.work) || 0; totV += Number(e.total_vat) || 0; });
  if ($("mx-tot-work")) $("mx-tot-work").textContent = (matrix && matrix.length) ? fmt(totW) : "—";
  if ($("mx-tot-vat")) $("mx-tot-vat").textContent = (matrix && matrix.length) ? fmt(totV) : "—";
  [].forEach.call(document.querySelectorAll("#mx .mx-r.expandable"), function (row) {
    row.onclick = function () { mxToggle(row.getAttribute("data-key")); };
    row.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); mxToggle(row.getAttribute("data-key")); } };
  });
}
function mxToggle(key) {
  var tb = $("mx"), row = tb.querySelector('[data-key="' + key + '"]'); if (!row) return;
  var open = !row.classList.contains("open");
  row.classList.toggle("open", open);
  [].forEach.call(tb.querySelectorAll('[data-parent="' + key + '"]'), function (ch) {
    ch.classList.toggle("hide", !open);
    if (!open) { ch.classList.remove("open"); mxHideDesc(ch.getAttribute("data-key")); }   // قفل = اخفي كل الأحفاد
  });
}
function mxHideDesc(key) {
  var tb = $("mx");
  [].forEach.call(tb.querySelectorAll('[data-parent="' + key + '"]'), function (ch) {
    ch.classList.add("hide"); ch.classList.remove("open"); mxHideDesc(ch.getAttribute("data-key"));
  });
}

// ---------- جدول السعر (الترتيب من كمبوننت pz-table) ----------
function renderPrice(rows) {
  $("priceTbl").innerHTML = (rows || []).map(function (r, i) {
    return '<tr' + (i === 0 ? ' class="pz-top"' : "") + "><td>" + esc(r.name) +
      "</td><td>" + fmt(r.avg_price) + "</td><td>" + esc(r.unit) + "</td></tr>";
  }).join("") || '<tr class="pz-empty"><td colspan="3">مفيش بيانات</td></tr>';
}

// ---------- شجرة التحليل (3 مستويات: الإجمالي ← اسم العنصر ← نطاق الأعمال ← النشاط) ----------
var rootOpen = false, selEl = -1, selSc = -1;

function nodeHTML(rk, name, val, max, sel, hasKids) {
  var exp = hasKids ? '<span class="expand">' + (sel ? "－" : "＋") + '</span>' : '';   // زرار التوسيع زي PBI
  return '<div class="dt-node' + (sel ? " sel open" : "") + '" tabindex="0" role="button"><b class="rk">' + rk + "</b>" +
    '<span class="nl">' + esc(name) + '</span><span class="nv">' + money(val) + "</span>" +
    '<span class="nb"><i style="width:' + Math.round(val / (max || 1) * 100) + '%"></i></span>' + exp + '</div>';
}
function fillCol(col, items, selIdx, onClick, hasKids) {
  var max = Math.max.apply(null, items.map(function (x) { return x.value; }).concat([1]));
  col.innerHTML = items.map(function (x, i) { return nodeHTML(i + 1, x.name, x.value, max, i === selIdx, hasKids); }).join("");
  [].forEach.call(col.children, function (el, i) {
    el.onclick = function () { onClick(i); };
    el.onkeydown = function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onClick(i); } };   // كيبورد
  });
}

// مستوى 1: النشاط (له أولاد → زرار +)
function renderElements() {
  fillCol($("col-element"), TREE, selEl, selectElement, true);
}
// مستوى 2: اسم العنصر (لنشاط مختار) (له أولاد → زرار +)
function renderScope() {
  if (selEl < 0) { $("cwrap-scope").style.display = "none"; return; }
  var act = TREE[selEl];
  $("h-sc").innerHTML = "اسم العنصر · " + esc(act.name) + ' <span class="cx">▾</span>';
  fillCol($("col-scope"), act.elements, selSc, selectScope, true);
  $("cwrap-scope").style.display = "";
}
// مستوى 3: نطاق الأعمال (لعنصر مختار) — ورقة، بلا زرار +
function renderActivity() {
  if (selEl < 0 || selSc < 0) { $("cwrap-activity").style.display = "none"; return; }
  var elm = TREE[selEl].elements[selSc];
  $("h-ac").innerHTML = "نطاق الأعمال · " + esc(elm.name) + ' <span class="cx">▾</span>';
  fillCol($("col-activity"), elm.scopes, -1, function () {}, false);
  $("cwrap-activity").style.display = "";
}

// يخلّي النود المختار (آخر واحد مدوس) في نص الـ240px — بعد ما حركة التمركز تخلص
function focusNode(node) {
  if (!node) return;
  setTimeout(function () {
    var dt = $("dt"); if (!dt) return;
    var nr = node.getBoundingClientRect(), dr = dt.getBoundingClientRect();
    var center = nr.top - dr.top + nr.height / 2;              // موضع النود جوّه نافذة السكرول
    var target = dt.scrollTop + center - dt.clientHeight / 2;  // خلّيه في النص
    dt.scrollTo({ top: Math.max(0, target), behavior: "smooth" });
  }, 260);   // بعد انتقال translateY (.22s)
}

function selectElement(i) {
  selEl = (selEl === i ? -1 : i);
  selSc = -1;
  renderElements();
  if (selEl < 0) { $("cwrap-scope").style.display = "none"; }
  renderScope();
  renderActivity();
  layoutTree();
  focusNode(selEl >= 0 ? $("col-element").children[selEl] : $("dt-root"));
}
function selectScope(i) {
  selSc = (selSc === i ? -1 : i);
  renderScope();
  renderActivity();
  layoutTree();
  focusNode(selSc >= 0 ? $("col-scope").children[selSc] : $("col-element").children[selEl]);
}

function resetTree() {
  rootOpen = false; selEl = -1; selSc = -1;
  $("dt-root").classList.remove("open"); $("root-exp").textContent = "＋";
  $("cwrap-element").style.display = "none";
  $("cwrap-scope").style.display = "none";
  $("cwrap-activity").style.display = "none";
  var rv = document.querySelector("#dt-root .nv"); if (rv) rv.textContent = money(TREE_ROOT);
  var re = $("root-exp"); if (re) re.style.display = TREE.length ? "" : "none";   // مفيش بيانات = مفيش زرار توسيع
  layoutTree();
}
$("dt-root").onclick = function () {
  if (!TREE.length) return;   // مفيش بيانات — مفيش توسيع
  rootOpen = !rootOpen;
  $("dt-root").classList.toggle("open", rootOpen);
  $("root-exp").textContent = rootOpen ? "－" : "＋";
  $("cwrap-element").style.display = rootOpen ? "" : "none";
  if (rootOpen) { renderElements(); }
  else { selEl = -1; selSc = -1; $("cwrap-scope").style.display = "none"; $("cwrap-activity").style.display = "none"; }
  layoutTree();
  focusNode($("dt-root"));
};

// ── التمركز (translateY) + zoom عشان بالظبط 5 صفوف يملوا الكارت (الزيادة تسكرول) ──
var _treeZoom = 1;
function layoutTree() {
  var body = $("dt-body"); if (!body) return;
  var nRoot = $("n-root"), cEl = $("col-element"), cSc = $("col-scope"), cAc = $("col-activity");
  body.style.zoom = "";   // نرجّع الزوم عشان نقيس الطبيعي
  [nRoot, cEl, cSc, cAc].forEach(function (w) { if (w) w.style.transform = ""; });
  var b = body.getBoundingClientRect();
  function cY(el) { var r = el.getBoundingClientRect(); return r.top - b.top + r.height / 2; }
  var ty = { root: 0, el: 0, sc: 0, ac: 0 };
  if (rootOpen && cEl.children.length) ty.root = cY(cEl) - cY(nRoot);          // الجذر في نص العناصر
  if (selEl >= 0 && cSc.children.length) ty.sc = cY(cEl.children[selEl]) - cY(cSc);   // العنصر في نص نطاقاته
  if (selSc >= 0 && cAc.children.length) ty.ac = (cY(cSc.children[selSc]) + ty.sc) - cY(cAc);  // النطاق في نص أنشطته
  // تطبيع: نزّح الكل لتحت بنفس المقدار عشان مفيش قص من فوق
  var sh = -Math.min(0, ty.root, ty.sc, ty.ac);
  if (nRoot) nRoot.style.transform = "translateY(" + (ty.root + sh) + "px)";
  if (cEl) cEl.style.transform = "translateY(" + sh + "px)";
  if (cSc) cSc.style.transform = "translateY(" + (ty.sc + sh) + "px)";
  if (cAc) cAc.style.transform = "translateY(" + (ty.ac + sh) + "px)";
  fitTree();     // zoom عشان 5 صفوف يملوا الكارت
  drawLinks();
}

// يحسب zoom بحيث ارتفاع (عنوان + 5 نودات) = ارتفاع الكارت المتاح؛ الزيادة تسكرول.
// نستخدم CSS zoom (مش transform) عشان الـscroll يتظبط صح مع التصغير.
function fitTree() {
  var dt = $("dt"), body = $("dt-body"); if (!dt || !body) { _treeZoom = 1; return; }
  var cols = [$("col-element"), $("col-scope"), $("col-activity")];
  var best = null;
  cols.forEach(function (c) { if (c && c.children.length > (best ? best.children.length : 0)) best = c; });
  var nodeH = 66, gap = 14;
  if (best && best.children.length >= 2) {
    var r0 = best.children[0].getBoundingClientRect(), r1 = best.children[1].getBoundingClientRect();
    nodeH = r0.height; gap = (r1.top - r0.bottom);
  } else if (best && best.children.length === 1) {
    nodeH = best.children[0].getBoundingClientRect().height;
  }
  var hd = body.querySelector(".dt-hd");
  var headerH = hd ? (hd.getBoundingClientRect().height + 12) : 42;   // + gap العمود
  var natural5 = headerH + 5 * nodeH + 4 * gap + 12;   // عنوان + 5 نودات + 4 مسافات + padding
  var s = dt.clientHeight / natural5;
  if (!isFinite(s) || s <= 0) s = 1;
  s = Math.min(s, 1.25);   // مايكبّرش أوي
  _treeZoom = s;
  body.style.zoom = s;
}

function drawLinks() {
  var body = $("dt-body"), svg = $("dtlinks"); if (!body || !svg) return;
  var cont = body.getBoundingClientRect();
  svg.setAttribute("width", body.scrollWidth); svg.setAttribute("height", body.scrollHeight);
  // مع الزوم، getBoundingClientRect بترجّع إحداثيات مكبّرة؛ نقسّم عشان مساحة الـSVG المحلية
  var z = _treeZoom || 1;
  function pt(el) { var r = el.getBoundingClientRect(); return { left: (r.left - cont.left) / z, right: (r.right - cont.left) / z, mid: (r.top - cont.top) / z + (r.height / z) / 2 }; }
  function curve(P, C, sel) {
    var mx = (P.right + C.left) / 2;
    return '<path class="dt-link' + (sel ? ' sel' : '') + '" d="M' + P.right + " " + P.mid + " C" + mx + " " + P.mid + ", " + mx + " " + C.mid + ", " + C.left + " " + C.mid +
      '" fill="none" stroke-width="' + (sel ? 2.5 : 1.5) + '"/>';   // اللون من CSS (var) — يتبدّل مع الثيم
  }
  var paths = "", cEl = $("col-element"), cSc = $("col-scope"), cAc = $("col-activity");
  if (rootOpen && cEl.children.length) { var P = pt($("dt-root")); [].forEach.call(cEl.children, function (ch, i) { paths += curve(P, pt(ch), i === selEl); }); }
  if (selEl >= 0 && cSc.children.length) { var P2 = pt(cEl.children[selEl]); [].forEach.call(cSc.children, function (ch, i) { paths += curve(P2, pt(ch), i === selSc); }); }
  if (selSc >= 0 && cAc.children.length) { var P3 = pt(cSc.children[selSc]); [].forEach.call(cAc.children, function (ch) { paths += curve(P3, pt(ch), false); }); }
  svg.innerHTML = paths;
}
window.addEventListener("resize", layoutTree);

// ---------- تبويبات الفوتر (pz-tabbar) — side-effect: إعادة تخطيط الشجرة ----------
document.querySelector(".tabbar").addEventListener("pz-tab:change", function (e) {
  if (e.detail.tab === "tab-analysis") setTimeout(layoutTree, 30);
});

// ---------- فلاتر: أي تغيير يعيد الجلب ----------
var _resetting = false;   // أثناء زر التحديث منجيبش لكل select على حدة
["fProj", "fCon", "fExt"].forEach(function (id) {
  $(id).addEventListener("change", function () {
    if (id === "fProj") { $("fCon").value = ""; $("fExt").value = ""; }  // تغيير المشروع يصفّر التابعين
    if (_resetting) return;
    fetchReport();
  });
});

// زر إعادة ضبط الفلاتر (↻) — يرجّع التلاتة لوضعهم الأصلي + جلب واحد
$("fReset").addEventListener("click", function () {
  _resetting = true;
  ["fProj", "fCon", "fExt"].forEach(function (id) {
    $(id).value = "";
    $(id).dispatchEvent(new Event("change", { bubbles: true }));  // pz-select يحدّث العرض
  });
  _resetting = false;
  fetchReport();
});

// تصدير: جدول الماتريكس (كل الصفوف حتى المطويّة) — Excel / PDF من المكوّن المشترك
if ($("scExcel")) $("scExcel").addEventListener("click", function () {
  if (window.PZExport) PZExport.xlsx(document.querySelector("table.mx"), { sheet: "مقاولات الباطن", filename: "مقاولات_الباطن" });
});
if ($("scPdf")) $("scPdf").addEventListener("click", function () {
  if (window.PZExport) PZExport.print(document.querySelector("table.mx"), { title: "تقرير مقاولات الباطن — المطابقة بالقيد" });
});
// تصدير جدول متوسط سعر الوحدة (تاب التحليل)
if ($("spExcel")) $("spExcel").addEventListener("click", function () {
  if (window.PZExport) PZExport.xlsx(document.getElementById("priceTable"), { sheet: "متوسط الأسعار", filename: "متوسط_سعر_الوحدة" });
});
if ($("spPdf")) $("spPdf").addEventListener("click", function () {
  if (window.PZExport) PZExport.print(document.getElementById("priceTable"), { title: "متوسط سعر الوحدة — حسب النشاط" });
});
// «البيانات حتى» بقى مكوّن تلقائي (data-pz-datadate) — مفيش init هنا.

fetchReport();   // أول تحميل
