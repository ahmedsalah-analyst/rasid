// ====== state.js — الحالة المشتركة لكل الـ modules ======
// ES module live bindings: أي module يستورد rawTx مثلاً يرى القيمة الجديدة فور setRawTx()

export let rawTx            = [];
export let filteredAgg      = null;   // { projCat, projType, projTotal, projDet }
export let dateFilterActive = false;
export let defaultDateMin   = null;
export let defaultDateMax   = null;
export let projectsData     = [];
export let currentLang      = 'ar';
export let filteredProjectIds = null; // Set<string> | null

// ── cross-filter بالفئة (زي Power BI) — الضغط على قسم في الدونات ──
export let catGen  = null;   // فئة مختارة في تبويب «العام» (من donut1) أو null
export let catDet  = null;   // فئة مختارة في تبويب «التفاصيل» (من donut4) أو null
export let detToCat = {};    // خريطة ثابتة: تفصيل → فئته (det ابن cat في شجرة الحسابات)

export function setRawTx(v)              { rawTx = v; }
export function setCatGen(v)             { catGen = v; }
export function setCatDet(v)             { catDet = v; }
export function setDetToCat(v)           { detToCat = v || {}; }
export function setFilteredAgg(v)        { filteredAgg = v; }
export function setDateFilterActive(v)   { dateFilterActive = v; }
export function setDefaultDateMin(v)     { defaultDateMin = v; }
export function setDefaultDateMax(v)     { defaultDateMax = v; }
export function setProjectsData(v)       { projectsData = v; }
export function setCurrentLang(v)        { currentLang = v; }
export function setFilteredProjectIds(v) { filteredProjectIds = v; }
