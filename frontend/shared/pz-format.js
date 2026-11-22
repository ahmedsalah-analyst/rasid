/* pz-format.js — تنسيق التواريخ الموحّد لكل الموقع (global، مش module).
   العرض دايمًا يوم/شهر/سنة (dd/mm/yyyy) بأرقام إنجليزي.
   يهضم: ISO string / Date / رقم serial بتاع Excel / "YYYY-MM-DD HH:MM".
   window.PZFmt:
     .date(v)      -> "dd/mm/yyyy"           (تاريخ بحت)
     .dateTime(v)  -> "dd/mm/yyyy HH:MM"      (تاريخ + وقت للـtimestamp)
     .toISO(v)     -> "YYYY-MM-DD"            (للحفظ/الفرز، أو null)
     .parse(v)     -> Date | null            (يفهم dd/mm/yyyy كمان) */
(function () {
  var PLACEHOLDER = "—";

  // serial تاريخ إكسل (يوم 1 = 1899-12-31، مع خطأ 1900 المعروف)
  function excelSerialToDate(n) { return new Date(Math.round((n - 25569) * 86400000)); }

  // يحوّل أي مدخل لـ Date صالح أو null (بلا لبس: dd/mm/yyyy تتقري يوم/شهر/سنة)
  function toDate(v) {
    if (v == null || v === "" || v === "-" || v === PLACEHOLDER) return null;
    if (v instanceof Date) return isNaN(v.getTime()) ? null : v;
    if (typeof v === "number") {
      var d0 = excelSerialToDate(v);
      return isNaN(d0.getTime()) ? null : d0;
    }
    var s = String(v).trim();
    // dd/mm/yyyy أو dd-mm-yyyy (بدون لبس — الأول يوم دايمًا)
    var m = s.match(/^(\d{1,2})[\/\-](\d{1,2})[\/\-](\d{4})$/);
    if (m) {
      var d1 = new Date(+m[3], +m[2] - 1, +m[1]);
      return isNaN(d1.getTime()) ? null : d1;
    }
    // ISO أو "YYYY-MM-DD HH:MM[:SS]" — نخلي المسافة T عشان Safari
    var d2 = new Date(s.replace(" ", "T"));
    if (!isNaN(d2.getTime())) return d2;
    var d3 = new Date(s);
    return isNaN(d3.getTime()) ? null : d3;
  }

  function pad(n) { return String(n).padStart(2, "0"); }

  function date(v) {
    var d = toDate(v);
    if (!d) return (v == null || v === "") ? PLACEHOLDER : String(v);
    return pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + "/" + d.getFullYear();
  }

  function dateTime(v) {
    var d = toDate(v);
    if (!d) return (v == null || v === "") ? PLACEHOLDER : String(v);
    return pad(d.getDate()) + "/" + pad(d.getMonth() + 1) + "/" + d.getFullYear()
         + " " + pad(d.getHours()) + ":" + pad(d.getMinutes());
  }

  // ISO محلّي (مش UTC) — عشان input[type=date] والفرز الكرونولوجي
  function toISO(v) {
    var d = toDate(v);
    if (!d) return null;
    return d.getFullYear() + "-" + pad(d.getMonth() + 1) + "-" + pad(d.getDate());
  }

  window.PZFmt = { date: date, dateTime: dateTime, toISO: toISO, parse: toDate, PLACEHOLDER: PLACEHOLDER };
})();
