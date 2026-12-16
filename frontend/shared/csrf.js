// csrf.js — حماية CSRF موحّدة: بنضيف توكن الحماية تلقائياً في هيدر أي طلب fetch بيغيّر بيانات.
// السيرفر (core.csrf_protect) بيرفض أي POST/PUT/PATCH/DELETE من غير X-CSRF-Token = توكن الجلسة،
// والتوكن متاح للـJS في كوكي csrf_token.
// الاستخدام: {{ js("csrf") }} في <head> قبل أي سكريبت تاني — في كل صفحة بتعمل حفظ/تعديل.
// وفيه pzPostJSON(url, data) — اختصار POST بجسم JSON (تحت).
// ملاحظة: XMLHttpRequest مش بيعدّي على الـwrapper ده — اللي بيستخدمه يضيف الهيدر بنفسه (زي upload.js).
(function () {
    if (window.__pzCsrfFetch) return;   // لو اتحمّل مرتين مانلفّش fetch مرتين
    window.__pzCsrfFetch = true;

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
        const p = _origFetch.call(this, input, init);
        // الجلسة اتقفلت (خروج من جهاز تاني / تغيير كلمة المرور / انتهت مدتها) → صفحة الدخول
        if (sameOrigin && url.indexOf("/api/") >= 0) {
            p.then(function (res) {
                if (res.status !== 401) return;
                res.clone().json().then(function (d) {
                    if (d && (d.revoked || d.idle || d.expired)) {
                        try { sessionStorage.setItem("pz_logout_msg", d.message || ""); } catch (_) { /* تجاهل */ }
                        try { window.top.location.href = "/"; } catch (_) { window.location.href = "/"; }
                    }
                }).catch(function () { /* مش JSON */ });
            }).catch(function () { /* خطأ شبكة — اللي نادى بيتعامل معاه */ });
        }
        return p;
    };

    // مساعد: POST بجسم JSON — نفس fetch بالظبط (والتوكن بيتضاف من الغلاف فوق)
    window.pzPostJSON = function (url, data) {
        return fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) });
    };
})();
