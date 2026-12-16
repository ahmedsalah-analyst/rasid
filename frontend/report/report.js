// report.js — صفحة التقرير جوّه راصد: بيجيب اسم التقرير ورابطه من السيرفر (حسب صلاحية المستخدم)
// ويعرضه في iframe، مع «ملء الشاشة» و«فتح في تبويب جديد».
(function () {
    var id = location.pathname.split("/").filter(Boolean)[1] || "";
    var en = (function () { try { return localStorage.getItem("pz_lang") === "en"; } catch (e) { return false; } })();
    document.getElementById("rp-newtab-t").textContent = en ? "Open in new tab" : "فتح في تبويب جديد";
    document.getElementById("rp-full-t").textContent = en ? "Full screen" : "ملء الشاشة";
    function msg(text) { var m = document.getElementById("rp-msg"); m.textContent = text; m.hidden = false; }

    fetch("/api/report/" + encodeURIComponent(id)).then(function (r) { return r.json(); }).then(function (d) {
        if (!d.success) { msg(d.message || (en ? "Report not available" : "التقرير مش متاح")); return; }
        var title = en ? (d.title_en || d.title) : d.title;
        document.getElementById("rp-title").textContent = title;
        document.title = title;
        msg(en ? "Loading the report…" : "جاري تحميل التقرير…");
        var fr = document.getElementById("rp-frame");
        fr.addEventListener("load", function () { document.getElementById("rp-msg").hidden = true; }, { once: true });
        fr.src = d.url;
        document.getElementById("rp-newtab").href = d.url;
    }).catch(function () { msg(en ? "Connection error" : "خطأ في الاتصال"); });

    document.getElementById("rp-full").addEventListener("click", function () {
        var box = document.getElementById("rp-box");
        var req = box.requestFullscreen || box.webkitRequestFullscreen;
        if (req) req.call(box).catch(function () {});
    });
})();
