// reconcile/index.js — شاشة مطابقة القيود (pvt_بالقيد) + فلاتر أعمدة زي الإكسل
(function () {
  "use strict";
  // (حماية CSRF في /shared/csrf.js — بيتحمّل في index.html قبل الملف ده)

  var $ = function (id) { return document.getElementById(id); };

  var COLS = ["رقم القيد", "كود المشروع", "الحالة", "مدين_المركز", "دائن_المركز",
              "صافي_المركز", "إجمالي_التحليل", "الفرق"];
  var MONEY = { "مدين_المركز": 1, "دائن_المركز": 1, "صافي_المركز": 1, "إجمالي_التحليل": 1, "الفرق": 1 };
  var _money = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
  var THR = 10;

  var state = { search: "", sort: { col: "الفرق", dir: "desc" },
                page: 1, pageSize: 100, filters: {}, meta: { projects: [], statuses: [] },
                canEdit: false };

  // ── الثيم ──
  if (window.pzTheme) pzTheme.wire("themeToggleBtn");

  function loading(on) { var o = $("rcLoading"); if (o) o.classList.toggle("hidden", !on); }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
    return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  function cellText(col, v) {
    if (col === "رقم القيد") return String(Math.round(Number(v) || 0));
    if (MONEY[col]) return _money.format(Number(v) || 0);
    return esc(v);
  }

  // ── تحميل قيم الفلاتر + العدّادات + آخر تحديث ──
  function loadMeta() {
    return fetch("/api/reconcile/meta").then(function (r) { return r.json(); }).then(function (d) {
      if (!d || !d.success) { throw new Error(d && d.message ? d.message : "meta"); }
      THR = d.red_threshold || 10; $("rcThr").textContent = THR;
      $("rcAt").textContent = d.at ? d.at.replace("T", " ") : "—";
      $("rcDataDate").textContent = d.data_date || "—";
      $("rcTotal").textContent = d.total;
      $("rcRed").textContent = d.red_total;
      state.meta.projects = d.projects || [];
      state.meta.statuses = d.statuses || [];
      state.canEdit = !!d.can_edit;
    });
  }

  // ── خلية الملاحظات: أيقونة واحدة. النص مخفي، يظهر ببالون عند hover ──
  //   فيه ملاحظة → أيقونة تعليق (hover=إظهار، click=تعديل للمحرّر).
  //   مفيش ملاحظة → (+) باهت للمحرّر فقط، ولا شيء للعارض.
  function noteCellInner(has) {
    if (has)
      return '<button type="button" class="rc-note-btn has-note" aria-label="عرض/تعديل الملاحظة">'
           + '<i class="fa-solid fa-comment-dots"></i></button>';
    if (state.canEdit)
      return '<button type="button" class="rc-note-btn add" title="إضافة ملاحظة">'
           + '<i class="fa-solid fa-plus"></i></button>';
    return "";
  }
  function noteCell(r) {
    return '<td class="rc-note">' + noteCellInner((r["ملاحظة"] || "") !== "") + "</td>";
  }

  // ── تحويل فلاتر الأعمدة لجسم الطلب ──
  function body() {
    var f = state.filters, numFilters = {};
    Object.keys(f).forEach(function (col) {
      if (f[col] && f[col].type === "num") numFilters[col] = { op: f[col].op, v1: f[col].v1, v2: f[col].v2 };
    });
    return {
      projects: (f["كود المشروع"] && f["كود المشروع"].values) || [],
      statuses: (f["الحالة"] && f["الحالة"].values) || [],
      color: (f["الفرق"] && f["الفرق"].check) ? "red" : "all",   // "الأحمر فقط" من داخل popover الفرق
      search: state.search, numFilters: numFilters,
      sort: state.sort, page: state.page, pageSize: state.pageSize,
    };
  }

  function query() {
    loading(true);
    return pzPostJSON("/api/reconcile/query", body()).then(function (r) { return r.json(); }).then(function (d) {
      loading(false);
      if (!d || !d.success) { render([]); $("rcEmpty").textContent = (d && d.message) || "تعذّر التحميل"; return; }
      render(d.rows || [], d);
    }).catch(function () { loading(false); render([]); $("rcEmpty").textContent = "خطأ اتصال"; });
  }

  function render(rows, d) {
    $("rcBody").innerHTML = rows.map(function (r) {
      var qd = String(Math.round(Number(r["رقم القيد"]) || 0));
      var cells = COLS.map(function (c) {
        var cls = MONEY[c] ? " class=\"num" + (c === "الفرق" && r.red ? " diff-red" : "") + "\"" : "";
        return "<td" + cls + ">" + cellText(c, r[c]) + "</td>";
      }).join("");
      return "<tr data-qayd=\"" + esc(qd) + "\" data-proj=\"" + esc(r["كود المشروع"])
        + "\" data-note=\"" + encodeURIComponent(r["ملاحظة"] || "") + "\">"
        + cells + noteCell(r) + "</tr>";
    }).join("");
    if (rows.length) $("rcEmpty").textContent = "مفيش نتائج";
    $("rcEmpty").classList.toggle("hidden", rows.length > 0);
    var total = d ? d.total : 0, size = d ? d.page_size : state.pageSize, page = d ? d.page : 1;
    var pages = Math.max(1, Math.ceil(total / size));
    $("rcPage").textContent = page; $("rcPages").textContent = pages;
    $("rcPrev").disabled = page <= 1; $("rcNext").disabled = page >= pages;
    if (d && d.at) $("rcAt").textContent = d.at.replace("T", " ");
    markSort();
  }

  function markSort() {
    document.querySelectorAll("#rcTable th.sortable").forEach(function (th) {
      var old = th.querySelector(".rc-sort"); if (old) old.remove();
      if (th.getAttribute("data-col") === state.sort.col) {
        var s = document.createElement("span"); s.className = "rc-sort";
        s.textContent = state.sort.dir === "desc" ? " ▼" : " ▲";
        th.querySelector(".th-lbl").appendChild(s);
      }
    });
  }

  // ── بالون إظهار الملاحظة عند hover ──
  var _bubble = null;
  function bubbleEl() {
    if (!_bubble) { _bubble = document.createElement("div"); _bubble.className = "rc-note-bubble"; _bubble.hidden = true; document.body.appendChild(_bubble); }
    return _bubble;
  }
  function hideBubble() { if (_bubble) _bubble.hidden = true; }
  function trNote(tr) { try { return decodeURIComponent(tr.getAttribute("data-note") || ""); } catch (_) { return ""; } }

  $("rcBody").addEventListener("mouseover", function (e) {
    var b = e.target.closest ? e.target.closest(".rc-note-btn.has-note") : null;
    if (!b) return;
    var tr = b.closest("tr"); var note = tr ? trNote(tr) : "";
    if (!note) return;
    var bb = bubbleEl(); bb.textContent = note; bb.hidden = false;
    var r = b.getBoundingClientRect();
    bb.style.top = (r.bottom + 6) + "px"; bb.style.left = r.left + "px";
    requestAnimationFrame(function () {
      var w = bb.offsetWidth, L = r.left;
      if (L + w > window.innerWidth - 8) bb.style.left = Math.max(8, window.innerWidth - 8 - w) + "px";
    });
  });
  $("rcBody").addEventListener("mouseout", function (e) {
    if (e.target.closest && e.target.closest(".rc-note-btn.has-note")) hideBubble();
  });

  // ── تعديل الملاحظات (مودال لكل صف) — admin/editor فقط ──
  $("rcBody").addEventListener("click", function (e) {
    var btn = e.target.closest ? e.target.closest(".rc-note-btn") : null;
    if (!btn || !state.canEdit) return;
    hideBubble();
    var tr = btn.closest("tr"); if (tr) openNoteEditor(tr);
  });

  function openNoteEditor(tr) {
    var qayd = tr.getAttribute("data-qayd"), proj = tr.getAttribute("data-proj");
    var cur = ""; try { cur = decodeURIComponent(tr.getAttribute("data-note") || ""); } catch (_) {}
    var wrap = document.createElement("div");
    wrap.className = "rc-note-edit";
    wrap.innerHTML =
      '<label class="rc-note-lbl">قيد <b>' + esc(qayd) + '</b> · مشروع <b>' + esc(proj) + '</b></label>'
      + '<textarea class="rc-note-area" rows="6" maxlength="5000" placeholder="اكتب سبب اختلاف القيد أو أي ملاحظة…"></textarea>'
      + '<div class="rc-note-actions">'
      + '<button type="button" class="pz-btn ghost sm" data-act="cancel">إلغاء</button>'
      + '<button type="button" class="pz-btn sm" data-act="save">حفظ</button></div>';
    var ta = wrap.querySelector(".rc-note-area"); ta.value = cur;
    var m = pzModal({ title: "ملاحظة القيد", content: wrap, width: 520 });
    wrap.querySelector('[data-act="cancel"]').addEventListener("click", function () { m.close(); });
    wrap.querySelector('[data-act="save"]').addEventListener("click", function () {
      var note = ta.value.trim(), saveBtn = this;
      saveBtn.disabled = true; saveBtn.textContent = "جارٍ الحفظ…";
      pzPostJSON("/api/reconcile/note", { qayd: Number(qayd), project: Number(proj), note: note })
        .then(function (r) { return r.json(); })
        .then(function (d) {
          if (!d || !d.success) throw new Error(d && d.message ? d.message : "save");
          tr.setAttribute("data-note", encodeURIComponent(note));
          var cell = tr.querySelector(".rc-note");
          if (cell) cell.innerHTML = noteCellInner(note !== "");
          hideBubble();
          m.close();
        })
        .catch(function (err) {
          saveBtn.disabled = false; saveBtn.textContent = "حفظ";
          alert((err && err.message) || "تعذّر حفظ الملاحظة");
        });
    });
  }

  function reload() { state.page = 1; query(); }

  // ── فلاتر الأعمدة: من pz-table الموحّد (data-colfilter="manual") ──
  var rcTable = $("rcTable");
  // مصدر قيم الـchecklist (المشروع/الحالة من الميتا؛ باقي الأعمدة رقمية)
  rcTable.pzColValues = function (col) {
    if (col === "كود المشروع") return state.meta.projects;
    if (col === "الحالة") return state.meta.statuses;
    return [];
  };
  // أي تغيير في فلاتر الأعمدة → حدّث الحالة واعمل query على السيرفر
  rcTable.addEventListener("pz-colfilter:change", function (e) {
    state.filters = e.detail.filters || {};
    reload();
  });

  // ── فرز بالضغط على اسم العمود ──
  document.querySelectorAll("#rcTable th.sortable .th-lbl").forEach(function (lbl) {
    lbl.addEventListener("click", function () {
      var th = lbl.closest("th"), col = th.getAttribute("data-col");
      if (state.sort.col === col) state.sort.dir = state.sort.dir === "desc" ? "asc" : "desc";
      else { state.sort.col = col; state.sort.dir = th.classList.contains("num") ? "desc" : "asc"; }
      reload();
    });
  });

  // ── فلاتر الهيدر العامة ──
  var _t;
  $("fSearch").addEventListener("input", function () {
    var v = this.value; clearTimeout(_t);
    _t = setTimeout(function () { state.search = v; reload(); }, 300);
  });
  $("fClearAll").addEventListener("click", function () {
    if (window.PZTable && PZTable.clearFilters) PZTable.clearFilters(rcTable);
    else { state.filters = {}; reload(); }
  });

  // ── الترقيم ──
  $("rcPrev").addEventListener("click", function () { if (state.page > 1) { state.page--; query(); } });
  $("rcNext").addEventListener("click", function () { state.page++; query(); });
  $("rcSize").addEventListener("change", function () { state.pageSize = Number(this.value) || 100; reload(); });

  // ── تحديث يدوي ──
  $("fRefresh").addEventListener("click", function () {
    loading(true);
    pzPostJSON("/api/reconcile/refresh", {})
      .then(function () { return new Promise(function (res) { setTimeout(res, 1000); }); })
      .then(function () { return loadMeta(); })
      .then(function () { return query(); })
      .catch(function () { loading(false); });
  });

  // ── تصدير Excel (كل الصفوف المفلترة من السيرفر) ──
  $("fExcel").addEventListener("click", function () {
    loading(true);
    pzPostJSON("/api/reconcile/export", body()).then(function (r) {
      if (!r.ok) throw new Error("export");
      var dn = r.headers.get("Content-Disposition") || "";
      var m = dn.match(/filename\*=UTF-8''([^;]+)/);
      var name = m ? decodeURIComponent(m[1]) : "reconcile.xlsx";
      return r.blob().then(function (b) { return { b: b, name: name }; });
    }).then(function (o) {
      loading(false);
      var u = URL.createObjectURL(o.b);
      var a = document.createElement("a"); a.href = u; a.download = o.name;
      document.body.appendChild(a); a.click(); a.remove();
      setTimeout(function () { URL.revokeObjectURL(u); }, 1000);
    }).catch(function () { loading(false); });
  });

  // ── PDF: يجيب كل الصفوف المفلترة، يبني نسخة نضيفة، ويطبع ──
  var PLBL = { "مدين_المركز": "مدين المركز", "دائن_المركز": "دائن المركز", "صافي_المركز": "صافي المركز", "إجمالي_التحليل": "إجمالي التحليل" };
  function buildPrint(rows, total) {
    var thead = "<tr>" + COLS.map(function (c) { return "<th>" + esc(PLBL[c] || c) + "</th>"; }).join("")
      + "<th>ملاحظات</th></tr>";
    var tb = rows.map(function (r) {
      return "<tr>" + COLS.map(function (c) {
        var cls = MONEY[c] ? ("num" + (c === "الفرق" && r.red ? " red" : "")) : "";
        return '<td class="' + cls + '">' + cellText(c, r[c]) + "</td>";
      }).join("") + '<td class="rc-note-print">' + esc(r["ملاحظة"] || "") + "</td></tr>";
    }).join("");
    var when = window.PZFmt ? PZFmt.dateTime(new Date()) : new Date().toLocaleString("ar-EG");
    $("pz-print").innerHTML = "<h2>مطابقة القيود</h2>" +
      '<div class="sub">مركز التكلفة ↔ التحليل النهائي · ' + total + " قيد · " + when + "</div>" +
      "<table><thead>" + thead + "</thead><tbody>" + tb + "</tbody></table>";
  }
  $("fPdf").addEventListener("click", function () {
    loading(true);
    var b = body(); b.page = 1; b.pageSize = 100000;   // كل الصفوف المفلترة
    pzPostJSON("/api/reconcile/query", b).then(function (r) { return r.json(); }).then(function (d) {
      loading(false);
      if (!d || !d.success) return;
      buildPrint(d.rows || [], d.total);
      $("pz-print").hidden = false;
      window.print();
    }).catch(function () { loading(false); });
  });
  window.addEventListener("afterprint", function () {
    var p = $("pz-print"); if (p) { p.hidden = true; p.innerHTML = ""; }
  });

  // ── الإقلاع ──
  loadMeta().then(query).catch(function () {
    loading(false); $("rcEmpty").classList.remove("hidden");
    $("rcEmpty").textContent = "تعذّر تحميل المطابقة";
  });
})();
