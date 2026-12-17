<div dir="rtl">

# راصد — Rasid

**راصد بيخلّي موظفين الشركة يدخلوا ويعدّلوا بيانات الشركة بأمان، من غير ما حد يلمس قاعدة البيانات بإيده.**

- راصد بيشتغل على قاعدة **MySQL أو MariaDB**: يا قاعدة موجودة عندكم، يا القاعدة اللي جاية معاه.
- الموظف بيرفع ملف Excel أو بيعدّل صف، وراصد بيتأكد من كل قيمة قبل ما تتحفظ.
- كل تغيير بيتسجّل: مين عمله، وإمتى، وكان إيه قبله. وأي عملية ممكن تترجع.
- تقارير الشركة (Power BI أو أي موقع) بتبقى في نفس المكان، وكل واحد بيشوف اللي يخصّه بس.
- بيشتغل كموقع، وكتطبيق على الكمبيوتر وعلى الموبايل.

[⬇️ نزّل آخر إصدار](https://github.com/ahmedsalah-analyst/rasid/releases/latest) · [📖 الدليل الكامل](docs/DELIL.md) · [English](#english)

<p align="center">
  <img src="docs/images/home.jpg" width="66%" alt="الصفحة الرئيسية">
  <img src="docs/images/phone.jpg" width="22%" alt="راصد على الموبايل">
</p>

## يقدر يعمل إيه

| | |
|---|---|
| **أي جدول** | راصد بيقرا الجداول والأعمدة من القاعدة نفسها. مش محتاج برمجة ولا إعداد لكل جدول. |
| **رفع Excel بأمان** | إضافة أو تحديث أو حذف من ملف. الملف بيترفع كله أو مفيش حاجة خالص، إلا لو اخترت "الصفوف السليمة بس". وفي التحديث، الخانة الفاضية بتسيب القيمة القديمة زي ما هي. |
| **جدول جديد من Excel** | ارفع ملف، وراصد يقترح الأنواع والربط بالجداول التانية بكلام بسيط. مثلاً: «قطعة» موجودة في جدول الوحدات، فيتربط بيه. |
| **قوائم بدل الكتابة** | الأعمدة المربوطة بتظهر كقائمة تختار منها، وفي ملفات Excel تقدر تكتب الاسم وراصد يحوّله للكود. |
| **سجل وتراجع** | سجل لكل تعديل، وتراجع عن أي عملية مع التأكد إن محدش عدّل نفس الصفوف بعدها. وفيه سلة محذوفات للجداول اللي مفعّل فيها الحذف القابل للاسترجاع. |
| **صلاحيات** | أدمن، ومحرّر، ومشاهد، والجداول المسموحة لكل مستخدم. لوحة الأدمن بتطلب كلمة المرور تاني. |
| **التقارير** | روابط لأي تقرير، والأدمن بيختار مين يشوف كل واحد. |
| **هوية الشركة** | الاسم، واللوجو، والألوان، والخلفية (صورة أو فيديو). عربي وإنجليزي، ووضع فاتح وغامق. |
| **نسخ احتياطي** | نسخة يومية تلقائية، ونسخة وقت ما تحب، واسترجاع. وبياخد نسخة لوحده قبل أي تحديث. |
| **الوصول** | من الجهاز ده بس، أو من أي مكان عن طريق Tailscale (الموظفين مش بيثبّتوا حاجة)، أو على شبكة الشركة بشهادتها. |

<p align="center">
  <img src="docs/images/data-manager.png" width="49%" alt="إدارة البيانات">
  <img src="docs/images/new-table.png" width="35%" alt="جدول جديد من Excel">
</p>

## التثبيت (ويندوز)

1. نزّل **`Rasid-Setup-<الإصدار>.exe`** من [الإصدارات](https://github.com/ahmedsalah-analyst/rasid/releases/latest)، وشغّله. هيطلب صلاحيات أدمن.
2. لو الشركة معندهاش سيرفر MySQL أو MariaDB، سيب علامة **"قاعدة البيانات المدمجة"**.
3. في الآخر المتصفح هيفتح **معالج الإعداد**. فيه 6 خطوات: اللغة، والقاعدة، وحساب الأدمن، وهوية الشركة، وراصد هيتفتح منين، والملخص.

<p align="center"><img src="docs/images/setup-access.jpg" width="70%" alt="معالج الإعداد: راصد هيتفتح منين؟"></p>

**المتطلبات:**
- Windows 10 أو 11، أو Windows Server 2016 وأحدث (64-bit).
- لو هتستخدم قاعدة موجودة: MySQL 8 أو MariaDB 10.6 وأحدث.

راصد بيتثبّت كخدمة ويندوز بتشتغل لوحدها مع تشغيل الجهاز، حتى لو محدش سجّل دخول على الويندوز.

**على الموبايل والكمبيوتر:** افتح رابط راصد في Chrome أو Edge، واختار **"تثبيت التطبيق"**. على الآيفون: Safari ← مشاركة ← **"إضافة إلى الشاشة الرئيسية"**.

**التحديث:** شغّل المثبّت الجديد فوق القديم. هياخد نسخة احتياطية الأول، وبعدين يحدّث، وبياناتك زي ما هي. ولوحة الأدمن بتقولك لما يكون فيه إصدار جديد.

**الإزالة:** من "إعدادات ويندوز ← التطبيقات". البيانات والنسخ الاحتياطية بتفضل محفوظة في `C:\ProgramData\Rasid`.

كل التفاصيل في **[الدليل الكامل](docs/DELIL.md)**: الاستخدام، والصلاحيات، وTailscale، والشهادة، وحل المشاكل.

## للمطورين

```
python -m venv .venv && .venv\Scripts\pip install -r requirements-dev.txt
.venv\Scripts\python app.py              # تطوير — http://127.0.0.1:5000
.venv\Scripts\python -m pytest           # الاختبارات (بتشغّل MySQL مؤقت على الجهاز)
.venv\Scripts\python installer\build.py  # المثبّت → dist\
```

- البنية والقرارات التقنية: [docs/DESIGN.md](docs/DESIGN.md).
- الاختبارات: [tests/README.md](tests/README.md).
- المثبّت: [installer/README.md](installer/README.md).

## الترخيص

راصد برنامج حر تحت رخصة [GNU GPL v3](LICENSE).
المثبّت بيضم MariaDB (GPLv2) وWinSW (MIT) وخط IBM Plex Sans Arabic (OFL). التفاصيل في `THIRD-PARTY.txt` جوّه مجلد البرنامج.

</div>

---

<a id="english"></a>
## English

**Rasid lets a company's employees add and edit company data safely, without anyone touching the database by hand.**

- It works on **MySQL or MariaDB**: your own database, or the one Rasid installs.
- Employees upload Excel files or edit rows, and Rasid checks every value before it is saved.
- Every change is logged (who, when, the value before) and can be undone.
- The company's reports (Power BI or any site) sit in the same place, each one visible only to the people it is for.
- It runs as a website and as an app on computers and phones (PWA).

**Highlights:**
- **Works with any table:** columns come straight from the database.
- **Excel upload:** all-or-nothing by default, with an explicit "valid rows only" choice. In an update, an empty cell keeps the old value.
- **New table from Excel:** Rasid suggests the column types and links to existing tables by name or code.
- **Undo with conflict checks, and a trash** for tables with recoverable delete.
- **Roles:** admin, editor and viewer, plus per-user table access. The admin panel asks for the password again.
- **Branding:** company identity, Arabic/English, light/dark.
- **Backups:** daily, manual, before every update, and restore.
- **Access:** this computer only, Tailscale (employees install nothing), or the company certificate (HTTPS).

**Install (Windows 10/11, Server 2016+):**
1. Download `Rasid-Setup-<version>.exe` from [Releases](https://github.com/ahmedsalah-analyst/rasid/releases/latest) and run it.
2. Keep "built-in database" ticked if you have no MySQL/MariaDB server.
3. The setup wizard opens in the browser.

Rasid runs as a Windows service under a limited account. Its data lives in `C:\ProgramData\Rasid`, and uninstalling keeps it.

**Develop:** see the commands above, [docs/DESIGN.md](docs/DESIGN.md) and [tests/README.md](tests/README.md).

**License:** [GPL v3](LICENSE). The installer bundles MariaDB (GPLv2), WinSW (MIT) and IBM Plex Sans Arabic (OFL).
