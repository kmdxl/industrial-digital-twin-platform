# سجل القبول الوظيفي المحلي على PostgreSQL

**التاريخ:** 2026-12-24  
**المشروع:** Industrial Digital Twin Platform  
**المستودع:** `kmdxl/industrial-digital-twin-platform`  
**الفرع:** `feature/mvp-demo-slice`  
**Commit المتحقق:** `3ef7196eba668bca8fed32c2855302eda72ddb96`  
**نوع التحقق:** قبول وظيفي محلي لشريحة MVP بعد نقل بيانات العرض. هذا السجل لا يمثل قبول Production أو قبول M0a/M0b.

## 1. البيئة

| العنصر | الحالة المتحققة |
|---|---|
| نظام التطوير | Windows 10 |
| قاعدة البيانات | PostgreSQL 18 |
| اسم القاعدة | `idtp_mvp` |
| دور اتصال API | `app_runtime` |
| رأس الهجرات | `0014_m2_ingestion` |
| عنوان API المحلي | `http://127.0.0.1:8001` |
| حالة PostgreSQL service | Running |
| حالة API بعد التشغيل | TCP 8001 reachable |
| Readiness | `{"status":"ready"}` |
| تسجيل دخول المدير | نجح |

كان API يعمل عبر Uvicorn على عملية تطوير محلية. هذا المسار لا يساوي اختبار نشر Docker Compose على جهاز إنتاجي.

## 2. بيانات العرض التي تم نقلها والتحقق منها

نُقلت بيانات العرض من SQLite إلى PostgreSQL في معاملة واحدة، مع التحقق من رؤوس الهجرات وبصمات محتوى الصفوف وبصمة النسخة المنشورة. إجمالي الصفوف المنقولة كان 85 صفاً، ولم تُنقل جلسات المصادقة المؤقتة أو رموز الإعداد.

القاعدة القديمة `idtp` وملف SQLite الأصلي ونسخ PostgreSQL/SQLite الاحتياطية بقيت محفوظة ولم تُستخدم كوجهة لاختبارات القبول اللاحقة.

## 3. نتائج الاختبار الوظيفي

| الاختبار | النتيجة | الدليل |
|---|---|---|
| `GET /health/ready` | PASS | أعاد `{"status":"ready"}` |
| تسجيل دخول مدير العرض | PASS | نجح الدخول من واجهة التطبيق |
| واجهة المصنع | PASS | ظهر `IDTP Demo Factory` ومخطط خط الإنتاج |
| النسخة المنشورة | PASS | ظهرت `Version 1` بوضع القراءة فقط |
| `GET /api/v1/admin/factories` | PASS، HTTP 200 | مصنع واحد: `IDTP Demo Factory`، ID `188fe20e-cc16-40a6-b438-b11fcca993c7` |
| `GET /api/v1/factories/{factory_id}/model-draft` | PASS، HTTP 200 | Revision 2، عدد الأصول 29، وعدد وصلات التدفق 14 |
| `GET /api/v1/factories/{factory_id}/products` | PASS، HTTP 200 | منتج واحد: `PKG-UNIT-001`، `Standard Packaging Unit`، `pcs` |
| `GET /api/v1/factories/{factory_id}/machine-product-parameters` | PASS، HTTP 200 | 12 معاملة، كل واحدة `ideal_cycle_time_ms=1250`، وجميعها مرتبطة بالمنتج أعلاه |

توزيع الأصول الـ29: قسم واحد، خط إنتاج واحد، 8 محطات، 7 مخازن وسيطة، و12 آلة.

كل اختبارات API الواردة في هذا السجل كانت عمليات قراءة. لم يُطلب إنشاء بيانات أو تعديلها خلال القبول الوظيفي.

## 4. دليل CI على نفس commit

[GitHub Actions Run #513781](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51378150164) نُفّذ على commit `3ef7196eba668bca8fed32c2855302eda72ddb96` وانتهى بنجاح في جميع الوظائف الأربع:

| الوظيفة | النتيجة |
|---|---|
| Python Quality/Security | PASS، 240 اختبار Python |
| PostgreSQL Integration | PASS، 32 اختبار تكامل PostgreSQL 18 |
| Web Quality | PASS، 15 اختبار Node |
| Compose Smoke | PASS |

كما نجح Ruff، وحد إصدار FastAPI الأمني، وتدقيقات PyPA/OSV الأربعة، وفحوص HTTPS/readiness والعزل، واختبار تثبيت صور Offline، وإنشاء SBOM وفحص Grype. Grype تقرير فرز وليس إثباتاً بأن الصور خالية تماماً من الثغرات.

## 5. نتيجة pytest المحلية على Windows

التشغيل المحلي الشامل أعاد:

```text
229 passed, 14 failed, 32 skipped
```

الإخفاقات الأربعة عشر كلها من `tests/test_private_file_storage.py`:

- 13 اختباراً تعثرت عند `os.geteuid()`، وهي واجهة POSIX غير متاحة على Windows.
- اختبار واحد تعثر عند إنشاء Symbolic Link برسالة Windows `WinError 1314` لعدم توفر الامتياز المطلوب.

الاختبارات نفسها في ملف التخزين اجتازت ضمن تشغيل Linux CI. لذلك لا تُفسَّر إخفاقات Windows كفشل في نقل بيانات PostgreSQL، ولا يجوز إضعاف فحوص ملكية الملفات وصلاحياتها لإخفائها. يظل تشغيل الاختبارات محلياً على Windows غير أخضر بالكامل، بينما دليل Linux CI أخضر.

## 6. الحدود والحالة النهائية

- **PASS:** تشغيل PostgreSQL المحلي، تسجيل الدخول، ظهور نموذج المصنع، قراءة النسخة المنشورة، وقراءة المصنع والمسودة والمنتج ومعاملات الآلات.
- **PASS:** CI على commit المتحقق، بما يشمل تكامل PostgreSQL 18 وواجهة الويب وCompose smoke.
- **غير متحقق بهذا السجل:** تثبيت إنتاجي على جهاز العميل، اختبار الاستعادة الكامل، فتح M0b، أو استيراد ملفات تاريخية.
- **غير متاح في شريحة العرض الحالية:** واجهة استيراد CSV/XLSX، KPIs/OEE، محرك المحاكاة، أو ربط أجهزة/PLC/SCADA.

**الخلاصة:** قاعدة عرض PostgreSQL المحلية اجتازت فحوص القراءة ومسار العرض الوظيفي المسجل. هذا يثبت صلاحية شريحة MVP للعرض الجامعي ضمن الحدود المذكورة، ولا يرفع M0a أو M0b إلى حالة Accepted ولا يثبت الجاهزية الصناعية الإنتاجية.

