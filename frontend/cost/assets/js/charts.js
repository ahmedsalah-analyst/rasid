// ====== charts.js — منطق الرسوم البيانية + Drill-down الزمني ======
import * as state from './state.js';
import { generateColors, escapeHtml, fmtNum } from './utils.js';

// حالة داخلية خاصة بالـ module
let chartsList = {};

// ─── plugin: نسبة مئوية خارج القطاع بخط واصل (leader line) — للـpie/doughnut ───
// بيرسم لكل قطاع: خط من حافته لبرّه + النسبة عند النهاية. بيوزّع الليبلات رأسيًا
// على كل جهة عشان ما تتراكبش (قدر الإمكان). اللون = لون القطاع، النص = لون الثيم.
const outsidePctPlugin = {
    id: 'outsidePct',
    afterDraw(chart) {
        const meta = chart.getDatasetMeta(0);
        const arcs = meta && meta.data ? meta.data : [];
        const ds = chart.data.datasets[0] || {};
        const data = ds.data || [];
        const total = data.reduce((a, b) => a + (+b || 0), 0);
        if (!total || !arcs.length) return;
        const ctx = chart.ctx;
        const cx = arcs[0].x, cy = arcs[0].y;
        const tc = (getComputedStyle(document.body).getPropertyValue('--text-main') || '#0f172a').trim();
        const left = [], right = [];
        arcs.forEach((arc, i) => {
            const v = +data[i] || 0; if (v <= 0) return;
            const ang = (arc.startAngle + arc.endAngle) / 2;
            const cos = Math.cos(ang), sin = Math.sin(ang);
            const r = arc.outerRadius;
            const o = {
                pct: v / total * 100,
                color: (Array.isArray(ds.backgroundColor) ? ds.backgroundColor[i] : ds.backgroundColor) || '#888',
                sx: cx + cos * r, sy: cy + sin * r,          // حافة القطاع
                ex: cx + cos * (r + 9), ey: cy + sin * (r + 9), // الكوع
                cos: cos
            };
            (cos >= 0 ? right : left).push(o);
        });
        ctx.save();
        ctx.font = '700 10px Tajawal, sans-serif';
        ctx.textBaseline = 'middle';
        const gap = 13;
        const drawSide = (arr, dir) => {   // dir=1 يمين · -1 شمال
            arr.sort((a, b) => a.ey - b.ey);
            for (let k = 1; k < arr.length; k++)
                if (arr[k].ey - arr[k - 1].ey < gap) arr[k].ey = arr[k - 1].ey + gap;
            const bot = chart.chartArea.bottom - 2;
            for (let k = arr.length - 1; k > 0; k--)
                if (arr[k].ey > bot) arr[k].ey = arr[k - 1].ey;   // اسحب لفوق لو طفح
            const labelX = cx + dir * (Math.max(...arcs.map(a => a.outerRadius)) + 22);
            arr.forEach(o => {
                ctx.beginPath();
                ctx.moveTo(o.sx, o.sy);
                ctx.lineTo(o.ex, o.ey);
                ctx.lineTo(labelX - dir * 3, o.ey);
                ctx.strokeStyle = o.color; ctx.lineWidth = 1; ctx.stroke();
                ctx.fillStyle = tc || '#0f172a';
                ctx.textAlign = dir > 0 ? 'left' : 'right';
                ctx.fillText(o.pct.toFixed(1) + '%', labelX, o.ey);
            });
        };
        drawSide(right, 1);
        drawSide(left, -1);
        ctx.restore();
    }
};
const _OUTSIDE_PAD = { top: 16, bottom: 16, left: 46, right: 46 };
let _drillState = { level: 'year', year: null, quarter: null };
let _onDrillChange = null;

export function setDrillChangeCallback(fn) { _onDrillChange = fn; }
export function resetDrillState() { _drillState = { level: 'year', year: null, quarter: null }; }

// cross-filter بالفئة: callback بينده لما نضغط قسم في الدونات (app.js بيعيد الرسم)
let _onCatChange = null;
export function setCatFilterChangeCallback(fn) { _onCatChange = fn; }

