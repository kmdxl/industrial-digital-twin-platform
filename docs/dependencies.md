# سجل الاعتماديات والإصدارات والتراخيص

**تاريخ آخر مراجعة:** 2026-12-17  
**النطاق:** أساس M0a فقط  
**الحالة:** جرد مباشر محدث وفق ملفات المتطلبات الحالية. نجح pip-audit عبر PyPA وOSV على اعتماديات Python التشغيلية في Run #83، كما نجح CI في توليد خمسة SBOM بصيغة SPDX JSON. أضيف Grype v0.122.1 إلى CI لفحص ملفات SPDX الخمسة وإنتاج JSON وتقارير قاعدة البيانات؛ نتيجة أول تشغيل لهذا الفحص بعد التعديل قيد الانتظار. ADR-0013 ما زال Proposed حتى مراجعة نتائج الثغرات والتراخيص وتثبيت image digests.

## 1. قواعد القراءة

- ملفات المصدر للإصدارات المثبتة هي `backend/requirements.txt` و`backend/requirements-dev.txt`.
- هذا الجرد النصي يتبع ملفات المتطلبات الحالية ولا يمثل SBOM بحد ذاته. توجد تقارير SPDX منفصلة للصور الخمس التي يعرّفها Compose، ويُفحص كل تقرير بأداة Grype في CI. تدقيق pip-audit يبقى فحصاً مستقلاً لاعتماديات Python، ولا يحل أي من هذه الفحوص محل مراجعة شروط التراخيص.
- لا يعني ظهور ترخيص في الجدول حكماً قانونياً بملاءمته للتوزيع التجاري. يجب مراجعة شروط التوزيع الفعلية لكل حزمة ونسخة قبل إصدار المنتج.
- نتائج التدقيق المؤرخة في §8.4 مرتبطة بنسخ الاعتماديات ومصادر البيانات وقت Run #76؛ لا يجوز تعميمها على إصدارات لاحقة. نتائج Grype، عند اكتمالها، مرتبطة بالصور وملفات SBOM وقاعدة البيانات المسجلة في artifact الخاص بكل تشغيل.

## 2. اعتماديات التشغيل المباشرة

| الحزمة | الإصدار المثبت في ملف المتطلبات | الترخيص المعلن/المتحقق | الاستخدام | حالة التحقق |
|---|---:|---|---|---|
| FastAPI | 0.168.1 | MIT | HTTP API | مثبت في `requirements.txt`؛ اجتاز اختبارات Python وفحص حد الإصلاح والتدقيقين في Run #76 |
| Starlette | 1.10.0 | BSD-3-Clause | ASGI / HTTP foundation | متطلب مباشر مثبت؛ يفي بالحد الأدنى `>=1.6.0` الذي يطلبه FastAPI 0.168.1؛ اختبارات Python اجتازت في Run #76 |
| Uvicorn | 0.48.0 | BSD-3-Clause | ASGI server | بيانات التوزيعة المثبتة محلياً تتضمن `License-Expression: BSD-3-Clause` |
| SQLAlchemy | 2.0.50 | MIT | ORM وطبقة قاعدة البيانات | ملف الترخيص موجود في التوزيعة المثبتة محلياً؛ حقل SPDX غير متاح في الميتاداتا المحلية |
| Alembic | 1.18.4 | MIT | Database migrations | بيانات التوزيعة المثبتة محلياً تتضمن `License-Expression: MIT` |
| argon2-cffi | 25.1.0 | MIT | Password hashing | بيانات التوزيعة المثبتة محلياً تتضمن `License-Expression: MIT` |
| Pydantic | 2.13.5 | MIT | إعدادات ونماذج التحقق | بيانات التوزيعة المثبتة محلياً تتضمن `License-Expression: MIT` |
| psycopg[binary] | 3.3.9 | **LGPL-3.0-only** | PostgreSQL driver وbinary implementation | ميتاداتا PyPI الرسمية تعرض `LGPL-3.0-only` لكل من `psycopg` و`psycopg-binary`. لم تُثبت الحزمة في بيئة الفحص ولم تُختبر مع PostgreSQL. راجع §5 |

## 3. اعتماديات التطوير والاختبار

