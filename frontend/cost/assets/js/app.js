// ====== app.js — المنسِّق الرئيسي (ES Module entry point) ======
import * as state from './state.js';
import { translations } from './config.js';
import * as charts from './charts.js';
import * as map from './map.js';
import { autoLoadFromApi } from './data.js';
import * as tables from './tables.js';
import * as alerts from './alerts.js';
import { fmtNum } from './utils.js';

// ─── تاريخ الفلتر (من DOM) ───
function _getStartMs() {
    if (!state.dateFilterActive) return null;
    const v = document.getElementById('startDateFilter')?.value;
    return v ? new Date(v).getTime() : null;
}
function _getEndMs() {
    if (!state.dateFilterActive) return null;
    const v = document.getElementById('endDateFilter')?.value;
    return v ? new Date(v + 'T23:59:59').getTime() : null;
}

// ─── ربط Drill-down: يُحدِّث Timeline عند النقر على الرسم ───
charts.setDrillChangeCallback(() => {
    const projectId = document.getElementById('globalProjectFilter').value;
    const pool = state.filteredProjectIds !== null
        ? state.projectsData.filter(p => state.filteredProjectIds.has(p.id))
        : state.projectsData;
    const projects = projectId === 'all' ? pool : pool.filter(p => p.id === projectId);
    charts.refreshTimelineChart(projects, _getStartMs(), _getEndMs());
});

// ─── callbacks المستخدَمة مع data.js ───
const dataCallbacks = {
    showLoading: showLoadingOverlay,
    getLang:     () => state.currentLang,
    onDataReady: _onDataReady
};

// ─── ما يحدث بعد تحميل Excel بنجاح ───
function _onDataReady(newData, { rawTx, defaultDateMin, defaultDateMax }) {
    state.setRawTx(rawTx);
    // خريطة ثابتة تفصيل→فئة (للـcross-filter: فلترة جدول التفاصيل بالفئة)
    const detToCat = {};
    rawTx.forEach(t => { if (t.det) detToCat[t.det] = t.cat || 'أخرى'; });
    state.setDetToCat(detToCat);
    state.setCatGen(null); state.setCatDet(null);
    state.setDateFilterActive(false);
    state.setFilteredAgg(null);
    state.setFilteredProjectIds(null);

    if (defaultDateMin) {
        document.getElementById('startDateFilter').value = defaultDateMin;
        state.setDefaultDateMin(defaultDateMin);
    }
    if (defaultDateMax) {
        document.getElementById('endDateFilter').value = defaultDateMax;
        state.setDefaultDateMax(defaultDateMax);
    }

    state.setProjectsData(newData);
    charts.destroyCharts();
    charts.resetDrillState();

    const filter = document.getElementById('globalProjectFilter');
    filter.innerHTML = `<option value="all">${state.currentLang==='ar'?'كل المشاريع':'All Projects'}</option>`;
    populateProjectFilter();

    charts.initCharts(document.body.getAttribute('data-theme') || 'light');

    const zones = [...new Set(newData.map(p => p.zone).filter(z => z && z !== 'غير محدد'))];
    map.rebuildZoneFilters(zones, {
        onTimelineFilterChange: (activeProjects) => {
            charts.refreshTimelineChart(activeProjects, _getStartMs(), _getEndMs());
            tables.updateKPIs(activeProjects);
        }
    });

    map.renderMarkers('all', newData);
    updateDashboardData('all');
    alerts.generateAlerts(_onAlertClick);
}

// ─── تهيئة التطبيق ───
function init() {
    const savedTheme = (window.pzTheme ? pzTheme.effective() : (localStorage.getItem('theme') || 'light'));
    document.body.setAttribute('data-theme', savedTheme);
    document.getElementById('themeToggleBtn').innerHTML = '<i class="fa-solid fa-palette"></i>';

    // مفتاح لغة موحّد pz_lang (نقرأ lang القديم كـ fallback للتوافق)
    state.setCurrentLang(localStorage.getItem('pz_lang') || localStorage.getItem('lang') || 'ar');
    charts.resetDrillState();

    populateProjectFilter();
    applyLanguage(state.currentLang);
    map.initMap();
    charts.initCharts(savedTheme);
    charts.setCatFilterChangeCallback(_onCatChange);
    updateDashboardData('all');
    alerts.generateAlerts(_onAlertClick);
    autoLoadFromApi(dataCallbacks);
    _initEventListeners();
}
document.addEventListener('DOMContentLoaded', init);