// ألوان مبهتة للأقسام غير المختارة (تظليل الاختيار جوّه الدونات)
function _fade(col) {
    if (String(col)[0] !== '#') return col;   // hsl/غير hex — سيبه
    const c = String(col).replace('#', '');
    if (c.length < 6) return col;
    const r = parseInt(c.slice(0, 2), 16), g = parseInt(c.slice(2, 4), 16), b = parseInt(c.slice(4, 6), 16);
    return `rgba(${r},${g},${b},0.18)`;
}
function _dimColors(cats, colors, sel) {
    if (!sel) return colors;
    return cats.map((k, i) => (k === sel ? colors[i] : _fade(colors[i])));
}
// عند الضغط على قسم: toggle (نفس القسم يلغي) · فراغ = مسح
function _onArcClick(chart, cats, setter, current, els) {
    const cat = (els && els.length) ? cats[els[0].index] : null;
    setter((cat && current !== cat) ? cat : null);
    if (_onCatChange) _onCatChange();
}

// ─── تهيئة الرسوم ───
export function initCharts(theme = 'light') {
    const tc = theme === 'dark' ? '#f8fafc' : '#0f172a';

    const circleTooltip = {
        callbacks: {
            label: ctx => {
                const total = ctx.dataset.data.reduce((a, b) => a + b, 0);
                const pct   = total > 0 ? ((ctx.raw / total) * 100).toFixed(1) : '0';
                return ` ${ctx.label}: ${fmtNum(ctx.raw * 1000, 3)}M  (${pct}%)`;
            }
        }
    };
    const barTooltip = { callbacks: { label: ctx => ` ${fmtNum(ctx.raw * 1000, 3)}M` } };
    // تسميات القيم فوق الأعمدة (align: 'end' للأفقي / 'top' للرأسي)
    const valueLabels = align => ({
        anchor: 'end', align, clamp: true,
        formatter: v => fmtNum(v * 1000, 1) + 'M',
        font: { family: 'Tajawal', size: 9, weight: 'bold' },
        color: tc
    });
    // رسم دائري (doughnut/pie) بالإعدادات المشتركة — onClick اختياري
    const circleChart = (id, type, onClick) => new Chart(document.getElementById(id), {
        type,
        data: { labels: [], datasets: [{ data: [], backgroundColor: [], borderWidth: 1 }] },
        options: { responsive: true, maintainAspectRatio: false, layout: { padding: _OUTSIDE_PAD }, ...(onClick && { onClick }),
            plugins: { legend: { display: false }, tooltip: circleTooltip, datalabels: { display: false } } },
        plugins: [outsidePctPlugin]
    });

    chartsList.donut1 = circleChart('donutChart1', 'doughnut',
        (e, els) => _onArcClick(chartsList.donut1, chartsList.donut1.$cats || [], state.setCatGen, state.catGen, els));
    chartsList.pie1 = circleChart('pieChart1', 'pie');
    chartsList.barHorizontal = new Chart(document.getElementById('horizontalBarChart1'), {
        type: 'bar',
        data: { labels: [], datasets: [{ data: [], backgroundColor: [], barThickness: 16 }] },
        options: {
            indexAxis: 'y', responsive: true, maintainAspectRatio: false,
            plugins: {
                legend: { display: false },
                tooltip: barTooltip,
                datalabels: valueLabels('end')
            },
            scales: {
                x: { ticks: { color: tc, font: { family: 'Tajawal', size: 9 }, callback: v => fmtNum(v * 1000, 0) + 'M' } },
                y: { ticks: { color: tc, font: { family: 'Tajawal', size: 10 } } }
            }
        }
    });

    // Timeline — Drill-down: Year → Quarter → Month
    chartsList.timeline = new Chart(document.getElementById('timelineChartCanvas'), {
        type: 'bar',
        data: { labels: [], datasets: [{ data: [], backgroundColor: '#b81d56', barPercentage: 0.6 }] },
        options: {
            responsive: true, maintainAspectRatio: false,
            layout: { padding: { bottom: 12 } },
            plugins: { legend: { display: false }, tooltip: { callbacks: { label: ctx => ` ${fmtNum(ctx.raw * 1000, 3)}M` } }, datalabels: { display: false } },
            scales: {
                x: { ticks: { color: tc, font: { family: 'Tajawal', size: 9 } } },
                y: { ticks: { color: tc, font: { family: 'Tajawal', size: 10 }, callback: v => fmtNum(v * 1000, 1) + 'M' } }
            },
            onClick: (evt, elements) => {
                if (elements.length > 0 && _drillState.level !== 'month') {
                    drillDownTimeline(chartsList.timeline.data.labels[elements[0].index]);
                }
            }
        }
    });
    chartsList.donut4 = circleChart('donutChart4', 'doughnut',
        (e, els) => _onArcClick(chartsList.donut4, chartsList.donut4.$cats || [], state.setCatDet, state.catDet, els));
    chartsList.barVertical4 = new Chart(document.getElementById('verticalBarChart4'), {
        type: 'bar',
        data: { labels: [], datasets: [{ data: [], backgroundColor: [], borderRadius: 4 }] },
        options: {
            responsive: true, maintainAspectRatio: false,
            layout: { padding: { top: 16 } },
            plugins: {
                legend: { display: false },
                tooltip: barTooltip,
                datalabels: valueLabels('top')
            },
            scales: {
                x: { ticks: { color: tc, font: { family: 'Tajawal', size: 9 } } },
                y: { ticks: { color: tc, font: { family: 'Tajawal', size: 10 }, callback: v => fmtNum(v * 1000, 0) + 'M' } }
            }
        }
    });
}

