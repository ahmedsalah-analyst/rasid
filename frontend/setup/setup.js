// setup.js — معالج إعداد راصد: 6 خطوات، كل خطوة بتتحفظ على السيرفر قبل اللي بعدها.
(function () {
    var $ = function (id) { return document.getElementById(id); };
    var step = 1, LAST = 6, embedded = false;
    var TXT = {
        ar: { title: "إعداد راصد", subtitle: "خطوات قليلة وراصد يبقى جاهز لشركتك.", s1: "لغة الواجهة",
              s1hint: "دي اللغة الافتراضية لكل الموظفين، وكل واحد يقدر يغيّرها لنفسه بعدين.",
              s2: "قاعدة البيانات", dbEmbedded: "القاعدة المدمجة مع راصد (للشركات اللي ماعندهاش سيرفر قاعدة)",
              dbExisting: "قاعدة موجودة عندنا (MySQL 8 أو MariaDB 10.6 وأحدث)", dbHost: "عنوان السيرفر", dbPort: "المنفذ",
              dbName: "اسم القاعدة", dbUser: "مستخدم القاعدة", dbPass: "كلمة مرور القاعدة", dbTest: "اختبار الاتصال",
              s3: "حساب الأدمن الأول", adUser: "اسم المستخدم", adName: "الاسم", adPass: "كلمة المرور", adConfirm: "تأكيد كلمة المرور",
              adHint: "8 أحرف على الأقل، فيها حرف إنجليزي كبير وصغير ورقم ورمز.",
              s4: "هوية الشركة", s4hint: "اختياري — تقدر تغيّره وتضيف اللوجو والخلفية بعدين من لوحة الأدمن.",
              brAr: "اسم الشركة (عربي)", brEn: "اسم الشركة (إنجليزي)", brColor: "اللون الأساسي",
              s5: "الموظفين هيفتحوا راصد إزاي؟", acLocal: "من الجهاز ده بس",
              acTs: "من أي مكان عن طريق Tailscale (مجاني — بيتثبّت على الجهاز ده بس)",
              acCert: "على شبكة الشركة بشهادة الشركة (HTTPS)",
              acTsNote: "بعد الإعداد: ثبّت Tailscale على الجهاز ده وسجّل دخول بحساب Gmail، وبعدين شغّل الأمر الموجود في الدليل. الموظفين مش محتاجين يثبّتوا حاجة.",
              acCertFile: "مكان ملف الشهادة (PEM)", acKeyFile: "مكان ملف المفتاح (PEM)",
              s6: "ملخص", back: "رجوع", next: "التالي", finish: "تشغيل راصد", steps: ["اللغة", "القاعدة", "الأدمن", "الهوية", "الوصول", "ملخص"],
              testing: "بنجرّب الاتصال…", saving: "بنحفظ…", sumLang: "اللغة", sumDb: "القاعدة", sumAdmin: "الأدمن",
              sumBrand: "الشركة", sumAccess: "الوصول", embeddedName: "القاعدة المدمجة", done: "خلصنا! بنفتح صفحة الدخول…", restarting: "خلصنا! راصد بيعيد تشغيل نفسه على العنوان الجديد، استنى ثواني…",
              acNames: { local: "الجهاز ده بس", tailscale: "Tailscale", certificate: "شهادة الشركة" } },
        en: { title: "Rasid setup", subtitle: "A few steps and Rasid is ready for your company.", s1: "Interface language",
              s1hint: "This is the default for all employees; each person can change it for themselves later.",
              s2: "Database", dbEmbedded: "The database that comes with Rasid (for companies without a database server)",
              dbExisting: "An existing database (MySQL 8 or MariaDB 10.6+)", dbHost: "Server address", dbPort: "Port",
              dbName: "Database name", dbUser: "Database user", dbPass: "Database password", dbTest: "Test connection",
              s3: "First admin account", adUser: "Username", adName: "Name", adPass: "Password", adConfirm: "Confirm password",
              adHint: "At least 8 characters with an uppercase and a lowercase letter, a digit and a symbol.",
              s4: "Company identity", s4hint: "Optional — you can change it and add the logo and background later in the admin panel.",
              brAr: "Company name (Arabic)", brEn: "Company name (English)", brColor: "Main colour",
              s5: "How will employees open Rasid?", acLocal: "From this computer only",
              acTs: "From anywhere through Tailscale (free — installed on this computer only)",
              acCert: "On the company network with the company certificate (HTTPS)",
              acTsNote: "After setup: install Tailscale on this computer, sign in with a Gmail account, then run the command in the guide. Employees install nothing.",
              acCertFile: "Certificate file (PEM)", acKeyFile: "Key file (PEM)",
              s6: "Summary", back: "Back", next: "Next", finish: "Start Rasid", steps: ["Language", "Database", "Admin", "Identity", "Access", "Summary"],
              testing: "Testing the connection…", saving: "Saving…", sumLang: "Language", sumDb: "Database", sumAdmin: "Admin",
              sumBrand: "Company", sumAccess: "Access", embeddedName: "Embedded database", done: "Done! Opening the sign-in page…", restarting: "Done! Rasid is restarting on the new address, wait a few seconds…",
              acNames: { local: "This computer only", tailscale: "Tailscale", certificate: "Company certificate" } }
    };
    function lang() { var r = document.querySelector("input[name=lang]:checked"); return r ? r.value : "ar"; }
    function t(k) { return TXT[lang()][k]; }
    function apply() {
        document.documentElement.lang = lang(); document.documentElement.dir = lang() === "ar" ? "rtl" : "ltr";
        document.querySelectorAll("[data-t]").forEach(function (el) { var v = t(el.getAttribute("data-t")); if (typeof v === "string") el.textContent = v; });
        $("su-steps").innerHTML = "";
        t("steps").forEach(function (name, i) {
            var li = document.createElement("li"); li.textContent = (i + 1) + ". " + name;
            if (i + 1 === step) li.className = "on"; else if (i + 1 < step) li.className = "done";
            $("su-steps").appendChild(li);
        });
        $("su-next").textContent = step === LAST ? t("finish") : t("next");
        $("su-back").style.visibility = step === 1 ? "hidden" : "visible";
    }
    function show(n) {
        step = n;
        document.querySelectorAll(".su-card").forEach(function (c) { c.hidden = Number(c.dataset.step) !== n; });
        if (n === LAST) summary();
        apply();
    }
    function msg(id, text, kind) { var m = $(id); m.textContent = text || ""; m.className = "su-msg " + (kind || ""); }
    function post(url, body) {
        return pzPostJSON(url, body).then(function (r) { return r.json(); });
    }
    function dbBody() {
        return { host: $("db-host").value.trim(), port: Number($("db-port").value || 3306), database: $("db-name").value.trim(),
                 user: $("db-user").value.trim(), password: $("db-pass").value };
    }
    function dbMode() { return document.querySelector("input[name=dbmode]:checked").value; }
    function access() { return document.querySelector("input[name=access]:checked").value; }

    function summary() {
        var ul = $("su-summary"); ul.textContent = "";
        [[t("sumLang"), lang() === "ar" ? "العربية" : "English"],
         [t("sumDb"), dbMode() === "embedded" ? t("embeddedName") : dbBody().user + "@" + dbBody().host + "/" + dbBody().database],
         [t("sumAdmin"), $("ad-user").value.trim()],
         [t("sumBrand"), $("br-ar").value.trim() || "راصد"],
         [t("sumAccess"), t("acNames")[access()]]].forEach(function (p) {
            var li = document.createElement("li"); li.textContent = p[0] + ": " + p[1]; ul.appendChild(li);
        });
    }

    // كل خطوة: بتتحقق وتحفظ على السيرفر، وترجّع true لو ينفع ننقل للي بعدها
    var SAVE = {
        1: function () { return Promise.resolve(true); },
        2: function () {
            msg("db-msg", t("saving"));
            return post("/setup/api/save-db", dbMode() === "embedded" ? { embedded: true } : dbBody()).then(function (d) {
                if (!d.success) { msg("db-msg", d.message, "err"); return false; }
                if ((d.warnings || []).length) msg("db-msg", d.warnings.join("\n"), "warn"); else msg("db-msg", "");
                return true;
            });
        },
        3: function () {
            return post("/setup/api/admin", { username: $("ad-user").value.trim(), name: $("ad-name").value.trim(),
                                              password: $("ad-pass").value, confirm: $("ad-confirm").value }).then(function (d) {
                if (!d.success) { msg("ad-msg", d.message, "err"); return false; }
                msg("ad-msg", ""); return true;
            });
        },
        4: function () { return Promise.resolve(true); },
        5: function () { return Promise.resolve(true); },
        6: function () {
            return post("/setup/api/finish", { lang: lang(), access_mode: access(), brand_name_ar: $("br-ar").value.trim(),
                                               brand_name_en: $("br-en").value.trim(), color_primary: $("br-color").value,
                                               tls_cert_file: $("ac-cert-file").value.trim(), tls_key_file: $("ac-key-file").value.trim() }).then(function (d) {
                if (!d.success) { msg("fin-msg", d.message, "err"); return false; }
                try { localStorage.setItem("pz_lang", lang()); } catch (e) {}
                var next = d.next_url || "/";
                if (!d.restarting) { msg("fin-msg", t("done"), "ok"); setTimeout(function () { location.href = next; }, 1200); return false; }
                // راصد بيعيد تشغيل نفسه على العنوان الجديد — نستنى لحد ما يرجع
                msg("fin-msg", t("restarting") + "\n" + next, "ok");
                if (next.charAt(0) !== "/" && next.indexOf(location.origin + "/") !== 0) {
                    setTimeout(function () { location.href = next; }, 8000);
                    return false;
                }
                var tries = 0;
                (function wait() {
                    setTimeout(function () {
                        fetch("/api/version", { cache: "no-store" }).then(function (r) {
                            if (r.ok) location.href = next; else if (++tries < 40) wait();
                        }).catch(function () { if (++tries < 40) wait(); });
                    }, tries === 0 ? 4000 : 1500);   // أول مرة: نستنى لحد ما القديم يقفل
                })();
                return false;
            });
        }
    };

    $("su-next").addEventListener("click", function () {
        var b = $("su-next"); b.disabled = true;
        SAVE[step]().then(function (ok) { if (ok && step < LAST) show(step + 1); })
            .catch(function () { msg(step === 2 ? "db-msg" : step === 3 ? "ad-msg" : "fin-msg", "Connection error", "err"); })
            .then(function () { b.disabled = false; });
    });
    $("su-back").addEventListener("click", function () { if (step > 1) show(step - 1); });
    document.querySelectorAll("input[name=lang]").forEach(function (r) { r.addEventListener("change", apply); });
    document.querySelectorAll("input[name=dbmode]").forEach(function (r) {
        r.addEventListener("change", function () { $("su-db-form").hidden = dbMode() === "embedded"; $("db-test").hidden = dbMode() === "embedded"; });
    });
    document.querySelectorAll("input[name=access]").forEach(function (r) {
        r.addEventListener("change", function () { $("ac-ts").hidden = access() !== "tailscale"; $("ac-cert").hidden = access() !== "certificate"; });
    });
    $("db-test").addEventListener("click", function () {
        msg("db-msg", t("testing"));
        post("/setup/api/test-db", dbBody()).then(function (d) {
            msg("db-msg", d.message + ((d.warnings || []).length ? "\n" + d.warnings.join("\n") : ""), d.success ? ((d.warnings || []).length ? "warn" : "ok") : "err");
        }).catch(function () { msg("db-msg", "Connection error", "err"); });
    });

    fetch("/setup/api/state").then(function (r) { return r.json(); }).then(function (d) {
        embedded = !!d.embedded_available;
        $("su-embedded-opt").hidden = !embedded;
        if (embedded) { document.querySelector("input[name=dbmode][value=embedded]").checked = true; $("su-db-form").hidden = true; $("db-test").hidden = true; }
    }).catch(function () {});
    show(1);
})();