// ─── تعبئة Dropdown المشاريع ───
function populateProjectFilter() {
    const filter = document.getElementById('globalProjectFilter');
    const frag   = document.createDocumentFragment();
    state.projectsData.forEach(p => {
        const opt = document.createElement('option');
        opt.value = p.id;
        opt.textContent = state.currentLang === 'ar' ? p.nameAr : p.nameEn;
        frag.appendChild(opt);
    });
    filter.appendChild(frag);
}

// ─── فلتر التاريخ ───
function onDateFilterChange() {
    state.setDateFilterActive(true);
    applyGlobalFilters();
}

// ─── إعادة ضبط الفلاتر ───
function resetFilters() {
    document.getElementById('globalProjectFilter').value = 'all';
    if (state.defaultDateMin) document.getElementById('startDateFilter').value = state.defaultDateMin;
    if (state.defaultDateMax) document.getElementById('endDateFilter').value   = state.defaultDateMax;

    state.setDateFilterActive(false);
    state.setFilteredAgg(null);
    state.setFilteredProjectIds(null);
    charts.resetDrillState();

    updateDashboardData('all');
    map.renderMarkers('all', state.projectsData);
}

// ─── التصفية الشاملة ───
function applyGlobalFilters() {
    const projectId = document.getElementById('globalProjectFilter').value;
    const startMs   = _getStartMs();
    const endMs     = _getEndMs();

    if (state.dateFilterActive && (startMs !== null || endMs !== null) && state.rawTx.length) {
        const filtered = state.rawTx.filter(tx => {
            if (tx.dateMs === null) return false;
            if (startMs !== null && tx.dateMs < startMs) return false;
            if (endMs   !== null && tx.dateMs > endMs)   return false;
            return true;
        });

        const projCat = {}, projType = {}, projTotal = {}, projDet = {};
        filtered.forEach(tx => {
            if (!projTotal[tx.proj]) {
                projTotal[tx.proj] = 0; projCat[tx.proj] = {};
                projType[tx.proj]  = [0,0,0,0,0]; projDet[tx.proj] = {};
            }
            projTotal[tx.proj] += tx.val;
            const catKey = tx.cat || 'أخرى';
            projCat[tx.proj][catKey] = (projCat[tx.proj][catKey] || 0) + tx.val;
            projType[tx.proj][tx.catIdx] += tx.val;
            const detKey = tx.det || 'أخرى';
            projDet[tx.proj][detKey] = (projDet[tx.proj][detKey] || 0) + tx.val;
        });

        const activeCodes = new Set(Object.keys(projTotal));
        state.setFilteredProjectIds(new Set(state.projectsData.filter(p => activeCodes.has(p.code)).map(p => p.id)));
        state.setFilteredAgg({ projCat, projType, projTotal, projDet });
    } else {
        state.setFilteredProjectIds(null);
        state.setFilteredAgg(null);
    }

    updateDashboardData(projectId);
    if (projectId !== 'all') {
        map.focusMapOnProject(projectId);
    } else {
        const pool = state.filteredProjectIds !== null
            ? state.projectsData.filter(p => state.filteredProjectIds.has(p.id))
            : state.projectsData;
        map.renderMarkers('all', pool);
    }
}