| الحزمة | الإصدار في ملف المتطلبات | الترخيص | حالة التحقق |
|---|---:|---|---|
| pytest | 9.0.2 | MIT | ميتاداتا التوزيعة المثبتة محلياً وملف الترخيص |
| httpx | 0.28.1 | BSD-3-Clause | بيانات التوزيعة المثبتة محلياً وملف الترخيص |
| Ruff | 0.14.10 | لم يُتحقق في هذه البيئة | فحص lint اجتاز في Run #76 |
| pip-audit | 2.9.0 | Apache-2.0؛ يعيد استخدام أمثلة مرخصة بـ ISC | شُغّل في Run #71 عبر PyPA وOSV؛ كلا التدقيقين أبلغ عن عدم وجود ثغرات معروفة في الاعتماديات المفحوصة |

## 4. صور الحاويات

| الصورة | المرجع في ملفات النشر | نتيجة التحقق الخارجي | ما لم يُتحقق منه |
|---|---|---|---|
| Python | `python:3.13.18-slim-bookworm` | وسم ظاهر في Docker Hub الرسمي بتاريخ 2026-11-23 | لم تُسحب الصورة ولم يُبنَ Dockerfile محلياً |
| PostgreSQL | `postgres:18.7-bookworm` | وسم ظاهر في Docker Hub الرسمي بتاريخ 2026-11-23 | لم تُسحب الصورة ولم تُختبر تهيئة الأدوار والمهاجرات داخلها |
| Nginx | `nginx:1.30-alpine` | وسم ظاهر في Docker Hub الرسمي بتاريخ 2026-11-23؛ تم تجنب وسم `1.30.8-alpine` الذي لم يتوفر له إثبات موثوق في الفحص | لم تُسحب الصورة؛ وسم `1.30-alpine` متحرك وليس تثبيتاً ببصمة digest |

الوسوم ليست بديلاً عن تثبيت البصمات (image digests) في مسار إصدار إنتاجي. يجب حفظ digests لكل معمارية بعد سحب الصور واعتمادها.

## 5. نقطة ترخيص تحتاج حسمًا

تُعلن PyPI أن `psycopg` 3.3.9 و`psycopg-binary` 3.3.9 مرخصان بـ `LGPL-3.0-only`. كما تشير صفحة PyPI للحزمة الثنائية إلى عدم وجود provenance مرفق بملفات الإصدار وقت الفحص.

هذا لا يكفي وحده لاستنتاج أن الاعتمادية ممنوعة تجارياً أو أنها مناسبة تلقائياً. يلزم تحليل أثر الترخيص على طريقة دمج/توزيع التطبيق وصور الحاويات، ثم تسجيل النتيجة في ADR-0013. لا أقدّم تفسيراً قانونياً ولا أعتبر القرار محسوماً. إلى أن يتم ذلك، لا تُعد حزمة التشغيل جاهزة للتوزيع التجاري.

المصادر الرسمية:

