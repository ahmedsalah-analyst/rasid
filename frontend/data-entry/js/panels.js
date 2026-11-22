// panels.js — الهَب المركزي: إدارة اللوحة النشِطة (renderPanels)، الفوتر السياقي،
// الأكورديون، توسيع السايدبار، ومحرّر البيانات + ربط الأعمدة (المتداخلين مع اللوحة).
// بيستورد دوال التحميل من مميزات الكروت، وبيسجّل نفسه كـrenderer في state.
import { $, RT, showNotif, ceLog, edEsc, edAttr } from "./core.js";
import { S, setActive, setRenderer } from "./state.js";
import { uoLoad } from "./myops.js";
import { revTable, revToolbar, revBlank, revLoad } from "./review.js";
import { teLoad } from "./tableedit.js";
import { rowSyncForm, rowL } from "./rowentry.js";
import { refLoad } from "./reference.js";

// ══════════ محرّر البيانات inline (نصوص + حالة) ══════════
const EDT_STR = {
    ar: { editor: "محرّر البيانات", console: "سجل العمليات", page: (p, t) => `صفحة ${p} من ${t}`,
          saved: (n) => `تم حفظ ${n} خلية`, missing: "أعمدة مطلوبة ناقصة", extra: "أعمدة زيادة (مش في الجدول)",
          loading: "جاري التحميل…", noedits: "مفيش تعديلات للحفظ", needfile: "افتح ملف واختر الجدول والشيت الأول",
          errs: (n) => `${n} خلية فيها مشكلة`, ok: "مفيش أخطاء ظاهرة" },
    en: { editor: "Data editor", console: "Operations Console", page: (p, t) => `Page ${p} of ${t}`,
          saved: (n) => `Saved ${n} cells`, missing: "Missing required columns", extra: "Extra columns (not in table)",
          loading: "Loading…", noedits: "No edits to save", needfile: "Open a file and pick table + sheet first",
          errs: (n) => `${n} cell(s) with issues`, ok: "No visible errors" }
};
const edt = () => EDT_STR[(pzI18n.getLang && pzI18n.getLang() === "en") ? "en" : "ar"];

let edPage = 1, edPages = 1, edSize = 100, edEdits = {};

// ══════════ إدارة اللوحة الرئيسية — الكروت هي المتحكّم ══════════
function _panelHideAll() {
    document.querySelector(".console-box").classList.add("hidden");
    $("ce-empty").classList.add("hidden");
    $("ce-editor").classList.add("hidden");
    $("ce-rowentry").classList.add("hidden");
    $("ce-review").classList.add("hidden");
    $("ce-tableedit").classList.add("hidden");
    $("ce-mapping").classList.add("hidden");
    const rf = $("ce-reference"); if (rf) rf.classList.add("hidden");
    const uv = $("ce-uo-view"); if (uv) uv.classList.add("hidden");
}
export function renderPanels() {
    _panelHideAll();
    // الكروت الإحصائية تختفي في «تعديل الجدول» و«مراجعة البيانات» (ملهاش لازمة هناك)
    const sg = document.querySelector(".stat-grid");
    if (sg) sg.classList.toggle("hidden", S.activeSec === "edittable" || S.activeSec === "review" || S.activeSec === "reference");
    // الفوتر السياقي الموحّد: يعرض مجموعة القسم النشِط (mapping←editor←activeSec)
    $("ce-editor-fab-label").textContent = S.edOn ? edt().console : edt().editor;
    ceFootShow();
    if (S.mapOn) {   // ربط الأعمدة (فوتر) يطغى على الكل
        $("ce-mapping").classList.remove("hidden");
        $("ce-view-icon").textContent = "swap_horiz"; $("ce-view-title").textContent = RT("mapColumns");
        ceMarkActiveCard(null); return;
    }
    if (S.edOn) {   // محرّر البيانات (فوتر) يطغى على أي كارت
        $("ce-editor").classList.remove("hidden");
        $("ce-view-icon").textContent = "edit_note"; $("ce-view-title").textContent = edt().editor;
        ceMarkActiveCard(null); return;
    }
    if (S.activeSec === "myops") {
        $("ce-uo-view").classList.remove("hidden");
        $("ce-view-icon").textContent = "history"; $("ce-view-title").textContent = RT("secMyOps");
        if ($("ce-uo-table").value) uoLoad(); else $("ce-uo-list").innerHTML = "";
    } else if (S.activeSec === "download" || S.activeSec === "excel") {
        document.querySelector(".console-box").classList.remove("hidden");
        $("ce-view-icon").textContent = "terminal"; $("ce-view-title").textContent = edt().console;
    } else if (S.activeSec === "row") {
        $("ce-rowentry").classList.remove("hidden");
        $("ce-view-icon").textContent = "note_add"; $("ce-view-title").textContent = rowL().open;
        rowSyncForm();
    } else if (S.activeSec === "review") {
        $("ce-review").classList.remove("hidden");
        $("ce-view-icon").textContent = "fact_check"; $("ce-view-title").textContent = RT("secReview");
        if (revTable()) { revToolbar(true); revLoad(); } else { revBlank(); }
    } else if (S.activeSec === "edittable") {
        $("ce-tableedit").classList.remove("hidden");
        $("ce-view-icon").textContent = "edit_square"; $("ce-view-title").textContent = RT("secEditTable");
        if ($("ce-edit-table").value) teLoad(1); else { $("ce-te-content").innerHTML = ""; $("ce-te-status").textContent = ""; }
    } else if (S.activeSec === "reference") {
        $("ce-reference").classList.remove("hidden");
        $("ce-view-icon").textContent = "list_alt"; $("ce-view-title").textContent = RT("secReference");
        if ($("ce-reftable").value) refLoad(); else { $("ce-ref-content").innerHTML = ""; $("ce-ref-status").textContent = ""; $("ce-ref-count").textContent = ""; }
    } else {
        $("ce-empty").classList.remove("hidden");
        $("ce-view-icon").textContent = ""; $("ce-view-title").textContent = "";
    }
    ceMarkActiveCard(S.activeSec);
}
setRenderer(renderPanels);   // state.setActive هينده renderPanels من دلوقتي

