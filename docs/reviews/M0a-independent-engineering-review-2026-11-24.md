# المراجعة الهندسية المستقلة وخطة إغلاق M0a

**التاريخ:** 2026-11-24  
**الحالة:** `M0a = In Progress`، لا قبول للمرحلة  
**القرار المرجعي:** `DEC-M0A-01`  
**النطاق:** مراجعة مستقلة لقاعدة الكود والوثائق والاختبارات؛ لا تغيير معمارية أو تقنيات، ولا بدء M0b.

## 1. الملخص التنفيذي

أُعيد فحص قاعدة الكود المستخرجة من حزمة المشروع، وملفات `PROJECT_STATE.md` و`dependencies.md` وتقرير M0a السابق وملف CI. أُعيد تشغيل الاختبارات الممكنة محلياً. النتيجة:

- `34 passed, 1 skipped` في Pytest؛ اختبار PostgreSQL الوحيد متخطى لأن متغيري اتصال قاعدة الاختبار غير متاحين.
- نجحت فحوص `compileall` و`node --check` و`sh -n` وتحليل YAML لـ Compose، كما اجتاز Nginx المضيف 1.26.3 فحص `nginx -t` باستخدام شهادة مؤقتة وupstream بديل.
- لا Docker Engine/Compose أو Podman أو PostgreSQL/psql أو Docker socket في البيئة. لذلك لم تنفذ PostgreSQL أو Compose أو Offline installation فعلياً.
- لا يوجد `.git` أو Git remote في الأرشيف ومساحة العمل. ملف GitHub Actions موجود لكنه لم يُشغّل.
- اكتُشف تنبيه FastAPI عالي الشدة يشمل النسخة المثبتة 0.128.2 مع استخدام Query parameter في `/audit`؛ لم تُرقَّ الحزمة لأن التنزيل والبناء والاختبار غير متاحين.
- لا Ruff ولا `pip-audit` ولا أداة SBOM متاحة. لم يُنتج SBOM ولم يُدّعَ خلو الاعتماديات من الثغرات.

**الحكم:** توجد مكونات منفذة واختبارات جزئية ناجحة، لكن أدلة PostgreSQL وDocker وOffline وSBOM/الفحص الأمني وRuff/CI غير مكتملة. لا أوصي بقبول M0a الآن. لم يبدأ M0b.

## 2. المصادر التي تمت مطابقتها

- `docs/PROJECT_STATE.md` ونسخته العليا `/mnt/data/PROJECT_STATE.md`.
- `docs/dependencies.md` و`docs/reviews/M0a-implementation-report-2026-11-23.md`.
- `compose.yaml`, `deploy/backend.Dockerfile`, `deploy/nginx/default.conf`, `deploy/postgres-init/001-roles.sql`.
- `backend/requirements*.txt`, Alembic migration, `backend/tests/`.
- `.github/workflows/ci.yml` و` scripts/export-offline-images.sh`.

لم أعدّل كود التطبيق أو بنية الخدمات أو برنامج تشغيل قاعدة البيانات في هذه المراجعة. التعديلات المنفذة توثيقية فقط، لتسجيل أدلة الفحص الفعلية والقيود.

**تصحيح عدّ المتطلبات والقرارات:** تقارير 2026-11-23 تذكر 50 متطلباً و28 معرّف قرار. عند إعادة عدّ صفوف `FR-*` فعلياً في `requirements.md` و`traceability.md` داخل الحزمة المستلمة، وجدت **49 متطلباً فريداً في كل ملف** ومجموعتي المعرّفات متطابقتين. كما وجدت **27 معرّف `DEC-*` فريداً**، وكلها لها صف في `decisions/README.md`. لذلك أُصحح حالة المشروع الحالية إلى 49/49 و27/27؛ وأبقي الأرقام الأقدم في تقاريرها التاريخية دون تعديل صامت لها.

## 3. عدّ خدمات Docker Compose

ملف `compose.yaml` يعرّف **خمسة service entries**:

| الخدمة | الدور | مستمرة؟ | Healthcheck معرف؟ | منافذ host |
|---|---|---:|---:|---|
| `db` | PostgreSQL 18.7 | نعم | نعم، `pg_isready` | لا |
| `migrate` | `alembic upgrade head` | لا، مهمة one-shot | لا؛ يراقب Compose اكتمالها | لا |
| `api` | FastAPI | نعم | نعم، `/health/ready` محلياً | لا |
| `worker` | عملية Worker | نعم، لكنها خاملة عمداً حتى M2 | لا | لا |
| `proxy` | Nginx TLS reverse proxy | نعم | لا | نعم، 8443 فقط |

