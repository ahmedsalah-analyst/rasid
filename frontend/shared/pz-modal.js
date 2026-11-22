/*
 * pz-modal.js — نظام مودال موحّد.
 *
 * window.pzModal(opts) → { overlay, card, body, close }
 *   opts:
 *     content        Node | string   — المحتوى الداخلي. لو Node موجود في الصفحة
 *                                       بيتنقل للمودال وبيرجع مكانه عند القفل (الـID والـ
 *                                       listeners المربوطة تفضل سليمة).
 *     title          string (HTML)   — لو موجود بيتعمل هيدر فيه العنوان + زر إغلاق.
 *     closable       bool (def true) — يظهر زر (×) ويقفل بالخلفية/ESC.
 *     danger         bool            — نسخة حمرا.
 *     width          number|string   — أقصى عرض للكارت.
 *     cardClass      string          — كلاس إضافي للكارت.
 *     dir            'rtl'|'ltr'     — اتجاه (افتراضي حسب لغة المستخدم).
 *     closeOnBackdrop / closeOnEsc   bool (def true).
 *     onClose        function        — يتنده عند القفل.
 *
 * window.pzConfirm(opts) → Promise<boolean>  (متوافق مع الاستخدام القديم).
 */
(function () {
    if (window.pzModal) return;

    function getLang() {
        var l = localStorage.getItem("pz_lang") || localStorage.getItem("lang")
             || document.documentElement.lang || "en";
        return String(l).toLowerCase().indexOf("ar") === 0 ? "ar" : "en";
    }

    function stash() {
        var s = document.getElementById("pz-modal-stash");
        if (!s) { s = document.createElement("div"); s.id = "pz-modal-stash"; s.style.display = "none"; document.body.appendChild(s); }
        return s;
    }

    window.pzModal = function (opts) {
        opts = opts || {};
        var closable = opts.closable !== false;

        var overlay = document.createElement("div");
        overlay.className = "pz-modal-overlay";
        overlay.dir = opts.dir || (getLang() === "ar" ? "rtl" : "ltr");

        var card = document.createElement("div");
        card.className = "pz-modal-card" + (opts.danger ? " danger" : "") + (opts.cardClass ? " " + opts.cardClass : "");
        card.setAttribute("role", "dialog");
        card.setAttribute("aria-modal", "true");
        if (opts.width) card.style.maxWidth = (typeof opts.width === "number" ? opts.width + "px" : opts.width);

        if (opts.title || closable) {
            var head = document.createElement("div");
            head.className = "pz-modal-head";
            var h = document.createElement("div");
            h.className = "pz-modal-title";
            if (opts.title) h.innerHTML = opts.title;
            head.appendChild(h);
            if (closable) {
                var x = document.createElement("button");
                x.type = "button"; x.className = "pz-modal-close"; x.innerHTML = "&times;";
                x.setAttribute("aria-label", "إغلاق");
                x.addEventListener("click", function () { close(); });
                head.appendChild(x);
            }
            card.appendChild(head);
        }

        var body = document.createElement("div");
        body.className = "pz-modal-body";
        var moved = null, moveParent = null, moveNext = null;
        var c = opts.content;
        if (c != null) {
            if (typeof c === "string") { body.innerHTML = c; }
            else {
                moved = c; moveParent = c.parentNode; moveNext = c.nextSibling;
                if (moved.classList) moved.classList.remove("pz-modal-hidden");
                body.appendChild(moved);
            }
        }
        card.appendChild(body);
        overlay.appendChild(card);
        document.body.appendChild(overlay);
        requestAnimationFrame(function () { overlay.classList.add("show"); });

        var done = false;
        function close() {
            if (done) return; done = true;
            document.removeEventListener("keydown", onKey);
            overlay.classList.remove("show");
            if (moved) {   // رجّع العقدة مكانها الأصلي (أو للـstash)
                if (moveParent) { moveNext ? moveParent.insertBefore(moved, moveNext) : moveParent.appendChild(moved); }
                else { stash().appendChild(moved); }
            }
            setTimeout(function () { overlay.remove(); }, 180);
            if (opts.onClose) opts.onClose();
        }
        function onKey(e) { if (e.key === "Escape" && opts.closeOnEsc !== false) close(); }
        if (opts.closeOnBackdrop !== false)
            overlay.addEventListener("click", function (e) { if (e.target === overlay) close(); });
        document.addEventListener("keydown", onKey);
        setTimeout(function () {
            var f = card.querySelector("input,select,textarea,button:not(.pz-modal-close)");
            if (f) try { f.focus(); } catch (_) {}
        }, 40);

        return { overlay: overlay, card: card, body: body, close: close };
    };

    // ===== pzConfirm فوق pz-modal =====
    var PRESETS = {
        ar: {
            insert: function (t, s) { return "تأكيد إضافة صفوف من «" + s + "» إلى جدول «" + t + "»؟"; },
            update: function (t, s) { return "تأكيد تحديث صفوف جدول «" + t + "» من «" + s + "»؟"; },
            delete: function (t, s) { return "تأكيد حذف صفوف من جدول «" + t + "»؟\nالإجراء ده لا يمكن التراجع عنه."; },
            title_insert: "تأكيد الإضافة", title_update: "تأكيد التحديث", title_delete: "تأكيد الحذف",
            confirm: "تأكيد", cancel: "إلغاء",
        },
        en: {
            insert: function (t, s) { return 'Insert rows from "' + s + '" into "' + t + '"?'; },
            update: function (t, s) { return 'Update rows in "' + t + '" from "' + s + '"?'; },
            delete: function (t, s) { return 'Delete rows from "' + t + '"?\nThis cannot be undone.'; },
            title_insert: "Confirm Insert", title_update: "Confirm Update", title_delete: "Confirm Delete",
            confirm: "Confirm", cancel: "Cancel",
        },
    };

    window.pzConfirm = function (opts) {
        opts = opts || {};
        var lang = getLang(), t = PRESETS[lang];
        var danger = !!opts.danger, title, message;
        if (opts.op && t[opts.op]) {
            danger = (opts.op === "delete");
            title = t["title_" + opts.op];
            message = t[opts.op](opts.table || "", opts.sheet || "");
        } else {
            title = (lang === "ar" ? opts.titleAr : opts.titleEn) || opts.title || "";
            message = (lang === "ar" ? opts.messageAr : opts.messageEn) || opts.message || "";
        }
        var okText = opts.confirmText || t.confirm, cancelText = opts.cancelText || t.cancel;

        return new Promise(function (resolve) {
            var wrap = document.createElement("div");
            var icon = document.createElement("div"); icon.className = "pz-modal-icon"; icon.textContent = danger ? "⚠️" : "❓";
            var ttl = document.createElement("div"); ttl.className = "pz-confirm-title"; ttl.textContent = title;
            var msg = document.createElement("div"); msg.className = "pz-confirm-msg"; msg.textContent = message;
            var act = document.createElement("div"); act.className = "pz-modal-actions";
            var caB = document.createElement("button"); caB.className = "pz-modal-cancel"; caB.textContent = cancelText;
            var okB = document.createElement("button"); okB.className = "pz-modal-ok"; okB.textContent = okText;
            act.appendChild(caB); act.appendChild(okB);
            wrap.appendChild(icon); wrap.appendChild(ttl); wrap.appendChild(msg); wrap.appendChild(act);

            var answered = false;
            var m = pzModal({
                content: wrap, danger: danger, closable: false, cardClass: "pz-confirm", width: 400,
                // القفل بأي طريقة (ESC/خلفية/إلغاء) = false
                onClose: function () { document.removeEventListener("keydown", onKey); if (!answered) { answered = true; resolve(false); } }
            });
            function fin(v) { if (answered) return; answered = true; document.removeEventListener("keydown", onKey); resolve(v); m.close(); }
            function onKey(e) { if (e.key === "Enter") fin(true); }   // ESC بيتولّاه pzModal
            caB.addEventListener("click", function () { fin(false); });
            okB.addEventListener("click", function () { fin(true); });
            document.addEventListener("keydown", onKey);
            setTimeout(function () { okB.focus(); }, 50);
        });
    };
})();
