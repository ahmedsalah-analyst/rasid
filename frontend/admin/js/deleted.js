// deleted.js — سلة المحذوفات: عرض الجداول اللي فيها صفوف محذوفة، تحديد متعدد، واسترجاع جماعي.
// العرض محدود بـ500 (الأحدث)؛ البحث (رقم المفتاح أو الوصف) بيفلتر على السيرفر عشان
// الصفوف القديمة اللي بره الـ500 توصل برضه.
// (classic script — بيشارك النطاق العام مع core.js: $, T, _esc, _attr, showNotif، وpzConfirm من pz-modal)

// صفوف الداتا الظاهرة بس (البحث في pz-table بيخفي بـstyle.display='none')
function _delVisibleRows() {
    return [].slice.call(document.querySelectorAll("#deleted-tbody tr"))
        .filter(r => r.dataset.pk != null && r.style.display !== "none");
}
// المفاتيح المحددة الظاهرة بس (تحديد الكل بيحترم البحث)
function _delSelectedPks() {
    return _delVisibleRows()
        .filter(r => { const c = r.querySelector(".pz-ck-row"); return c && c.checked; })
        .map(r => JSON.parse(r.dataset.pk));   // المفتاح الكامل (قيمة أو {عمود: قيمة})
}
// المفتاح للعرض: القيمة نفسها، أو قيم المفتاح المركّب مفصولة بـ /
function _delKeyLabel(k) { return (k && typeof k === "object") ? Object.values(k).join(" / ") : String(k); }
function _delUpdateBtn() {
    const n = _delSelectedPks().length;
    const btn = $("restore-selected"), cnt = $("restore-count");
    if (cnt) cnt.textContent = `(${n})`;
    if (btn) btn.disabled = n === 0;
}

function _delSearchQ() { const s = $("del-search"); return s ? s.value.trim() : ""; }

let _delLastTotal = 0;   // إجمالي المحذوف في الجدول الحالي (مش المفلتر) — لعدّاد الدروب‌داون

async function loadDeletedTables() {
    try {
        const res = await fetch(`${location.pathname}api/deleted-tables`);
        const data = await res.json();
        const sel = $("del-table");
        sel.innerHTML = (data.tables || []).map(t =>
            `<option value="${_attr(t.table)}">${_esc(t.table)}${t.deleted_count != null ? ` — ${T("deletedCount")(t.deleted_count)}` : ""}</option>`
        ).join("");
        if (sel.value) loadDeleted(sel.value);
    } catch (_) { /* تجاهل */ }
}

async function loadDeleted(table, q) {
    if (q == null) q = _delSearchQ();   // الافتراضي = قيمة صندوق البحث الحالية
    const tb = $("deleted-tbody"), empty = $("deleted-empty"), hint = $("del-hint");
    tb.innerHTML = "";
    try {
        const url = `${location.pathname}api/deleted?table=${encodeURIComponent(table)}` +
                    (q ? `&q=${encodeURIComponent(q)}` : "");
        const res = await fetch(url);
        const data = await res.json();
        const items = data.items || [];
        const shown = data.shown != null ? data.shown : items.length;
        _delLastTotal = data.total != null ? data.total : shown;
        // لو في بحث ومفيش نتائج، نعتمد على التلميح بدل رسالة «مفيش محذوفات» العامة
        empty.classList.toggle("hidden", items.length > 0 || !!q);
        // صف بـdata-pk فقط — عمود التحديد بيضيفه pz-table تلقائيًا (data-checkbox + MutationObserver)
        tb.innerHTML = items.map(it => `<tr data-pk="${_attr(JSON.stringify(it.pk))}">
            <td>${_esc(_delKeyLabel(it.pk))}</td>
            <td>${_esc(it.label || "")}</td>
        </tr>`).join("");
        if (hint) {
            if (q) {
                hint.textContent = `${shown} نتيجة للبحث «${q}»` + (shown >= 500 ? " — أول 500، ضيّق البحث" : "");
            } else if (_delLastTotal > shown) {
                hint.textContent = `بتعرض أحدث ${shown} من ${_delLastTotal} صف محذوف — استخدم البحث عشان توصل للصفوف الأقدم.`;
            } else {
                hint.textContent = "";
            }
        }
        _delUpdateBtn();
        return items.length;
    } catch (_) { empty.classList.remove("hidden"); if (hint) hint.textContent = ""; return 0; }
}

