// ====== alerts.js — قائمة التنبيهات ودروبداون التحذيرات ======
import * as state from './state.js';
import { translations } from './config.js';
import { escapeHtml } from './utils.js';

export function toggleAlertsDropdown() {
    document.getElementById('alertsDropdown').classList.toggle('active');
}

// onAlertClick(projectId) — callback يأتي من app.js لتفادي الاعتماد الدائري
export function generateAlerts(onAlertClick) {
    const container = document.getElementById('alertsListContainer');
    container.innerHTML = '';
    const lang = state.currentLang;
    let alertCount = 0;

    const frag = document.createDocumentFragment();
    [...state.projectsData]
        .sort((a, b) => {
            const rank = h => h === 'Critical' ? 0 : h === 'Warning' ? 1 : 2;
            return rank(a.health) - rank(b.health);
        })
        .forEach(p => {
            if (p.health === 'Excellent') return;
            alertCount++;
            const isCritical = p.health === 'Critical';
            const isHold     = p.contractStatus === 'Hold';
            const pName = escapeHtml(lang === 'ar' ? p.nameAr : p.nameEn);
            const pct   = p.consumptionPct != null ? p.consumptionPct.toFixed(1) + '%' : '-';

            const text = lang === 'ar'
                ? (isCritical
                    ? `🚨 حرج: "${pName}" — ${isHold ? `Hold | نسبة الاستهلاك ${pct}` : `نسبة الاستهلاك ${pct} (تجاوزت 90%)`}`
                    : `⚠️ تنبيه: "${pName}" — نسبة الاستهلاك ${pct}`)
                : (isCritical
                    ? `🚨 Critical: "${pName}" — ${isHold ? `Hold | Consumption ${pct}` : `Consumption ${pct} (exceeded 90%)`}`
                    : `⚠️ Warning: "${pName}" — Consumption ${pct}`);

            const item = document.createElement('div');
            item.className = `alert-item${isCritical ? ' alert-critical' : ' alert-warning'}`;
            item.addEventListener('click', () => onAlertClick(p.id));
            item.innerHTML = `<span class="alert-text">${text}</span>`;
            frag.appendChild(item);
        });

    if (alertCount === 0) {
        const empty = document.createElement('div');
        empty.className = 'alert-item';
        empty.style.color = 'var(--success-green)';
        empty.textContent = `✅ ${lang === 'ar' ? 'كل المشاريع في حالة ممتازة' : 'All projects are in excellent condition'}`;
        container.appendChild(empty);
    } else {
        container.appendChild(frag);
    }

    document.getElementById('alertsCount').textContent = alertCount;
}
