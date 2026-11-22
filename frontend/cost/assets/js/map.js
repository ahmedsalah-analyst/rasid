// ====== map.js — الخريطة التفاعلية وفلاتر المناطق ======
import * as state from './state.js';
import { escapeHtml } from './utils.js';
import { egyptCenter, getZoneColor } from './config.js';

// حالة داخلية للـ module
let mapInstance = null;
let markersList = [];

export function initMap() {
    mapInstance = L.map('map', { zoomControl: true }).setView(egyptCenter, 7);
    L.tileLayer('https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png', {
        attribution: '© OpenStreetMap contributors',
        // لو النت قطع والبلاطة فشلت: نعرض بلاطة شفافة بدل أيقونة صورة مكسورة،
        // فتبان خلفية الخريطة النضيفة والنقاط تفضل ظاهرة (تدهور رشيق)
        errorTileUrl: 'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///yH5BAEAAAAALAAAAAABAAEAAAIBRAA7'
    }).addTo(mapInstance);
}

export function getMapInstance() { return mapInstance; }

// ─── رسم المؤشرات — يقرأ state.filteredAgg و state.currentLang تلقائياً ───
export function renderMarkers(zoneFilter, projects) {
    if (!mapInstance) return;
    markersList.forEach(m => mapInstance.removeLayer(m));
    markersList = [];

    const filtered = zoneFilter === 'all'
        ? projects
        : projects.filter(p => p.zone === zoneFilter);
    if (!filtered.length) return;

    const fagg    = state.filteredAgg;
    const lang    = state.currentLang;
    const maxCost = Math.max(...filtered.map(p => p.totalCost)) || 1;
    const MIN_R = 8, MAX_R = 30;
    const bounds  = [];

    filtered.forEach(p => {
        const activeCost = fagg?.projTotal[p.code] != null
            ? fagg.projTotal[p.code] / 1e9 : p.totalCost;
        const radius = MIN_R + Math.sqrt(Math.max(0, activeCost) / maxCost) * (MAX_R - MIN_R);

        const marker = L.circleMarker(p.coords, {
            radius: Math.round(radius),
            fillColor: p.color, color: '#ffffff', weight: 2, fillOpacity: 0.85,
            projectId: p.id
        }).addTo(mapInstance);

        const isAr  = lang === 'ar';
        const pName = escapeHtml(isAr ? p.nameAr : p.nameEn);
        marker.bindPopup(`
            <div style="font-family:'Tajawal',sans-serif;min-width:200px;direction:${isAr?'rtl':'ltr'}">
                <div style="background:${p.color};color:#fff;padding:6px 10px;border-radius:4px 4px 0 0;font-weight:700;font-size:13px">${pName}</div>
                <table style="width:100%;border-collapse:collapse;font-size:12px">
                    <tr style="border-bottom:1px solid #eee">
                        <td style="padding:5px 8px;color:#666">${isAr?'مدير المشروع':'Project Manager'}</td>
                        <td style="padding:5px 8px;font-weight:600">${escapeHtml(p.manager)}</td>
                    </tr>
                    <tr style="border-bottom:1px solid #eee">
                        <td style="padding:5px 8px;color:#666">${isAr?'المنطقة':'Zone'}</td>
                        <td style="padding:5px 8px">
                            <span style="display:inline-block;width:10px;height:10px;border-radius:50%;background:${p.color};margin-${isAr?'left':'right'}:4px;vertical-align:middle"></span>
                            ${escapeHtml(p.zone)}
                        </td>
                    </tr>
                    <tr style="border-bottom:1px solid #eee">
                        <td style="padding:5px 8px;color:#666">${isAr?'حالة العقد':'Contract Status'}</td>
                        <td style="padding:5px 8px;font-weight:600;color:${p.contractStatus==='Hold'?'#e74c3c':'#27ae60'}">${escapeHtml(p.contractStatus)}</td>
                    </tr>
                    <tr>
                        <td style="padding:5px 8px;color:#666">${isAr?'إجمالي التكلفة':'Total Cost'}</td>
                        <td style="padding:5px 8px;font-weight:700;color:#074237">${(activeCost*1000).toFixed(3)}M</td>
                    </tr>
                </table>
            </div>`, { maxWidth: 280 });
        marker.on('mouseover', function() { this.openPopup(); });
        marker.on('mouseout',  function() { this.closePopup(); });

        markersList.push(marker);
        bounds.push(p.coords);
    });

    if (bounds.length > 0)
        mapInstance.fitBounds(bounds, { padding: [60,60], maxZoom: zoneFilter==='all' ? 9 : 12 });
}

// ─── تركيز على مشروع — يقرأ من state مباشرة ───
export function focusMapOnProject(projectId) {
    const p = state.projectsData.find(pr => pr.id === projectId);
    if (p && mapInstance) {
        const pool = state.filteredProjectIds !== null
            ? state.projectsData.filter(pr => state.filteredProjectIds.has(pr.id))
            : state.projectsData;
        renderMarkers(p.zone, pool);
        mapInstance.setView(p.coords, 12);
        const m = markersList.find(mk => mk.options.projectId === projectId);
        if (m) m.openPopup();
    }
}