إذن هناك **أربع عمليات دائمة** (`db`, `api`, `worker`, `proxy`) وخدمة خامسة مؤقتة `migrate`. صياغة ADR-0001 تصف العمليات الدائمة، وليست خطأ معمارياً؛ لكن الوصف السابق «أربع خدمات Compose» غير دقيق عند عدّ تعريفات YAML. صححت المعمارية وADR وسجل الحالة لتوضيح الفرق.

**الفحوص الثابتة:** خمسة تعريفات؛ الشبكة `idtp-private` محددة `internal: true`؛ منفذ host الوحيد للـ `proxy` هو `${IDTP_HTTPS_PORT:-8443}:8443`؛ لا منافذ منشورة لـ DB 5432 أو API 8000 أو Worker.

**الفحوص غير المتاحة:** لم يُشغّل `docker compose config`, `up`, `ps`, `port`, أو `exec`؛ لذلك لا يوجد تحقق runtime من الحاويات أو DNS أو health checks أو قواعد الشبكة. وجود network declaration لا يثبت سلوك Docker الفعلي.

ملاحظة جودة: `worker` و`proxy` لا يملكان Healthcheck مستقلّاً. نجاح `migrate` يتحقق عبر `service_completed_successfully`، وهذا شرط ترتيب تشغيل وليس Healthcheck. ينبغي إما إثبات مراقبة بديلة مقبولة ضمن متطلبات M0a أو إضافة فحوص صحة ضمن النطاق المعتمد، لكن لا أغيّر Compose دون دورة اختبار فعلية.

## 4. Git repository وGitHub Actions

### ما وجدته

- `git` CLI موجود (`git version 2.47.3`).
- لا يوجد مجلد `.git` داخل الأرشيف أو جذر مساحة العمل.
- `git rev-parse --show-toplevel` يعيد `fatal: not a git repository`؛ لا يوجد `origin` أو remote يمكن عرضه.
- `.github/workflows/ci.yml` موجود ويحدد triggers على `push`, `pull_request`, و`workflow_dispatch`.
- لا يوجد تأكيد لاتصال GitHub connector/تفويضه في بيئة هذه الجلسة. ربط حساب GitHub في واجهة المنتج لا يحول ZIP إلى clone محلي ولا ينشئ تاريخ commits أو remote آلياً.

### ما يلزم لتشغيل CI فعلياً

1. توفير عنوان repository حقيقي وإتاحة clone/checkout له بمصادقة مخولة، أو ربط GitHub connector ومنحه الوصول للمستودع المطلوب.
2. توفير Git working tree يحوي `.git`، والتحقق من `git remote -v` وbranch/commit المراد فحصه.
3. رفع الملفات ومراجعة تغييراتها في branch، ثم push؛ أو تشغيل `workflow_dispatch` من GitHub Actions. يجب تفعيل Actions والسماح بالـ workflow permissions المطلوبة.
4. متابعة Run ID وسجلات كل Job؛ مجرد وجود workflow في ZIP ليس دليلاً على CI.

لا توجد حاجة إلى أسرار صناعية حقيقية. القيم الموجودة في Workflow حالياً موسومة للاختبار فقط، ولكن يجب أن تبقى في سياق CI مؤقت.

## 5. خطة توفير PostgreSQL وDocker مع الحفاظ على Offline-capable

### 5.1 بيئة PostgreSQL/CI

الأفضل تنفيذ الاختبارات على Linux runner يدعم Docker Engine وCompose v2، أو مضيف اختبار معزول مماثل. Workflow الحالي يحتوي بالفعل على خدمة `postgres:18.7-bookworm` وخطوات لإعداد الأدوار الخمسة وتطبيق Alembic عبر `app_migrator` وتشغيل تكامل PostgreSQL عبر `app_runtime`.

التسلسل المطلوب:

