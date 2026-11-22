// ====== tables.js — ملء جداول التكاليف والتفاصيل والمتجاوزين ======
import * as state from './state.js';
import { translations } from './config.js';
import { escapeHtml, fmtNum } from './utils.js';

// حالة فرز جدول "التكلفة حسب البنود" — بتفضل ثابتة بعد إعادة البناء (تغيير الفلتر)
// col: 'name' (نوع التكلفة) | 'total' (إجمالي/نسبة — نفس الترتيب) · dir: 'asc'|'desc'
let itemsSort = { col: 'total', dir: 'desc' };
let detSort   = { col: 'total', dir: 'desc' };   // فرز جدول التفاصيل
let _itemsProjects = null;          // آخر projects — عشان إعادة البناء عند الضغط على الهيدر
let _itemsSortWired = false;        // ربط مستمعي الهيدر مرة واحدة
let _detSortWired = false;
let _unitWired = false;

// صيغة عرض عمود «إجمالي التكلفة»:
//   short = مختصر ذكي (لاحقة تلقائية B/M/K + خانة عشرية واحدة، بلا كوما) — أسهل قراءة
//   full  = الرقم الكامل بالكوما (بلا لاحقة) — للدقة
let itemsMode = 'short', detMode = 'short';
const _MODE_NEXT = { short: 'full', full: 'short' };
const _MODE_LBL = { short: 'مختصر', full: 'كامل' };
function _abbr(vRaw) {
    var n = Number(vRaw) || 0, a = Math.abs(n), s;
    if (a >= 1e9)      s = (n / 1e9).toFixed(1) + 'B';
    else if (a >= 1e6) s = (n / 1e6).toFixed(1) + 'M';
    else if (a >= 1e3) s = (n / 1e3).toFixed(1) + 'K';
    else               return String(Math.round(n));
    return s.replace('.0', '');   // 88.0K → 88K
}
function _fmtMoney(vRaw, mode) {
    return mode === 'full' ? fmtNum(vRaw, 0) : _abbr(vRaw);
}

function _sortItems(entries) {
    const s = itemsSort.dir === 'asc' ? 1 : -1;
    return entries.slice().sort((a, b) => {
        if (itemsSort.col === 'name') return s * String(a[0]).localeCompare(String(b[0]), 'ar');
        return s * (a[1] - b[1]);   // total/نسبة: كلاهما بيتناسب مع القيمة
    });
}

// رؤوس أعمدة جدول البنود فقط (مش جدول التفاصيل اللي بيستخدم نفس الكلاسات)
function _itemsHeadThs() {
    const t = document.getElementById('costItemsTable');
    return t ? t.querySelectorAll('thead th') : [];
}

// مؤشّر السهم على رأس الأعمدة (▲/▼) للعمود النشِط
function _updateItemsSortArrows() {
    const ths = _itemsHeadThs();
    const map = ['name', 'total', 'total'];   // ترتيب الأعمدة: نوع / إجمالي / نسبة
    ths.forEach((th, i) => {
        let a = th.querySelector('.sort-arrow');
        if (!a) { a = document.createElement('span'); a.className = 'sort-arrow'; th.appendChild(a); }
        a.textContent = (map[i] === itemsSort.col) ? (itemsSort.dir === 'asc' ? ' ▲' : ' ▼') : '';
    });
}

function _wireItemsSort() {
    if (_itemsSortWired) return;
    const ths = _itemsHeadThs();
    if (!ths.length) return;
    const map = ['name', 'total', 'total'];
    ths.forEach((th, i) => {
        th.style.cursor = 'pointer';
        th.title = 'اضغط للترتيب';
        th.addEventListener('click', () => {
            const col = map[i];
            if (itemsSort.col === col) itemsSort.dir = (itemsSort.dir === 'asc' ? 'desc' : 'asc');
            else { itemsSort.col = col; itemsSort.dir = (col === 'name' ? 'asc' : 'desc'); }
            if (_itemsProjects) updateCostTables(_itemsProjects);   // إعادة بناء بنفس الفلتر
        });
    });
    _itemsSortWired = true;
}