export function destroyCharts() {
    Object.values(chartsList).forEach(c => { if (c?.destroy) c.destroy(); });
    chartsList = {};
}

// ─── تحديث بيانات الـ 5 رسوم (N فئة من عمود التكلفة) ───
export function updateChartsData(projects) {
    if (!chartsList.donut1) return;
    const fagg   = state.filteredAgg;
    const catMap = {};
    projects.forEach(p => {
        const catData = (fagg && fagg.projCat[p.code]) || p.costsByCategory || {};
        Object.entries(catData).forEach(([cat, rawVal]) => {
            const key = cat || 'أخرى';
            catMap[key] = (catMap[key] || 0) + rawVal;
        });
    });
    const fullKeys  = Object.keys(catMap);
    const catLabels = fullKeys.map(k => {
        const i = k.indexOf('-');
        return (i !== -1 ? k.slice(i+1).trim() : k.trim()) || k;
    });
    const catBn     = fullKeys.map(k => catMap[k] / 1e9);
    const catColors = generateColors(fullKeys.length);
    const setChart  = (chart, lbl, dat, col) => {
        if (!chart) return;
        chart.data.labels = lbl;
        chart.data.datasets[0].data = dat;
        if (col) chart.data.datasets[0].backgroundColor = col;
        chart.update();
    };
    // تظليل الاختيار (cross-filter): الأقسام غير المختارة تبهت. العام=catGen · التفاصيل=catDet
    const genColors = _dimColors(fullKeys, catColors, state.catGen);
    const detColors = _dimColors(fullKeys, catColors, state.catDet);
    setChart(chartsList.donut1,        catLabels, catBn, genColors);
    setChart(chartsList.pie1,          catLabels, catBn, genColors);
    setChart(chartsList.barHorizontal, catLabels, catBn, genColors);
    setChart(chartsList.donut4,        catLabels, catBn, detColors);
    setChart(chartsList.barVertical4,  catLabels, catBn, detColors);
    if (chartsList.donut1) chartsList.donut1.$cats = fullKeys;   // مفاتيح الفئات الكاملة (للـonClick)
    if (chartsList.donut4) chartsList.donut4.$cats = fullKeys;
    _buildDonutLegend('donutLegend1', catLabels, catBn, catColors);
    _buildDonutLegend('donutLegend4', catLabels, catBn, catColors);
    _buildDonutLegend('pieLegend',    catLabels, catBn, catColors);
}

function _buildDonutLegend(legendId, labels, bn, colors) {
    const el = document.getElementById(legendId);
    if (!el) return;
    el.innerHTML = labels.map((lbl, i) => {
        const val = fmtNum(bn[i] * 1000, 2);
        return `<div style="display:flex;align-items:center;gap:5px;padding:3px 0;border-bottom:1px solid var(--border-color);">
            <span style="width:9px;height:9px;border-radius:50%;background:${colors[i]};flex-shrink:0;"></span>
            <span style="flex:1;color:var(--text-main);font-size:10px;line-height:1.3;">${escapeHtml(lbl)}</span>
            <span style="color:var(--text-muted);font-size:10px;white-space:nowrap;">${val}M</span>
        </div>`;
    }).join('');
}

// ─── ألوان الثيم ───
export function updateChartThemes(theme) {
    const tc = theme === 'dark' ? '#f8fafc' : '#0f172a';
    for (const chart of Object.values(chartsList)) {
        if (chart.options.plugins?.legend?.labels) chart.options.plugins.legend.labels.color = tc;
        if (chart.options.plugins?.datalabels?.color != null) chart.options.plugins.datalabels.color = tc;
        if (chart.options.scales?.x?.ticks) chart.options.scales.x.ticks.color = tc;
        if (chart.options.scales?.y?.ticks) chart.options.scales.y.ticks.color = tc;
        chart.update();
    }
}