// ─── تحديث اللوحة ───
function updateDashboardData(projectId) {
    const pool = state.filteredProjectIds !== null
        ? state.projectsData.filter(p => state.filteredProjectIds.has(p.id))
        : state.projectsData;
    const activeProjects = projectId === 'all' ? pool : pool.filter(p => p.id === projectId);

    _lastProjectId = projectId;
    const fagg = state.filteredAgg;
    let totalCost = 0, totalCW = 0, totalCV = 0;
    activeProjects.forEach(p => {
        // إجمالي التكلفة: لو فيه فلتر فئة (عام) نحسب الفئة دي بس، وإلا الإجمالي
        if (state.catGen) {
            const cm = (fagg && fagg.projCat[p.code]) || p.costsByCategory || {};
            totalCost += (cm[state.catGen] || 0) / 1e9;
        } else {
            totalCost += fagg?.projTotal[p.code] != null ? fagg.projTotal[p.code] / 1e9 : p.totalCost;
        }
        totalCW   += p.contractWorks;
        totalCV   += p.contractValue;
    });

    document.getElementById('kpiTotalCost').textContent     = fmtNum(totalCost * 1000, 3) + 'M';
    document.getElementById('kpiContractWorks').textContent = fmtNum(totalCW, 3) + 'M';
    document.getElementById('kpiContractValue').textContent = fmtNum(totalCV * 1000, 3) + 'M';
    // نسبة استهلاك العقد = إجمالي التكلفة ÷ (إجمالي الأعمال التعاقدية + قيمة التعاقد)
    // توحيد للمليون: التكلفة والقيمة مخزّنة /1e9 (×1000=M)، الأعمال مخزّنة /1e6 (=M مباشرة)
    const costM  = totalCost * 1000;
    const denomM = totalCW + totalCV * 1000;
    document.getElementById('kpiContractUsage').textContent = (denomM > 0 ? ((costM / denomM) * 100).toFixed(2) : '0.00') + '%';

    // لوحة التواريخ
    const isAr      = state.currentLang === 'ar';
    const mLbl      = isAr ? 'شهر' : 'Month(s)';
    const dLbl      = isAr ? 'يوم' : 'Day(s)';
    const fmtDur    = (mo, d) => (!mo && !d) ? '-' : `${Math.round(mo)} ${mLbl} (${Math.round(d).toLocaleString()} ${dLbl})`;

    if (projectId !== 'all' && activeProjects.length > 0) {
        const p = activeProjects[0];
        document.getElementById('dateContract').textContent     = p.dates.contract    || '-';
        document.getElementById('datePlannedStart').textContent = p.dates.plannedStart || '-';
        document.getElementById('datePlannedEnd').textContent   = p.dates.plannedEnd   || '-';
        document.getElementById('dateActualStart').textContent  = p.dates.actualStart  || '-';
        document.getElementById('dateActualEnd').textContent    = p.dates.actualEnd    || '-';
        document.getElementById('durDaysVal').textContent       = fmtDur(p.durationMonths, p.durationDays);
        document.getElementById('elapsedDaysVal').textContent   = (p.elapsedDays||0).toLocaleString() + ' ' + dLbl;
    } else {
        ['dateContract','datePlannedStart','datePlannedEnd','dateActualStart','dateActualEnd']
            .forEach(id => { document.getElementById(id).textContent = '-'; });
        const tmo = activeProjects.reduce((s,p) => s + (p.durationMonths||0), 0);
        const td  = activeProjects.reduce((s,p) => s + (p.durationDays||0), 0);
        const te  = activeProjects.reduce((s,p) => s + (p.elapsedDays||0), 0);
        document.getElementById('durDaysVal').textContent     = fmtDur(tmo, td);
        document.getElementById('elapsedDaysVal').textContent = te.toLocaleString() + ' ' + dLbl;
    }

    tables.updateCostTables(activeProjects);
    tables.updateModalInfo(activeProjects);
    charts.updateChartsData(activeProjects);
    charts.refreshTimelineChart(activeProjects, _getStartMs(), _getEndMs());
    _renderCatChips();
}

// ─── cross-filter بالفئة (الضغط على الدونات) ───
let _lastProjectId = 'all';
function _onCatChange() { updateDashboardData(_lastProjectId); }   // إعادة رسم عناصر البُعد الفئوي

// شارة الفلتر (اسم الفئة + ×) فوق كل تبويب
function _renderCatChips() {
    const mk = (host, cat, clear) => {
        const el = document.getElementById(host);
        if (!el) return;
        if (!cat) { el.innerHTML = ''; el.style.display = 'none'; return; }
        el.style.display = '';
        el.innerHTML =
            `<span class="cat-chip"><i class="fa-solid fa-filter"></i>` +
            `<b>${cat.replace(/[<>&]/g, '')}</b>` +
            `<button class="cat-chip-x" title="مسح الفلتر" aria-label="مسح">&times;</button></span>`;
        el.querySelector('.cat-chip-x').addEventListener('click', clear);
    };
    mk('catChipGen', state.catGen, () => { state.setCatGen(null); _onCatChange(); });
    mk('catChipDet', state.catDet, () => { state.setCatDet(null); _onCatChange(); });
}

// ─── اللغة والثيم ───
function toggleLanguage() {
    state.setCurrentLang(state.currentLang === 'ar' ? 'en' : 'ar');
    localStorage.setItem('pz_lang', state.currentLang);

    const filter  = document.getElementById('globalProjectFilter');
    const savedId = filter.value;
    filter.innerHTML = `<option value="all">${state.currentLang==='ar'?'كل المشاريع':'All Projects'}</option>`;
    populateProjectFilter();
    filter.value = savedId;

    applyLanguage(state.currentLang);
    charts.updateChartLabels();
    updateDashboardData(savedId);
    alerts.generateAlerts(_onAlertClick);
}