1. إنشاء PostgreSQL 18.7 بقاعدة اختبار فارغة وبأسرار عشوائية مؤقتة.
2. تطبيق `deploy/postgres-init/001-roles.sql` بصفة bootstrap، والتحقق من خصائص كل role: LOGIN/NOLOGIN، SUPERUSER، CREATEDB، CREATEROLE، INHERIT، العضويات وSET ROLE، امتيازات schema/table/sequence.
3. تطبيق كل migrations من `alembic upgrade head` عبر `app_migrator` لا superuser، والتحقق من جداول الإصدار والقيود والمشغلات.
4. تشغيل اختبارات `app_runtime` للتحقق من أقل الصلاحيات وعمليات المنظمة/المصنع وقيود audit.
5. تشغيل اختبارين أو أكثر متزامنين لإنشاء أول Admin، ثم عمليتي خفض/تعطيل متزامنتين لاثنين من Admins؛ يجب أن يثبت سجل قاعدة البيانات عدم وجود حالة صفر Admin فعّال.
6. تنفيذ محاولة UPDATE/DELETE/TRUNCATE على audit بحساب `app_runtime`، والتحقق من فشلها، ثم التحقق من أن `app_backup` قراءة فقط وأن `app_maintenance` محدود وفق SQL المعتمد.
7. حفظ سجلات الاختبار، نواتج SQL role inspection، migration head، وRun ID ضمن أدلة التسليم.

### 5.2 بيئة Docker/Compose

على نفس runner أو مضيف Docker:

1. `docker compose --env-file .env config --quiet`.
2. توليد أسرار اختبار وTLS محليين، ثم `docker compose up --build -d`.
3. إثبات حالات الحاويات وhealth status، واكتمال migration، ونجاح HTTPS عبر proxy إلى API ثم DB.
4. إثبات عدم وجود نشر host لـ 5432 و8000 وأي منفذ Worker؛ وفحص `docker compose port` و`docker inspect` والشبكة الفعلية.
5. إثبات أن `api` و`worker` يتصلان بقاعدة البيانات كـ `app_runtime` لا `app_owner` أو superuser.
6. تشغيل اختبارات smoke وIDOR / الصلاحيات قبل تنظيف الحجم والشبكة والبيانات المؤقتة.

### 5.3 مسار Offline-capable عملي

القرار المعتمد هو Offline-capable وليس Air-gapped إلزامياً. مسار التحقق المقترح:

1. على builder متصل ومراقب، اسحب الصور المحددة وابنِ صور backend من requirements بعد حل الاعتماديات.
2. سجل digests الفعلية للصور، ولّد SBOM وترخيص/فحصاً للصورة النهائية، ثم صدّر جميع الصور التي يعيدها `docker compose config --images` مع manifest وSHA-256.
3. انقل الحزمة إلى VM/مضيف اختبار بلا DNS ولا إنترنت، مع Docker Engine وCompose مثبتين مسبقاً أو ضمن حزمة تثبيت محلية معتمدة.
4. تحقق من SHA-256، ثم `docker load -i idtp-images.tar`، ثم `docker compose ... up --pull never --no-build -d`.
5. اختبر readiness وHTTPS وإجراء إعداد Admin باستخدام بيانات اختبار، وتأكد أن جميع الموارد runtime محلية ولا يوجد طلب CDN/telemetry.
6. سجل packet/egress observation، حالة الصور، وhealth results بعد فصل الشبكة، ثم نظف بيئة الاختبار.

الحالة الحالية أقل من ذلك: `export-offline-images.sh` يطلب pull/build ثم `docker save` وSHA. وjob CI يتحقق من checksum وtar listing فقط؛ لا يقوم بـ `docker load` ولا يبدأ التطبيق على مضيف مفصول عن الشبكة. لذلك لا يصح وصف Offline installation بأنها Tested.

## 6. SBOM والاعتماديات والثغرات

### 6.1 الوضع المحلي الفعلي

لم تتوفر أوامر `ruff`, `pip-audit`, `syft`, `cyclonedx-py`, `grype`, `trivy`، كما لم تتوفر `docker` أو PostgreSQL. فشلت محاولة تنزيل أدوات التدقيق بسبب عدم توفر DNS/الاتصال بمستودعات الحزم في البيئة. `psycopg` و`psycopg-binary` غير مثبتين في Python environment الحالي، فلا يوجد اختبار driver runtime. كما أن ملف requirements يثبت الاعتماديات المباشرة فقط ولا يوجد lockfile أو hashes للشجرة الانتقالية.

`python -m pip check` أظهر تضارباً منفصلاً في بيئة التنفيذ المشتركة (`moviepy` يتطلب Pillow أقل من 12 بينما البيئة تحتوي Pillow 12.3.0). هذا ليس من اعتماديات IDTP المباشرة؛ ويؤكد أن البيئة الحالية ليست virtualenv نظيفة للمشروع.

### 6.2 تنبيه FastAPI

