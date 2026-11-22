// ====== data.js — قراءة ومعالجة بيانات لوحة Cost ======
import { showToast, fmtDate, mapCostToIndex } from './utils.js';
import { COST_CATEGORIES, RENTAL_TYPES, getZoneColor } from './config.js';

// ─── تحميل حي من الداتابيز عن طريق الـ API (بدل ملف الإكسل الثابت) ───
export async function autoLoadFromApi(callbacks) {
    const { showLoading, onDataReady } = callbacks;

    try {
        showLoading(true, 'جاري تحميل البيانات...');
        const res = await fetch('/api/reports/dashboard-data');
        if (res.status === 401) { window.location.href = '/'; return; }
        const body = await res.json();
        if (!body.success) throw new Error(body.message || 'فشل تحميل البيانات');

        // "cached" بقت الوضع الطبيعي دلوقتي (بتتحدّث كل 20 دقيقة في الخلفية) —
        // التحذير يظهر بس لو النسخة قديمة فعلاً (يعني التحديث الدوري بدأ يفشل)
        if (body.stale) {
            const when = body.cached_at ? (window.PZFmt ? PZFmt.dateTime(body.cached_at) : new Date(body.cached_at).toLocaleString('ar-EG')) : '';
            showToast('⚠️ آخر تحديث للبيانات قديم' + (when ? ` (${when})` : '') + ' — الداتابيز ممكن تكون مش متاحة', 'error');
        }

        await processDatasets(body.payload, callbacks);
    } catch (e) {
        showLoading(false);
        console.warn('autoLoadFromApi failed:', e.message);
        showLoading(true, '⚠️ تعذر تحميل البيانات: ' + e.message);
    }
}