// فرز عام (بالاسم أو بالقيمة)
function _sortBy(entries, s) {
    const m = s.dir === 'asc' ? 1 : -1;
    return entries.slice().sort((a, b) =>
        s.col === 'name' ? m * String(a[0]).localeCompare(String(b[0]), 'ar') : m * (a[1] - b[1]));
}

// ── فرز جدول التفاصيل (بالضغط على الرأس) ──
function _detHeadThs() {
    const t = document.getElementById('detailsTable');
    return t ? t.querySelectorAll('thead th[data-sortk]') : [];
}
function _updateDetSortArrows() {
    _detHeadThs().forEach(th => {
        let a = th.querySelector('.sort-arrow');
        if (!a) { a = document.createElement('span'); a.className = 'sort-arrow'; th.appendChild(a); }
        a.textContent = (th.getAttribute('data-sortk') === detSort.col) ? (detSort.dir === 'asc' ? ' ▲' : ' ▼') : '';
    });
}
function _wireDetSort() {
    if (_detSortWired) return;
    const ths = _detHeadThs();
    if (!ths.length) return;
    ths.forEach(th => {
        th.style.cursor = 'pointer';
        th.title = 'اضغط للترتيب';
        th.addEventListener('click', () => {
            const col = th.getAttribute('data-sortk');
            if (detSort.col === col) detSort.dir = (detSort.dir === 'asc' ? 'desc' : 'asc');
            else { detSort.col = col; detSort.dir = (col === 'name' ? 'asc' : 'desc'); }
            if (_itemsProjects) updateCostTables(_itemsProjects);
        });
    });
    _detSortWired = true;
}

// ── زر تبديل الوحدة (M/K/H) للجدولين — يفضل ثابت ──
function _wireUnitToggles() {
    if (_unitWired) return;
    const bi = document.getElementById('itemsUnitBtn');
    const bd = document.getElementById('detUnitBtn');
    if (bi) { bi.textContent = _MODE_LBL[itemsMode]; bi.addEventListener('click', e => {
        e.stopPropagation();   // مايفعّلش فرز العمود
        itemsMode = _MODE_NEXT[itemsMode]; bi.textContent = _MODE_LBL[itemsMode];
        if (_itemsProjects) updateCostTables(_itemsProjects);
    }); }
    if (bd) { bd.textContent = _MODE_LBL[detMode]; bd.addEventListener('click', e => {
        e.stopPropagation();
        detMode = _MODE_NEXT[detMode]; bd.textContent = _MODE_LBL[detMode];
        if (_itemsProjects) updateCostTables(_itemsProjects);
    }); }
    if (bi || bd) _unitWired = true;
}