- [psycopg 3.3.9 على PyPI](https://pypi.org/project/psycopg/3.3.9/)
- [psycopg-binary 3.3.9 على PyPI](https://pypi.org/project/psycopg-binary/3.3.9/)
- [pip-audit 2.9.0 على PyPI](https://pypi.org/project/pip-audit/2.9.0/)
- [Python 3.13.18-slim-bookworm على Docker Hub](https://hub.docker.com/_/python/tags?name=3.13.18-slim-bookworm)
- [PostgreSQL 18.7-bookworm على Docker Hub](https://hub.docker.com/_/postgres/tags?name=18.7-bookworm)
- [Nginx 1.30-alpine على Docker Hub](https://hub.docker.com/_/nginx/tags?name=1.30-alpine)

## 6. حدود الفحص المحلي في مراجعة 2026-11-24 (تاريخية)

- بيئة الاختبار: Python 3.13.5. الاعتماديات المباشرة المثبتة محلياً شملت FastAPI وUvicorn وSQLAlchemy وAlembic وargon2-cffi وPydantic، إضافة إلى pytest وhttpx.
- لم يكن `psycopg` أو `psycopg-binary` أو Ruff أو pip-audit مثبتاً. فشلت محاولة تجهيز بيئة تدقيق منفصلة بسبب تعذر الوصول الشبكي إلى مستودع الحزم من بيئة التنفيذ.
- لا يوجد تقرير فحص CVE أو SBOM انتقالي.
- لم تتوفر Docker/Compose لسحب الصور أو بناء الحاويات أو اختبار الحزمة غير المتصلة.
- لم يُعتمد `ADR-0013`، ولم تتغير تقنية الوصول إلى PostgreSQL في هذه الجولة.

## 7. المطلوب قبل إغلاق ADR-0013

1. **SBOM صور التشغيل: Generated / Verified.** أُنتجت تقارير SPDX JSON للصور الخمس الحالية في Run #82. يجب الاحتفاظ بالتقارير مع إصدار المنتج، وتجديدها عند تغيير image digest أو محتوى الصورة. إذا أُضيفت مراحل بناء متعددة أو مكونات build-time غير موجودة في الصور النهائية، فيجب توسيع نطاق SBOM ليغطيها.
2. **فحص الثغرات:** تشغيل أداة فحص صور على SBOMs/الصور، وتوثيق النتائج الخاصة بحزم نظام التشغيل واعتماديات اللغات ومعالجة النتائج وفق تقييم موثق. pip-audit وحده لا يغطي كل مكونات الصور.
3. **مراجعة التراخيص:** التحقق من تراخيص الحزم المباشرة والانتقالية وتقييم LGPL-3.0-only الخاص بـ Psycopg في طريقة التوزيع المقصودة؛ بيانات الترخيص المستخرجة في SBOM ليست حكماً قانونياً.
4. **ثبات الصور:** التحقق من مصادر الصور وبصمات digests وتسجيلها ثم تثبيتها في ملفات النشر.
5. إعادة الاختبار بعد أي تغيير للإصدارات أو برنامج تشغيل قاعدة البيانات أو image digest.
6. تحديث سجل القرار، وعدم تحويل ADR-0013 إلى Accepted قبل توثيق الأدلة والاعتماد المطلوب.


## 8. مراجعة أمنية مستقلة بتاريخ 2026-11-24 (لقطة تاريخية)

### 8.1 FastAPI: مانع أمني كان مفتوحاً وقت مراجعة 2026-11-24

- الإصدار المثبت في `backend/requirements.txt` هو `FastAPI 0.128.2`.
- نشر مشروع FastAPI التنبيه `GHSA-f56c-v883-vx8r` بتاريخ 2026-11-17 بدرجة High وCVSS 7.5: معالجة عدد كبير من معاملات الطلب قد تستهلك CPU بشكل تربيعي وتؤخر بقية الطلبات في العامل. الإصدارات `>=0.123.2,<0.163.2` متأثرة وفق شروط المسارات الموضحة في التنبيه؛ الإصلاح المعلن `0.163.2`.
- يوجد في `backend/app/api/routes.py` مسار `read_audit` ويستقبل `factory_id` كمعامل Query. لذلك يطابق إصدار FastAPI المثبت نطاق الإصدارات المتأثرة ومسار query parameter المحدد في التنبيه.
- إعداد Nginx الحالي يحدد `client_max_body_size 8m` ولا يضع حدوداً صريحة خاصة بطول query string أو حجم request headers. حدود Nginx الافتراضية/الحدود الخارجية قد تقلل بعض الأثر، لكنها ليست إصلاحاً للثغرة. لا يوجد اختبار ضغط/استغلال في هذه الجولة.
- **الإجراء الموصى به:** ترقية FastAPI إلى إصدار مصحح لا يقل عن `0.163.2` بعد فحص التوافق، وحل Starlette/Pydantic وبقية الشجرة الانتقالية، ثم إعادة pytest وRuff و`pip-audit` واختبار Compose. لم تُغيّر النسخة في هذه الجولة لغياب الشبكة وبيئة البناء والاختبار.
- المصدر: [FastAPI GHSA-f56c-v883-vx8r](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r).

**الحالة وقت مراجعة 2026-11-24:** مانع قبول أمني مفتوح آنذاك. عولج لاحقاً وفق §8.4. لا يعني السجل أن استغلالاً حدث أو أن النظام تعرض له.

### 8.2 Psycopg: تقييم تقني للخيارات، لا رأي قانوني

تعرض PyPI التعبير `LGPL-3.0-only` لكل من `psycopg 3.3.9` و`psycopg-binary 3.3.9`، كما يظهر التعبير نفسه لحزمة `psycopg-c 3.3.9`. لذلك فإن استبدال binary بمكوّن C أو استعمال النسخة pure-Python من Psycopg لا يغيّر عائلة الترخيص المعلنة. وتظهر صفحات ملفات 3.3.9 المتاحة على PyPI عدم وجود provenance مرفق، وهو مؤشر سلسلة توريد يستحق التتبع ولا يثبت بحد ذاته وجود حزمة ضارة.

الخيارات التقنية:

1. **الإبقاء على Psycopg:** لا تغيير في المعمارية أو الشيفرة. يوثق فريق المنتج طريقة توزيع التطبيق والحاوية، ثم يطلب مراجعة مختص قانوني/تراخيص قبل التوزيع التجاري. هذا يحافظ على خط الأساس، لكنه لا يغلق قرار التوزيع حتى المراجعة.
2. **تقييم `pg8000` كبديل محتمل:** إصدار PyPI `pg8000 1.31.6` يعلن BSD 3-Clause وهو سائق PostgreSQL pure-Python، وSQLAlchemy يوثق له dialect بصيغة `postgresql+pg8000://`. هذا خيار بديل تقني وليس قراراً معتمداً. تطبيقه يتطلب موافقة المالك لأنه يغير driver المحدد، وتعديل DSN في Compose وCI وإعدادات Alembic/التطبيق، ثم إعادة اختبارات Migrations والامتيازات والتزامن وسجل التدقيق والأداء على PostgreSQL الفعلي.
3. **عدم تغيير السائق الآن:** هو الخيار التنفيذي المتبع في هذه الجولة؛ `ADR-0013` يبقى Proposed، ولا أستنتج من اسم الترخيص وحده حكم سماح/منع تجاري.

لا أقدم تفسيراً قانونياً أو حكماً على مدى توافق LGPL مع نموذج توزيع بعينه. يلزم تحديد طريقة التوزيع (صورة container فقط، أو حزم Python، أو كليهما) ومراجعة مختص.

المصادر الرسمية: [psycopg 3.3.9](https://pypi.org/project/psycopg/3.3.9/)، [psycopg-binary 3.3.9](https://pypi.org/project/psycopg-binary/3.3.9/)، [psycopg-c 3.3.9](https://pypi.org/project/psycopg-c/3.3.9/)، [pg8000 1.31.6](https://pypi.org/project/pg8000/1.31.6/)، [SQLAlchemy PostgreSQL dialects](https://docs.sqlalchemy.org/en/21/dialects/postgresql.html#pg8000).

### 8.3 حالة SBOM والفحص الآلي في مراجعة 2026-11-24 (تاريخية)

- لا يوجد SBOM محفوظ. لا يصح توليده من قائمة المتطلبات المباشرة وحدها ثم وصفه بأنه SBOM للصورة؛ ملف Dockerfile يحل الاعتماديات الانتقالية أثناء بناء الصورة، ولا يوجد lock/constraints يحصر تلك الشجرة.
- لم يتوفر `syft` أو `cyclonedx-py` أو `pip-audit` أو `grype` أو `trivy` محلياً، وتعذر تثبيتها لأن DNS/الاتصال إلى مستودعات الحزم غير متاح في بيئة التنفيذ.
- يوجد في `.github/workflows/ci.yml` خطوة `pip-audit --strict --requirement backend/requirements.txt`، لكنها غير مشغّلة في هذه الجولة.
- قبل اعتماد ADR-0013: أنشئ SBOM من image digest المبنية فعلياً (SPDX أو CycloneDX)، وسجّل SBOM منفصل لبيئة التطوير عند الحاجة، وشغّل فحصاً على ملفات القفل/البيئة المبنية، واحتفظ بالمخرجات مع بصمات الصور والتراخيص.


### 8.4 تحديث FastAPI ونتائج التدقيق (2026-12-16)

- رُفع FastAPI من `0.134.0` إلى `0.168.1`، وStarlette من `1.3.1` إلى `1.10.0`. يعلن FastAPI 0.168.1 متطلب Starlette `>=1.6.0`، لذا فإن الإصدار المثبت يفي بحد التوافق المعلن.
- ينص التنبيه upstream `GHSA-f56c-v883-vx8r` على أن الإصلاح يبدأ من FastAPI `0.163.2`. الإصدار المثبت حالياً أعلى من حد الإصلاح. أضيف `scripts/check_fastapi_security_floor.py` ليفحص تطابق الإصدار المثبت مع pin الموجود في `requirements.txt`، ويمنع الرجوع دون الحد المصحح.
- في GitHub Actions Run #74 على commit `662bde0`، نجحت وظيفة `python-quality-security`: **31 passed, 1 warning**، ونجح `compileall` وفحص الحد الأمني وRuff. التحذير غير حاجب وينشأ من استخدام HTTPX مع `starlette.testclient`؛ تقترح Starlette الانتقال إلى `httpx2` لتكامل TestClient مستقبلاً، ولم نغير عميل الاختبار ضمن إصلاح الثغرة.
- تدقيق `pip-audit` باستخدام مصدر PyPA وتدقيق آخر باستخدام OSV في Run #74 أبلغا كلاهما: **No known vulnerabilities found** لقائمة اعتماديات التشغيل التي فُحصت في هذا التشغيل.
- لم تُكمل وظيفتا PostgreSQL وCompose في Run #74 تهيئة الصور؛ أعاد Docker Hub `429 Too Many Requests` أثناء سحب الصور. لذلك لم تُعد اختبارات PostgreSQL/Compose بعد الترقية. آخر تشغيل كامل ناجح لهذين المسارين هو Run #67 على commit `c5586af`، قبل ترقية FastAPI وStarlette.
- هذا يعالج مانع إصدار FastAPI المحدد، لكنه لا يغلق `ADR-0013`: لا يزال SBOM الكامل، وفحص الصور والاعتماديات الانتقالية على مستوى الصورة، ومراجعة LGPL-3.0-only الخاصة بـ Psycopg، وتثبيت image digests بنحو غير قابل للتغيير، بنوداً مفتوحة.

المصادر:
- [FastAPI security advisory GHSA-f56c-v883-vx8r](https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r)
- [FastAPI 0.168.1 على PyPI](https://pypi.org/project/fastapi/0.168.1/)
- [Starlette release notes](https://starlette.dev/release-notes/)
- [pip-audit: مصادر التدقيق المدعومة](https://github.com/pypa/pip-audit)



### 8.5 اكتمال CI بعد معالجة سحب صور Docker (2026-12-16)

- **GitHub Actions Run #76** على commit `fa4cb7e` اكتمل بنتيجة **Success**، واجتازت الوظائف الثلاث جميعاً.
- `python-quality-security`: **31 passed, 1 warning**؛ نجح فحص FastAPI الأمني وRuff، وأبلغ تدقيقا PyPA وOSV عن `No known vulnerabilities found` لاعتماديات Python التشغيلية التي فُحصت. التحذير الوحيد غير حاجب من Starlette حول تكامل HTTPX القديم في `TestClient`.
- `postgres-integration`: نجح بدء PostgreSQL، وتهيئة أدوار قاعدة البيانات، وMigration بصفة `app_migrator`، وتشخيص schema/role، واختبارات الأدوار والتزامن والتدقيق.
- `compose-smoke`: نجح بناء الخدمات وتشغيلها، وفحص عزل الشبكات ونشر HTTPS، وفحوص readiness وAPI وتهيئة Admin الأول، وتصدير حزمة الصور والتحقق من checksum وtar archive.
- عولجت مشكلة Docker Hub في CI بإعداد Docker daemon على GitHub-hosted runners لاستخدام `https://mirror.gcr.io` كذاكرة عامة لصور Docker Hub. يبدأ Docker بالتحقق من الذاكرة، ثم يرجع إلى Docker Hub إذا لم تكن الصورة متاحة فيها. هذا إعداد CI فقط، ولا يغير `compose.yaml` أو أسماء الصور أو بيئة المنتج أو يتطلب حساب Google Cloud. لا يضمن موفر الذاكرة الاحتفاظ الدائم بكل صورة.
- هذا التشغيل يؤكد نجاح مسارات PostgreSQL وCompose على FastAPI 0.168.1 وStarlette 1.10.0، لكنه لا يغلق `ADR-0013`: لا يزال SBOM الكامل، وفحص صور الحاويات وحزم نظام التشغيل، ومراجعة ترخيص Psycopg `LGPL-3.0-only`، وتثبيت digests للإصدار الإنتاجي، مفتوحاً.
- نجاح تصدير حزمة الصور والتحقق من سلامتها لا يساوي اختبار تثبيت كامل على مضيف مفصول عن الإنترنت؛ يظل هذا الاختبار مطلوباً ضمن قبول Offline-capable.

رابط الدليل: [GitHub Actions Run #76](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/49902836782)



### 8.6 التحقق من تثبيت حزمة الصور محلياً (2026-12-17)

- **GitHub Actions Run #78** على commit `55d3161` اكتمل بنتيجة **Success**، واجتازت الوظائف الثلاث.
- في وظيفة `compose-smoke` صُدّرت الصور الخمس المحددة في Compose وتحقق SHA-256 وسلامة أرشيف TAR.
- أوقف CI الخدمات وحذف الحاويات والشبكات والمجلدات المؤقتة، ثم أزال مراجع الصور الخمس من Docker daemon وتحقق من اختفائها.
- أعاد CI تحميل الصور الخمس من `idtp-images.tar` باستخدام `docker load`، ثم شغّل `docker compose up --pull never --no-build`. هذا يمنع السحب من registry وإعادة بناء Dockerfiles في مرحلة التثبيت.
- نجح تشغيل PostgreSQL وAlembic وAPI وWorker وNginx، واجتاز HTTPS readiness، والصفحة الرئيسية، وتهيئة أول Admin (HTTP 201).
- أُجريت تهيئة bundle على GitHub-hosted runner متصل بالشبكة؛ الاختبار يثبت الاعتماد على الصور المحمّلة محلياً في مرحلة التثبيت، ولا يثبت اختباراً ميدانياً على مضيف عميل مفصول مادياً عن الشبكة.
- لا يغلق Run #78 بنود SBOM الكامل، وفحص CVEs والتراخيص داخل صور الحاويات، ومراجعة LGPL-3.0-only الخاصة بـ Psycopg، أو تثبيت image digests. تبقى هذه البنود مفتوحة ضمن ADR-0013.

رابط الدليل: [GitHub Actions Run #78](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50026478284)


### 8.7 استقرار فحص مرآة Docker في CI (2026-12-17)

- ظهر في Run #79 فشل مبكر في وظيفة `compose-smoke` عند التحقق من إعداد المرآة، رغم أن مخرجات `docker info` كانت تعرض `https://mirror.gcr.io/` بالفعل.
- السبب كان استخدام `grep -q` ضمن pipeline مع `set -o pipefail`؛ قد يؤدي الإنهاء المبكر للقراءة إلى `SIGPIPE` لدى العملية السابقة ونتيجة فشل زائفة.
- عُدّل `scripts/configure-ci-docker-mirror.sh` لالتقاط مخرجات `docker info` أولاً، ثم فحص النص المخزن دون pipeline.
- **Run #80** على commit `7d6264a` اكتمل بنتيجة **Success**، واجتازت الوظائف الثلاث؛ نجح إعداد المرآة في وظيفتي PostgreSQL وCompose، ونجح اختبار حزمة Offline بعد الإصلاح.
- هذا إصلاح موثوقية لبيئة CI فقط ولا يغير سلوك نشر العملاء.

رابط الدليل: [GitHub Actions Run #80](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50027433206)

### 8.8 إنشاء SBOM لصور النشر (2026-12-17)

- **GitHub Actions Run #82** على commit `dc8e548b054756b7e948417b26f9b04bfc6b36f0` اكتمل بنتيجة **Success**، واجتازت الوظائف الثلاث.
- استخدم CI أداة **Anchore Syft v1.57.2**، المثبتة بإجراء GitHub Action مثبت على commit SHA، وأنشأ SPDX JSON لكل صورة من صور Compose الخمس بنطاق `squashed` (محتويات نظام الملفات النهائي للصورة).
- نتائج فهرسة الحزم:
  | صورة التشغيل | عدد الحزم في SBOM | سجلات حزم مع بيانات ترخيص |
  |---|---:|---:|
  | `industrial-digital-twin-platform-api` | 131 | 123 |
  | `industrial-digital-twin-platform-migrate` | 131 | 123 |
  | `industrial-digital-twin-platform-worker` | 131 | 123 |
  | `nginx:1.30-alpine` | 72 | 71 |
  | `postgres:18.7-bookworm` | 163 | 159 |
- الإجمالي **628 مدخلاً للحزم عبر التقارير الخمسة**، وليس 628 حزمة فريدة؛ **599** من سجلات الحزم تحتوي بيانات ترخيص، و29 لا تحتوي الحقول التي احتسبها فحص CI. وجود metadata لا يثبت صحة الترخيص أو ملاءمته التجارية.
- أنشأ CI ملف `sbom-manifest.json` يحتوي commit، وإصدار Syft، ومرجع الصورة، وDocker image ID، وRepoDigests المتاحة، واسم SBOM وبصمته SHA-256، وعدد الحزم وحقول الترخيص المتاحة.
- رُفع artifact باسم `m0a-container-sboms-dc8e548b054756b7e948417b26f9b04bfc6b36f0`؛ الحجم 2,253,367 بايت، ومعرّف artifact `17104426473`، وبصمة ZIP `sha256:3d8bc3b49985066d3c50cfc07013e09709a74476b598c59174adf340e7cdf5b7`. انتهاء الصلاحية: **2027-03-17** (90 يوماً).
- هذه التقارير تغطي الصور الحالية كما بُنيت في CI، وتصف نظام الملفات النهائي فقط. لا تشمل حزم CI المضيفة أو أي أدوات بناء لا تدخل الصور النهائية، ولا تمثل فحص CVE أو رأياً قانونياً.
- بقي فحص الحاويات والثغرات، ومراجعة تراخيص Psycopg والتبعيات الانتقالية، وتثبيت image digests، مفتوحاً ضمن ADR-0013.

رابط الدليل: [GitHub Actions Run #82](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50029822487)

### 8.9 تفعيل فحص ثغرات صور الحاويات (2026-12-17)

- أضيف Anchore Grype \`v0.122.1\` إلى وظيفة \`compose-smoke\`، ويُنزّل عبر \`anchore/scan-action/download-grype\` المثبت على commit SHA \`11983a512817154c80a9db660c1a184be7513ed6\` (إصدار الإجراء v7.4.3). إصدار أداة الفحص مثبت صراحةً، ولا يُستخدم مرجع tag متغير في workflow.
- يفحص Grype تقارير SPDX JSON الخمسة التي أنتجها Syft (\`api\`, \`migrate\`, \`worker\`, \`nginx\`, \`postgres\`) بصيغة SBOM scan target. لا يعيد بناء الصور أو سحبها، ولا يغير مسار تثبيت Offline.
- يحفظ CI تقرير JSON مستقلاً لكل صورة، مع \`grype-version.json\` و\`grype-db-status.json\` و\`grype-summary.json\`. يضم الملخص مرجع الصورة، وبصمة SBOM والتقرير، وعدد المطابقات وتوزيعها حسب الشدة، وعدد المطابقات المتجاهلة.
- تعتمد تقارير Grype على قاعدة بيانات الثغرات التي يحدّثها Grype عند الحاجة. يسجل artifact بيانات حالة القاعدة المستخدمة في الفحص حتى يمكن تفسير النتائج زمنياً.
- السياسة الأولية **Report-only**: لم يُمرر \`--fail-on\` ولم توضع عتبة High/Critical أو غيرها؛ الغرض جمع خط الأساس ومراجعته أولاً. لا يمنع ذلك فشل CI عند تعطل التنزيل أو قاعدة البيانات أو أداة الفحص أو التحقق البنيوي من التقارير.
- يجب قراءة كل نتيجة وفق نوع المطابقة ومستوى الثقة، والتحقق من المطابقات القائمة على CPE عند الحاجة، ثم توثيق قرار المعالجة/القبول المسبب لكل حالة قبل أي سياسة حظر. لا تُضاف استثناءات عامة أو ignore rules دون دليل ومبرر قابل للمراجعة.
- لا تساوي \`match_count\` عدد الثغرات الفريدة: قد تتكرر الحزمة/الاستشارة ذاتها عبر الصور الثلاث المبنية من صورة API. مجموع المطابقات أداة لتلخيص التقارير وليس عدّاً لـ CVEs الفريدة.
- أول تشغيل للفحص بعد إضافة الخطوة لم يكتمل بعد لحظة كتابة هذا التحديث؛ لا توجد نتائج رقمية موثقة هنا. يجب تسجيلها بعد نجاح التشغيل وقراءة artifact.

المراجع التقنية:
- [Grype scan targets](https://oss.anchore.com/docs/guides/vulnerability/scan-targets/)
- [Grype JSON output and interpretation](https://oss.anchore.com/docs/guides/vulnerability/interpreting-results/)
- [Grype vulnerability database](https://oss.anchore.com/docs/guides/vulnerability/database/)

