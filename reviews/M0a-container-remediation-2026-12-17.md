# مراجعة معالجة ثغرات صور Backend وPostgreSQL في M0a

**التاريخ:** 2026-12-17  
**الفرع:** `fix/m0a-postgres-debian-security`  
**الـ commit النهائي:** `24ad471204c22f632877694bd8f0255d47553956`  
**الحالة:** جولتا معالجة جزئيتان متحققتان؛ M0a ما زالت In Progress وADR-0013 Proposed.

## 1. النطاق

توثق هذه المراجعة جولتي تحديث مستقلتين في صور النشر:

1. صورة Backend المشتركة بين API وMigration وWorker.
2. صورة PostgreSQL المشتقة من الصورة الرسمية 18.7-bookworm.

لم تتغير صورة Nginx في هاتين الجولتين. لم تتغير PostgreSQL major/minor version أو volume/data layout. لم تُضف ignore rules ولم تُفعّل بوابة CVE حاظرة.

## 2. معالجة Backend

في commit `bb3d91a1c7fcbec81260a1bf96f86167dd52f1e0` أضيف تحديث حزم Debian أثناء بناء `python:3.13.18-slim-bookworm` في `deploy/backend.Dockerfile`. بقي إصدار Python كما هو، وأعيد بناء الصور الثلاث المشتركة.

