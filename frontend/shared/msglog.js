/*
 * msglog.js — سجل الرسائل (التوستات) المشترك عبر الإطارات (نفس الأصل).
 *   - أي showNotif في أي صفحة/إطار بينادي pzMsg.push → بيتخزّن في localStorage.
 *   - الشِل الرئيسي بيقرأ pzMsg.list() ويعرضها في الجرس، ويحدّث العدّاد لحظيًا:
 *       • storage event  → لمّا إطار تاني (iframe) يكتب رسالة.
 *       • pz-msg event    → لمّا نفس الإطار يكتب (storage مبيطلعش لنفس الإطار).
 *   - يتمسح مع Sign Out (pzMsg.clear).
 */
(function () {
    var KEY = "pz_messages", READ = "pz_messages_read", CAP = 60;
    function _load() { try { return JSON.parse(localStorage.getItem(KEY) || "[]"); } catch (e) { return []; } }
    function _save(a) { try { localStorage.setItem(KEY, JSON.stringify(a.slice(-CAP))); } catch (e) {} }
    function _ping() { try { window.dispatchEvent(new CustomEvent("pz-msg")); } catch (e) {} }

    window.pzMsg = {
        push: function (text, type) {
            if (!text) return;
            var a = _load();
            a.push({ t: String(text), type: type || "info", at: Date.now() });
            _save(a);
            _ping();                       // نفس الإطار
        },
        list: function () { return _load().slice().reverse(); },   // الأحدث أولًا
        clear: function () {
            try { localStorage.removeItem(KEY); localStorage.removeItem(READ); } catch (e) {}
            _ping();
        },
        unread: function () {
            var r = parseInt(localStorage.getItem(READ) || "0", 10) || 0;
            return _load().filter(function (m) { return m.at > r; }).length;
        },
        markRead: function () {
            try { localStorage.setItem(READ, String(Date.now())); } catch (e) {}
            _ping();
        }
    };
})();
