/*
 * pz-toast.js — توست موحّد لكل الصفحات.
 *   window.pzToast(msg, type)  — type: ok | info | warn | err  (الافتراضي info)
 *   بيقبل أسماء قديمة: success→ok, error/danger→err, warning→warn, dim→info.
 *   مكدّس فوق-يمين، بيختفي لوحده، وبيتسجّل في الجرس (pzMsg) بمفرداته (ok/info/warning/error).
 */
(function () {
    if (window.pzToast) return;
    var CAP = 5, LIFE = 3500;
    var NORM = { ok: "ok", success: "ok", info: "info", dim: "info",
                 warn: "warn", warning: "warn", err: "err", error: "err", danger: "err" };
    var BELL = { ok: "ok", info: "info", warn: "warning", err: "error" };

    function container() {
        var c = document.getElementById("pz-toast-container");
        if (!c) { c = document.createElement("div"); c.id = "pz-toast-container"; document.body.appendChild(c); }
        return c;
    }

    window.pzToast = function (msg, type) {
        if (!msg) return;
        var t = NORM[String(type || "").toLowerCase()] || "info";
        if (window.pzMsg) { try { pzMsg.push(msg, BELL[t]); } catch (e) {} }   // سجّل في الجرس

        var c = container();
        while (c.children.length >= CAP) c.removeChild(c.firstElementChild);   // سقف العدد
        var el = document.createElement("div");
        el.className = "pz-toast pz-toast-" + t;
        el.textContent = msg;
        c.appendChild(el);
        requestAnimationFrame(function () { el.classList.add("show"); });
        setTimeout(function () {
            el.classList.remove("show");
            setTimeout(function () { el.remove(); }, 350);
        }, LIFE);
        return el;
    };
})();
