/*
 * session.js — مؤقّت خمول الجلسة (idle timeout) مع تنبيه قبل الخروج التلقائي.
 *   - أي تفاعل بيحدّث آخر نشاط في localStorage "pz_activity" — بيشتغل في كل الصفحات
 *     والإطارات (نفس الأصل)، فالنشاط جوّه التقرير/إدخال البيانات بيتحسب.
 *   - العدّاد بيشتغل في الصفحة الرئيسية (top window) بس، ولمّا يكون المستخدم مسجّل دخول:
 *     قبل الانتهاء بدقيقتين يظهر تنبيه، ولو فضل خامل يسجّل خروج تلقائي.
 */
(function () {
    var KEY = "pz_activity";
    var IDLE_MS = 30 * 60 * 1000;   // أقصى خمول: 30 دقيقة
    var WARN_MS = 2 * 60 * 1000;    // التنبيه: قبلها بدقيقتين
    var now = function () { return Date.now(); };
    var last = function () { return parseInt(localStorage.getItem(KEY) || "0", 10) || now(); };

    // ── نبضة النشاط (throttled) — تشتغل في كل الصفحات والإطارات ──
    var lastPing = 0, lastServerPing = 0;
    function ping() {
        var t = now();
        if (t - lastPing > 5000) { lastPing = t; localStorage.setItem(KEY, String(t)); }
        // نبضة للسيرفر كل 5 دقايق وقت النشاط الحقيقي — تحدّث last_seen فما يطردش
        // المستخدم النشِط اللي بيقرا من غير ما يعمل أي طلب API
        if (t - lastServerPing > 5 * 60 * 1000) {
            lastServerPing = t;
            try { fetch("/api/heartbeat", { method: "POST" }); } catch (e) {}
        }
    }
    ["mousemove", "mousedown", "keydown", "touchstart", "scroll", "click"].forEach(function (ev) {
        window.addEventListener(ev, ping, { passive: true });
    });
    ping();

    // ── العدّاد + التنبيه: في الصفحة العليا بس (مش جوّه iframe) ──
    if (window.top !== window.self) return;

    var modal = null, countEl = null;
    function build() {
        modal = document.createElement("div");
        modal.id = "pz-session-modal";
        modal.style.cssText = "position:fixed;inset:0;z-index:99999;display:none;align-items:center;" +
            "justify-content:center;background:rgba(0,0,0,0.55);font-family:'Poppins','IBM Plex Sans Arabic',sans-serif;";
        modal.innerHTML =
            '<div style="background:#12141f;color:#e6e7f0;border:1px solid rgba(255,255,255,0.15);' +
            'border-radius:14px;padding:24px 26px;max-width:340px;text-align:center;' +
            'box-shadow:0 20px 50px rgba(0,0,0,0.5);">' +
            '<div style="font-size:1.6rem;margin-bottom:8px;">⏳</div>' +
            '<h3 style="font-size:1rem;margin-bottom:8px;">الجلسة على وشك الانتهاء</h3>' +
            '<p style="font-size:0.85rem;color:#aeb2c8;line-height:1.7;">هيتم تسجيل خروجك تلقائيًا خلال ' +
            '<b id="pz-session-count">120</b> ثانية لعدم النشاط.</p>' +
            '<button id="pz-session-stay" style="margin-top:14px;padding:9px 24px;border:none;' +
            'border-radius:20px;background:#00d2ff;color:#00131a;font-weight:600;cursor:pointer;">أكمل جلستي</button>' +
            '</div>';
        document.body.appendChild(modal);
        countEl = modal.querySelector("#pz-session-count");
        modal.querySelector("#pz-session-stay").addEventListener("click", function () {
            localStorage.setItem(KEY, String(now())); hide();
        });
    }
    function show() { if (!modal) build(); modal.style.display = "flex"; }
    function hide() { if (modal) modal.style.display = "none"; }

    function logout() {
        try { fetch("/api/logout", { method: "POST" }); } catch (e) {}
        setTimeout(function () { location.href = "/"; }, 150);
    }

    function tick() {
        // بس لو المستخدم مسجّل دخول (الـ workspace ظاهر) — مفيش تنبيه على صفحة اللوجين
        var ws = document.getElementById("workspace-section");
        var authed = ws && !ws.classList.contains("hidden");
        if (!authed) { hide(); return; }

        var idle = now() - last();
        if (idle >= IDLE_MS) { hide(); logout(); return; }
        if (idle >= IDLE_MS - WARN_MS) {
            show();
            if (countEl) countEl.textContent = Math.ceil((IDLE_MS - idle) / 1000);
        } else {
            hide();
        }
    }

    // المعفيون (الأدمن + idle_exempt) مايتطردوش بالخمول — نوقف العدّاد لهم
    document.addEventListener("DOMContentLoaded", function () {
        fetch("/api/me").then(function (r) { return r.ok ? r.json() : null; }).then(function (d) {
            if (d && d.logged_in && d.idle_exempt) return;   // معفى → مفيش مؤقّت خمول
            setInterval(tick, 5000);
        }).catch(function () { setInterval(tick, 5000); });
    });
})();
