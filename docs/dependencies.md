# سجل الاعتماديات والإصدارات والتراخيص

**تاريخ آخر مراجعة:** 2026-12-24  
**النطاق:** أساس M0a وصور النشر الحالية  
**الحالة:** تدقيقات PyPA/OSV لاعتماديات Python نجحت في [Run #406](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51652876704). كما أنشأ CI ستة تقارير SBOM وفحص Grype v0.122.1؛ سجل 1,623 مطابقة حزم/تنبيه و40 مطابقة CPE fallback. حسب أعلى شدة لمعرفات الفحص الفريدة: 5 Critical و45 High و102 Medium و18 Low و60 Negligible و1 Unknown. صورة Nginx سجلت صفر matches في هذا التشغيل، فيما ظلت نتائج في PostgreSQL وصور Backend بحاجة إلى فرز. هذا لا يثبت القابلية للاستغلال ولا الخلو من الثغرات. تظل مراجعة التراخيص الانتقالية، بما فيها Psycopg المعلن بترخيص LGPL-3.0-only، وتثبيت image digests مفتوحين؛ لذلك يبقى ADR-0013 Proposed.



## 1. قواعد القراءة

- ملفات المصدر للإصدارات المثبتة هي `backend/requirements.txt` و`backend/requirements-dev.txt`.
- هذا الجرد النصي يتبع ملفات المتطلبات الحالية ولا يمثل SBOM بحد ذاته. ينتج CI لكل صورة تقرير SPDX JSON للجرد والترخيص، وتقرير Syft JSON أصلياً يحتفظ ببيانات Syft الموسعة، ويُفحص Syft JSON بواسطة Grype. تدقيق pip-audit يبقى فحصاً مستقلاً لاعتماديات Python، ولا يحل أي من هذه الفحوص محل مراجعة شروط التراخيص.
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

## 4. صور الحاويات (الحالة المتحققة في Run #99)

| الصورة | المرجع في ملفات النشر | نتيجة التحقق في CI | ما لم يُتحقق منه |
|---|---|---|---|
| Backend | `python:3.13.18-slim-bookworm` عبر `deploy/backend.Dockerfile` | بُنيت صور API/Migrate/Worker وفُحصت في Run #99؛ نتائجها موثقة في artifact Grype | لم تُثبّت صورة Backend النهائية المنشورة بمرجع Registry digest |
| PostgreSQL | `idtp-postgres:18.7-bookworm-security1` من `postgres:18.7-bookworm` | بُنيت، واجتازت PostgreSQL integration وCompose smoke وOffline reinstall في Run #99؛ بقي PostgreSQL 18.7 | قاعدة الصورة الرسمية ما زالت مرجع tag؛ يلزم تثبيت digest إنتاجي |
| Nginx | `idtp-nginx:1.30-alpine-security1` من `nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce` | بُنيت وفُحصت في Run #99؛ Nginx 1.30.9-r1 وAlpine 3.24.4-r0؛ أُزيلت أربع CVEs من نتائج الصورة | مرجع upstream مثبت بالـdigest، لكن الصورة المشتقة المحلية لم تُنشر كـRegistry image digest؛ CVE-2025-60876 لا تزال مفتوحة |

تثبيت Nginx upstream base بالـdigest لا يعني أن كل مراجع صور التشغيل النهائية قد أصبحت immutable. يجب تسجيل وتثبيت digests الإنتاجية لكل صورة منشورة ومعمارية مستهدفة قبل الإصدار.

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

1. **SBOM صور التشغيل: Generated / Verified في CI.** أنشأ Run #99 تقارير SPDX JSON وSyft JSON الأصلية للصور الخمس. يجب الاحتفاظ بالتقارير مع إصدار المنتج وتجديدها عند تغيير image digest أو محتوى الصورة. إذا أُضيفت مراحل بناء متعددة أو مكونات build-time غير موجودة في الصور النهائية، فيجب توسيع نطاق SBOM ليغطيها.
2. **فحص الثغرات: Executed / Triage Open.** نفذ Run #99 Grype v0.122.1 على SBOMs الصور الخمس. يجب استكمال فرز CVE-2025-60876 ونتائج Critical الخمس و30 CPE fallback matches؛ نجاح تنفيذ الفحص لا يعني معالجة كل النتائج. pip-audit وحده لا يغطي كل مكونات الصور.
3. **مراجعة التراخيص: Open.** التحقق من تراخيص الحزم المباشرة والانتقالية وتقييم LGPL-3.0-only الخاص بـ Psycopg في طريقة التوزيع المقصودة؛ بيانات الترخيص المستخرجة في SBOM ليست حكماً قانونياً.
4. **ثبات الصور: Partially Verified.** صورة Nginx upstream مثبتة بالـdigest، لكن صورة Backend وقاعدة PostgreSQL وبقية مراجع الإنتاج النهائية تحتاج إلى تثبيت digests مناسبة لكل معمارية مستهدفة.
5. **Offline acceptance: CI Verified / Customer Host Open.** نجح تصدير الصور وإعادة تحميلها وإعادة تشغيل Compose دون pulls أو builds على runner؛ يلزم اختبار قبول مماثل على مضيف العميل المقصود مع فصل الشبكة مادياً.
6. إعادة الاختبار بعد أي تغيير للإصدارات أو برنامج تشغيل قاعدة البيانات أو image digest.
7. تحديث سجل القرار، وعدم تحويل ADR-0013 إلى Accepted قبل توثيق الأدلة والاعتماد المطلوب.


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

- أضيف Anchore Grype v0.122.1 إلى وظيفة compose-smoke عبر anchore/scan-action/download-grype المثبت على commit SHA 11983a512817154c80a9db660c1a184be7513ed6 (إصدار الإجراء v7.4.3).
- الفحص Report-only؛ لا توجد عتبة شدة تفشل CI عند ظهور CVE. يفشل CI عند تعطل الأداة أو قاعدة البيانات أو التحقق من SBOM/التقرير.
- بعد الجولة الأولى، أضيف التقاط رموز Go في Syft باستخدام SYFT_GOLANG_CAPTURE_SYMBOLS=all، كما أضيفت إحصاءات CVE/الحزمة الفريدة. لكن فحص SPDX وحده لم ينقل metadata الرموز إلى Grype، ولذلك استمر تحذير Go والمطابقات الواسعة.
- لا تمثل match_count عدد الثغرات الفريدة: قد تتكرر الحزمة/الاستشارة نفسها عبر الصور الثلاث المبنية من صورة API. مجموع المطابقات أداة لتلخيص التقارير وليس عدّاً لـ CVEs الفريدة.

### 8.10 نتائج فحص صور النشر (Run #87، 2026-12-17)

**التنفيذ المصحح:**

- ينشئ Syft v1.57.2 مخرجين لكل صورة ضمن نظام الملفات النهائي (squashed): SPDX JSON للجرد والترخيص، وSyft JSON الأصلي للفحص الأمني. اختير JSON الأصلي لأنه يحتفظ ببيانات Syft الموسعة، ومنها رموز Go.
- يفحص Grype v0.122.1 ملفات Syft JSON الخمسة. استخدم التشغيل قاعدة بيانات v6.1.11، مبنية في 2026-12-17T06:19:49Z، وحالتها valid=true.
- التقط Syft في صورة PostgreSQL أربعة ملفات Go ثنائية مع رموز فعلية (2,884 رمزاً). لم يسجل Grype أي Go advisories في Run #87، واختفى تحذير غياب الرموز الذي ظهر عند فحص SPDX وحده.

**النتائج الفعلية:**

| صورة النشر | المطابقات الخام | CVE IDs داخل الصورة | Critical | High |
|---|---:|---:|---:|---:|
| Backend API | 297 | 158 | 5 | 64 |
| Migration | 297 | 158 | 5 | 64 |
| Worker | 297 | 158 | 5 | 64 |
| Nginx | 13 | 5 | 1 | 9 |
| PostgreSQL | 569 | 204 | 14 | 118 |
| **الإجمالي** | **1,473** | **227 CVE فريدة عبر الصور** | **30 خام** | **319 خام** |

- بعد إزالة تكرار CVE IDs عبر الصور: 227 CVE فريدة؛ بحسب أعلى شدة لكل CVE: 6 Critical، و50 High، و91 Medium، و20 Low، و60 Negligible.
- يوجد 718 finding فريداً على مستوى (namespace + CVE + نوع الحزمة + اسم الحزمة + الإصدار). ليست هذه أعداد CVEs فريدة إضافية.
- سجّل Grype 30 سجل مطابقة يستخدم CPE fallback (57 ملاحظة تفصيلية من نوع cpe-match). تتطلب هذه المطابقات تحققاً يدوياً؛ لم يُضف أي ignore rule، وعدد ignoredMatches يساوي صفراً.
- نتائج صور API/Migrate/Worker متطابقة في عدد المطابقات والشدة لأنها مبنية من صورة Backend مشتركة؛ لا يجوز جمع CVE IDs الفريدة لكل صورة واعتبارها ثغرات مستقلة.
- هذا الفحص لا يعني أن الصور خالية من الثغرات أو أن كل CVE قابلة للوصول من التطبيق. Grype يطابق metadata الحزم مع قاعدة بيانات محددة، ولا ينفذ تحليل reachability ديناميكياً.

**أعلى نتائج Critical وقراءة الانطباق:**

| CVE | الحزمة المرصودة | Grype fix state | ملاحظة الفرز |
|---|---|---|---|
| CVE-2025-7458 | SQLite 3.40.1-2+deb12u2 في صور Backend وPostgreSQL | wont-fix في قاعدة الفحص | Debian Bookworm يسجلها no-DSA/minor. تتطلب SQL statements مصاغة؛ المنتج يعتمد PostgreSQL في النشر. وجود المكتبة مثبت، لكن مسار وصول إنتاجي إليها غير مثبت. |
| CVE-2026-151128 | Perl Module::Load ضمن Perl 5.36.0-7+deb12u4 | not-fixed | Debian Bookworm ما زال متأثراً ولا يسجل إصداراً مصححاً. يجب التحقق من الحاجة التشغيلية إلى Perl ومسارات استدعائه. |
| CVE-2026-151129 | Perl Module::Load ضمن Perl 5.36.0-7+deb12u4 | not-fixed | Debian Bookworm ما زال متأثراً ولا يسجل إصداراً مصححاً. يجب التحقق من الحاجة التشغيلية إلى Perl ومسارات استدعائه. |
| CVE-2026-4738 | Alpine zlib 1.3.2-r1 في Nginx | fixed: 1.4-r0 | Alpine Tracker يحدد 1.4-r0 كإصدار مصحح. وصف CVE يخص نسخة zlib المضمنة في GDAL؛ لا يظهر GDAL في SBOM الحالية، لذا يلزم التحقق من انطباق الربط على حزمة zlib العامة قبل تقدير الخطر. |
| CVE-2026-5450 | glibc 2.36-9+deb12u14/u15 في صور Debian | wont-fix | Debian Bookworm/Bookworm Security يظل متأثراً، مع تصنيف no-DSA/minor. لا يظهر إصلاح Bookworm في سجل Debian المستخدم وقت المراجعة. |
| CVE-2026-6653 | libxml2 2.9.14+dfsg-1.3~deb12u6 في PostgreSQL | wont-fix | Debian Bookworm يؤجل الإصلاح ويصفه بأنه minor؛ الإصلاح upstream يتطلب خط إصدار أحدث، وليس حزمة Bookworm مصححة. |

المصادر المرجعية لكل نتيجة متاحة في Debian Security Tracker وAlpine Security Tracker. انظر تقرير الفرز reviews/M0a-container-vulnerability-review-2026-12-17.md للروابط المباشرة وتفاصيل CPE fallback.

**High findings ذات إصدار إصلاح مسجل في قاعدة Grype:**

- CVE-2025-6020: Linux-PAM من 1.5.2-6+deb12u2 إلى 1.5.2-6+deb12u3.
- CVE-2026-136270: glibc Bookworm إلى 2.36-9+deb12u15.
- CVE-2026-140044 وCVE-2026-38753 وCVE-2026-38754: BusyBox Alpine من 1.37.0-r31 إلى الإصدارات المصححة r32/r34/r33 بحسب التنبيه.
- CVE-2026-150246: حزم login/passwd إلى 1:4.13.1+dfsg1-0+deb12u1.
- CVE-2026-53613 وCVE-2026-53615: util-linux إلى 2.38.1-5+deb12u4.
- CVE-2026-85091: zlib1g إلى 1:1.2.13.dfsg-1+deb12u1.

كما توجد 12 CVE فريدة بدرجة Medium و4 بدرجة Low وواحدة Negligible لها إصدارات إصلاح مسجلة. ذكر إصدار إصلاح لا يعني أنه طُبق: الصور الحالية لم تُحدّث لهذه الإصدارات بعد. يؤكد Debian أن PAM يصلح في Bookworm من 1.5.2-6+deb12u3، وأن glibc يصلح CVE-2026-136270 في Bookworm من 2.36-9+deb12u15.

**Artifacts ودليل التشغيل:**

- Run #87: [M0a validation](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50049216357)، الوظائف الثلاث Success، وهو تشغيل خط الأساس الذي استخرجت منه نتائج الفرز التفصيلي.\n- Run #88: [M0a validation](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50051982104)، الوظائف الثلاث Success؛ أعاد Grype النتائج نفسها وأكد التقاط 2,884 رمز Go وعدم وجود Go-module matches.
- SBOM artifact ID 17115910073، الحجم 5,541,049 bytes، SHA-256 b1882e2820dc5fad1a46aeae77e11043be7396edeb790d3531f8af21feb8baa9.
- Vulnerability reports artifact ID 17115985286، الحجم 556,840 bytes، SHA-256 1c3e01d943c715d645166c7ea1db41350ec65f361c1a678898d5784958785651. أعاد Run #88 الرفع في artifact ID 17115713185، الحجم 556,466 bytes، SHA-256 b450a5063ea4708d61a9990fdc3028d9b3303e508c5bfd652f3429ad1b9733eb.
- تنتهي صلاحية الحزمتين في 2027-03-17.

**القرار:** فحص الثغرات أصبح فعالاً ومتحققاً آلياً، لكنه لا يغلق ADR-0013. يلزم تطبيق الإصلاحات المناسبة، وفرز CPE fallback وقابلية الوصول للنتائج غير المصححة، ثم إعادة الفحص. تبقى مراجعة ترخيص Psycopg وتثبيت image digests واختبار Offline على مضيف العميل مفتوحة. يظل CI Report-only إلى أن يعتمد المالك سياسة حظر مبنية على baseline ومعالجات موثقة.



### 8.11 معالجة صور Backend (2026-12-17)

- أضيف `apt-get update` و`apt-get upgrade` في `deploy/backend.Dockerfile` لصورة `python:3.13.18-slim-bookworm`. بقي إصدار Python كما هو، وشملت المعالجة صور API وMigration وWorker المشتركة في Dockerfile.
- اكتمل [Run #91](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50070793218) على commit `bb3d91a1c7fcbec81260a1bf96f86167dd52f1e0` بنتيجة Success للوظائف الثلاث، مع فحص SBOM وGrype بعد البناء.
- بعد هذه الجولة كانت نتيجة الصور الخمس 1,314 مطابقة خام، و218 CVE IDs فريدة، و607 findings فريدة على مستوى namespace/CVE/نوع الحزمة/الاسم/الإصدار. التوزيع الفريد: 6 Critical و47 High و87 Medium و18 Low و60 Negligible.
- لا يعني انخفاض النتائج إغلاق المراجعة؛ بقيت مراجعة PostgreSQL وNginx وبقية النتائج غير المصححة مطلوبة.

### 8.12 معالجة صورة PostgreSQL (2026-12-17)

- أضيف `deploy/postgres.Dockerfile` بصورة مشتقة من `postgres:18.7-bookworm`، وسمّيت صورة النشر المحلية `idtp-postgres:18.7-bookworm-security1`.
- يستخدم Dockerfile `apt-get install --only-upgrade` للحزم المثبتة المستهدفة فقط، مع فحوص حد أدنى للإصدارات أثناء البناء:
  - PAM: `libpam-modules` و`libpam-modules-bin` و`libpam-runtime` و`libpam0g`، كلها `1.5.2-6+deb12u3`.
  - `login` و`passwd`: `1:4.13.1+dfsg1-0+deb12u1`.
  - `zlib1g`: `1:1.2.13.dfsg-1+deb12u1`.
- يتحقق البناء أيضاً من أن `postgres --version` ما زال PostgreSQL 18.7. ويستخدم Compose الصورة المشتقة دون تغيير volume الخاص ببيانات PostgreSQL.
- عُدّل `scripts/export-offline-images.sh` لسحب صورة `proxy` الجاهزة فقط، ثم بناء الصور المحلية (Backend وPostgreSQL) قبل حفظ bundle؛ وبذلك لا يحاول سكربت التصدير سحب صورة PostgreSQL المشتقة من Registry غير موجودة.
- في [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571)، أكملت الوظائف الثلاث Success. نجحت اختبارات العقود، وتكامل PostgreSQL، وCompose، وإعادة التثبيت من Offline bundle، وSBOM وGrype.
- في صورة PostgreSQL انخفضت المطابقات من 569 إلى 557، وCVE IDs الفريدة من 204 إلى 199. أزيلت نتائج CVE-2025-6020 وCVE-2026-150246 وCVE-2026-85091؛ وبقيت 5 CVEs Critical داخل صورة PostgreSQL.
- نتيجة الصور الخمس في Run #96: 1,302 مطابقة خام، 213 CVE IDs فريدة، و579 package/CVE/version findings فريدة. التوزيع الفريد حسب أعلى شدة: 6 Critical و44 High و85 Medium و18 Low و60 Negligible. بقيت CPE fallback matches عند 30، ولم تسجل نتائج ignored.
- SBOM artifact: ID `17127800392`، الحجم 5,570,842 bytes، SHA-256 `3e80bb9f3139f19d0dcf559a79a0645e7dd7bdd52f0b4a1e506ba7b373386392`.
- Grype reports artifact: ID `17127796374`، الحجم 511,908 bytes، SHA-256 `012af10eaa7119e5a040e1e9713ad885970ef3c0763e4de4f9074e03811674e2`. انتهاء صلاحية الحزمتين 2027-03-17.
- يظل Grype Report-only، ولا تعني هذه المعالجة أن جميع الثغرات أُغلقت. النتائج الحرجة المتبقية في PostgreSQL مرتبطة بـ SQLite وPerl وglibc وlibxml2، ويجب استكمال مراجعة الانطباق ومسارات الاستخدام قبل أي استثناء.

راجع `reviews/M0a-container-remediation-2026-12-17.md` لتفاصيل المقارنة والحدود، وراجع `reviews/M0a-container-vulnerability-review-2026-12-17.md` لخط الأساس الأصلي في Run #87.

### 8.13 معالجة صورة Nginx/Alpine (2026-12-17)

- أضيف `deploy/nginx.Dockerfile` لبناء الصورة المحلية `idtp-nginx:1.30-alpine-security1`، من صورة الأساس الرسمية `nginx:1.30-alpine` المثبتة على Multi-platform Index Digest: `sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`.
- بقي Nginx على `1.30.9-r1` وAlpine على `3.24.4-r0`. حدّث البناء الحزم المستهدفة فقط، مع فحوص إصدارات دنيا باستخدام `apk version -t`: `busybox` و`busybox-binsh` إلى `1.37.0-r35` (الحد الأدنى المطلوب `1.37.0-r34`) و`zlib` إلى `1.4-r0`. كما أظهر SBOM `ssl_client` بالإصدار `1.37.0-r35` نتيجة حل التبعيات. لم يُستخدم `apk upgrade` شامل.
- غيّر Compose صورة خدمة `proxy` إلى الصورة المحلية المشتقة وأضاف Dockerfile build reference، مع الحفاظ على المنافذ وTLS وmounts والشبكات وقيود الأمان.
- عُدّل `scripts/export-offline-images.sh` لسحب Nginx base المثبت بالـdigest صراحةً، ثم بناء صور Compose محلياً والتحقق من وجود صورة Nginx المشتقة في manifest قبل تصدير الحزمة.
- [Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374) على commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba` اكتمل Success في الوظائف الثلاث: `python-quality-security` و`postgres-integration` و`compose-smoke`. شمل النجاح بناء الصورة فعلياً، وHTTPS/API readiness، وفحص عزل الشبكات، وتصدير TAR وإعادة تحميل الصور وإعادة التثبيت باستخدام `--pull never --no-build`.
- في صورة Nginx انخفضت المطابقات من 13 إلى 3، وCVE IDs من 5 إلى 1 مقارنة ب Run #97. اختفت CVE-2026-4738 (Critical) وCVE-2026-140044 وCVE-2026-38753 وCVE-2026-38754 (High).
- النتيجة الوحيدة المتبقية في Nginx هي CVE-2025-60876 (Medium)، وتتكرر على `busybox` و`busybox-binsh` و`ssl_client` بالإصدار `1.37.0-r35`. حقل Grype للإصلاح لا يسجل fixed versions أو حالة إصلاح معروفة؛ لم تُدّع معالجتها ولم تُضف أي ignore rule.
- نتيجة الصور الخمس في Run #99: 1,292 مطابقة خام، و209 CVE IDs فريدة، و569 package/CVE/version findings فريدة. التوزيع بحسب أعلى شدة فريدة: 5 Critical و41 High و85 Medium و18 Low و60 Negligible. بقيت 30 CPE fallback matches (57 observations) و0 ignored matches. ظل الفحص Report-only.
- مقارنة Run #96 ب Run #99: انخفاض 10 مطابقة خام و4 CVE IDs فريدة و10 package/CVE/version findings. انخفض Critical من 6 إلى 5 وHigh من 44 إلى 41؛ بقيت الفئات الأخرى دون تغيير.
- SBOM artifact: ID `17138314084`، الحجم 5,571,917 bytes، SHA-256 `0fb9368c0b7c3173c6bba9c8fef58e1cffd3a3069c2b4341ea8090e22778487e`.
- Grype reports artifact: ID `17141650282`، الحجم 511,354 bytes، SHA-256 `b619d3db325eac0f3c6ea8769b07f46a245def8ee011550280a4af413fd06194`.
- يظل CVE-2025-60876 بحاجة إلى مراجعة applicability/reachability. يسجل تقرير PostgreSQL خمس CVEs Critical، أربع منها تظهر أيضاً في صور Backend الثلاث بسبب اشتراكها في قاعدة النظام؛ كما تبقى 30 CPE fallback matches بحاجة إلى فرز. لا يغلق ذلك ADR-0013 ولا يقبل M0a.

راجع `reviews/M0a-container-remediation-2026-12-17-run99.md` لتفاصيل التنفيذ والأدلة.