// ─── بناء أزرار المناطق ───
// callbacks: { onTimelineFilterChange(activeProjects) }
// يظهر التلميح والـfade بس لو قائمة المناطق قابلة للتمرير ولسه مش في آخرها
function _setupZoneScrollHint() {
    const wrap = document.getElementById('zoneListWrap');
    const list = document.getElementById('zoneFilterList');
    if (!wrap || !list) return;
    const update = () => {
        const scrollable = list.scrollHeight > list.clientHeight + 4;
        wrap.classList.toggle('scrollable', scrollable);
        const atBottom = list.scrollTop + list.clientHeight >= list.scrollHeight - 4;
        wrap.classList.toggle('at-bottom', atBottom);
    };
    list.onscroll = update;
    requestAnimationFrame(update);
    setTimeout(update, 120);
}

export function rebuildZoneFilters(zones, callbacks = {}) {
    const { onTimelineFilterChange = () => {} } = callbacks;

    // ── أزرار الخريطة ──
    const geoList = document.getElementById('zoneFilterList');
    if (geoList) {
        geoList.innerHTML = '';
        const frag = document.createDocumentFragment();

        const allBtn = document.createElement('button');
        allBtn.className = 'zone-btn active';
        allBtn.title = state.currentLang === 'en' ? 'Show all zones on the map' : 'عرض كل المناطق على الخريطة';
        allBtn.onclick = function() {
            _activateGeoBtn(this);
            const pool = _getCurrentPool();
            renderMarkers('all', pool);
        };
        allBtn.innerHTML = `<span data-i18n-data="all">${state.currentLang==='en'?'All Zones':'كل المناطق'}</span>
            <span class="dot" style="background-color:var(--primary-green);"></span>`;
        frag.appendChild(allBtn);

        zones.forEach(zone => {
            const btn = document.createElement('button');
            btn.className = 'zone-btn';
            btn.dataset.zone = zone;
            btn.title = (state.currentLang === 'en' ? 'Filter the map by zone: ' : 'فلترة الخريطة على منطقة: ') + zone;
            btn.onclick = function() {
                _activateGeoBtn(this);
                renderMarkers(zone, _getCurrentPool());
            };
            btn.innerHTML = `<span>${escapeHtml(zone)}</span>
                <span class="dot" style="background-color:${getZoneColor(zone)};"></span>`;
            frag.appendChild(btn);
        });
        geoList.appendChild(frag);

        // عدّاد المناطق + تلميح «فيه كمان تحت»
        const countEl = document.getElementById('zoneCount');
        if (countEl) countEl.textContent = state.currentLang === 'en'
            ? `${zones.length} zones` : `${zones.length} منطقة`;
        _setupZoneScrollHint();
    }

    // ── دليل الألوان ──
    const mapLegend = document.getElementById('mapLegend');
    if (mapLegend) {
        const isAr = state.currentLang === 'ar';
        mapLegend.innerHTML =
            zones.map(z => `<div class="legend-item">
                <span class="legend-color" style="background:${getZoneColor(z)};"></span>
                <span>${escapeHtml(z)}</span>
            </div>`).join('') +
            `<div class="map-legend-size-hint">
                <span class="cs" style="width:8px;height:8px;"></span>
                <span class="cs" style="width:16px;height:16px;"></span>
                <span>${isAr?'حجم الدائرة = إجمالي التكلفة':'Circle size = Total Cost'}</span>
            </div>`;
    }

    // ── أزرار Timeline ──
    const timelineList = document.getElementById('timelineZoneList');
    if (timelineList) {
        timelineList.innerHTML = '';
        const frag = document.createDocumentFragment();

        const allTlBtn = document.createElement('button');
        allTlBtn.className = 'zone-btn active';
        allTlBtn.title = state.currentLang === 'en' ? 'Show all zones in the timeline' : 'عرض كل المناطق في الموقف الزمني';
        allTlBtn.onclick = function() { _filterZoneTimeline('all', this, onTimelineFilterChange); };
        allTlBtn.textContent = state.currentLang === 'en' ? 'All Zones' : 'كل المناطق';
        frag.appendChild(allTlBtn);

        zones.forEach(zone => {
            const btn = document.createElement('button');
            btn.className = 'zone-btn';
            btn.dataset.zone = zone;
            btn.title = (state.currentLang === 'en' ? 'Filter the timeline by zone: ' : 'فلترة الموقف الزمني على منطقة: ') + zone;
            btn.onclick = function() { _filterZoneTimeline(zone, this, onTimelineFilterChange); };
            btn.textContent = zone;
            frag.appendChild(btn);
        });
        timelineList.appendChild(frag);
    }
}

// ─── دوال داخلية ───
function _getCurrentPool() {
    return state.filteredProjectIds !== null
        ? state.projectsData.filter(p => state.filteredProjectIds.has(p.id))
        : state.projectsData;
}

function _activateGeoBtn(btn) {
    btn.parentElement.querySelectorAll('.zone-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
}

function _filterZoneTimeline(zone, btn, onFilterChange) {
    btn.parentElement.querySelectorAll('.zone-btn').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');

    document.querySelectorAll('#overBudgetTable tbody tr').forEach(r => {
        if (r.classList.contains('total-row')) return;
        r.style.display = (zone==='all' || r.getAttribute('data-zone')===zone) ? '' : 'none';
    });

    const basePool = _getCurrentPool();
    const activeProjects = zone === 'all' ? basePool : basePool.filter(p => p.zone === zone);
    onFilterChange(activeProjects);
}