التنبيه الرسمي `GHSA-f56c-v883-vx8r` نشر في 2026-11-17 بدرجة High وCVSS 7.5، ويتعلق بالاستهلاك التربيعي للـ CPU عند استخراج الكثير من request parameters. النطاق المتأثر `>=0.123.2,<0.163.2`، والإصدار المصحح المعلن `0.163.2`. يعتمد خطر query/header على طريقة الإعلان عن المعاملات. النسخة المثبتة هنا `0.128.2`، ومسار `read_audit` في `backend/app/api/routes.py` يعلن `factory_id` كـ query parameter.

هذا تطابق مباشر لشروط مسار query في النطاق المتأثر، ويجب اعتباره **Blocker أمني** إلى أن تُرفع النسخة إلى إصدار مصحح ويعاد حل الاعتماديات والاختبارات. لم أجرِ الترقية لعدم القدرة على تنزيل وبناء وتشغيل نسخة بديلة بصورة موثوقة. حدود Nginx الحالية لا تعادل إصلاح الثغرة.

المصدر الرسمي: https://github.com/fastapi/fastapi/security/advisories/GHSA-f56c-v883-vx8r

### 6.3 Psycopg

بيانات PyPI تعلن `LGPL-3.0-only` لكل من `psycopg` و`psycopg-binary` 3.3.9 و`psycopg-c` 3.3.9. بالتالي تغيير extra binary إلى C أو pure Python لا يحل وحده مسألة عائلة الترخيص.

الخيار الأقل تغييراً هو إبقاء Psycopg مع توثيق طريقة التوزيع وطلب مراجعة مختص قبل التوزيع التجاري. بديل يمكن تقييمه بعد موافقة المالك هو `pg8000` 1.31.6: pure Python وBSD 3-Clause، وله Dialect موثق في SQLAlchemy عبر `postgresql+pg8000`. لا يُقترح تغييره الآن؛ فهو يتطلب تغيير DSN/requirements/Compose/CI ثم إعادة كل اختبارات PostgreSQL والمهاجرات والتزامن والتدقيق والأداء. لا أقدم حكماً قانونياً بشأن LGPL.

المصادر: https://pypi.org/project/psycopg/3.3.9/ ، https://pypi.org/project/psycopg-binary/3.3.9/ ، https://pypi.org/project/psycopg-c/3.3.9/ ، https://pypi.org/project/pg8000/1.31.6/ ، https://docs.sqlalchemy.org/en/21/dialects/postgresql.html#pg8000

### 6.4 SBOM

لا يوجد SBOM في هذه الحزمة. لا ينبغي إنشاء SBOM ادعائي من top-level requirements فقط. يجب توليد SBOM من صورة Docker المبنية فعلياً، مع digest معلوم وشجرة packages المحلولة، ويفضل SPDX أو CycloneDX. يجب أن يرافقه تقرير ثغرات وتراخيص وتاريخ الفحص ومصادره.

## 7. نتائج الاختبارات والفحوص التي أمكن تشغيلها

الأوامر التي أُعيد تنفيذها في مساحة المشروع:

```text
cd backend && PYTHONPATH=. python -m pytest -q
34 passed, 1 skipped in 7.58s
SKIPPED tests/test_postgres_integration.py::test_postgres_roles_migrations_and_concurrent_admin_governance
Reason: PostgreSQL integration requires IDTP_POSTGRES_TEST_URL and IDTP_MIGRATION_DATABASE_URL.

python -m compileall -q app migrations tests ../scripts  -> PASS
node --check web/assets/app.js                         -> PASS
sh -n scripts/*.sh                                    -> PASS
PyYAML load compose.yaml                              -> PASS
nginx -t (host Nginx 1.26.3; temporary local cert/upstream) -> PASS
```

`nginx -t` لم يشغل Nginx ولم يختبر صورة Compose `nginx:1.30-alpine` أو DNS الخاص بـ `api`.

## 8. مصفوفة حالة الأدلة حسب المجال

تعريف الحالات: `Implemented` وجود تنفيذ/إعداد في الملفات؛ `Tested` تشغيل اختبار محدد؛ `Verified` تحقق مستقل من النتيجة ضمن حدود الاختبار. `Not Verified` يعني عدم وجود دليل تشغيلي كافٍ، ولا يمكن تحويله إلى PASS بالاستنتاج.