// ── الفوتر السياقي الموحّد (#ce-footer) ──
function _footGrp(name) { return document.querySelector('#ce-footer [data-foot="' + name + '"]'); }
export function ceMountFooter() {   // نقل العناصر المقيمة في البانلات/السايدبار جوّه مجموعات الفوتر (نفس الـID، listeners سليمة)
    const mv = (grp, ...ids) => { const g = _footGrp(grp); ids.forEach(id => { const el = $(id); if (g && el) g.appendChild(el); }); };
    mv("editor", "ce-editor-save", "ce-editor-pager");
    mv("mapping", "ce-map-auto");
    mv("row", "ce-row-actions");
    mv("myops", "ce-uo-undo");   // قبل العدّاد
    mv("review", "ce-rev-pager");
    mv("edittable", "ce-te-pager");
}
function ceFootShow() {
    const f = S.mapOn ? "mapping" : (S.edOn ? "editor" : S.activeSec);
    document.querySelectorAll("#ce-footer .ce-foot-grp").forEach(g => {
        g.style.display = (g.dataset.foot === f) ? "" : "none";
    });
}
// علامة بصرية على الكارت النشِط (عشان اليوزر يعرف مين فاتح اللوحة)
function ceMarkActiveCard(sec) {
    const map = { download: '.ce-card[data-sec="download"]', excel: '.ce-card[data-sec="excel"]',
                  row: "#ce-rowcard", review: "#ce-revcard", edittable: "#ce-editcard",
                  reference: "#ce-refcard" };
    document.querySelectorAll(".ce-card").forEach(c => c.classList.remove("is-active"));
    if (sec && map[sec]) { const el = document.querySelector(map[sec]); if (el) el.classList.add("is-active"); }
}

function edOpen() {
    if (!$("ce-table").value || !$("ce-sheet").value) { showNotif(edt().needfile, "error"); return; }
    S.edOn = true;
    renderPanels();
    edLoad(1);
}
function edClose() {
    S.edOn = false;
    $("ce-editor").classList.remove("fs");
    $("ce-fullscreen").querySelector(".material-symbols-outlined").textContent = "fullscreen";
    renderPanels();
}
// تغيير الجدول/الشيت = ربط أعمدة جديد (نصفّر الـmapping القديم)
$("ce-table").addEventListener("change", () => { S.mapping = {}; if (S.edOn) edClose(); if (S.mapOn) mapClose(); });
$("ce-sheet").addEventListener("change", () => { S.mapping = {}; if (S.edOn) edClose(); if (S.mapOn) mapClose(); });
// فوتر محرّر البيانات — شغّال دايمًا؛ لو مفيش شيت يقول «حمّل شيت الأول»
$("ce-editor-fab").addEventListener("click", () => {
    if (S.edOn) edClose();
    else edOpen();   // edOpen يطلّع «حمّل شيت الأول» لو مفيش شيت
});

