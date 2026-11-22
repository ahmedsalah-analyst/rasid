/* pz-export : تصدير موحّد لأي جدول pz-table.
   PZExport.xlsx(table, {sheet, filename})  → يبني ملف .xlsx من السيرفر وينزّله.
   PZExport.print(table, {title, sub})       → نسخة نضيفة للطباعة/PDF.
   بيقرا كل صفوف الـtbody (حتى المخفية) + يكشف الأعمدة الرقمية تلقائيًا. */
(function () {
  "use strict";
  function csrf() { var m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/); return m ? decodeURIComponent(m[1]) : ""; }
  function numParse(s) {
    var t = String(s).replace(/,/g, "").replace("%", "").replace(/[^\d.\-]/g, "");
    var n = parseFloat(t);
    return (t !== "" && !isNaN(n) && /^-?\d*\.?\d+$/.test(t)) ? n : null;
  }
  function esc(s) { return String(s == null ? "" : s).replace(/[&<>]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]; }); }

  function readTable(table) {
    var skipCk = table.hasAttribute("data-checkbox");
    var headThs = [].slice.call(table.querySelectorAll("thead th")).filter(function (th) { return !th.querySelector(".pz-ck-all"); });
    var headers = headThs.map(function (th) { var l = th.querySelector(".th-lbl"); return (l ? l.textContent : th.textContent).replace(/[▲▼▸►◄]/g, "").trim(); });
    var trs = [].slice.call(table.querySelectorAll("tbody tr")).filter(function (tr) { return !tr.classList.contains("pz-empty"); });
    var matrix = trs.map(function (tr) {
      var tds = [].slice.call(tr.children); if (skipCk) tds = tds.slice(1);
      return tds.map(function (td) { return td.textContent.trim(); });
    });
    var numCol = headers.map(function (_, i) {
      var any = false;
      for (var r = 0; r < matrix.length; r++) { var v = matrix[r][i]; if (v === "" || v == null) continue; any = true; if (numParse(v) === null) return false; }
      return any;
    });
    var columns = headers.map(function (h, i) { return { label: h, num: numCol[i] }; });
    var rows = matrix.map(function (row) { return row.map(function (v, i) { return numCol[i] ? (numParse(v) === null ? "" : numParse(v)) : v; }); });
    return { columns: columns, rows: rows };
  }

  function download(blob, name) {
    var u = URL.createObjectURL(blob);
    var a = document.createElement("a"); a.href = u; a.download = name;
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(u); }, 1000);
  }

  // يبعت بيانات الجداول للسيرفر يبني الـ.xlsx، وينزّل الملف
  function postXlsx(payload, filename) {
    return fetch("/api/export/xlsx", {
      method: "POST", headers: { "Content-Type": "application/json", "X-CSRF-Token": csrf() },
      body: JSON.stringify(payload),
    }).then(function (r) { if (!r.ok) throw new Error("export"); return r.blob(); })
      .then(function (b) { download(b, (filename || "export") + ".xlsx"); });
  }

  // حاوية الطباعة #pz-print (بتتعمل مرة واحدة)
  function printHost() {
    var host = document.getElementById("pz-print");
    if (!host) { host = document.createElement("div"); host.id = "pz-print"; host.className = "pz-print"; document.body.appendChild(host); }
    return host;
  }

  // جدول HTML نضيف للطباعة من ناتج readTable (الأرقام بفاصلة الآلاف + منزلتين)
  function tableHtml(d) {
    var thead = "<tr>" + d.columns.map(function (c) { return "<th>" + esc(c.label) + "</th>"; }).join("") + "</tr>";
    var tb = d.rows.map(function (row) {
      return "<tr>" + row.map(function (v, i) {
        var num = d.columns[i].num;
        var txt = (num && typeof v === "number") ? v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }) : v;
        return '<td class="' + (num ? "num" : "") + '">' + esc(txt) + "</td>";
      }).join("") + "</tr>";
    }).join("");
    return "<table><thead>" + thead + "</thead><tbody>" + tb + "</tbody></table>";
  }

  window.PZExport = {
    xlsx: function (table, opts) {
      opts = opts || {}; var d = readTable(table);
      return postXlsx({ columns: d.columns, rows: d.rows, sheet: opts.sheet || "تقرير", filename: opts.filename || "export" }, opts.filename);
    },
    // تصدير عدة جداول في ملف Excel واحد (ورقة لكل جدول)
    // specs = [{table, sheet}, ...]
    xlsxSheets: function (specs, opts) {
      opts = opts || {};
      var sheets = (specs || []).filter(function (s) { return s && s.table; }).map(function (s) {
        var d = readTable(s.table);
        return { sheet: s.sheet || "ورقة", columns: d.columns, rows: d.rows };
      });
      return postXlsx({ sheets: sheets, filename: opts.filename || "export" }, opts.filename);
    },
    // طباعة/PDF لعدة جداول في صفحة واحدة (كل جدول بعنوان فرعي)
    // specs = [{table, title}, ...]
    printTables: function (specs, opts) {
      opts = opts || {};
      var host = printHost();
      var parts = (specs || []).filter(function (s) { return s && s.table; }).map(function (s) {
        return (s.title ? '<div class="sub">' + esc(s.title) + "</div>" : "") + tableHtml(readTable(s.table));
      }).join("");
      host.innerHTML = "<h2>" + esc(opts.title || "تقرير") + "</h2>" + parts;
      host.hidden = false; window.print();
    },
    print: function (table, opts) {
      opts = opts || {}; var d = readTable(table);
      var host = printHost();
      host.innerHTML = "<h2>" + esc(opts.title || "تقرير") + "</h2>" +
        (opts.sub ? '<div class="sub">' + esc(opts.sub) + "</div>" : "") + tableHtml(d);
      host.hidden = false; window.print();
    },
    // مؤشر «البيانات حتى»: يجيب أكبر تاريخ فعلي للتقرير ويحطّه في عنصر
    dataDate: function (reportKey, el) {
      return fetch("/api/data-date?report=" + encodeURIComponent(reportKey))
        .then(function (r) { return r.json(); })
        .then(function (d) {
          var e = (typeof el === "string") ? document.getElementById(el) : el;
          if (e) e.textContent = (d && d.date) ? d.date : "—";
        }).catch(function () {});
    },
  };

  // مكوّن «البيانات حتى» التلقائي — <span data-pz-datadate="cost|subcontract|reconcile|customer"></span>
  // يبني الأيقونة + الليبل + يجيب التاريخ. صفر markup/init متكرّر في الصفحات.
  function initDataDates(root) {
    (root || document).querySelectorAll("[data-pz-datadate]").forEach(function (el) {
      if (el.__pzdd) return; el.__pzdd = 1;
      var key = el.getAttribute("data-pz-datadate");
      el.innerHTML = '<i class="fa-solid fa-calendar-check"></i> البيانات حتى: <b>—</b>';
      var b = el.querySelector("b");
      fetch("/api/data-date?report=" + encodeURIComponent(key))
        .then(function (r) { return r.json(); })
        .then(function (d) { if (b) b.textContent = (d && d.date) ? d.date : "—"; })
        .catch(function () {});
    });
  }
  window.PZExport.initDataDates = initDataDates;
  if (document.readyState !== "loading") initDataDates();
  else document.addEventListener("DOMContentLoaded", function () { initDataDates(); });

  window.addEventListener("afterprint", function () { var h = document.getElementById("pz-print"); if (h) { h.hidden = true; h.innerHTML = ""; } });
})();
