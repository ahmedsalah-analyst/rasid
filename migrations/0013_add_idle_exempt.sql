-- إعفاء بعض الحسابات من الخروج التلقائي بسبب الخمول (idle timeout).
-- 0 = خاضع للخمول (الافتراضي)، 1 = معفى. الأدمن معفى تلقائيًا في الكود.
ALTER TABLE `app_users` ADD COLUMN `idle_exempt` TINYINT(1) NOT NULL DEFAULT 0;
