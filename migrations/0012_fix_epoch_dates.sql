-- تصحيح تواريخ 1970-01-01 (Unix epoch) الناتجة عن قيمة 0 في خانة تاريخ.
-- المفروض تبقى NULL (مفيش تاريخ اعتماد). 1970-01-01 مش تاريخ حقيقي في السياق ده.

UPDATE `client_invoice` SET `تاريخ الاعتماد` = NULL WHERE `تاريخ الاعتماد` = '1970-01-01';
UPDATE `client_invoice` SET `Submitted_Date`  = NULL WHERE `Submitted_Date`  = '1970-01-01';