// ══════════ ربط الأعمدة (Column Mapping) ══════════
function mapOpen() {
    if (!$("ce-table").value || !$("ce-sheet").value) { showNotif(edt().needfile, "error"); return; }
    if (S.edOn) edClose();
    S.mapOn = true; renderPanels(); mapLoad();
}
function mapClose() { S.mapOn = false; renderPanels(); }
$("ce-mapping-fab").addEventListener("click", () => (S.mapOn ? mapClose() : mapOpen()));
$("ce-map-back").addEventListener("click", mapClose);   // رجوع للكونسول من فوتر ربط الأعمدة
$("ce-map-auto").addEventListener("click", () => { S.mapping = {}; mapLoad(true); });

async function mapLoad(reAuto) {
    const t = $("ce-table").value, s = $("ce-sheet").value;
    $("ce-map-status").textContent = "…"; $("ce-map-content").innerHTML = "";
    try {
        const d = await (await fetch(`/api/mapping-suggest?table=${encodeURIComponent(t)}&sheet=${encodeURIComponent(s)}`)).json();
        if (!d.success) { $("ce-map-status").textContent = d.message || "خطأ"; return; }
        // لو أول مرة أو مطابقة تلقائية → ابدأ من الـauto
        if (reAuto || !Object.keys(S.mapping).length) {
            S.mapping = {};
            d.excel_cols.forEach(ec => { S.mapping[ec] = d.auto[ec] || ""; });
        }
        const opt = (sel) => `<option value=""${!sel ? " selected" : ""}>— تجاهل —</option>` +
            d.db_cols.map(c => `<option value="${edAttr(c)}"${c === sel ? " selected" : ""}>${edEsc(c)}</option>`).join("");
        const rows = d.excel_cols.map(ec => {
            const sel = S.mapping[ec] || "";
            const warn = sel ? "" : ' class="map-skip"';
            return `<div class="map-row"${warn}>
                <div class="map-ex">${edEsc(ec)}</div>
                <span class="material-symbols-outlined map-arrow">arrow_back</span>
                <select class="map-sel" data-ex="${edAttr(ec)}">${opt(sel)}</select></div>`;
        }).join("");
        // تنبيه للأعمدة المطلوبة اللي مفيش حاجة متربوطة بيها
        const mapped = new Set(Object.values(S.mapping).filter(Boolean));
        const unmatched = d.db_cols.filter(c => !mapped.has(c));
        const note = unmatched.length ? `<p class="ce-hint map-note">أعمدة الجدول من غير مصدر: ${unmatched.map(edEsc).join("، ")}</p>` : "";
        const head = `<div class="map-head">
                <div class="map-ex"><span class="material-symbols-outlined">table_view</span> ${RT("mapExcelSide")}</div>
                <span class="map-arrow"></span>
                <div class="map-sel-h"><span class="material-symbols-outlined">database</span> ${RT("mapDbSide")}</div></div>`;
        $("ce-map-content").innerHTML = note + head + rows;
        $("ce-map-status").textContent = "";
    } catch (_) { $("ce-map-status").textContent = "خطأ في الاتصال"; }
}
$("ce-map-content").addEventListener("change", (e) => {
    const sel = e.target.closest(".map-sel"); if (!sel) return;
    S.mapping[sel.dataset.ex] = sel.value;
    sel.closest(".map-row").classList.toggle("map-skip", !sel.value);
});