export function updateChartLabels() {
    updateChartThemes(document.body.getAttribute('data-theme') || 'light');
}

// ─── Timeline Hierarchy ───
// يقرأ state.rawTx, state.dateFilterActive, state.currentLang مباشرة
function getTimelineChartData(projects, startMs, endMs) {
    const projCodes = new Set(projects.map(p => p.code));
    const lang = state.currentLang;
    const MONTH_EN = ['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'];
    const MONTH_AR = ['يناير','فبراير','مارس','أبريل','مايو','يونيو',
                      'يوليو','أغسطس','سبتمبر','أكتوبر','نوفمبر','ديسمبر'];

    const txs = (state.rawTx || []).filter(tx => {
        if (!projCodes.has(tx.proj) || tx.dateMs === null) return false;
        if (state.catGen && (tx.cat || 'أخرى') !== state.catGen) return false;   // cross-filter بالفئة
        if (state.dateFilterActive) {
            if (startMs !== null && tx.dateMs < startMs) return false;
            if (endMs   !== null && tx.dateMs > endMs)   return false;
        }
        return true;
    });

    const sums = {};
    txs.forEach(tx => {
        const d = new Date(tx.dateMs);
        const y = d.getFullYear(), m = d.getMonth(), q = Math.ceil((m + 1) / 3);
        let key;
        if (_drillState.level === 'year') {
            key = String(y);
        } else if (_drillState.level === 'quarter') {
            if (y !== _drillState.year) return;
            key = `Q${q}`;
        } else {
            if (y !== _drillState.year || q !== _drillState.quarter) return;
            key = lang === 'ar' ? MONTH_AR[m] : MONTH_EN[m];
        }
        sums[key] = (sums[key] || 0) + tx.val;
    });

    let keys;
    if (_drillState.level === 'year') {
        keys = Object.keys(sums).sort();
    } else if (_drillState.level === 'quarter') {
        keys = ['Q1','Q2','Q3','Q4'].filter(k => sums[k] !== undefined);
    } else {
        const qMNs = lang === 'ar'
            ? [['يناير','فبراير','مارس'],['أبريل','مايو','يونيو'],
               ['يوليو','أغسطس','سبتمبر'],['أكتوبر','نوفمبر','ديسمبر']]
            : [['Jan','Feb','Mar'],['Apr','May','Jun'],['Jul','Aug','Sep'],['Oct','Nov','Dec']];
        keys = qMNs[_drillState.quarter - 1].filter(k => sums[k] !== undefined);
    }
    return { labels: keys, data: keys.map(k => (sums[k] || 0) / 1e9) };
}

export function refreshTimelineChart(projects, startMs, endMs) {
    if (!chartsList.timeline || !state.rawTx.length) return;
    const td = getTimelineChartData(projects, startMs, endMs);
    chartsList.timeline.data.labels = td.labels;
    chartsList.timeline.data.datasets[0].data = td.data;
    chartsList.timeline.update();
    updateTimelineBreadcrumb();
}

function updateTimelineBreadcrumb() {
    const lang  = state.currentLang;
    const btn   = document.getElementById('drillUpBtn');
    const crumb = document.getElementById('drillBreadcrumb');
    if (!btn || !crumb) return;
    if (_drillState.level === 'year') {
        btn.style.display = 'none';
        crumb.textContent = lang === 'ar' ? '📅 السنوات' : '📅 Years';
    } else if (_drillState.level === 'quarter') {
        btn.style.display = 'inline-flex';
        crumb.textContent = `${lang === 'ar' ? '📅 الأرباع' : '📅 Quarters'} — ${_drillState.year}`;
    } else {
        btn.style.display = 'inline-flex';
        crumb.textContent = `${lang === 'ar' ? '📅 الأشهر' : '📅 Months'} — ${_drillState.year} Q${_drillState.quarter}`;
    }
}

function drillDownTimeline(label) {
    if (_drillState.level === 'year') {
        _drillState = { level: 'quarter', year: parseInt(label), quarter: null };
    } else if (_drillState.level === 'quarter') {
        _drillState = { ..._drillState, level: 'month', quarter: parseInt(label.replace('Q', '')) };
    }
    if (_onDrillChange) _onDrillChange();
}

export function drillUpTimeline() {
    if (_drillState.level === 'month') {
        _drillState = { ..._drillState, level: 'quarter', quarter: null };
    } else if (_drillState.level === 'quarter') {
        _drillState = { level: 'year', year: null, quarter: null };
    }
    if (_onDrillChange) _onDrillChange();
}