// بعد استرجاع ناجح: حدّث عدّاد الأوبشن الحالي (بالإجمالي، مش المفلتر)؛ لو بقى 0 خالص شيل الأوبشن.
// بنحافظ على البحث الحالي، ومن غير إعادة بناء الدروب‌داون كله.
async function _delRefreshAfterRestore(table) {
    await loadDeleted(table);               // يحافظ على البحث الحالي
    const total = _delLastTotal;            // إجمالي المحذوف (مش المفلتر)
    const sel = $("del-table");
    const opt = [].slice.call(sel.options).find(o => o.value === table);
    if (!opt) return;
    if (total > 0) {
        opt.textContent = `${table} — ${T("deletedCount")(total)}`;
        return;
    }
    // الجدول فضي خالص → شيل أوبشنه بس
    opt.remove();
    const srch = $("del-search"); if (srch) srch.value = "";
    if (sel.options.length > 0) {
        sel.selectedIndex = 0;
        loadDeleted(sel.value, "");
    } else {
        $("deleted-tbody").innerHTML = "";
        $("deleted-empty").classList.remove("hidden");
        $("del-hint").textContent = "";
        _delUpdateBtn();
    }
}

// تغيير الجدول → نصفّر البحث ونعرض الأحدث
$("del-table").addEventListener("change", (e) => {
    const s = $("del-search"); if (s) s.value = "";
    loadDeleted(e.target.value, "");
});

// البحث (debounced) — بيستعلم السيرفر عشان يلاقي الصفوف القديمة بره الـ500
let _delSearchTimer;
$("del-search").addEventListener("input", () => {
    clearTimeout(_delSearchTimer);
    _delSearchTimer = setTimeout(() => {
        const t = $("del-table").value;
        if (t) loadDeleted(t);
    }, 300);
});

// أي تغيير checkbox: لو تحديد الكل اتفعّل، شيل التحديد عن المخفي (يحترم البحث)؛ وحدّث الزر
$("deleted-table").addEventListener("change", (e) => {
    if (e.target.classList && e.target.classList.contains("pz-ck-all") && e.target.checked) {
        document.querySelectorAll("#deleted-tbody tr").forEach(r => {
            if (r.style.display === "none") {
                const c = r.querySelector(".pz-ck-row");
                if (c) { c.checked = false; r.classList.remove("pz-sel"); }
            }
        });
    }
    _delUpdateBtn();
});

// استرجاع المحدد (جماعي)
$("restore-selected").addEventListener("click", async () => {
    const table = $("del-table").value;
    const pks = _delSelectedPks();
    if (!pks.length) return;
    const ok = await pzConfirm({
        titleAr: "استرجاع المحدد", titleEn: "Restore selected",
        messageAr: T("restoreSelConfirm")(pks.length), messageEn: T("restoreSelConfirm")(pks.length),
    });
    if (!ok) return;
    const btn = $("restore-selected");
    btn.disabled = true;
    try {
        const res = await pzPostJSON(`${location.pathname}api/restore`, { table, pks });
        const data = await res.json();
        if (data.success) {
            const restored = data.restored != null ? data.restored : pks.length;
            showNotif(T("restoredMsg")(restored, pks.length), restored > 0 ? "ok" : "error");
            _delRefreshAfterRestore(table);
        } else {
            showNotif(data.message || "فشل الاسترجاع", "error");
            btn.disabled = false;
        }
    } catch (_) { showNotif(T("connErr"), "error"); btn.disabled = false; }
});