export function updateCostTables(projects) {
    _itemsProjects = projects;
    _wireUnitToggles();
    const fagg = state.filteredAgg;
    const lang = state.currentLang;

    // ── جدول "التكلفة حسب البنود الرئيسية" (N فئة ديناميكية) ──
    const catMap = {};
    if (fagg?.projCat) {
        projects.forEach(p => {
            const pc = fagg.projCat[p.code];
            if (pc) Object.entries(pc).forEach(([cat,v]) => {
                const key = cat || 'أخرى';
                catMap[key] = (catMap[key]||0)+v;
            });
        });
    } else if (state.rawTx.length) {
        const codes = new Set(projects.map(p => p.code));
        state.rawTx.forEach(tx => {
            if (!codes.has(tx.proj)) return;
            const key = tx.cat || 'أخرى';
            catMap[key] = (catMap[key]||0)+tx.val;
        });
    } else {
        projects.forEach(p => p.costs.forEach(c => { catMap[c.type] = (catMap[c.type]||0)+c.val; }));
    }

    const grandTotal = Object.values(catMap).reduce((s, v) => s + v, 0);
    let catEntries = _sortItems(Object.entries(catMap));   // فرز حسب اختيار المستخدم (ثابت)
    // cross-filter: لو فيه فئة مختارة من الدونات، الجدول يعرض صفها بس
    if (state.catGen) catEntries = catEntries.filter(([k]) => k === state.catGen);
    const shownTotal = catEntries.reduce((s, [, v]) => s + v, 0);

    const tbodyItems = document.querySelector('#costItemsTable tbody');
    if (tbodyItems) {
        tbodyItems.innerHTML = '';
        const fragCat = document.createDocumentFragment();
        catEntries.forEach(([cat, cost]) => {
            const i     = cat.indexOf('-');
            const short = i !== -1 ? cat.slice(i+1).trim() : cat.trim();
            const pct   = grandTotal > 0 ? ((cost/grandTotal)*100).toFixed(1)+'%' : '0%';
            const tr    = document.createElement('tr');
            tr.innerHTML = `
                <td title="${escapeHtml(cat)}">${escapeHtml(short)}</td>
                <td class="data-bar-cell">
                    <div class="data-bar" style="width:${pct};"></div>
                    <span class="bar-val">${_fmtMoney(cost, itemsMode)}</span>
                </td>
                <td style="text-align:center;font-size:11px;color:var(--text-muted);white-space:nowrap;">${pct}</td>`;
            fragCat.appendChild(tr);
        });
        tbodyItems.appendChild(fragCat);
    }
    _wireItemsSort();
    _updateItemsSortArrows();
    const tfootItems = document.querySelector('#costItemsTable tfoot');
    if (tfootItems) {
        const footPct = grandTotal > 0 ? ((shownTotal / grandTotal) * 100).toFixed(1) + '%' : '100%';
        tfootItems.innerHTML = `<tr>
            <td data-i18n="totalGeneral">${translations[lang].totalGeneral}</td>
            <td style="text-align:start;">${_fmtMoney(shownTotal, itemsMode)}</td>
            <td style="text-align:center;">${footPct}</td>
        </tr>`;
    }

    // ── جدول تفاصيل المشروع (عمود "تفاصيل التكاليف") ──
    const tbodyDet = document.querySelector('#detailsTable tbody');
    if (tbodyDet) {
        tbodyDet.innerHTML = '';
        const detMap = {};
        projects.forEach(p => {
            const dd = fagg?.projDet?.[p.code] || p.detailsByCode || {};
            Object.entries(dd).forEach(([k,v]) => {
                const key = k || 'أخرى';
                detMap[key] = (detMap[key]||0)+v;
            });
        });
        const detTotal = Object.values(detMap).reduce((a,b)=>a+b, 0);
        // cross-filter: لو فيه فئة مختارة من donut4، نعرض التفاصيل التابعة ليها بس (det ابن cat)
        let detEntries = _sortBy(Object.entries(detMap), detSort);
        if (state.catDet) detEntries = detEntries.filter(([det]) => (state.detToCat[det] || 'أخرى') === state.catDet);
        const shownDet = detEntries.reduce((a,[,v])=>a+v, 0);
        const fragDet  = document.createDocumentFragment();
        detEntries.forEach(([det,v]) => {
            const tr = document.createElement('tr');
            tr.innerHTML = `
                <td>${escapeHtml(det)}</td>
                <td style="text-align:center">${_fmtMoney(v, detMode)}</td>
                <td style="text-align:center">${detTotal>0?((v/detTotal)*100).toFixed(2)+'%':'0.00%'}</td>`;
            fragDet.appendChild(tr);
        });
        tbodyDet.appendChild(fragDet);
        _wireDetSort(); _updateDetSortArrows();
        const tfootDet = document.querySelector('#detailsTable tfoot');
        if (tfootDet) {
            const dp = detTotal > 0 ? ((shownDet/detTotal)*100).toFixed(2) + '%' : '100.00%';
            tfootDet.innerHTML = `<tr>
                <td data-i18n="totalGeneral">${translations[lang].totalGeneral}</td>
                <td style="text-align:center">${_fmtMoney(shownDet, detMode)}</td>
                <td style="text-align:center">${dp}</td>
            </tr>`;
        }
    }

    // ── جدول المتجاوزين للميزانية (ديناميكي مع date filter) ──
    const countOver = updateKPIs(projects);
    const tbodyOver = document.querySelector('#overBudgetTable tbody');
    tbodyOver.innerHTML = '';
    const fragOver = document.createDocumentFragment();
    state.projectsData.forEach(p => {
        const actual = fagg?.projTotal[p.code] != null ? fagg.projTotal[p.code]/1e9 : p.totalCost;
        const pct    = p.totalContract > 0 ? (actual/p.totalContract)*100 : 0;
        if (p.contractStatus !== 'Hold' && pct < 90) return;
        const reason = p.contractStatus === 'Hold'
            ? '<span style="color:#e74c3c;font-weight:700">Hold</span>'
            : `<span style="color:#e74c3c;font-weight:700">${pct.toFixed(1)}%</span>`;
        const tr = document.createElement('tr');
        tr.setAttribute('data-zone', p.zone);
        tr.innerHTML = `
            <td style="text-align:center">${reason}</td>
            <td>${escapeHtml(lang==='ar'?p.nameAr:p.nameEn)}</td>`;
        fragOver.appendChild(tr);
    });
    const trTotal = document.createElement('tr');
    trTotal.className = 'total-row';
    trTotal.innerHTML = `
        <td style="text-align:center;">${countOver}</td>
        <td data-i18n="totalOverBudget">${translations[lang].totalOverBudget}</td>`;
    fragOver.appendChild(trTotal);
    tbodyOver.appendChild(fragOver);
}