اكتمل [Run #91](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50070793218) بنجاح في وظائف Python/Security وPostgreSQL وCompose، بما في ذلك Offline bundle وSBOM وGrype.

بعد هذه الجولة كانت نتيجة الصور الخمس 1,314 مطابقة خام، و218 CVE IDs فريدة، و607 findings فريدة على مستوى namespace/CVE/نوع الحزمة/الاسم/الإصدار. التوزيع الفريد حسب أعلى شدة: 6 Critical و47 High و87 Medium و18 Low و60 Negligible.

## 3. معالجة PostgreSQL

### التنفيذ

أضيف `deploy/postgres.Dockerfile` من قاعدة `postgres:18.7-bookworm`، وأنشئت صورة النشر المحلية `idtp-postgres:18.7-bookworm-security1`.

استخدم Dockerfile `apt-get install --only-upgrade` للحزم المثبتة المستهدفة فقط. أضيفت فحوص بناء باستخدام `dpkg-query` و`dpkg --compare-versions` لمنع نجاح البناء إذا لم تتحقق الحدود الدنيا التالية:

| الحزم | الحد الأدنى المطلوب |
|---|---|
| `libpam-modules`, `libpam-modules-bin`, `libpam-runtime`, `libpam0g` | `1.5.2-6+deb12u3` |
| `login`, `passwd` | `1:4.13.1+dfsg1-0+deb12u1` |
| `zlib1g` | `1:1.2.13.dfsg-1+deb12u1` |

كما يتحقق Dockerfile من أن `postgres --version` ما زال PostgreSQL 18.7. أظهر SBOM الفعلي الإصدارات المطلوبة، وظلت حزم الخادم:

- `postgresql-18`: `18.7-1.pgdg12+5`
- `postgresql-18-jit`: `18.7-1.pgdg12+5`
- `postgresql-client-18`: `18.7-1.pgdg12+5`

أصبح Compose يبني الصورة المشتقة بدلاً من الاعتماد مباشرة على صورة Registry. ولأن الصورة المحلية المشتقة ليست صورة منشورة في Registry، عُدّل `scripts/export-offline-images.sh` لسحب خدمة `proxy` الجاهزة فقط، ثم بناء الصور المحلية قبل تصدير bundle. حفظت أسماء الصور النهائية في manifest واختبر CI إعادة تثبيتها دون pulls أو builds.

### نتيجة الفحص

اكتمل [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571) على commit `24ad471204c22f632877694bd8f0255d47553956` بنتيجة Success لجميع الوظائف الثلاث:

- `python-quality-security`
- `postgres-integration`
- `compose-smoke`

في تقرير PostgreSQL قبل التحديث (Run #91)، كانت هناك 569 مطابقة خام و204 CVE IDs فريدة: 5 Critical و44 High و80 Medium و16 Low و59 Negligible.

بعد التحديث (Run #96)، أصبحت 557 مطابقة خام و199 CVE IDs فريدة: 5 Critical و41 High و78 Medium و16 Low و59 Negligible.

اختفت CVEs الثلاث المستهدفة من تقرير صورة PostgreSQL:

- CVE-2025-6020 (Linux-PAM)
- CVE-2026-150246 (shadow-utils: login/passwd)
- CVE-2026-85091 (zlib)

هذا يثبت اختفاء المطابقات المحددة بعد تحديث الحزم؛ ولا يثبت وحده قابلية استغلال أي نتيجة أخرى أو عدمها.

## 4. مقارنة نتيجة الصور الخمس

| المؤشر | خط الأساس Run #87 | بعد Backend Run #91 | بعد PostgreSQL Run #96 |
|---|---:|---:|---:|
| المطابقات الخام | 1,473 | 1,314 | 1,302 |
| CVE IDs الفريدة | 227 | 218 | 213 |
| findings فريدة للحزمة/CVE/الإصدار | 718 | 607 | 579 |
| Critical فريدة | 6 | 6 | 6 |
| High فريدة | 50 | 47 | 44 |
| Medium فريدة | 91 | 87 | 85 |
| Low فريدة | 20 | 18 | 18 |
| Negligible فريدة | 60 | 60 | 60 |

قواعد التمييز مهمة: المطابقات الخام ليست CVEs فريدة، وunique package findings ليست CVEs إضافية. صور API وMigration وWorker تشترك في نظام Backend الأساسي، لذلك تتكرر بعض المطابقات بين تقاريرها.

في Run #96 بقيت 30 CPE fallback matches (57 ملاحظة تفصيلية من نوع cpe-match)، و0 ignored matches، و0 Go-module advisories. قاعدة Grype v6.1.11 كانت `valid=true`، وأداة Grype هي v0.122.1. السياسة ما زالت Report-only.

## 5. النتائج غير المحسومة

لا تزال هناك 6 CVEs Critical فريدة على مستوى الصور الخمس. تضم صورة PostgreSQL خمساً:

- CVE-2025-7458: `libsqlite3-0`، Grype fix state = `wont-fix`.
- CVE-2026-151128 وCVE-2026-151129: Perl Module::Load ضمن Perl 5.36.0-7+deb12u4، fix state = `not-fixed`.
- CVE-2026-5450: glibc 2.36-9+deb12u15، fix state = `wont-fix` في قاعدة الفحص؛ Debian Bookworm يسجلها no-DSA/minor.
- CVE-2026-6653: libxml2 2.9.14+dfsg-1.3~deb12u6، fix state = `wont-fix`؛ Debian Bookworm يسجلها postponed/minor.

تبقى صورة Nginx دون تحديث في هذه الجولة، وتشمل نتائج BusyBox ذات إصدارات إصلاح متاحة. تحتاج CVE-2026-4738 في zlib/Alpine إلى مراجعة انطباق قبل اعتبارها ثغرة مؤكدة في سياق المنتج، لأن وصف التنبيه يرتبط بمكوّن GDAL غير الموجود في SBOM.

لا يثبت Grype الوصول التشغيلي إلى مسار مكتبة أو قابلية الاستغلال. يجب مراجعة المكونات الفعلية والمسارات قبل قبول النتائج أو استثنائها. لم تُضف أي استثناءات.

## 6. الأدلة والبصمات

- [GitHub Actions Run #91](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50070793218): معالجة Backend وإعادة فحص الصور.
- [GitHub Actions Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571): التحقق النهائي من معالجة PostgreSQL والاختبارات الثلاثة.
- SBOM artifact ID: `17127800392`; size: `5,570,842` bytes; SHA-256: `3e80bb9f3139f19d0dcf559a79a0645e7dd7bdd52f0b4a1e506ba7b373386392`.
- Vulnerability reports artifact ID: `17127796374`; size: `511,908` bytes; SHA-256: `012af10eaa7119e5a040e1e9713ad885970ef3c0763e4de4f9074e03811674e2`.
- تنتهي صلاحية الـ artifacts في 2027-03-17.

## 7. القرار والخطوات التالية

تمت معالجة مجموعات الحزم المثبتة ذات الإصلاحات المحددة في Backend وPostgreSQL، وتحقق CI من التشغيل وOffline bundle وSBOM وGrype. لا يغلق ذلك ADR-0013 ولا يقبل M0a.

الخطوة التالية: معالجة Nginx/Alpine، ثم مراجعة CVEs الحرجة المتبقية وCPE fallback. وبعدها تستكمل مراجعة تراخيص Psycopg، وتثبيت image digests، وتجربة تثبيت على مضيف العميل مفصول مادياً عن الشبكة. تبقى M0a In Progress وADR-0013 Proposed حتى إغلاق هذه البنود ومراجعة المالك للأدلة.
