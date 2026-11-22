// state.js — الحالة المشتركة بين الموديولات + مبدّل اللوحة النشِطة.
// بيكسر أي دورة اعتماد: الموديورات بتستورد S/setActive من هنا (مش من panels)،
// وpanels بيسجّل دالة العرض عبر setRenderer. كده الاعتماد اتجاه واحد (DAG).

export const S = {
    excelLoaded: false,   // اتّرفع ملف إكسيل صالح؟ (كان ceExcelLoaded)
    mapping: {},          // ربط الأعمدة {excelCol: dbCol|""} (كان ceMapping)
    activeSec: null,      // 'download' | 'excel' | 'row' | 'review' | 'edittable' | 'myops' | null
    edOn: false,          // محرّر البيانات مفتوح؟
    mapOn: false,         // لوحة ربط الأعمدة مفتوحة؟
};

let _render = () => {};
export function setRenderer(fn) { _render = fn; }

// activeSec = الكارت اللي لوحته ظاهرة. آخر كارت اتفتح هو النشِط. null = صندوق فاضي.
export function setActive(sec) {
    S.activeSec = sec;
    S.mapOn = false;
    if (sec !== "excel") S.edOn = false;
    _render();
}
