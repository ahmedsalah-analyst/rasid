        // ── حماية CSRF: بنضيف توكن الحماية تلقائياً في هيدر أي طلب بيغيّر بيانات ──
        (function () {
            const _origFetch = window.fetch;
            const UNSAFE = new Set(["POST", "PUT", "PATCH", "DELETE"]);
            function _csrfToken() {
                const m = document.cookie.match(/(?:^|;\s*)csrf_token=([^;]+)/);
                return m ? decodeURIComponent(m[1]) : "";
            }
            window.fetch = function (input, init) {
                init = init || {};
                const method = (init.method
                    || (input && typeof input === "object" && input.method)
                    || "GET").toUpperCase();
                const url = (typeof input === "string") ? input : (input && input.url) || "";
                const sameOrigin = url.startsWith("/") || url.startsWith(window.location.origin);
                if (sameOrigin && UNSAFE.has(method)) {
                    const headers = new Headers(
                        init.headers || (input && typeof input === "object" && input.headers) || {}
                    );
                    if (!headers.has("X-CSRF-Token")) headers.set("X-CSRF-Token", _csrfToken());
                    init.headers = headers;
                }
                return _origFetch.call(this, input, init);
            };
        })();

        // ════════════════════════════════════════
        //   Utilities
        // ════════════════════════════════════════
        const $ = id => document.getElementById(id);

        // ════════════════════════════════════════
        //   الترجمة
        // ════════════════════════════════════════
        const TRANSLATIONS = {
            en: {
                subtitle:        "Cost Control System",
                userPlaceholder: "Username",
                passPlaceholder: "Password",
                rememberMe:      "Remember me",
                signIn:          "Sign In",
                signingIn:       "Signing in…",
                welcome:         "Welcome, ",
                signOut:         "Sign Out",
                connectionErr:   "Connection error. Please try again.",
                failedWS:        "Failed to load workspace",
                signedOut:       "Signed out successfully",
                comingSoon:      "is coming soon",
                greetMorning:    "Good morning",
                greetAfternoon:  "Good afternoon",
                greetEvening:    "Good evening",
                soonBadge:       "Soon",
                hsProjects:"Projects", hsActive:"Active", hsContract:"Total Contracts",
                hsUnderReview:"Under Review", hsCustomers:"Customers", hsSubs:"Subcontractors",
                hsMillion:"M", hsRecent:"Recent Activity", hsStats:"Key Metrics",
                hsIns:"Insert", hsUpd:"Update", hsDel:"Delete", hsEdit:"Edit",
                langBtn:         "عربي",
            },
            ar: {
                subtitle:        "نظام التحكم في التكاليف",
                userPlaceholder: "اسم المستخدم",
                passPlaceholder: "كلمة المرور",
                rememberMe:      "تذكرني",
                signIn:          "تسجيل الدخول",
                signingIn:       "جاري الدخول…",
                welcome:         "أهلاً، ",
                signOut:         "تسجيل الخروج",
                connectionErr:   "خطأ في الاتصال. حاول مرة أخرى.",
                failedWS:        "فشل تحميل مساحة العمل",
                signedOut:       "تم تسجيل الخروج بنجاح",
                comingSoon:      "قريباً",
                greetMorning:    "صباح الخير",
                greetAfternoon:  "طاب يومك",
                greetEvening:    "مساء الخير",
                soonBadge:       "قريباً",
                hsProjects:"المشاريع", hsActive:"نشطة", hsContract:"إجمالي العقود",
                hsUnderReview:"تحت الاعتماد", hsCustomers:"العملاء", hsSubs:"مقاولو الباطن",
                hsMillion:"م", hsRecent:"آخر النشاط", hsStats:"المؤشرات",
                hsIns:"إضافة", hsUpd:"تعديل", hsDel:"حذف", hsEdit:"تعديل ملف",
                langBtn:         "English",
            }
        };

        // ══════════════════════════════════════════════════════════════
        //   نص المساعدة (❓) بتاع الصفحة الرئيسية — عدّل الخطوات من هنا بس.
        //   كل جملة في steps = نقطة في القائمة. عربي/إنجليزي بيتبدّلوا مع زر اللغة.
        // ══════════════════════════════════════════════════════════════
        const HOME_HELP = {
            ar: {
                title: "التعليمات",
                steps: [
                    "هتلاقي أيقونات الأقسام — دوس على أي واحدة عشان تفتحها.",
                    "\"التكاليف\": لوحة مؤشرات ومتابعة تكاليف المشاريع.",
                    "\"إدخال التكاليف\": رفع وتعديل وحذف البيانات في قاعدة البيانات عن طريق رفع ملف الاكسيل.",
                    "\"مقاولات الباطن\": لوحة مؤشرات ومتابعة المقاولين بالتفصيل.",
                    "\"العملاء\": لوحة مؤشرات ومتابعة مستخلصات العملاء بالتفصيل.",
                    "\"الكل\": لوحة مؤشرات ومتابعة العملاء و المقاولين و التكاليف معا في تقرير واحد.",
                    "\"علاقات العملاء\": لوحة بحث عن تفاصيل مقاول او عميل محدد.",
                ],
            },
            en: {
                title: "Help",
                steps: [
                    "You'll find the section icons — click any one to open it.",
                    "\"Cost\": dashboard for monitoring project costs and KPIs.",
                    "\"Cost Entry\": upload, update and delete database records via an Excel file.",
                    "\"Sub Contract\": dashboard for monitoring subcontractors in detail.",
                    "\"Customer\": dashboard for monitoring customer invoices in detail.",
                    "\"All\": dashboard combining customers, contractors and costs in one report.",
                    "\"CRM\": search panel for a specific contractor's or customer's details.",
                ],
            },
        };

        let currentLang = localStorage.getItem("pz_lang") || "en";
        let userName = "", wsItems = [];   // للـ workspace (تحية + إعادة بناء عند تغيير اللغة)

        function t(key) {
            return TRANSLATIONS[currentLang][key];
        }

        function applyLang() {
            const isAr = currentLang === "ar";
            document.documentElement.lang = currentLang;
            document.documentElement.dir = isAr ? "rtl" : "ltr";

            const _sub = $("subtitle"); if (_sub) _sub.textContent = t("subtitle");
            $("username").placeholder        = t("userPlaceholder");
            $("password").placeholder        = t("passPlaceholder");
            $("remember-label").textContent  = t("rememberMe");
            $("lang-btn").innerHTML          = `<i class="fa-solid fa-globe"></i>`;
            $("lang-btn").title              = `Switch to ${t("langBtn")}`;
            $("welcome-text").textContent    = t("welcome");

            const loginBtn = $("login-btn");
            if (!loginBtn.disabled) loginBtn.textContent = t("signIn");

            localStorage.setItem("pz_lang", currentLang);
            applyWorkspaceLang();
            applyHelpText();
            updateMenuMeta();
        }

        // ترجمة تسميات أيقونات الـ workspace حسب اللغة الحالية
        // (ملاحظة: بادج "DB Connected" مالوش دعوة بالترجمة — بيفضل إنجليزي دايماً)
        function wsLabel(item) {
            return currentLang === "ar" ? (item.label_ar || item.label) : item.label;
        }
        function applyWorkspaceLang() {
            document.querySelectorAll("#grid-container [data-label-en]").forEach(el => {
                el.textContent = currentLang === "ar"
                    ? el.getAttribute("data-label-ar")
                    : el.getAttribute("data-label-en");
            });
            // تحديث محتوى الـ popover باللغة (لو ظاهر للأدمن)
            const corner = $("ws-corner"); if (corner && !corner.classList.contains("hidden")) loadHomeStats();
        }

        // بناء نص المساعدة حسب اللغة الحالية من HOME_HELP (بتتنادى من applyLang)
        function applyHelpText() {
            const h = HOME_HELP[currentLang] || HOME_HELP.en;
            const titleEl = $("help-title");
            if (titleEl) titleEl.textContent = h.title;
            const list = $("help-list");
            if (list) {
                list.innerHTML = "";
                h.steps.forEach(s => {
                    const li = document.createElement("li");
                    li.textContent = s;           // textContent — آمن ضد أي HTML
                    list.appendChild(li);
                });
            }
        }

        $("lang-btn").addEventListener("click", () => {
            // لو في صفحة مفتوحة جوّه الـ frame (تقرير / Cost Entry) → زر البار العلوي
            // هو اللي يترجم الصفحة دي بالكامل (بيشغّل زر الترجمة الداخلي بتاعها)
            if (document.body.classList.contains("framed")) {
                const btn = _frameControl("langToggleBtn", "ce-lang-btn");
                if (btn) btn.click();
                currentLang = localStorage.getItem("pz_lang") || currentLang; // زامن لغة الـ shell
                applyWorkspaceLang();   // كمان نترجم تسميات السايدبار مع تغيير اللغة
                return;
            }
            currentLang = currentLang === "en" ? "ar" : "en";
            applyLang();
        });

        // ── لوحة التعليمات ──
        $("help-btn").addEventListener("click", () => {
            // نفس الفكرة: وهو في صفحة مفتوحة، زر المساعدة العلوي يفتح مساعدة الصفحة دي
            if (document.body.classList.contains("framed")) {
                const btn = _frameControl("helpToggleBtn");
                if (btn) {
                    btn.click();
                    _anchorFrameHelpUnderButton();   // تطلع ملاصقة للزر تحت البار مباشرة
                }
                return;
            }
            $("help-panel").classList.toggle("hidden");
        });

        // نخلّي لوحة مساعدة الصفحة المفتوحة تظهر ملاصقة لزر المساعدة (نفس عمود الزر،
        // تحت البار العلوي مباشرة). الـ iframe نفس الأصل فنقدر نظبط ستايلها.
        function _anchorFrameHelpUnderButton() {
            const doc = _frameDoc();
            if (!doc) return;
            const panel = doc.getElementById("helpPanel");
            if (!panel) return;
            const r = $("user-menu-btn").getBoundingClientRect();
            panel.style.position = "fixed";
            panel.style.top = "6px";                                   // تحت البار مباشرة
            panel.style.left = Math.max(8, Math.round(r.left)) + "px"; // نفس عمود الزر
            panel.style.right = "auto";
        }
        $("help-close-btn").addEventListener("click", () => {
            $("help-panel").classList.add("hidden");
        });

        // ── زر الوضع الداكن في البار العلوي — يشغّل زر الثيم الداخلي للصفحة المفتوحة ──
        function _effectiveTheme() {
            const s = localStorage.getItem("pz_theme") || "auto";
            if (s === "auto") return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
            return s;
        }
        function updateThemeIcon() {
            const b = $("theme-btn");
            if (b) b.textContent = _effectiveTheme() === "dark" ? "☀️" : "🌙";
        }
        $("theme-btn").addEventListener("click", () => {
            if (document.body.classList.contains("framed")) {
                const btn = _frameControl("themeToggleBtn", "ce-theme-btn");
                if (btn) { btn.click(); setTimeout(updateThemeIcon, 60); }
            } else {
                // على الهوم مفيش صفحة مفتوحة — بنحفظ التفضيل بس (يطبّق لما تفتح صفحة)
                const cur = _effectiveTheme();
                localStorage.setItem("pz_theme", cur === "dark" ? "light" : "dark");
                updateThemeIcon();
            }
        });

        // ════════════════════════════════════════
        //   قائمة الحساب (أفاتار) — بتعيد استخدام منطق الأزرار المخفية
        // ════════════════════════════════════════
        function updateMenuMeta() {
            const ar = currentLang === "ar";
            $("um-lang-label").textContent   = ar ? "اللغة" : "Language";
            $("um-theme-label").textContent  = ar ? "الوضع الداكن" : "Dark mode";
            $("um-help-label").textContent   = ar ? "المساعدة" : "Help";
            $("um-logout-label").textContent = ar ? "تسجيل الخروج" : "Sign out";
            $("um-changepw-label").textContent = ar ? "تغيير كلمة المرور" : "Change password";
            $("um-admin-label").textContent    = ar ? "لوحة الأدمن" : "Admin panel";
            $("um-notifs-label").textContent   = ar ? "الإشعارات" : "Notifications";
            $("um-activity-label").textContent = ar ? "سجل نشاطي" : "My activity";
            $("um-sessions-label").textContent = ar ? "الجلسات النشطة" : "Active sessions";
            $("um-profile-label").textContent  = ar ? "الملف الشخصي" : "My profile";
            $("um-shortcuts-label").textContent= ar ? "اختصارات لوحة المفاتيح" : "Keyboard shortcuts";
            $("um-about-label").textContent    = ar ? "عن النظام" : "About";
            $("um-support-label").textContent  = ar ? "الدعم الفني" : "IT support";
            $("um-lang-val").textContent = ar ? "عربي" : "EN";
            const dark = _effectiveTheme() === "dark";
            $("um-theme-val").textContent = ar ? (dark ? "داكن" : "فاتح") : (dark ? "Dark" : "Light");
            const ti = document.querySelector("#um-theme > i");
            if (ti) ti.className = dark ? "fa-solid fa-sun" : "fa-solid fa-moon";
        }
        function applyUserMenu(d) {
            const authed = !!(d && d.name);
            if (authed) {
                $("um-name").textContent = d.name;
                $("um-role").textContent = d.permissions || "";
                const ll = $("um-lastlogin");
                if (d.last_login) {
                    ll.textContent = (currentLang === "ar" ? "آخر دخول: " : "Last login: ")
                        + d.last_login + (d.last_login_ip ? " · " + d.last_login_ip : "");
                } else {
                    ll.textContent = currentLang === "ar" ? "أول تسجيل دخول 👋" : "First login 👋";
                }
                const adminLink = $("um-admin");
                if (d.admin_url) { adminLink.href = d.admin_url; adminLink.classList.remove("um-hidden"); }
                else adminLink.classList.add("um-hidden");
            } else {
                document.querySelectorAll(".um-admin-only").forEach(el => el.classList.add("um-hidden"));
            }
            document.querySelectorAll(".um-auth-only").forEach(el => el.classList.toggle("um-hidden", !authed));
            updateMenuMeta();
        }
        async function refreshUserMenu() {
            try {
                const r = await fetch("/api/me");
                if (r.ok) { const d = await r.json(); applyUserMenu(d.logged_in ? d : null); return; }
            } catch (_) { /* تجاهل */ }
            applyUserMenu(null);
        }
        $("user-menu-btn").addEventListener("click", (e) => {
            e.stopPropagation();
            $("user-menu-dropdown").classList.toggle("hidden");
            updateMenuMeta();
        });
        document.addEventListener("click", (e) => {
            if (!$("user-menu").contains(e.target)) $("user-menu-dropdown").classList.add("hidden");
        });
        // عناصر القائمة بتشغّل الأزرار المخفية (نفس المنطق تمامًا)
        $("um-lang").addEventListener("click", () => { $("lang-btn").click(); setTimeout(updateMenuMeta, 30); });
        $("um-theme").addEventListener("click", () => { $("theme-btn").click(); setTimeout(updateMenuMeta, 80); });
        $("um-help").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); $("help-btn").click(); });
        $("um-logout").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); doLogout(); });
        $("um-admin").addEventListener("click", () => { $("user-menu-dropdown").classList.add("hidden"); });

        // ── تغيير كلمة المرور (مودال) ──
        $("um-changepw").addEventListener("click", () => {
            $("user-menu-dropdown").classList.add("hidden");
            $("pw-current").value = ""; $("pw-new").value = ""; $("pw-confirm").value = "";
            $("pw-msg").textContent = ""; $("pw-msg").className = "";
            $("pw-modal").classList.remove("hidden");
            $("pw-current").focus();
        });
        $("pw-cancel").addEventListener("click", () => $("pw-modal").classList.add("hidden"));
        $("pw-modal").addEventListener("click", (e) => { if (e.target === $("pw-modal")) $("pw-modal").classList.add("hidden"); });
        $("pw-save").addEventListener("click", async () => {
            const ar = currentLang === "ar";
            const cur = $("pw-current").value, nw = $("pw-new").value, cf = $("pw-confirm").value;
            const msg = $("pw-msg");
            if (!cur || !nw) { msg.className = "err"; msg.textContent = ar ? "املأ كل الحقول" : "Fill all fields"; return; }
            if (nw !== cf) { msg.className = "err"; msg.textContent = ar ? "كلمتا المرور غير متطابقتين" : "Passwords don't match"; return; }
            $("pw-save").disabled = true;
            try {
                const r = await fetch("/api/change-password", {
                    method: "POST", headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ current: cur, new: nw }),
                });
                const d = await r.json();
                if (d.success) {
                    msg.className = "ok"; msg.textContent = d.message;
                    setTimeout(() => $("pw-modal").classList.add("hidden"), 1200);
                } else {
                    msg.className = "err"; msg.textContent = d.message || (ar ? "فشل التغيير" : "Failed");
                }
            } catch (_) {
                msg.className = "err"; msg.textContent = ar ? "خطأ في الاتصال" : "Connection error";
            } finally {
                $("pw-save").disabled = false;
            }
        });

        function showNotif(msg, type = "info") {
            const container = $("notif-container");
            const el = document.createElement("div");
            el.className = `notif notif-${type}`;
            el.textContent = msg;
            container.appendChild(el);
            requestAnimationFrame(() => el.classList.add("show"));
            setTimeout(() => {
                el.classList.remove("show");
                setTimeout(() => el.remove(), 350);
            }, 3500);
        }

        // ════════════════════════════════════════
        //   مزايا قائمة الحساب الإضافية
        //   (سجل نشاطي / إشعارات / جلسات / ملف شخصي / عن النظام / اختصارات / دعم)
        // ════════════════════════════════════════
        const AR = () => currentLang === "ar";
        const _esc = s => String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

        function openAcct(title, html) {
            $("acct-title").textContent = title;
            $("acct-body").innerHTML = html;
            $("acct-modal").classList.remove("hidden");
        }
        function closeAcct() { $("acct-modal").classList.add("hidden"); }
        $("acct-close").addEventListener("click", closeAcct);
        $("acct-modal").addEventListener("click", e => { if (e.target === $("acct-modal")) closeAcct(); });
        document.addEventListener("keydown", e => { if (e.key === "Escape" && !$("acct-modal").classList.contains("hidden")) closeAcct(); });
        function _hideMenu() { $("user-menu-dropdown").classList.add("hidden"); }

        // ── سجل نشاطي ──
        let _actOffset = 0;
        async function loadActivity(reset) {
            if (reset) { _actOffset = 0; openAcct(AR() ? "سجل نشاطي" : "My activity", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`); }
            try {
                const r = await fetch(`/api/my-activity?limit=30&offset=${_actOffset}`);
                const d = await r.json();
                if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
                const opAr = { insert: "إضافة", update: "تعديل", delete: "حذف" };
                const rows = d.items.map(it => {
                    const op = (it.operation || "").toLowerCase();
                    const opLabel = AR() ? (opAr[op] || op) : op;
                    const err = it.status && it.status !== "ok" && it.status !== "success";
                    return `<div class="acct-row op-${op} ${err ? "is-error" : ""}">
                        <i class="ar-icon fa-solid ${op === "delete" ? "fa-trash" : op === "update" ? "fa-pen" : "fa-plus"}"></i>
                        <div class="ar-main"><div>${_esc(opLabel)} · <b>${_esc(it.table || "")}</b>${it.rows ? ` (${it.rows})` : ""}</div>
                        ${err ? `<div class="ar-sub" style="color:#ff8a8a">${AR() ? "فشل" : "failed"}</div>` : ""}</div>
                        <div class="ar-time">${_esc(it.at || "")}</div></div>`;
                }).join("");
                const list = rows || `<div class="acct-empty">${AR() ? "لا يوجد نشاط بعد" : "No activity yet"}</div>`;
                const more = (_actOffset + d.items.length < d.total)
                    ? `<div class="acct-more"><button id="act-more">${AR() ? "عرض المزيد" : "Load more"}</button></div>` : "";
                if (_actOffset === 0) $("acct-body").innerHTML = `<div class="acct-body-list">${list}</div>${more}`;
                else {
                    document.querySelector("#acct-body .acct-body-list").insertAdjacentHTML("beforeend", rows);
                    const mb = document.querySelector(".acct-more"); if (mb) mb.remove();
                    $("acct-body").insertAdjacentHTML("beforeend", more);
                }
                const mbtn = $("act-more"); if (mbtn) mbtn.addEventListener("click", () => { _actOffset += 30; loadActivity(false); });
            } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
        }
        $("um-activity").addEventListener("click", () => { _hideMenu(); loadActivity(true); });

        // ── الجلسات النشطة ──
        async function loadSessions() {
            _hideMenu();
            openAcct(AR() ? "الجلسات النشطة" : "Active sessions", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
            try {
                const r = await fetch("/api/sessions"); const d = await r.json();
                if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
                const rows = d.items.map(s => `<div class="acct-row ${s.current ? "is-current" : ""}">
                    <i class="ar-icon fa-solid fa-desktop"></i>
                    <div class="ar-main"><div>${_esc(s.device)} ${s.current ? `<span class="acct-badge-cur">${AR() ? "هذا الجهاز" : "This device"}</span>` : ""}</div>
                    <div class="ar-sub">${_esc(s.ip || "")} · ${AR() ? "آخر ظهور" : "last seen"} ${_esc(s.last_seen || "")}</div></div></div>`).join("");
                const btn = `<button class="acct-danger-btn" id="act-logout-all"><i class="fa-solid fa-right-from-bracket"></i> ${AR() ? "تسجيل الخروج من كل الأجهزة الأخرى" : "Sign out all other devices"}</button>`;
                $("acct-body").innerHTML = `<div class="acct-body-list">${rows}</div>${btn}`;
                $("act-logout-all").addEventListener("click", async () => {
                    if (!confirm(AR() ? "هيتم إنهاء جلستك على كل الأجهزة الأخرى. متأكد؟" : "This ends your sessions on all other devices. Continue?")) return;
                    try {
                        const dd = await (await fetch("/api/logout-all", { method: "POST" })).json();
                        showNotif(dd.message || "", dd.success ? "success" : "error");
                        if (dd.success) loadSessions();
                    } catch (_) { showNotif(AR() ? "خطأ في الاتصال" : "Connection error", "error"); }
                });
            } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
        }
        $("um-sessions").addEventListener("click", loadSessions);

        // ── الإشعارات ──
        async function loadNotifs() {
            _hideMenu();
            openAcct(AR() ? "الإشعارات" : "Notifications", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
            try {
                const d = await (await fetch("/api/notifications")).json();
                const rows = (d.items || []).map(n => `<div class="acct-row ${n.type === "error" ? "is-error" : ""}">
                    <i class="ar-icon fa-solid ${_esc(n.icon || "fa-bell")}"></i>
                    <div class="ar-main"><div>${_esc(n.text)}</div></div>
                    <div class="ar-time">${_esc(n.at || "")}</div></div>`).join("");
                $("acct-body").innerHTML = rows ? `<div class="acct-body-list">${rows}</div>`
                    : `<div class="acct-empty">${AR() ? "لا توجد تنبيهات 🎉" : "No notifications 🎉"}</div>`;
            } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
        }
        $("um-notifs").addEventListener("click", loadNotifs);

        let _notifTimer = null;
        async function refreshNotifBadge() {
            try {
                const r = await fetch("/api/notifications"); if (!r.ok) return;
                const d = await r.json(); const n = d.count || 0;
                const b = $("um-avatar-badge"), c = $("um-notifs-count");
                if (n > 0) { b.textContent = n; b.classList.remove("hidden"); c.textContent = n; c.classList.remove("hidden"); }
                else { b.classList.add("hidden"); c.classList.add("hidden"); }
            } catch (_) { /* تجاهل */ }
        }
        function startNotifPolling() { refreshNotifBadge(); if (_notifTimer) clearInterval(_notifTimer); _notifTimer = setInterval(refreshNotifBadge, 60000); }
        function stopNotifPolling() { if (_notifTimer) { clearInterval(_notifTimer); _notifTimer = null; } $("um-avatar-badge").classList.add("hidden"); $("um-notifs-count").classList.add("hidden"); }
        window._startNotifPolling = startNotifPolling;
        window._stopNotifPolling = stopNotifPolling;

        // ── الملف الشخصي ──
        async function loadProfile() {
            _hideMenu();
            openAcct(AR() ? "الملف الشخصي" : "My profile", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
            try {
                const d = await (await fetch("/api/profile")).json();
                if (!d.success) { $("acct-body").innerHTML = `<div class="acct-empty">${_esc(d.message || "")}</div>`; return; }
                $("acct-body").innerHTML = `<div class="acct-form">
                    <label>${AR() ? "اسم المستخدم" : "Username"}</label><input value="${_esc(d.username)}" disabled>
                    <label>${AR() ? "الاسم" : "Name"}</label><input id="pf-name" value="${_esc(d.name)}" maxlength="100">
                    <label>${AR() ? "الإيميل" : "Email"}</label><input id="pf-email" value="${_esc(d.email)}" maxlength="150" placeholder="name@company.com">
                    <label>${AR() ? "الموبايل" : "Phone"}</label><input id="pf-phone" value="${_esc(d.phone)}" maxlength="30" placeholder="01xxxxxxxxx">
                    <p class="acct-msg" id="pf-msg"></p>
                    <div class="acct-actions"><button class="pw-btn-outline" id="pf-cancel">${AR() ? "إلغاء" : "Cancel"}</button>
                    <button class="pw-btn-primary" id="pf-save">${AR() ? "حفظ" : "Save"}</button></div></div>`;
                $("pf-cancel").addEventListener("click", closeAcct);
                $("pf-save").addEventListener("click", async () => {
                    const msg = $("pf-msg"); const name = $("pf-name").value.trim();
                    if (!name) { msg.className = "acct-msg err"; msg.textContent = AR() ? "الاسم مطلوب" : "Name required"; return; }
                    $("pf-save").disabled = true;
                    try {
                        const dd = await (await fetch("/api/profile", { method: "POST", headers: { "Content-Type": "application/json" },
                            body: JSON.stringify({ name, email: $("pf-email").value.trim(), phone: $("pf-phone").value.trim() }) })).json();
                        msg.className = "acct-msg " + (dd.success ? "ok" : "err"); msg.textContent = dd.message || "";
                        if (dd.success) { $("um-name").textContent = dd.name; setTimeout(closeAcct, 1000); }
                    } catch (_) { msg.className = "acct-msg err"; msg.textContent = AR() ? "خطأ في الاتصال" : "Connection error"; }
                    finally { $("pf-save").disabled = false; }
                });
            } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
        }
        $("um-profile").addEventListener("click", loadProfile);

        // ── عن النظام ──
        async function loadAbout() {
            _hideMenu();
            openAcct(AR() ? "عن النظام" : "About", `<div class="acct-empty">${AR() ? "جاري التحميل…" : "Loading…"}</div>`);
            try {
                const d = await (await fetch("/api/about")).json();
                const kv = (k, v) => `<div class="acct-kv"><span>${k}</span><span>${_esc(v || "—")}</span></div>`;
                $("acct-body").innerHTML =
                    kv(AR() ? "النظام" : "System", "Rasid") +
                    kv(AR() ? "الإصدار" : "Version", "v" + d.version) +
                    kv(AR() ? "تاريخ البناء" : "Build date", d.build_date) +
                    kv(AR() ? "وقت الخادم" : "Server time", d.server_time) +
                    kv(AR() ? "مهلة الخمول" : "Idle timeout", (AR() ? d.idle_minutes + " دقيقة" : d.idle_minutes + " min")) +
                    `<div class="acct-kv"><span>${AR() ? "التحديثات" : "Updates"}</span><span style="color:#34d399">${AR() ? "أحدث إصدار ✓" : "Up to date ✓"}</span></div>`;
            } catch (_) { $("acct-body").innerHTML = `<div class="acct-empty">${AR() ? "خطأ في الاتصال" : "Connection error"}</div>`; }
        }
        $("um-about").addEventListener("click", loadAbout);

        // ── اختصارات لوحة المفاتيح ──
        const SHORTCUTS = [
            { k: "G", ar: "فتح أول تقرير", en: "Open first report" },
            { k: "T", ar: "تبديل الوضع الداكن", en: "Toggle dark mode" },
            { k: "L", ar: "تبديل اللغة", en: "Toggle language" },
            { k: "?", ar: "المساعدة", en: "Help" },
            { k: "Esc", ar: "إغلاق النوافذ", en: "Close dialogs" },
        ];
        $("um-shortcuts").addEventListener("click", () => {
            _hideMenu();
            const rows = SHORTCUTS.map(s => `<div class="acct-kbd"><span>${AR() ? s.ar : s.en}</span><kbd>${s.k}</kbd></div>`).join("");
            openAcct(AR() ? "اختصارات لوحة المفاتيح" : "Keyboard shortcuts", rows);
        });
        document.addEventListener("keydown", e => {
            if (e.ctrlKey || e.altKey || e.metaKey) return;
            const t = e.target;
            if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
            const k = e.key;
            if (k === "?") { const h = $("um-help"); if (h && !h.classList.contains("um-hidden")) $("help-btn").click(); }
            else if (k === "t" || k === "T") { $("theme-btn").click(); updateMenuMeta(); }
            else if (k === "l" || k === "L") { $("lang-btn").click(); }
            else if (k === "g" || k === "G") { const a = document.querySelector("#grid-container a[href]"); if (a) a.click(); }
        });

        // ── الدعم الفني (mailto جاهز) ──
        $("um-support").addEventListener("click", async e => {
            e.preventDefault(); _hideMenu();
            let email = "it@rasid.local", ver = "1.0.0";
            try { const d = await (await fetch("/api/about")).json(); email = d.support_email || email; ver = d.version || ver; } catch (_) { /* تجاهل */ }
            const subj = encodeURIComponent(`مشكلة في نظام Cost Control — ${$("um-name").textContent || ""}`);
            const body = encodeURIComponent(`الصفحة: ${location.href}\nالإصدار: v${ver}\n\nوصف المشكلة:\n`);
            window.location.href = `mailto:${email}?subject=${subj}&body=${body}`;
        });

        // ── مؤقّت الجلسة (عرض داخل القائمة + تمديد) ──
        (function () {
            const IDLE_MS = 30 * 60 * 1000; let last = Date.now();
            ["mousemove", "keydown", "click", "scroll"].forEach(ev => document.addEventListener(ev, () => { last = Date.now(); }, { passive: true }));
            function fmt() {
                const rem = Math.max(0, IDLE_MS - (Date.now() - last));
                const m = Math.floor(rem / 60000), s = Math.floor((rem % 60000) / 1000);
                return `${m}:${String(s).padStart(2, "0")}`;
            }
            setInterval(() => {
                const el = $("um-sessiontimer");
                if (!el || $("user-menu-dropdown").classList.contains("hidden")) return;
                el.innerHTML = `${AR() ? "مهلة الجلسة" : "Session"}: <b style="color:#00d2ff">${fmt()}</b> · <a href="#" id="um-extend" style="color:#00d2ff">${AR() ? "تمديد" : "extend"}</a>`;
                const ex = $("um-extend"); if (ex) ex.onclick = ev => { ev.preventDefault(); last = Date.now(); fetch("/api/me"); showNotif(AR() ? "تم تمديد الجلسة" : "Session extended", "success"); };
            }, 1000);
        })();

        // ════════════════════════════════════════
        //   التحقق من الجلسة عند تحميل الصفحة
        // ════════════════════════════════════════
        async function checkSession() {
            try {
                const res = await fetch("/api/me");
                if (res.ok) {
                    const data = await res.json();
                    if (data.logged_in) {
                        await loadWorkspace(data.name);
                        return;
                    }
                }
            } catch (_) { /* الاتصال فاشل، نعرض اللوجين */ }

            // محاولة استعادة username من localStorage (remember me)
            const saved = localStorage.getItem("saved_username");
            if (saved) $("username").value = saved;
        }

        // ════════════════════════════════════════
        //   تسجيل الدخول
        // ════════════════════════════════════════
        $("login-form").addEventListener("submit", async (e) => {
            e.preventDefault();
            const btn = $("login-btn");
            const errEl = $("login-error");
            errEl.textContent = "";
            btn.disabled = true;
            btn.textContent = t("signingIn");

            const username = $("username").value.trim();
            const password = $("password").value;

            try {
                const res = await fetch("/api/login", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ username, password }),
                });
                const data = await res.json();

                if (data.success) {
                    if ($("remember-me").checked) {
                        localStorage.setItem("saved_username", username);
                    } else {
                        localStorage.removeItem("saved_username");
                    }
                    showNotif(data.message, "info");
                    await loadWorkspace(data.name);
                    refreshUserMenu();
                } else {
                    errEl.textContent = data.message;
                    showNotif(data.message, "error");
                }
            } catch (_) {
                errEl.textContent = t("connectionErr");
                showNotif(t("connectionErr"), "error");
            } finally {
                btn.disabled = false;
                btn.textContent = t("signIn");
            }
        });

        // ════════════════════════════════════════
        //   تحميل الـ Workspace
        // ════════════════════════════════════════
        async function loadWorkspace(name) {
            try {
                const res = await fetch("/api/workspace");
                if (!res.ok) throw new Error();
                const data = await res.json();
                renderWorkspace(name, data.items);
                startNotifPolling();
            } catch (_) {
                showNotif(t("failedWS"), "error");
            }
        }

        // ── بناء شبكة الـ workspace (الأصل: أيقونة + اسم) ──
        function buildGrid(items) {
            const grid = $("grid-container");
            grid.innerHTML = "";
            items.forEach(item => {
                const div = document.createElement("div");
                div.className = "grid-item" + (item.ready ? "" : " coming-soon");
                if (item.ready && item.url) {
                    div.innerHTML = `<div class="icon-box"><i class="${item.icon}"></i></div>
                        <a href="${item.url}" data-label-en="${item.label}" data-label-ar="${item.label_ar || item.label}">${wsLabel(item)}</a>`;
                    div.addEventListener("click", (e) => { e.preventDefault(); openFrame(item.url); });
                } else {
                    div.innerHTML = `<div class="icon-box"><i class="${item.icon}"></i></div>
                        <span data-label-en="${item.label}" data-label-ar="${item.label_ar || item.label}">${wsLabel(item)}</span>`;
                    div.addEventListener("click", () => showNotif(`"${wsLabel(item)}" ${t("comingSoon")}`, "info"));
                }
                grid.appendChild(div);
            });
        }

        // ── مؤشرات + آخر نشاط (أدمن فقط) — أيقونتان أعلى شمال الكارت + popover ──
        function hsMoney(v) {
            const n = Number(v) || 0;
            if (Math.abs(n) >= 1e6) return (n / 1e6).toLocaleString(currentLang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 1 }) + t("hsMillion");
            return n.toLocaleString(currentLang === "ar" ? "ar-EG" : "en-US", { maximumFractionDigits: 0 });
        }
        async function loadHomeStats() {
            const corner = $("ws-corner"); if (!corner) return;
            let d;
            try {
                const res = await fetch("/api/home-stats");
                if (!res.ok) { corner.classList.add("hidden"); return; }   // مش أدمن
                d = await res.json();
                if (!d.success) { corner.classList.add("hidden"); return; }
            } catch (_) { corner.classList.add("hidden"); return; }
            corner.classList.remove("hidden");
            const s = d.stats;
            const kpi = (icon, lbl, val, cls) => `<div class="hs-kpi ${cls || ''}">
                <div class="hs-ic">${icon}</div><div><div class="hs-val">${val}</div><div class="hs-lbl">${lbl}</div></div></div>`;
            const kpis = [
                kpi("🏗️", t("hsProjects"), s.projects.toLocaleString()),
                kpi("⚙️", t("hsActive"), s.active.toLocaleString(), "ok"),
                kpi("💰", t("hsContract"), hsMoney(s.contract), "accent"),
                kpi("🧾", t("hsUnderReview"), hsMoney(s.underReview), "accent"),
                kpi("👤", t("hsCustomers"), s.customers.toLocaleString()),
                kpi("👷", t("hsSubs"), s.subs.toLocaleString()),
            ].join("");
            $("ws-stats-pop").innerHTML = `<div class="pop-title">📊 ${t("hsStats")}</div><div class="hs-kpis">${kpis}</div>`;
            const opAr = { INSERT: t("hsIns"), UPDATE: t("hsUpd"), DELETE: t("hsDel"), EDIT: t("hsEdit") };
            const recent = (d.recent || []).map(r => `<li>
                <span class="hr-op hr-${(r.op || '').toLowerCase()}">${opAr[(r.op || '').toUpperCase()] || r.op}</span>
                <span class="hr-tbl">${r.table || ''}</span>
                <span class="hr-meta">${r.by || ''} · ${r.at || ''}</span></li>`).join("");
            $("ws-recent-pop").innerHTML = `<div class="pop-title">🕒 ${t("hsRecent")}</div>` +
                (recent ? `<ul class="hs-recent-ul">${recent}</ul>` : `<div class="pop-empty">—</div>`);
        }
        // بدّل بين شبكة الأيقونات والداتا (المؤشرات/آخر النشاط) جوّه الكارت نفسه
        function wsToggleView(popId, btn) {
            const pop = $(popId); if (!pop) return;
            const grid = $("grid-container");
            const welcome = document.querySelector(".welcome-msg");
            const wasShowing = !pop.hasAttribute("hidden");
            // اخفي أي عرض شغّال + شيل التمييز
            document.querySelectorAll(".ws-pop").forEach(p => p.setAttribute("hidden", ""));
            document.querySelectorAll(".ws-cbtn").forEach(b => b.classList.remove("active"));
            if (wasShowing) {
                // نفس الأيقونة تاني → رجوع للشبكة
                if (grid) grid.style.display = "";
                if (welcome) welcome.style.display = "";
            } else {
                // اعرض الداتا مكان الشبكة (والترحيب يختفي)
                pop.removeAttribute("hidden");
                if (btn) btn.classList.add("active");
                if (grid) grid.style.display = "none";
                if (welcome) welcome.style.display = "none";
            }
        }
        (function wsViewInit() {
            const sb = $("ws-stats-btn"), rb = $("ws-recent-btn");
            if (sb) sb.addEventListener("click", (e) => { e.stopPropagation(); wsToggleView("ws-stats-pop", sb); });
            if (rb) rb.addEventListener("click", (e) => { e.stopPropagation(); wsToggleView("ws-recent-pop", rb); });
        })();

        function renderWorkspace(name, items) {
            userName = name || "User";
            wsItems = items || [];
            $("user-name").textContent = name || "User";
            buildGrid(wsItems);
            loadHomeStats();

            // الانتقال من لوجين → workspace
            const loginSec = $("login-section");
            const workSec  = $("workspace-section");
            const container = $("app-container");

            loginSec.classList.add("fade-out");
            setTimeout(() => {
                loginSec.classList.add("hidden");
                workSec.classList.remove("hidden");
                container.classList.add("expanded");
                $("help-btn").classList.remove("hidden");

                requestAnimationFrame(() => {
                    requestAnimationFrame(() => workSec.classList.add("fade-in"));
                });
            }, 400);
        }

        // ════════════════════════════════════════
        //   فتح/قفل الصفحة جوّه frame (Cost / Cost Entry)
        // ════════════════════════════════════════
        function openFrame(url) {
            $("content-frame").src = url;
            document.body.classList.add("framed");
            document.documentElement.style.overflow = "hidden"; // يقفل scroll الشِل داخل التقرير (بديل مضمون لـ :has)
            document.body.classList.remove("sidebar-open"); // اقفل السايدبار بعد اختيار صفحة
            // علّم الأيقونة المفتوحة كـ "نشطة" في السايدبار
            document.querySelectorAll("#grid-container .grid-item").forEach(el => el.classList.remove("active"));
            const _activeLink = document.querySelector('#grid-container a[href="' + url + '"]');
            if (_activeLink) _activeLink.closest(".grid-item").classList.add("active");
            $("frame-container").classList.remove("hidden");
            // ننقل زرار اللغة والـ Help يقعدوا جنب زرار "الرئيسية"
            $("frame-topbar").appendChild($("top-controls"));
            $("frame-topbar").appendChild($("help-panel"));
            // نستنى فريم واحد عشان الـ hidden تتشال فعلياً قبل ما نبدأ
            // الـ transition (opacity/transform) لحركة fade-in سلسة
            requestAnimationFrame(() => {
                requestAnimationFrame(() => $("frame-container").classList.add("visible"));
            });
            _startFrameChromePolling();
            const video = $("bg-video");
            if (video) video.pause();
        }

        function closeFrame() {
            document.body.classList.remove("framed");
            document.documentElement.style.overflow = ""; // رجّع scroll الشِل للرئيسية
            document.body.classList.remove("sidebar-open");
            document.querySelectorAll("#grid-container .grid-item.active").forEach(el => el.classList.remove("active"));
            if (_frameChromeTimer) { clearInterval(_frameChromeTimer); _frameChromeTimer = null; }
            $("frame-container").classList.remove("visible");
            $("content-frame").src = "about:blank";
            // نرجّع زرار اللغة والـ Help لمكانهم الأصلي جوه الكارت
            const glassCard = document.querySelector("#app-container .glass-card");
            $("app-container").insertBefore($("top-controls"), glassCard);
            $("app-container").insertBefore($("help-panel"), glassCard);
            // رجعنا للـ workspace: زر المساعدة متاح تاني، وبنزامن لغة الـ shell مع أي
            // تبديل حصل جوّه الصفحة المفتوحة قبل ما نقفلها
            $("help-btn").classList.remove("hidden");
            $("theme-btn").classList.add("hidden");
            currentLang = localStorage.getItem("pz_lang") || currentLang;
            applyLang();
            // نستنى الحركة تخلص قبل ما نشيل الفريم من الـ layout خالص
            setTimeout(() => $("frame-container").classList.add("hidden"), 350);
            const video = $("bg-video");
            if (video) video.play().catch(() => {});
        }

        $("frame-close-btn").addEventListener("click", closeFrame);

        // ── الوصول لعناصر الصفحة المفتوحة جوّه الـ iframe (نفس الأصل → مسموح) ──
        function _frameDoc() {
            try { return $("content-frame").contentDocument; } catch (_) { return null; }
        }
        function _frameControl(...ids) {
            const doc = _frameDoc();
            if (!doc) return null;
            for (const id of ids) {
                const el = doc.getElementById(id);
                if (el) return el;
            }
            return null;
        }

        // نخفي أزرار اللغة/المساعدة المكررة اللي جوّه الصفحة (البار العلوي بقى بيتحكم
        // فيها)، ونظهر زر المساعدة العلوي بس لو الصفحة فيها مساعدة. بنعملها بمجرد ما
        // DOM الفريم يجهز (polling) بدل ما نستنى حدث load اللي بيتأخر مع الخطوط/CDN خارجية.
        let _frameChromeTimer = null;
        function applyFrameChrome() {
            if (!document.body.classList.contains("framed")) return true;   // مفيش فريم → وقّف
            const doc = _frameDoc();
            if (!doc || !doc.body) return false;                            // لسه بيحمّل → كمّل
            if (!doc.getElementById("pz-shell-hidden-controls")) {
                const st = doc.createElement("style");
                st.id = "pz-shell-hidden-controls";
                st.textContent =
                    "#langToggleBtn,#helpToggleBtn,#ce-lang-btn,#themeToggleBtn,#ce-theme-btn{display:none !important;}";
                (doc.head || doc.documentElement).appendChild(st);
            }
            const hasHelp = !!doc.getElementById("helpToggleBtn");
            $("help-btn").classList.toggle("hidden", !hasHelp);
            $("help-panel").classList.add("hidden");
            // زر الوضع الداكن في البار العلوي: يظهر لو الصفحة فيها ثيم، ويشغّل زرها الداخلي
            const hasTheme = !!(doc.getElementById("themeToggleBtn") || doc.getElementById("ce-theme-btn"));
            $("theme-btn").classList.toggle("hidden", !hasTheme);
            updateThemeIcon();
            updateMenuMeta();
            return doc.readyState === "complete";                           // وقّف لما الصفحة تكمل
        }
        function _startFrameChromePolling() {
            if (_frameChromeTimer) clearInterval(_frameChromeTimer);
            let tries = 0;
            _frameChromeTimer = setInterval(() => {
                if (applyFrameChrome() || ++tries > 150 ||
                    !document.body.classList.contains("framed")) {
                    clearInterval(_frameChromeTimer);
                    _frameChromeTimer = null;
                }
            }, 40);
        }
        $("content-frame").addEventListener("load", applyFrameChrome);      // أمان إضافي

        // ── إظهار/إخفاء السايدبار: ديسكتوب بمرور الماوس على الحافة، موبايل بالزر ──
        (function () {
            const edge    = $("sidebar-edge");
            const handle  = $("sidebar-handle");
            const sidebar = document.querySelector(".app-container");
            const canHover = window.matchMedia("(hover: hover)");
            const open  = () => document.body.classList.add("sidebar-open");
            const close = () => document.body.classList.remove("sidebar-open");

            if (edge) edge.addEventListener("mouseenter", () => {
                if (document.body.classList.contains("framed")) open();
            });
            // اقفل لما الماوس يسيب السايدبار (ديسكتوب بس)
            if (sidebar) sidebar.addEventListener("mouseleave", () => {
                if (canHover.matches) close();
            });
            // لو دخلنا الحافة وطلعنا من غير ما نوصل السايدبار → اقفل
            if (edge) edge.addEventListener("mouseleave", () => {
                setTimeout(() => {
                    if (sidebar && !sidebar.matches(":hover")) close();
                }, 140);
            });
            // زر الموبايل: تبديل الفتح/القفل
            if (handle) handle.addEventListener("click", () => {
                document.body.classList.toggle("sidebar-open");
            });
        })();

        // ════════════════════════════════════════
        //   حالة الاتصال بالداتابيز — ظاهرة في كل الصفحات
        //   (من صفحة اللوجين لحد أي صفحة مفتوحة جوّه الـ frame)
        // ════════════════════════════════════════
        async function checkDbStatus() {
            const badge = $("ce-status-badge");
            const text  = $("ce-status-text");
            try {
                const res  = await fetch("/api/db-status");
                const data = await res.json();
                if (data.connected) {
                    badge.classList.remove("offline");
                    text.textContent = "DB Connected";
                } else {
                    badge.classList.add("offline");
                    text.textContent = "DB Offline";
                }
            } catch (_) {
                badge.classList.add("offline");
                text.textContent = "DB Offline";
            }
        }

        // ════════════════════════════════════════
        //   تسجيل الخروج
        // ════════════════════════════════════════
        async function doLogout() {
            try {
                await fetch("/api/logout", { method: "POST" });
            } catch (_) { /* تجاهل الأخطاء */ }

            stopNotifPolling();
            closeFrame();

            // إعادة الصفحة لوضع اللوجين
            const loginSec = $("login-section");
            const workSec  = $("workspace-section");
            const container = $("app-container");

            workSec.classList.remove("fade-in");
            setTimeout(() => {
                workSec.classList.add("hidden");
                loginSec.classList.remove("hidden", "fade-out");
                container.classList.remove("expanded");
                $("password").value = "";
                $("login-error").textContent = "";
                $("help-btn").classList.add("hidden");
                $("help-panel").classList.add("hidden");
                applyUserMenu(null);
            }, 400);

            showNotif(t("signedOut"), "info");
        }

        // ════════════════════════════════════════
        //   البدء
        // ════════════════════════════════════════
        applyLang();
        checkSession();
        refreshUserMenu();
        checkDbStatus();
        setInterval(checkDbStatus, 30000);

        // رقم الإصدار في الفوتر (مصدر واحد من السيرفر)
        fetch("/api/version").then(r => r.json()).then(d => {
            if (d && d.version) $("app-version").textContent = "v" + d.version;
        }).catch(() => {});