function applyLanguage(lang) {
    // الاتجاه ثابت RTL — مايتقلبش مع اللغة (مرحلة 1). النص يتبع لغته عبر dir=auto.
    document.documentElement.setAttribute('lang', lang);
    document.querySelectorAll('[data-i18n]').forEach(el => {
        const k = el.getAttribute('data-i18n');
        if (translations[lang][k]) el.textContent = translations[lang][k];
    });
    document.querySelectorAll('[data-i18n-data]').forEach(el => {
        const v = el.getAttribute('data-i18n-data');
        el.textContent = translations[lang][v] || v;
    });
}

function toggleTheme() {
    const t = document.body.getAttribute('data-theme') === 'dark' ? 'light' : 'dark';
    document.body.setAttribute('data-theme', t);
    localStorage.setItem('theme', t);
    document.getElementById('themeToggleBtn').innerHTML = t==='dark' ? '<i class="fa-solid fa-sun"></i>' : '<i class="fa-solid fa-moon"></i>';
    charts.updateChartThemes(t);
}

// التبويبات من pz-tabbar — side-effect: إعادة حساب حجم الخريطة عند فتح تبويب التوزيع
function _onTabChange(e) {
    if (e.detail.tab === 'geographic-tab') {
        const mi = map.getMapInstance();
        if (mi) setTimeout(() => mi.invalidateSize(), 100);
    }
}

// ─── المودال (pzModal) ───
let _detailsModal = null;
function openDetailsModal()  { _detailsModal = pzModal({ content: document.getElementById('detailsModal-content'), closable: false }); }
function closeDetailsModal() { if (_detailsModal) { _detailsModal.close(); _detailsModal = null; } }

// ─── callback التنبيهات (يُمرَّر لـ alerts.js لتفادي الاعتماد الدائري) ───
function _onAlertClick(projectId) {
    document.getElementById('globalProjectFilter').value = projectId;
    applyGlobalFilters();
    alerts.toggleAlertsDropdown();
}

// ─── Loading Overlay ───
function showLoadingOverlay(show, msg) {
    const el = document.getElementById('loadingOverlay');
    el.classList.toggle('hidden', !show);   // آلية موحّدة مع pz-loading.css
    if (msg) document.getElementById('loadingMsg').innerHTML =
        msg.split('\n').map(l => `<span>${l}</span>`).join('<br>');
}

// ─── ربط event listeners بعد تحميل DOM ───
function _initEventListeners() {
    document.getElementById('globalProjectFilter').addEventListener('change', applyGlobalFilters);
    document.getElementById('resetFiltersBtn').addEventListener('click', resetFilters);
    document.getElementById('startDateFilter').addEventListener('change', onDateFilterChange);
    document.getElementById('endDateFilter').addEventListener('change', onDateFilterChange);
    document.getElementById('alertsBellBtn').addEventListener('click', alerts.toggleAlertsDropdown);
    document.getElementById('alertsCloseBtn').addEventListener('click', alerts.toggleAlertsDropdown);
    document.getElementById('langToggleBtn').addEventListener('click', toggleLanguage);
    document.getElementById('themeToggleBtn').addEventListener('click', (e) => {
        if (window.pzTheme) { e.stopPropagation(); pzTheme._openMenu(document.getElementById('themeToggleBtn')); }
        else toggleTheme();
    });
    if (window.pzTheme) window.addEventListener('pztheme', () => {
        // الثيمات الملوّنة الفاتحة تُعامَل كـ light في الرسوم
        charts.updateChartThemes(pzTheme.isDark() ? 'dark' : 'light');
    });
    document.getElementById('drillUpBtn').addEventListener('click', charts.drillUpTimeline);
    document.getElementById('openDetailsModalBtn').addEventListener('click', openDetailsModal);
    document.querySelector('.tabs-container').addEventListener('pz-tab:change', _onTabChange);
    // الخلفية/ESC بيتولّاهم pzModal؛ زر (×) جوّه المحتوى بينده closeDetailsModal
    document.getElementById('closeDetailsModalBtn').addEventListener('click', closeDetailsModal);
}
