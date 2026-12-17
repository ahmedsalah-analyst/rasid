// access-choice.js — «راصد هيتفتح منين؟»: 3 اختيارات بكلام بسيط + الخطوات بتاعة كل اختيار.
// بيستخدمه معالج الإعداد ولوحة الأدمن (نفس الكلام في المكانين).
//   var ac = RasidAccess.mount(container, { lang: "ar", info: {...من السيرفر}, unsure: true });
//   ac.mode() / ac.cert() / ac.key() / ac.setLang("en") / ac.setInfo(info)
(function () {
    var TXT = {
        ar: {
            local: { t: "من الجهاز ده بس", badge: "الأسهل", d: "لو هتستخدم راصد بنفسك على الجهاز ده، أو بتجرّبه الأول." },
            tailscale: { t: "من أي مكان: الموبايل والبيت والفروع",
                         d: "الموظفين يفتحوا راصد برابط آمن من أي مكان، ومش محتاجين يثبّتوا أي حاجة. محتاج برنامج مجاني اسمه Tailscale على الجهاز ده بس." },
            certificate: { t: "من أجهزة الشركة على نفس الشبكة",
                           d: "لو قسم الـIT عندكم عنده شهادة أمان للشبكة الداخلية (ملفين: شهادة ومفتاح)." },
            localDetail: "راصد هيفتح على الرابط ده، على الجهاز ده بس — محدّش من جهاز تاني يقدر يوصله:",
            tsHead: "اعمل الخطوات دي مرة واحدة على الجهاز اللي عليه راصد:",
            ts1: "نزّل Tailscale من tailscale.com/download وثبّته، وسجّل دخول بحساب Gmail.",
            ts2: "افتح «موجّه الأوامر» (CMD) واكتب الأمر ده:",
            ts3: "لو ظهرلك رابط بيطلب تفعيل «Funnel»، افتحه ووافق.",
            ts4: "هيظهرلك رابط آخره ts.net — ده رابط راصد. ابعته للموظفين.",
            certHead: "الخطوات:",
            c1: "اطلب من قسم الـIT ملفين: ملف الشهادة (آخره pem أو crt)، وملف المفتاح (آخره key) من غير كلمة سر.",
            c2: "حط الملفين في المجلد ده:",
            c3: "اكتب مكان كل ملف:",
            c4: "الموظفين هيفتحوا راصد من أجهزة الشركة على الرابط ده:",
            certFile: "ملف الشهادة", keyFile: "ملف المفتاح",
            copy: "نسخ", copied: "اتنسخ ✓",
            unsure: "مش متأكد؟ اختار «من الجهاز ده بس» دلوقتي، وتقدر تغيّره بعدين من لوحة الأدمن ← «طريقة الوصول»."
        },
        en: {
            local: { t: "This computer only", badge: "Easiest", d: "If you will use Rasid yourself on this computer, or you are trying it out first." },
            tailscale: { t: "From anywhere: phones, home and branches",
                         d: "Employees open Rasid with a secure link from anywhere and install nothing. Needs a free program called Tailscale on this computer only." },
            certificate: { t: "From company computers on the same network",
                           d: "If your IT department has a security certificate for the internal network (two files: certificate and key)." },
            localDetail: "Rasid opens at this address, on this computer only — no other device can reach it:",
            tsHead: "Do these steps once on the computer that runs Rasid:",
            ts1: "Download Tailscale from tailscale.com/download, install it and sign in with a Gmail account.",
            ts2: "Open the Command Prompt (CMD) and type this command:",
            ts3: "If a link asks you to enable “Funnel”, open it and accept.",
            ts4: "You will see a link ending in ts.net — that is Rasid's link. Send it to employees.",
            certHead: "Steps:",
            c1: "Ask IT for two files: the certificate (.pem or .crt) and the key (.key) — the key without a password.",
            c2: "Put both files in this folder:",
            c3: "Enter where each file is:",
            c4: "Employees open Rasid from company computers at:",
            certFile: "Certificate file", keyFile: "Key file",
            copy: "Copy", copied: "Copied ✓",
            unsure: "Not sure? Choose “This computer only” now; you can change it later in the admin panel → “Access”."
        }
    };
    var ICONS = { local: "fa-desktop", tailscale: "fa-mobile-screen-button", certificate: "fa-building" };
    var MODES = ["local", "tailscale", "certificate"];

    function el(tag, cls, text) {
        var e = document.createElement(tag);
        if (cls) e.className = cls;
        if (text != null) e.textContent = text;
        return e;
    }

    function mount(root, opts) {
        opts = opts || {};
        var lang = opts.lang === "en" ? "en" : "ar";
        var info = opts.info || {};
        var mode = MODES.indexOf(info.mode) >= 0 ? info.mode : "local";
        var certVal = info.tls_cert_file || "", keyVal = info.tls_key_file || "";
        var uid = "ac" + Math.random().toString(36).slice(2, 8);

        function T(k) { return TXT[lang][k]; }

        function codeRow(value) {
            var row = el("div", "ac-code");
            row.appendChild(el("code", null, value));
            var b = el("button", "ac-copy", T("copy")); b.type = "button";
            b.addEventListener("click", function () {
                var done = function () { b.textContent = T("copied"); setTimeout(function () { b.textContent = T("copy"); }, 1600); };
                if (navigator.clipboard && window.isSecureContext) navigator.clipboard.writeText(value).then(done, function () {});
                else { var r = document.createRange(); r.selectNodeContents(row.firstChild); var s = getSelection(); s.removeAllRanges(); s.addRange(r); }
            });
            row.appendChild(b);
            return row;
        }

        function li(text, extra) { var i = el("li", null, text); if (extra) i.appendChild(extra); return i; }

        function detail() {
            var d = el("div", "ac-detail");
            if (mode === "local") {
                d.appendChild(el("p", null, T("localDetail")));
                d.appendChild(codeRow(info.local_url || "http://127.0.0.1:5000/"));
            } else if (mode === "tailscale") {
                d.appendChild(el("h4", null, T("tsHead")));
                var ol = el("ol");
                ol.append(li(T("ts1")), li(T("ts2"), codeRow(info.tailscale_command || "tailscale funnel --bg 5000")),
                          li(T("ts3")), li(T("ts4")));
                d.appendChild(ol);
            } else {
                d.appendChild(el("h4", null, T("certHead")));
                var ol2 = el("ol");
                var files = el("div", "ac-files");
                [["cert", T("certFile"), certVal, "company.pem"], ["key", T("keyFile"), keyVal, "company.key"]].forEach(function (f) {
                    var lab = el("label"); lab.appendChild(el("span", null, f[1]));
                    var inp = el("input"); inp.id = uid + "-" + f[0]; inp.value = f[2]; inp.autocomplete = "off";
                    inp.placeholder = (info.tls_dir || "C:\\ProgramData\\Rasid\\tls") + "\\" + f[3];
                    inp.addEventListener("input", function () { if (f[0] === "cert") certVal = inp.value; else keyVal = inp.value; });
                    lab.appendChild(inp); files.appendChild(lab);
                });
                ol2.append(li(T("c1")), li(T("c2"), codeRow(info.tls_dir || "C:\\ProgramData\\Rasid\\tls")),
                           li(T("c3"), files), li(T("c4"), codeRow(info.network_url || "https://…/")));
                d.appendChild(ol2);
            }
            return d;
        }

        function render() {
            root.textContent = "";
            var opts_ = el("div", "ac-options"); opts_.setAttribute("role", "radiogroup");
            MODES.forEach(function (m) {
                var lab = el("label", "ac-opt" + (m === mode ? " on" : ""));
                var inp = el("input"); inp.type = "radio"; inp.name = uid; inp.value = m; inp.checked = m === mode;
                inp.addEventListener("change", function () { mode = m; render(); if (opts.onChange) opts.onChange(m); });
                var icon = el("span", "ac-icon"); icon.appendChild(el("i", "fa-solid " + ICONS[m]));
                var title = el("span", "ac-title", T(m).t);
                if (T(m).badge) title.appendChild(el("span", "ac-badge", T(m).badge));
                lab.append(inp, icon, title, el("p", "ac-desc", T(m).d));
                opts_.appendChild(lab);
            });
            root.appendChild(opts_);
            root.appendChild(detail());
            if (opts.unsure) root.appendChild(el("p", "ac-foot", T("unsure")));
        }

        render();
        return {
            mode: function () { return mode; },
            cert: function () { return certVal.trim(); },
            key: function () { return keyVal.trim(); },
            setLang: function (l) { lang = l === "en" ? "en" : "ar"; render(); },
            setInfo: function (i) {
                info = i || {};
                if (MODES.indexOf(info.mode) >= 0) mode = info.mode;
                certVal = info.tls_cert_file || certVal; keyVal = info.tls_key_file || keyVal;
                render();
            },
            label: function (m) { return T(m || mode).t; }
        };
    }

    window.RasidAccess = { mount: mount };
})();
