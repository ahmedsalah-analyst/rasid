// newtable.js — «جدول جديد من ملف Excel»: يرفع الملف، يعرض اقتراحات راصد لكل عمود
// (الاسم، النوع، الربط بجدول موجود) بكلام بسيط، والأدمن يعدّل ويعمل الجدول.
// (classic script — بيشارك النطاق العام مع core.js: $, showNotif, pzI18n, loadAvailableTables)

const NT_TXT = {
    ar: {
        kinds: { int: "رقم صحيح (زي 5 أو 120)", decimal: "رقم بكسور (زي 12.5)", date: "تاريخ", datetime: "تاريخ ووقت",
                 bool: "نعم / لا", text: "نص قصير", longtext: "نص طويل" },
        name: "الاسم في الجدول", kind: "نوع البيانات", link: "مربوط بجدول", noLink: "مش مربوط",
        req: "لازم يتملى", use: "خد العمود ده", samples: "أمثلة: ", blanks: (n) => ` · ${n} خانة فاضية`,
        byLabel: (t) => `«${t}» بالاسم`, byKey: (t) => `«${t}» بالكود`,
        all: " ✓", miss: (n) => ` (ناقص ${n})`, sameAs: (t) => `زي جدول «${t}»`,
        noteLabel: (t) => `هيتربط بجدول «${t}»: راصد هيخزّن كود كل اسم بدل الاسم نفسه. بعد كده تقدر تكتب الاسم في ملفات Excel أو تختاره من قائمة، وراصد مش هيقبل اسم مش موجود في «${t}».`,
        noteKey: (t) => `القيم دي أكواد من جدول «${t}». بعد كده تقدر تكتب الكود أو الاسم في ملفات Excel أو تختاره من قائمة، وراصد مش هيقبل حاجة مش موجودة في «${t}».`,
        notePossible: (ts) => `الأرقام دي ممكن تكون أكواد من: ${ts}. لو هي فعلاً أكواد من واحد منهم اختاره من «مربوط بجدول» — ولو مجرد أرقام (زي الكمية) سيبها.`,
        noteMissing: (t, vals, n) => `ممكن يتربط بجدول «${t}»، بس فيه ${n} قيمة مش موجودة هناك: ${vals}. ضيفهم في «${t}» الأول لو عايز تربطه.`,
        pkAuto: "رقم تلقائي لكل صف (1، 2، 3…)", pkCol: (h) => h, pkIs: "ده اللي بيميّز كل صف",
        cols: (n) => `الأعمدة (${n})`, create: (n) => `اعمل الجدول وارفع ${n} صف`, creating: "بنعمل الجدول…",
        reading: "بنقرا الملف…", tableName: "اكتب اسم للجدول الجديد",
        done: (t, n) => `اتعمل جدول «${t}» واترفع فيه ${n} صف.`, open: "افتح الجدول",
        access: "عشان الموظفين يشوفوه: من «المستخدمين» ادّيهم صلاحية على الجدول ده.",
        failed: "مفيش حاجة اتعملت — الصفوف دي فيها مشاكل، صلّحها في الملف وجرّب تاني:",
        line: "سطر الإكسيل", reason: "السبب"
    },
    en: {
        kinds: { int: "Whole number (like 5 or 120)", decimal: "Number with decimals (like 12.5)", date: "Date",
                 datetime: "Date and time", bool: "Yes / No", text: "Short text", longtext: "Long text" },
        name: "Name in the table", kind: "Type of data", link: "Linked to table", noLink: "Not linked",
        req: "Must be filled", use: "Use this column", samples: "e.g. ", blanks: (n) => ` · ${n} empty cells`,
        byLabel: (t) => `“${t}” by name`, byKey: (t) => `“${t}” by code`,
        all: " ✓", miss: (n) => ` (${n} missing)`, sameAs: (t) => `Same as table “${t}”`,
        noteLabel: (t) => `Linked to “${t}”: Rasid stores each name's code instead of the name. Later you can write the name in Excel files or pick it from a list, and Rasid won't accept a name that isn't in “${t}”.`,
        noteKey: (t) => `These values are codes from “${t}”. Later you can write the code or the name in Excel files or pick it from a list, and Rasid won't accept anything that isn't in “${t}”.`,
        notePossible: (ts) => `These numbers could be codes from: ${ts}. If they are, choose the table under “Linked to table” — if they are just numbers (like a quantity), leave it.`,
        noteMissing: (t, vals, n) => `This could link to “${t}”, but ${n} value(s) are not there: ${vals}. Add them to “${t}” first if you want the link.`,
        pkAuto: "An automatic number for each row (1, 2, 3…)", pkCol: (h) => h, pkIs: "This identifies each row",
        cols: (n) => `Columns (${n})`, create: (n) => `Create the table and add ${n} rows`, creating: "Creating the table…",
        reading: "Reading the file…", tableName: "Enter a name for the new table",
        done: (t, n) => `Table “${t}” was created with ${n} rows.`, open: "Open the table",
        access: "For employees to see it: give them access to this table under “Users”.",
        failed: "Nothing was created — these rows have problems. Fix them in the file and try again:",
        line: "Excel row", reason: "Reason"
    }
};
const ntT = () => NT_TXT[pzI18n.getLang() === "en" ? "en" : "ar"];
let ntState = null;      // آخر تحليل من السيرفر + اختيارات الأدمن

