-- المرحلة 2 من تطبيع «المنطقة»: مسح عمود Project_Area النصّي نهائياً.
-- كل الكود بقى يقرا المنطقة بالكود (id_Project_Area) من جدول «المناطق»:
-- التقارير + CRM + الفرونت + القوائم المرجعية + الإدخال اليدوي + الرفع.
--
-- مهم: triggers الأوديت القديمة بتذكر Project_Area بالاسم، فلو اتمسح العمود
-- قبل ما تتشال هتكسر أي كتابة على المشاريع. فبنمسحها الأول هنا، وبعد الـmigration
-- بنشغّل `python audit_setup.py install` عشان يعيد بناءها من الschema الجديد
-- (من غير Project_Area). الفجوة بين الخطوتين = ثواني بدون أوديت فقط، مش كسر.

-- 1) مسح triggers الأوديت القديمة للمشاريع (بتذكر Project_Area)
DROP TRIGGER IF EXISTS `audit_المشاريع_ins`;
DROP TRIGGER IF EXISTS `audit_المشاريع_upd`;
DROP TRIGGER IF EXISTS `audit_المشاريع_del`;

-- 2) مسح عمود النص (الكود id_Project_Area بقى هو المصدر الوحيد للمنطقة)
ALTER TABLE `المشاريع` DROP COLUMN `Project_Area`;