async function edLoad(page) {
    edEdits = {};
    $("ce-editor-status").textContent = edt().loading;
    const table = $("ce-table").value, sheet = $("ce-sheet").value;
    try {
        const res = await fetch(`/api/sheet-data?table=${encodeURIComponent(table)}&sheet=${encodeURIComponent(sheet)}&page=${page}&page_size=${edSize}`);
        const d = await res.json();
        if (!d.success) { showNotif(d.message || "فشل التحميل", "error"); return; }
        edPage = d.page; edPages = d.pages || 1;
        edRender(d);
    } catch (_) { showNotif("خطأ في تحميل البيانات", "error"); }
}
function edRender(d) {
    const cols = d.columns, extra = new Set(d.extra_cols || []), issues = d.issues || {};
    const thead = `<thead><tr><th class="rownum">#</th>` +
        cols.map(c => `<th class="${extra.has(c) ? "col-extra" : ""}" title="${extra.has(c) ? edEsc(edt().extra) : ""}">${edEsc(c)}</th>`).join("") +
        `</tr></thead>`;
    const tbody = "<tbody>" + d.rows.map(r => {
        const i = r.__i, ri = issues[String(i)] || {};
        const tds = cols.map(c => {
            const val = r[c] == null ? "" : r[c], err = ri[c];
            return `<td class="${err ? "cell-err" : ""}"${err ? ` title="${edAttr(err)}"` : ""}>` +
                   `<input class="cell-input" data-i="${i}" data-col="${edAttr(c)}" value="${edAttr(String(val))}"></td>`;
        }).join("");
        return `<tr><td class="rownum">${i + 1}</td>${tds}</tr>`;
    }).join("") + "</tbody>";
    $("ce-grid").innerHTML = thead + tbody;
    $("ce-page-info").textContent = edt().page(edPage, edPages);
    $("ce-page-prev").disabled = edPage <= 1;
    $("ce-page-next").disabled = edPage >= edPages;
    const warns = [];
    if ((d.missing_cols || []).length) warns.push(`${edt().missing}: ${d.missing_cols.join("، ")}`);
    if ((d.extra_cols || []).length) warns.push(`${edt().extra}: ${d.extra_cols.join("، ")}`);
    const w = $("ce-editor-warn");
    if (warns.length) { w.innerHTML = warns.map(edEsc).join("<br>"); w.classList.remove("hidden"); }
    else w.classList.add("hidden");
    const errCount = Object.values(issues).reduce((a, o) => a + Object.keys(o).length, 0);
    $("ce-editor-status").textContent = errCount ? edt().errs(errCount) : edt().ok;
}
$("ce-grid").addEventListener("input", (e) => {
    const inp = e.target.closest(".cell-input"); if (!inp) return;
    edEdits[inp.dataset.i + "||" + inp.dataset.col] = { i: parseInt(inp.dataset.i, 10), col: inp.dataset.col, value: inp.value };
    inp.closest("td").classList.add("cell-dirty");
});
$("ce-editor-save").addEventListener("click", async () => {
    const edits = Object.values(edEdits);
    if (!edits.length) { showNotif(edt().noedits, "info"); return; }
    const table = $("ce-table").value, sheet = $("ce-sheet").value;
    $("ce-editor-save").disabled = true;
    try {
        const res = await pzPostJSON("/api/sheet-save", { table, sheet, edits });
        const d = await res.json();
        if (d.success) { showNotif(edt().saved(d.saved), "success"); ceLog(`✏️ ${edt().saved(d.saved)} — ${table}/${sheet}`, "ok"); edLoad(edPage); }
        else showNotif(d.message || "فشل الحفظ", "error");
    } catch (_) { showNotif("خطأ في الاتصال", "error"); }
    finally { $("ce-editor-save").disabled = false; }
});
$("ce-page-prev").addEventListener("click", () => { if (edPage > 1) edLoad(edPage - 1); });
$("ce-page-next").addEventListener("click", () => { if (edPage < edPages) edLoad(edPage + 1); });

function edSetFsIcon(on) {
    $("ce-fullscreen").querySelector(".material-symbols-outlined").textContent = on ? "fullscreen_exit" : "fullscreen";
}
$("ce-fullscreen").addEventListener("click", () => edSetFsIcon($("ce-editor").classList.toggle("fs")));
document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && $("ce-editor").classList.contains("fs")) {
        $("ce-editor").classList.remove("fs"); edSetFsIcon(false);
    }
});

// ══════════ الكروت هي المتحكّم: دوسة الكارت تفتح لوحته ══════════
function ceSecOf(card) {
    if (card.id === "ce-rowcard") return "row";
    if (card.id === "ce-revcard") return "review";
    if (card.id === "ce-editcard") return "edittable";
    if (card.id === "ce-refcard") return "reference";
    return card.getAttribute("data-sec");   // download | excel
}
// أكورديون: كارت واحد بس مفتوح — فتح كارت يقفل الباقي
document.querySelectorAll(".ce-card > .ce-card-head").forEach((h) => {
    h.addEventListener("click", () => {
        const card = h.parentElement;
        const willOpen = !card.classList.contains("open");
        document.querySelectorAll(".ce-card.open").forEach(c => { if (c !== card) c.classList.remove("open"); });
        card.classList.toggle("open", willOpen);
        if (S.edOn) edClose();
        setActive(willOpen ? ceSecOf(card) : null);
    });
});

// توسيع/تضييق السايدبار (عادي ↔ واسع) — يفضل محفوظ على الجهاز
(function () {
    const widen = $("ce-widen");
    if (!widen) return;
    if (localStorage.getItem("pz_sidebar_wide") === "1")
        document.body.classList.add("sidebar-wide");
    widen.addEventListener("click", () => {
        const wide = document.body.classList.toggle("sidebar-wide");
        localStorage.setItem("pz_sidebar_wide", wide ? "1" : "0");
    });
})();