function _ntEl(tag, cls, txt) { const e = document.createElement(tag); if (cls) e.className = cls; if (txt != null) e.textContent = txt; return e; }
function _ntMsg(text, err) { const m = $("nt-msg"); m.textContent = text || ""; m.className = "nt-msg" + (err ? " err" : ""); }

async function _ntAnalyze(body, isFile) {
    _ntMsg(ntT().reading); $("nt-result").textContent = "";
    try {
        const res = isFile ? await fetch(`${location.pathname}api/new-table/analyze`, { method: "POST", body })
                           : await pzPostJSON(`${location.pathname}api/new-table/analyze`, body);
        const d = await res.json();
        if (!d.success) {
            _ntMsg(d.message, true);
            if (d.token) { ntState = { token: d.token, sheets: d.sheets, sheet: d.sheet, columns: [], rows: 0 }; _ntSheets(); }
            $("nt-body").hidden = !d.token; $("nt-cols").textContent = ""; $("nt-create").disabled = true;
            return;
        }
        _ntMsg("");
        d.columns.forEach(c => { c.use = true; });
        ntState = d;
        $("nt-table").value = d.table || "";
        _ntRender();
    } catch (_) { _ntMsg("Connection error", true); }
}

function _ntSheets() {
    const sel = $("nt-sheet"); sel.textContent = "";
    (ntState.sheets || []).forEach(s => { const o = _ntEl("option", null, s); o.value = s; o.selected = s === ntState.sheet; sel.appendChild(o); });
    $("nt-sheet-wrap").hidden = (ntState.sheets || []).length < 2;
}

function _ntPkOptions() {
    const sel = $("nt-pk"); sel.textContent = "";
    const auto = _ntEl("option", null, ntT().pkAuto); auto.value = "auto"; sel.appendChild(auto);
    ntState.columns.filter(c => c.unique && c.use && (c.kind === "int" || c.kind === "text")).forEach(c => {
        const o = _ntEl("option", null, ntT().pkCol(c.header)); o.value = String(c.index); sel.appendChild(o);
    });
    sel.value = [...sel.options].some(o => o.value === String(ntState.pk)) ? String(ntState.pk) : "auto";
    ntState.pk = sel.value === "auto" ? "auto" : Number(sel.value);
}