| المعيار | Implemented | Tested | Verified | Not Verified / القيد |
|---|---|---|---|---|
| Modular Monolith / حدود التطبيق | نعم | اختبار compile وبعض API | بنية الملفات وcompile فقط | الاختبارات المعمارية/حدود الاعتماديات الكاملة لم تُشغّل؛ لا lint |
| المصادقة والجلسات | نعم | جزئياً، اختبارات SQLite | نتائج test assertions المحددة فقط | سلوك PostgreSQL/Compose، العمر المطلق وجميع حالات الإبطال ليست مثبتة بالكامل |
| مصفوفة الصلاحيات | نعم | جزئياً؛ أربع نتائج `view_analytics` واختبارات إدارة العضوية | لا تتجاوز المسارات التي اجتازت الاختبار | كامل role × action × scope، المهام الخلفية والتصدير غير متحقق |
| العزل متعدد العملاء | قيود ونطاقات تطبيق موجودة | FK مركب على SQLite | منع العضوية المتقاطعة في سيناريو SQLite فقط | PostgreSQL FK/IDOR لكل API/worker/report/export غير متحقق |
| إنشاء أول Admin | نعم | تسلسلي على SQLite | لا | تزامن PostgreSQL موجود كاختبار لكنه skipped |
| حماية آخر Admin | نعم | تسلسلي على SQLite | لا | التزامن الفعلي على PostgreSQL غير متحقق |
| استعادة حساب Admin | نعم | اختبار نجاح/رفض على قاعدة الاختبار SQLite | assertions للمخرجات وإبطال الجلسات والتدقيق ضمن الاختبار | لا PostgreSQL أو Container runtime |
| Audit append-only / redaction | نعم، SQLite trigger + PostgreSQL migration/SQL | SQLite فقط | فقط قيد append-only/تنقيح البيانات المختبر | امتيازات PostgreSQL، trigger PostgreSQL، جميع الأحداث غير متحققة |
| أدوار PostgreSQL الخمسة | SQL موجود | لا | لا | لا PostgreSQL client/server أو psycopg متاح |
| Alembic migrations | migration موجودة | لا على PostgreSQL | لا | لا تطبيق عبر app_migrator على PostgreSQL |
| Compose services | 5 entries | YAML parsing فقط | static structure | لا docker compose config أو up/ps |
| الشبكة الداخلية وعدم نشر المنافذ | تعريفات static صحيحة | YAML inspection | تعريف `internal: true` والمنفذ المنشور proxy فقط | عزل الشبكة وpublished ports runtime غير متحقق |
| Health Checks | db/api معرفان وmigrate completion condition | YAML inspection | قراءة التعريفات فقط | لا حالة صحة runtime؛ worker/proxy بلا healthcheck |
| TLS/Nginx | config وTLS script موجودان | `nginx -t` host مع paths بديلة؛ TLS local سابقاً | صياغة Nginx المضيف فقط | صورة Nginx وDocker DNS وTLS داخل Compose غير متحقق |
| Offline image export | سكربت التصدير موجود | لا في هذه البيئة | لا | لا Docker ولا تحميل وتشغيل بلا إنترنت؛ CI لا يتجاوز checksum/tar listing |
| SBOM | لا مخرج SBOM | لا | لا | أداة وصورة مبنية غير متاحتين؛ لا transitive lock |
| فحص الثغرات | خطوة `pip-audit` في workflow | لا | لا | أداة غير موجودة؛ GHSA FastAPI معروف يدوياً |
| تراخيص Psycopg | مدخل أولي وسجل تقييم | بحث metadata خارجي | إعلان PyPI LGPL متحقق | الملاءمة القانونية للتوزيع التجاري غير محسومة |
| Ruff | موجود في requirements-dev وworkflow | لا | لا | Ruff غير مثبت ولا اتصال لتنزيله |
| GitHub CI | Workflow YAML موجود | لا | static review فقط | لا `.git`, origin, run ID أو checkout remote |

## 9. تصنيف العوائق وخط الإغلاق

### Blocker

1. معالجة FastAPI GHSA بترقية مصححة، ثم إعادة اختبار API والاعتماديات.
2. تشغيل PostgreSQL 18.7 فعلياً: migration بـ `app_migrator`، وفحص grants/roles، audit trigger، وعمليات التزامن لأول وآخر Admin.
3. تشغيل Docker Compose فعلياً والتحقق من services والاتصال الداخلي وpublished ports وhealth status.
4. إكمال مسار Offline: تصدير، SHA، `docker load`، `up --pull never` على مضيف بلا اتصال، smoke tests.
5. توليد SBOM وفحص الثغرات والتراخيص للشجرة المبنية؛ مراجعة أسلوب توزيع LGPL قبل حسم ADR-0013.