export function updateKPIs(projects) {
    const fagg = state.filteredAgg;
    const lang = state.currentLang;
    let countOver = 0;
    state.projectsData.forEach(p => {
        const actual = fagg?.projTotal[p.code] != null ? fagg.projTotal[p.code]/1e9 : p.totalCost;
        const pct    = p.totalContract > 0 ? (actual/p.totalContract)*100 : 0;
        if (p.contractStatus === 'Hold' || pct >= 90) countOver++;
    });
    const overEl = document.getElementById('overBudgetProjectsCount');
    if (overEl) overEl.textContent = countOver;

    const delay   = projects.reduce((s,p) => s+(p.startDelayDays||0), 0);
    const delayEl = document.getElementById('totalDelayDaysVal');
    if (delayEl) {
        const lbl = lang==='ar' ? ' يوم' : ' Days';
        delayEl.textContent = delay>=1000 ? (delay/1000).toFixed(1)+'K'+lbl : delay.toLocaleString()+lbl;
    }
    return countOver;
}

export function updateModalInfo(projects) {
    const lang    = state.currentLang;
    const mHealth = projects.some(p => p.health === 'Critical') ? 'Critical'
                  : projects.some(p => p.health === 'Warning')  ? 'Warning' : 'Excellent';
    if (projects.length === 1) {
        const p = projects[0];
        document.getElementById('detailsPM').textContent         = p.manager;
        document.getElementById('detailsOwner').textContent      = p.owner;
        document.getElementById('detailsConsultant').textContent = p.consultant;
        document.getElementById('detailsStatus').textContent     = translations[lang][p.health];
        document.getElementById('detailsNotes').textContent      = p.notesAr;
    } else {
        document.getElementById('detailsPM').textContent         = 'م. أحمد عبد السلام / محمد رأفت';
        document.getElementById('detailsOwner').textContent      = 'الشركة المصرية لتطوير البنية التحتية';
        document.getElementById('detailsConsultant').textContent = 'مكتب الاستشارات الهندسية الدولي / دار الهندسة';
        document.getElementById('detailsStatus').textContent     = translations[lang][mHealth] || mHealth;
        document.getElementById('detailsNotes').textContent      = 'يوجد مشاريع متجاوزة للميزانية قيد المتابعة الفنية والمراجعة الدورية.';
    }
}