function _ntNote(c) {
    const t = ntT();
    if (c.index === ntState.pk) return null;
    if (c.link) {
        return { cls: "", text: c.link.by === "label" ? t.noteLabel(c.link.table) : t.noteKey(c.link.table) };
    }
    const full = c.links.filter(l => l.missing_count === 0);
    if (full.length) return { cls: "", text: t.notePossible([...new Set(full.map(l => `«${l.table}»`))].join(" / ")) };
    // ناقص كام قيمة: مفيد بس للأسماء والأكواد النصية — أرقام زي الكمية بتطابق أكواد بالصدفة
    const part = c.links.find(l => l.by === "label" || c.kind === "text");
    if (part) return { cls: "warn", text: t.noteMissing(part.table, part.missing.join("، "), part.missing_count) };
    return null;
}

function _ntColumn(c) {
    const t = ntT();
    const box = _ntEl("div", "nt-col" + (c.use ? "" : " off"));
    const head = _ntEl("div", "nt-col-head");
    const useLab = _ntEl("label"); const use = _ntEl("input"); use.type = "checkbox"; use.checked = c.use; use.title = t.use;
    use.addEventListener("change", () => { c.use = use.checked; if (!c.use && ntState.pk === c.index) ntState.pk = "auto"; _ntRender(); });
    useLab.append(use, document.createTextNode(c.header));
    head.appendChild(useLab);
    head.appendChild(_ntEl("span", "nt-samples", (c.samples.length ? t.samples + c.samples.join("، ") : "") + (c.blanks ? t.blanks(c.blanks) : "")));
    box.appendChild(head);

    const grid = _ntEl("div", "nt-grid");
    const nameLab = _ntEl("label", null, t.name); const name = _ntEl("input"); name.value = c.name; name.autocomplete = "off";
    name.addEventListener("input", () => { c.name = name.value.trim(); });
    nameLab.appendChild(name);

    const kindLab = _ntEl("label", null, t.kind); const kind = _ntEl("select");
    ntState.kinds.forEach(k => { const o = _ntEl("option", null, t.kinds[k]); o.value = k; kind.appendChild(o); });
    kind.value = c.kind;
    kind.addEventListener("change", () => { c.kind = kind.value; _ntRender(); });
    kindLab.appendChild(kind);

    const linkLab = _ntEl("label", null, t.link); const link = _ntEl("select");
    const none = _ntEl("option", null, t.noLink); none.value = ""; link.appendChild(none);
    c.links.forEach(l => {
        const o = _ntEl("option", null, (l.by === "label" ? t.byLabel(l.table) : t.byKey(l.table)) + (l.missing_count ? t.miss(l.missing_count) : t.all));
        o.value = l.table + "|" + l.by; o.disabled = l.missing_count > 0; link.appendChild(o);
    });
    link.value = c.link ? c.link.table + "|" + c.link.by : "";
    link.disabled = c.index === ntState.pk || !c.links.length;
    link.addEventListener("change", () => {
        const [tb, by] = link.value.split("|"); c.link = link.value ? { table: tb, by } : null; _ntRender();
    });
    linkLab.appendChild(link);
    if (c.link) { kind.disabled = true; kind.title = t.sameAs(c.link.table); }

    const reqLab = _ntEl("label", "nt-req"); const req = _ntEl("input"); req.type = "checkbox";
    const isPk = c.index === ntState.pk;
    req.checked = isPk || c.required; req.disabled = isPk;
    req.addEventListener("change", () => { c.required = req.checked; });
    reqLab.append(req, document.createTextNode(isPk ? t.pkIs : t.req));

    grid.append(nameLab, kindLab, linkLab, reqLab);
    box.appendChild(grid);
    const note = c.use ? _ntNote(c) : null;
    if (note) box.appendChild(_ntEl("p", "nt-note " + note.cls, note.text));
    return box;
}

function _ntRender() {
    if (!ntState) return;
    const t = ntT();
    $("nt-body").hidden = false;
    _ntSheets(); _ntPkOptions();
    const used = ntState.columns.filter(c => c.use).length;
    $("nt-cols-title").textContent = t.cols(used);
    const wrap = $("nt-cols"); wrap.textContent = "";
    ntState.columns.forEach(c => wrap.appendChild(_ntColumn(c)));
    $("nt-create").textContent = t.create(ntState.rows);
    $("nt-create").disabled = !used;
}

