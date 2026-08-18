/*
 * confirm-modal.js — نافذة تأكيد مخصّصة بستايل الموقع بدل رسالة المتصفح (confirm()).
 * component مستقل: بيحقن الـ CSS بتاعه، وبيوفّر window.pzConfirm(opts) اللي بيرجّع
 * Promise<boolean> (true = المستخدم أكّد، false = ألغى).
 *
 * اللغة: بتتبع تفضيل المستخدم (pz_lang من صفحة الدخول، وإلا lang من الداشبورد،
 * وإلا لغة الصفحة نفسها).
 *
 * الاستخدام:
 *   const ok = await pzConfirm({ op: 'delete', table: 'مركز التكلفة', sheet: 'Sheet1' });
 *   const ok = await pzConfirm({ danger: true, titleAr:'حذف', titleEn:'Delete',
 *                                messageAr:'...', messageEn:'...' });
 */
(function () {
    if (window.pzConfirm) return;  // متتحقنش مرتين

    function getLang() {
        var l = localStorage.getItem("pz_lang") || localStorage.getItem("lang")
             || document.documentElement.lang || "en";
        return String(l).toLowerCase().indexOf("ar") === 0 ? "ar" : "en";
    }

    // رسائل جاهزة لعمليات Cost Entry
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

    function injectStyles() {
        if (document.getElementById("pz-confirm-styles")) return;
        var css = ""
            + ".pz-confirm-overlay{position:fixed;inset:0;background:rgba(15,23,42,.55);"
            + "display:flex;align-items:center;justify-content:center;z-index:3000;padding:20px;"
            + "opacity:0;transition:opacity .18s ease;}"
            + ".pz-confirm-overlay.show{opacity:1;}"
            + ".pz-confirm-card{background:var(--bg-card,#fff);color:var(--text-main,#1e293b);"
            + "border-radius:14px;box-shadow:var(--shadow-lg,0 12px 30px rgba(0,0,0,.25));"
            + "width:100%;max-width:400px;padding:24px 24px 20px;font-family:'Tajawal','Segoe UI',sans-serif;"
            + "transform:translateY(8px) scale(.98);transition:transform .18s ease;}"
            + ".pz-confirm-overlay.show .pz-confirm-card{transform:none;}"
            + ".pz-confirm-icon{width:44px;height:44px;border-radius:50%;display:flex;align-items:center;"
            + "justify-content:center;font-size:1.3rem;margin-bottom:14px;"
            + "background:rgba(7,66,55,.1);color:var(--primary-green,#074237);}"
            + ".pz-confirm-card.danger .pz-confirm-icon{background:rgba(239,68,68,.12);color:var(--danger-color,#ef4444);}"
            + ".pz-confirm-title{font-size:1.05rem;font-weight:800;margin-bottom:8px;}"
            + ".pz-confirm-msg{font-size:.92rem;line-height:1.65;color:var(--text-muted,#64748b);"
            + "white-space:pre-line;margin-bottom:20px;}"
            + ".pz-confirm-actions{display:flex;gap:10px;}"
            + ".pz-confirm-actions button{flex:1;padding:11px;border-radius:9px;font-family:inherit;"
            + "font-size:.9rem;font-weight:700;cursor:pointer;border:1px solid transparent;transition:filter .15s,background .15s;}"
            + ".pz-confirm-cancel{background:transparent;border-color:var(--border-color,#e2e8f0)!important;"
            + "color:var(--text-main,#334155);}"
            + ".pz-confirm-cancel:hover{background:var(--bg-body,#f1f5f9);}"
            + ".pz-confirm-ok{background:var(--primary-green,#074237);color:#fff;}"
            + ".pz-confirm-card.danger .pz-confirm-ok{background:var(--danger-color,#ef4444);}"
            + ".pz-confirm-ok:hover{filter:brightness(1.08);}";
        var el = document.createElement("style");
        el.id = "pz-confirm-styles";
        el.textContent = css;
        document.head.appendChild(el);
    }

    window.pzConfirm = function (opts) {
        opts = opts || {};
        injectStyles();
        var lang = getLang();
        var t = PRESETS[lang];

        var danger = !!opts.danger;
        var title, message;

        if (opts.op && t[opts.op]) {
            danger = (opts.op === "delete");
            title = t["title_" + opts.op];
            message = t[opts.op](opts.table || "", opts.sheet || "");
        } else {
            title = (lang === "ar" ? opts.titleAr : opts.titleEn) || opts.title || "";
            message = (lang === "ar" ? opts.messageAr : opts.messageEn) || opts.message || "";
        }
        var okText = opts.confirmText || t.confirm;
        var cancelText = opts.cancelText || t.cancel;

        return new Promise(function (resolve) {
            var overlay = document.createElement("div");
            overlay.className = "pz-confirm-overlay";
            overlay.dir = (lang === "ar") ? "rtl" : "ltr";

            var card = document.createElement("div");
            card.className = "pz-confirm-card" + (danger ? " danger" : "");
            card.setAttribute("role", "alertdialog");
            card.setAttribute("aria-modal", "true");

            var icon = document.createElement("div");
            icon.className = "pz-confirm-icon";
            icon.textContent = danger ? "⚠️" : "❓";

            var titleEl = document.createElement("div");
            titleEl.className = "pz-confirm-title";
            titleEl.textContent = title;

            var msgEl = document.createElement("div");
            msgEl.className = "pz-confirm-msg";
            msgEl.textContent = message;

            var actions = document.createElement("div");
            actions.className = "pz-confirm-actions";
            var cancelBtn = document.createElement("button");
            cancelBtn.className = "pz-confirm-cancel";
            cancelBtn.textContent = cancelText;
            var okBtn = document.createElement("button");
            okBtn.className = "pz-confirm-ok";
            okBtn.textContent = okText;
            actions.appendChild(cancelBtn);
            actions.appendChild(okBtn);

            card.appendChild(icon);
            card.appendChild(titleEl);
            card.appendChild(msgEl);
            card.appendChild(actions);
            overlay.appendChild(card);
            document.body.appendChild(overlay);
            requestAnimationFrame(function () { overlay.classList.add("show"); });

            var done = false;
            function close(result) {
                if (done) return;
                done = true;
                document.removeEventListener("keydown", onKey);
                overlay.classList.remove("show");
                setTimeout(function () { overlay.remove(); }, 180);
                resolve(result);
            }
            function onKey(e) {
                if (e.key === "Escape") close(false);
                else if (e.key === "Enter") close(true);
            }
            cancelBtn.addEventListener("click", function () { close(false); });
            okBtn.addEventListener("click", function () { close(true); });
            overlay.addEventListener("click", function (e) { if (e.target === overlay) close(false); });
            document.addEventListener("keydown", onKey);
            setTimeout(function () { okBtn.focus(); }, 40);
        });
    };
})();