### Important

- توفير repository checkout وremote، وتشغيل Ruff وworkflow CI، أو استخدام runner محلي مكافئ مع حفظ السجلات.
- تغطية بقية مصفوفة الصلاحيات والعزل في كل API/worker/export path موجود ضمن M0a.
- معالجة عدم وجود healthcheck مستقل لـ `proxy` و`worker` أو تقديم آلية مراقبة/معيار قبول واضح؛ لا تفترض أن healthcheck API يغطي الاثنين.

### Non-blocking / Future

- RLS مؤجل بالقرار المعتمد، ولا يضاف ضمن إغلاق M0a.
- Worker idle مقصود حتى M2؛ لا ينشأ queue/job semantics في هذه المرحلة.
- DEC-SEC-02 وDEC-OPS-02 متطلبان قبل M0b وفق الخطة، لا سبب لبدء M0b الآن.
- المراجعة الصناعية لـ ADR-0017 تبقى منفصلة عن قبول M0a.

## 10. خطة إغلاق التنفيذ

1. **بيئة runner:** checkout Git حقيقي مع Docker Engine/Compose v2، PostgreSQL 18.7، DNS/مستودعات الحزم متاحة للتنزيل الموثوق، Python 3.13، Ruff وpip-audit وSyft/أداة SBOM.
2. **التبعيات أولاً:** مراجعة FastAPI GHSA وتثبيت إصدار مصحح بعد resolution؛ تشغيل `pip check`, `pip-audit`, Ruff؛ بناء image والحصول على SBOM وdigests.
3. **PostgreSQL:** تنفيذ SQL roles ثم Alembic upgrade، فحص role attributes/grants، اختبار audit trigger/privileges، اختبار concurrency متكرر من عميلين/عمليات مستقلتين.
4. **Compose:** build/up وhealth، واختبارات HTTPS/API/DB، ports/network, runtime user. حفظ `docker compose ps`, `inspect`, logs و`docker compose port`.
5. **Offline:** export bundle كامل، نقل إلى VM disconnected، verify SHA، docker load، compose up مع `--pull never --no-build`، smoke tests ثم إثبات غياب الاتصال الخارجي.
6. **إغلاق التتبع:** تحديث حالة كل FR إلى Tested/Verified فقط عندما يوجد سجل مناسب؛ إخراج تقرير جديد وSHA-256؛ عرض بوابة M0a للمالك.

هذه خطة تنفيذ داخل M0a لا تغير نطاق المنتج أو المعمارية. إذا اقتضى إغلاق FastAPI أو Psycopg تغيير إصدار/driver، يظل التغيير محصوراً في dependency remediation؛ أي استبدال Driver يحتاج قرار مالك منفصل.

## 11. ملفات ووثائق تم تحديثها

- `docs/traceability.md`: إزالة العبارة الخاطئة «لا اختبار مكتوب أو مشغّل» وإضافة حالة الدليل الجزئي لمتطلبات M0a مع إبقاء بقية الأطوار Planned.
- `docs/architecture.md` و`docs/decisions/ADR-0001-modular-monolith-with-worker.md`: توضيح أربع عمليات دائمة مقابل five Compose entries مع `migrate` one-shot.
- `docs/dependencies.md`: إضافة FastAPI GHSA وتقييم Psycopg/pg8000 وحالة SBOM والفحص الآلي.
- `docs/PROJECT_STATE.md` و`README.md` و`docs/README.md` و`docs/changelog.md`: تحديث الحالة الفعلية وإحالات تقرير المراجعة.
- `/mnt/data/PROJECT_STATE.md`: نسخة مطابقة بايتياً للملف المرجعي داخل الوثائق.

## 12. الحكم

**M0a لم تُقبل.** بعض مكونات M0a `Implemented` واختبارات SQLite/الفحوص الثابتة `Tested` ونتائج محددة `Verified` ضمن نطاقها فقط. لكن PostgreSQL وDocker runtime وOffline installation وSBOM/automated vulnerability scan وCI الحقيقي ما زالت `Not Verified`. كما أن FastAPI GHSA يبقى مانعاً أمنياً مفتوحاً.

لا يبدأ M0b، ولا تُسجل M0a `Accepted`، قبل عرض الأدلة الجديدة على المالك والحصول على قبوله الصريح.