// ─── معالجة البيانات الرئيسية (مصفوفات جاهزة، مش لازم تكون من إكسيل) ───
export async function processDatasets(datasets, callbacks) {
    const { showLoading, onDataReady, getLang } = callbacks;
    const lang = getLang ? getLang() : 'ar';

    showLoading(true, 'جاري معالجة البيانات...');
    try {
        await new Promise(r => setTimeout(r, 60));

        // 1. جدول الترجمة: كود تفاصيل التكاليف → نوع التكلفة / التكلفة / تفاصيل التكاليف
        showLoading(true, 'جاري معالجة بنود التكاليف...');
        const dataRows = datasets['data'] || [];
        const codeToType     = {};
        const codeToCategory = {};
        const codeToDetail   = {};
        dataRows.forEach(r => {
            const code   = String(r['كود تفاصيل التكاليف'] || '');
            const type   = String(r['نوع التكلفة']          || '');
            const cat    = String(r['التكلفة']               || '');
            const detail = String(r['تفاصيل التكاليف']      || '');
            if (code && type)   codeToType[code]     = type;
            if (code && cat)    codeToCategory[code]  = cat;
            if (code && detail) codeToDetail[code]   = detail;
        });

        // 2. تجميع بيانات المعاملات من "التحليل النهائي"
        showLoading(true, 'جاري تجميع بيانات التكاليف...');
        await new Promise(r => setTimeout(r, 60));

        const analysisRows = datasets['التحليل النهائي'] || [];
        const costSums     = {};
        const rentalSums   = {};
        const costDateMap  = {};
        const categorySums = {};
        const detailsSums  = {};
        const rawTx        = [];

        analysisRows.forEach(r => {
            if (r['is_deleted'] == 1 || r['is_deleted'] === true || r['is_deleted'] === '1') return;
            const proj  = String(r['كود المشروع'] || '');
            const total = parseFloat(r['اجمالي التكلفة']) || 0;
            if (!proj || !total) return;

            const txCode   = String(r['كود تفاصيل التكاليف'] || '');
            const typeName = codeToType[txCode]     || '';
            const catName  = codeToCategory[txCode] || '';
            const detName  = codeToDetail[txCode]   || '';
            const catIdx   = mapCostToIndex(typeName);

            if (!costSums[proj]) costSums[proj] = [0,0,0,0,0];
            costSums[proj][catIdx] += total;

            {
                const catKey = catName || 'أخرى';
                if (!categorySums[proj]) categorySums[proj] = {};
                categorySums[proj][catKey] = (categorySums[proj][catKey] || 0) + total;
            }
            {
                const detKey = detName || 'أخرى';
                if (!detailsSums[proj]) detailsSums[proj] = {};
                detailsSums[proj][detKey] = (detailsSums[proj][detKey] || 0) + total;
            }

            const ri = RENTAL_TYPES.indexOf(typeName);
            if (ri >= 0) {
                if (!rentalSums[proj]) rentalSums[proj] = [0,0,0,0];
                rentalSums[proj][ri] += total;
            }

            // تاريخ القيد جاي من الـ API كنص ISO (YYYY-MM-DD) مش serial رقم إكسيل
            const dateRaw = r['تاريخ القيد'];
            let txDateMs = null;
            if (dateRaw) {
                const d = new Date(dateRaw);
                if (!isNaN(d.getTime())) {
                    txDateMs = d.getTime();
                    if (!costDateMap[proj]) {
                        costDateMap[proj] = { min: d, max: d };
                    } else {
                        if (d < costDateMap[proj].min) costDateMap[proj].min = d;
                        if (d > costDateMap[proj].max) costDateMap[proj].max = d;
                    }
                }
            }
            rawTx.push({ proj, cat: catName, det: detName, typeName, catIdx, dateMs: txDateMs, val: total });
        });

        // 3. بناء مصفوفة المشاريع
        showLoading(true, 'جاري بناء لوحة البيانات...');
        await new Promise(r => setTimeout(r, 60));

        const projRows = datasets['المشاريع'] || [];
        const newData  = [];

        projRows.forEach((r, idx) => {
            const code = String(r['كود المشروع'] || '');
            if (!code || code === 'كود المشروع') return;
            // صفحة التكاليف تعرض بس المشاريع اللي ليها قيد في تحليل التكاليف
            // (costSums مفاتيحه = أكواد المشاريع الموجودة في «التحليل النهائي»)
            if (!costSums[code]) return;

            const cv  = parseFloat(r['Contract_Value']) || 0;
            const tc  = parseFloat(r['Total_Contract']) || cv;
            const vos = parseFloat(r['V.Os_Value'])     || Math.max(0, tc - cv);
            const zone   = String(r['Project_Area'] || 'غير محدد');
            const status = String(r['Status']        || 'Working');

            const pCosts      = costSums[code]   || [0,0,0,0,0];
            const pRent       = rentalSums[code]  || [0,0,0,0];
            const totalActual = pCosts.reduce((a, b) => a + b, 0);

            // أيام التأخير في البدء
            let startDelayDays = 0;
            const ps = r['Start_date_planned'], as_ = r['Start_date_Actual'];
            if (ps && as_) {
                const dPs = new Date(ps), dAs = new Date(as_);
                if (!isNaN(dPs.getTime()) && !isNaN(dAs.getTime())) {
                    const diff = Math.round((dAs - dPs) / 86400000);
                    if (diff > 0) startDelayDays = diff;
                }
            }

            const consumptionPct = tc > 0 ? (totalActual / tc) * 100 : 0;
            const health = (status === 'Hold' || consumptionPct >= 90) ? 'Critical' :
                           consumptionPct >= 75                         ? 'Warning'  : 'Excellent';
            const projectName = String(r['اسم المشروع'] || `مشروع ${code}`);

            newData.push({
                id: `p${idx + 1}`, code,
                nameAr: projectName,
                nameEn: projectName,
                zone,
                manager:        String(r['Project_Manager']     || '-'),
                contractStatus: String(r['Contract_Status']     || r['Status'] || '-'),
                owner:          String(r['Owner_Main_Contract'] || '-'),
                consultant:     '-',
                coords: [parseFloat(r['Latitude']) || 30, parseFloat(r['Longitude']) || 31],
                color: getZoneColor(zone),
                totalCost:      totalActual / 1e9,
                contractWorks:  vos / 1e6,
                contractValue:  cv  / 1e9,
                totalContract:  tc  / 1e9,
                consumptionPct,
                dates: {
                    contract:     fmtDate(r['Contract_Date']),
                    plannedStart: fmtDate(r['Start_date_planned']),
                    plannedEnd:   fmtDate(r['Finish_Date_planned']),
                    actualStart:  fmtDate(r['Start_date_Actual']),
                    actualEnd:    fmtDate(r['Finish_Date_Actual'])
                },
                durationMonths: parseFloat(r['Contract_Duration(Month)']) || 0,
                durationDays:   Math.round((parseFloat(r['Contract_Duration(Month)']) || 0) * 30),
                elapsedDays:    Math.round(parseFloat(r['مر من الجدول الزمني']) || 0),
                costDateMin:    costDateMap[code] ? costDateMap[code].min : null,
                costDateMax:    costDateMap[code] ? costDateMap[code].max : null,
                costs: COST_CATEGORIES.map((type, i) => ({
                    type, val: pCosts[i],
                    pct: totalActual > 0 ? ((pCosts[i] / totalActual) * 100).toFixed(1) + '%' : '0%'
                })),
                operational: pRent.map(v => Math.round(v / 1000)),
                costsByCategory: categorySums[code] || {},
                detailsByCode:   detailsSums[code]  || {},
                startDelayDays,
                isOverBudget: consumptionPct >= 90,
                health,
                notesAr: String(r['note'] || '-')
            });
        });

        // 4. نطاق التواريخ من DimDate
        let defaultDateMin = null, defaultDateMax = null;
        try {
            const dimRows  = datasets['DimDate'] || [];
            const dimDates = dimRows.map(dr => {
                const v = dr['Date'];
                if (!v) return null;
                const d = new Date(v);
                return isNaN(d.getTime()) ? null : d;
            }).filter(Boolean);

            if (dimDates.length) {
                const toISO = d => d.toISOString().slice(0, 10);
                defaultDateMin = toISO(new Date(Math.min(...dimDates.map(d => d.getTime()))));
                defaultDateMax = toISO(new Date(Math.max(...dimDates.map(d => d.getTime()))));
            }
        } catch(_) {}

        // 5. تسليم البيانات لـ app.js
        onDataReady(newData, { rawTx, defaultDateMin, defaultDateMax });

    } catch(err) {
        console.error('خطأ في معالجة البيانات:', err);
        showToast('⚠️ ' + (lang === 'ar' ? 'خطأ في معالجة البيانات: ' : 'Data processing error: ') + err.message, 'err');
    } finally {
        showLoading(false);
    }
}