function _ntReset() {
    ntState = null; $("nt-body").hidden = true; $("nt-cols").textContent = ""; $("nt-file").value = "";
    $("nt-file-name").textContent = ""; _ntMsg("");
}

function _ntResult(d) {
    const t = ntT(), out = $("nt-result"); out.textContent = "";
    if (d.success) {
        const box = _ntEl("div", "nt-done");
        box.appendChild(_ntEl("div", null, "✓ " + t.done(d.table, d.rows)));
        const a = _ntEl("a", null, t.open + " ←"); a.href = "/data/?table=" + encodeURIComponent(d.table); a.target = "_top";
        box.appendChild(a);
        box.appendChild(_ntEl("div", "hint", t.access));
        out.appendChild(box);
        return;
    }
    const box = _ntEl("div", "nt-fail");
    box.appendChild(_ntEl("p", "nt-msg err", (d.message ? d.message + "\n" : "") + (d.failed_rows && d.failed_rows.length ? t.failed : "")));
    if (d.failed_rows && d.failed_rows.length) {
        const tbl = _ntEl("table", "pz-table pz-zebra"); const thead = _ntEl("thead"); const hr = _ntEl("tr");
        hr.append(_ntEl("th", null, t.line), _ntEl("th", null, t.reason)); thead.appendChild(hr); tbl.appendChild(thead);
        const tb = _ntEl("tbody");
        d.failed_rows.slice(0, 20).forEach(r => { const tr = _ntEl("tr"); tr.append(_ntEl("td", null, String(r["سطر الإكسيل"] ?? "")), _ntEl("td", null, String(r["سبب الفشل"] ?? ""))); tb.appendChild(tr); });
        tbl.appendChild(tb);
        const sc = _ntEl("div", "table-scroll"); sc.appendChild(tbl); box.appendChild(sc);
    }
    out.appendChild(box);
}

$("nt-file").addEventListener("change", () => {
    const f = $("nt-file").files[0];
    if (!f) return;
    $("nt-file-name").textContent = f.name;
    const fd = new FormData(); fd.append("file", f);
    _ntAnalyze(fd, true);
});
$("nt-sheet").addEventListener("change", () => { if (ntState) _ntAnalyze({ token: ntState.token, sheet: $("nt-sheet").value }); });
$("nt-pk").addEventListener("change", () => {
    if (!ntState) return;
    ntState.pk = $("nt-pk").value === "auto" ? "auto" : Number($("nt-pk").value);
    const c = ntState.columns.find(x => x.index === ntState.pk); if (c) { c.link = null; c.required = true; }
    _ntRender();
});
$("nt-cancel").addEventListener("click", _ntReset);
$("nt-create").addEventListener("click", async () => {
    if (!ntState) return;
    const t = ntT(), table = $("nt-table").value.trim();
    if (!table) { _ntMsg(t.tableName, true); $("nt-table").focus(); return; }
    const btn = $("nt-create"); btn.disabled = true; btn.textContent = t.creating; _ntMsg(""); $("nt-result").textContent = "";
    try {
        const body = {
            token: ntState.token, sheet: ntState.sheet, table, pk: ntState.pk,
            columns: ntState.columns.map(c => ({ index: c.index, name: c.name, kind: c.kind, required: c.required,
                                                 link: c.link, skip: !c.use }))
        };
        const d = await (await pzPostJSON(`${location.pathname}api/new-table/create`, body)).json();
        if (d.success) { _ntReset(); _ntResult(d); showNotif(t.done(d.table, d.rows)); loadAvailableTables(); return; }
        if (d.failed_rows) _ntResult(d); else _ntMsg(d.message, true);
    } catch (_) { _ntMsg("Connection error", true); }
    finally { if (ntState) _ntRender(); }
});

function newTableSetLang() { if (ntState) _ntRender(); }
