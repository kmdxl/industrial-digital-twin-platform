# PROJECT_STATE.md

**المشروع:** Industrial Digital Twin Platform  
**آخر تحديث:** 2026-12-17  
**المصدر المرجعي:** حزمة الوثائق v0.5 بعد مراجعة الاستلام بتاريخ 2026-11-23  
**حالة المشروع:** تنفيذ M0a قيد العمل  
**المرحلة الحالية:** M0a  
**حالة M0a:** In Progress؛ لا يوجد قبول نهائي للمرحلة من المالك.

## 0. آخر تحقق تنفيذي (2026-12-17)

- **آخر إعادة تحقق كاملة:** [Run #88](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50051982104) على commit de52e7c76dab20c97b29a590bf689a7ac1d03bf3، اكتمل Success لجميع الوظائف الثلاث: python-quality-security وpostgres-integration وcompose-smoke. هذا التشغيل أعاد نتائج خط الأساس الأمني نفسها المسجلة في Run #87 بعد تحديث الوثائق.
- **Python/Security:** 31 passed, 1 warning. نجح compileall وفحص الحد الأمني لـ FastAPI 0.168.1 وRuff وتدقيقا pip-audit عبر PyPA وOSV؛ لم يجد التدقيقان ثغرات معروفة في اعتماديات Python التشغيلية. التحذير الوحيد غير حاجب من تكامل Starlette TestClient مع HTTPX.
- **PostgreSQL:** نجحت تهيئة الأدوار الخمسة، وMigration بصفة app_migrator، وتشخيص سياق الدور والمخطط، واختبار التكامل الخاص بالأدوار والتزامن والتدقيق.
- **Compose والتشغيل:** نجح بناء الصور وتشغيل الخدمات، وعزل الشبكات ونشر HTTPS، وفحوص readiness والصفحة الرئيسية وتهيئة أول Admin (HTTP 201).
- **تثبيت Offline في CI:** صُدّرت الصور الخمس، وتحقق SHA-256، وأزيلت مراجع الصور من Docker daemon ثم أُعيد تحميلها من TAR، وأعيد تشغيل Compose باستخدام --pull never --no-build. نجحت readiness والصفحة الرئيسية وتهيئة Admin (HTTP 201) بعد إعادة التحميل. تم إعداد الحزمة على runner متصل؛ لا يزال اختبار جهاز العميل المستهدف مع فصل الشبكة مادياً مطلوباً.
- **SBOM الصور:** أنشأ Syft v1.57.2 لكل صورة مخرجين: SPDX JSON للجرد والترخيص، وSyft JSON الأصلي لاستخدام بيانات Syft الموسعة أثناء فحص الثغرات. يغطيان الصور الخمس ضمن نطاق squashed. بلغ مجموع SPDX 628 إدخال حزمة (ليس بالضرورة مكونات فريدة)، منها 599 مع بيانات ترخيص. التقط Syft أربعة ملفات Go ثنائية و2,884 رمزاً داخل صورة PostgreSQL.
- **فحص الحاويات:** فحص Grype v0.122.1 ملفات Syft JSON الأصلية للصور الخمس في Run #87، باستخدام قاعدة بيانات v6.1.11 الصالحة المبنية في 2026-12-17T06:19:49Z. سجّل الفحص 1,473 مطابقة خام عبر الصور، و227 CVE فريدة، و718 تركيبة فريدة من CVE والحزمة والإصدار. حسب أعلى شدة فريدة: 6 Critical و50 High و91 Medium و20 Low و60 Negligible. يوجد 30 سجل مطابقة باستخدام CPE fallback، ولم تُهمل أي مطابقة.
- **تصحيح دقة Go:** النسخة الأولى من الفحص على SPDX فقط سجلت 66 Go advisories، لأن صيغة SPDX لا تنقل بيانات الرموز الخاصة بـ Syft. حُوّل مدخل Grype إلى Syft JSON الأصلي مع التقاط الرموز؛ اختفت مطابقة Go الـ66 والتحذير المرتبط بغياب الرموز. هذا تصحيح لطريقة المطابقة وليس معالجة للثغرات في الحزم.
- **أهم ما بقي أمنياً:** ستة CVEs فريدة مصنفة Critical في قاعدة Grype؛ واحد منها له إصدار Alpine مصحح مسجل، والبقية تحتاج مراجعة قابلية الوصول أو انتظار إصلاح Bookworm/تقييمها. إضافة إلى ذلك، توجد 9 CVEs فريدة بدرجة High و12 Medium و4 Low و1 Negligible لها إصدارات إصلاح مسجلة. لم تُطبّق هذه الترقيات على الصور بعد. التفاصيل وسياق كل CVE في reviews/M0a-container-vulnerability-review-2026-12-17.md.
- **سياسة الفحص:** لا تزال Report-only؛ لا توجد عتبة شدة تُفشل CI عند ظهور CVE. يبقى فشل تنزيل الأداة أو قاعدة البيانات أو التحقق من تقاريرها فشلاً تقنياً في CI. لا توجد استثناءات أو ignore rules عامة.
- **Artifacts Run #87 baseline:** SBOM رقم 17115910073؛ وتقارير الثغرات رقم 17115985286.\n- **Artifacts إعادة التحقق Run #88:** SBOM رقم 17115954087 (5,540,393 bytes، SHA-256 6c1ae3a446856d96e901fce0bc7eb21fee0687e129a6e547c742b8088892f58a)؛ وتقارير الثغرات رقم 17115713185 (556,466 bytes، SHA-256 b450a5063ea4708d61a9990fdc3028d9b3303e508c5bfd652f3429ad1b9733eb). تنتهي صلاحية الحزمتين في 2027-03-17. أعاد Run #88 الأعداد نفسها دون أي Go-module matches.
- **حدود الاستنتاج:** نتائج Grype هي مطابقة لحزم SBOM مع قاعدة بيانات محددة زمنياً؛ لا تثبت قابلية استغلال كل نتيجة، ولا تقيّم الوصول إلى الوظيفة المصابة وقت التشغيل. كما أن SBOM لا يشمل أدوات البناء غير الموجودة في نظام الملفات النهائي، ولا يمثل حكماً قانونياً على التراخيص.
- **ADR-0013** يبقى Proposed: يلزم فرز CVEs ومعالجة ما له إصلاح وإعادة فحص الصور، ومراجعة LGPL-3.0-only الخاصة بـ Psycopg، وتثبيت image digests إنتاجية، وتجربة Offline على مضيف العميل المستهدف.
- **حالة M0a تبقى In Progress**؛ نجاح CI لا يعادل قبول المرحلة من المالك. لا يبدأ M0b قبل استكمال معايير القبول ومراجعة المالك للأدلة.



## 1. رؤية المنتج الحالية

بناء منصة صناعية تجارية موحدة، متعددة العملاء وقابلة للتخصيص، تبدأ بقطاع التعبئة والتغليف دون حصر النواة فيه. النشر الأول On-premise وقابل للعمل دون اتصال دائم بالإنترنت (Offline-capable)، مع دعم العربية والإنجليزية وواجهات RTL، وقابلية تشغيل محلية دون اعتماد على خدمة سحابية.

الإصدار الأول نموذج رقمي لخط إنتاج للتحليل والمؤشرات والمحاكاة، وليس توأماً رقمياً متصلاً فعلياً بالمعدات. لا يرسل أوامر تشغيل أو إيقاف أو تغيير إعدادات للمعدات. لا تُعرض بيانات المحاكاة أو الاصطناعية على أنها قياسات فعلية.

## 2. لقطة الحالة التنفيذية التاريخية (2026-11-24)

- بدأ تنفيذ `M0a` بموجب تفويض المالك الصريح المسجل في `DEC-M0A-01`؛ لا توجد موافقة لبدء M0b أو أي مرحلة لاحقة.
- قاعدة الكود الحالية Modular Monolith، وتضم API ووحدات الهوية والصلاحيات والحوكمة والتدقيق، وWorker خاملاً حتى M2، وواجهة محلية، وتهيئة PostgreSQL/Compose ومهاجرات.
- آخر إعادة تشغيل فعلية: **34 passed, 1 skipped** (`backend`: `PYTHONPATH=. python -m pytest -q`). الاختبار المتخطى `test_postgres_roles_migrations_and_concurrent_admin_governance` بسبب غياب `IDTP_POSTGRES_TEST_URL` و`IDTP_MIGRATION_DATABASE_URL`. لا تثبت اختبارات SQLite صلاحيات PostgreSQL أو التزامن الفعلي.
- اجتازت فحوص هذه الجولة `compileall` و`node --check` و`sh -n` وتحليل YAML لـ Compose. اجتاز Nginx المضيف `1.26.3` فحص `nginx -t` بشهادة محلية وupstream بديل؛ هذا لا يختبر صورة `nginx:1.30-alpine` أو DNS داخل Docker.
- لا تتوفر أوامر `docker`, `docker compose`, `podman`, `psql`, `postgres`, `initdb`, `pg_ctl` أو `pg_isready`، ولا Docker socket؛ لذلك لم تُشغّل Migrations أو امتيازات الأدوار أو Compose ولا الاتصال الداخلي/health checks تشغيلياً.
- `ruff`, `pip-audit`, `syft`, `cyclonedx-py`, `grype`, `trivy` غير مثبتة ولم يمكن تنزيلها بسبب غياب DNS/الاتصال بمستودعات الحزم. لا يوجد SBOM كامل؛ `docs/dependencies.md` جرد أولي ومراجعة يدوية، و`ADR-0013` ما زال `Proposed`.
- اكتُشف أن FastAPI 0.128.2 ضمن نطاق التنبيه الأمني High `GHSA-f56c-v883-vx8r` (منشور 2026-11-17، الإصلاح 0.163.2)؛ ومسار `/audit` يعلن `factory_id` كـ Query parameter. بقيت الترقية مانعاً مفتوحاً لأن بيئة تنزيل/بناء/اختبار نسخة جديدة غير متاحة. كذلك Psycopg 3.3.9 و`psycopg-binary` يعلنان `LGPL-3.0-only`؛ يلزم تقييم لطريقة التوزيع ومراجعة مختص قبل اعتماد ADR-0013.
- تبقى M0a `In Progress`، ولم تجتز بوابة القبول النهائية، ولا تنتقل إلى M0b.
- عُدلت `traceability.md` بتاريخ 2026-11-24 لتسجيل حالات الاختبار الجزئية المدعومة بالأسماء والنتائج على SQLite، مع إبقاء أجزاء PostgreSQL/Compose/Offline/الاعتماديات `Not Verified`، والمراحل المستقبلية `مخطط`. لا يرفع الاختبار الجزئي المتطلب إلى Verified.
- تقارير G1-G7 تثبت تحققاً حسابياً مستقلاً للقيم، ولا تمثل اختبار محرك برمجي أو تحققاً صناعياً.


### تفسير عدّ خدمات Compose

`compose.yaml` يعرّف خمسة service entries: `db`, `migrate`, `api`, `worker`, `proxy`. أربع منها عمليات طويلة العمر (`db`, `api`, `worker`, `proxy`)؛ `migrate` عملية one-shot لتطبيق Alembic قبل بدء التطبيق. لذلك فإن عبارة ADR-0001 عن أربع عمليات دائمة صحيحة، بينما عدّ عناصر Compose يساوي خمسة.

### Git/GitHub وCI

الأرشيف المُسلّم هو snapshot للملفات، ولا يحتوي مجلد `.git` أو تاريخ commits أو remote. في بيئة التنفيذ هذه `git` CLI موجود، لكن `git rev-parse --show-toplevel` يفشل لأن الدليل ليس repository. لا ينشئ ربط حساب GitHub في واجهة المنتج نسخة clone محلية تلقائياً، كما لم يكن GitHub connector متصلاً/مفوضاً في هذه الجلسة. يلزم checkout حقيقي أو clone بعنوان repository ومصادقة صالحة، وضبط `origin`، ثم push إلى branch مع تفعيل GitHub Actions؛ عندها تُشغّل push/pull_request/workflow_dispatch المعرّفة في الملف.

## 3. قرارات اعتمدها المالك صراحةً

تسجل `decisions/README.md` القرارات التأسيسية وقرارات النطاق التالية بوصفها معتمدة من المالك:

- `DEC-FND-01` إلى `DEC-FND-05`: النواة العامة والتخصيص والقطاع الأول والفريق ونمط النشر التأسيسي.
- `DEC-MVP-01` و`DEC-MVP-02`: حدود MVP ونوافذ التوقف المجدولة كمعامل سيناريو.
- `DEC-NAME-01`: تسمية الإصدار الأول وحدود الادعاء، وعدم وصف الإصدار الأول بأنه Digital Twin متصل.
- `DEC-SEC-01`: الحد الأمني الأساسي.
- `DEC-KPI-01` و`DEC-CMP-01`: نطاق مؤشر الخط المؤقت والمقارنة بخط أساس السعة المثالية.
- `DEC-OPS-01`: مفتاح استرداد مستقل لكل تثبيت يحتفظ به العميل خارج الخادم.
- `DEC-SIM-01`: نطاق نموذج المحاكاة A.
- `DEC-IAM-01` (2026-11-22): اعتماد مصفوفة الأدوار والصلاحيات وحوكمة الإدارة في `security-and-permissions.md` §2 و§2.1 فقط.
- `DEC-DEP-01` (2026-11-22): اعتماد Offline-capable للإصدار الأول، وعدم اشتراط Air-gapped كامل ضمن MVP.
- `DEC-M0A-01` (2026-11-23): اعتماد حزمة الوثائق المصححة v0.5 وخط الأساس التقني لـ M0a (Modular Monolith؛ proxy/api/worker/db؛ عزل organization_id بنطاقات التطبيق وRLS مؤجل؛ إعدادات الجلسات والمصادقة §4؛ حسابات قاعدة البيانات الخمسة §3)، مع تفويض صريح ببدء M0a.

## 4. قرارات معتمدة بتفويض هندسي، وليست موافقة مالك صريحة على كل تفصيل

- `DEC-SIM-02`: تفاصيل دلالات المحاكاة ضمن التفويض المسجل في الوثائق؛ تبقى القيود الصناعية الستة في ADR-0017 مفتوحة للمراجعة المختصة.
- `DEC-CAL-01` و`DEC-TZ-01` و`DEC-SEQ-01`: أُغلقت بتوصيات هندسية مفوضة وافق المستخدم على اعتمادها في تكليف 2026-11-22، دون وصفها كموافقة مالك صريحة على كل تفصيل.

## 5. قرارات مفتوحة

- `DEC-SEC-02`: مدة الاحتفاظ بسجل التدقيق، مطلوبة قبل إنهاء M0b.
- `DEC-UX-01`: الأجهزة المستهدفة، مطلوبة قبل M1.
- `DEC-DEMO-01`: سيناريو العرض النهائي، مطلوب قبل M5.
- `DEC-OPS-02`: أداة تشفير النسخ، بعد تجربة عملية وقبل M0b.
- `DEC-OPS-03`: تكرار النسخ واحتفاظها ومكانها واختبار الاستعادة الدوري، مطلوب قبل M6.
- `DEC-BIZ-01`: نموذج الإيراد والسوق الأول، غير حاجب.
- `DEC-PLAN-01`: ساعات العمل الأسبوعية والموعد المستهدف، غير حاجب.
- `DEC-PERF-01`: عتبات الأداء، تُحدد بعد القياس الأولي.

## 6. قرارات تقنية اعتمدها المالك لـ M0a

اعتمد المالك في `DEC-M0A-01` بتاريخ 2026-11-23 ما يلي، ضمن النطاق المحدد في سجل القرارات:

- `ADR-0001`: Modular Monolith وأربع عمليات تشغيل دائمة (`proxy`, `api`, `worker`, `db`). ملف Compose يحتوي خمسة service entries بإضافة `migrate` كمهمة one-shot قبل `api` و`worker`؛ لا يغير ذلك المعمارية المعتمدة.
- `ADR-0005`: `organization_id` على جداول العميل، وحدود وصول مقيّدة بالنطاق في طبقة التطبيق؛ RLS **Deferred**.
- `ADR-0012`: المصادقة المحلية وإعدادات Argon2id والجلسات وCSRF والتقييد وانتهاء الخمول/العمر القصوى كما في `security-and-permissions.md` §4.
- `security-and-permissions.md` §3: حسابات قاعدة البيانات الخمسة وصلاحياتها؛ API وWorker لا يعملان بصفة app_owner أو superuser.
- `ADR-0016`: تم تحديثه ليعكس قبول حسابات M0a؛ تبقى مدة الاحتفاظ بالتدقيق DEC-SEC-02 مفتوحة، وتفاصيل التصدير تحتاج اختباراً.
- `ADR-0013`: أُنشئ جرد أولي في `dependencies.md`، لكنه غير معتمد؛ تدقيق الاعتماديات الانتقالية والثغرات، وحسم أثر ترخيص Psycopg `LGPL-3.0-only`، وتثبيت image digests، ما زالت مفتوحة.

## 7. ما تم إنجازه والتحقق منه في مراجعة 2026-11-24 (لقطة تاريخية)

### الاستلام الوثائقي

- استُخرجت حزمة الوثائق المصححة v0.5 وفُحصت فعلياً؛ اختبار ZIP/CRC ناجح.
- تطابق `requirements.md` و`traceability.md` في **49 معرّف FR فريداً** (49=49)، وجميع معرّفات القرارات الـ27 لها صف في سجل القرارات. رقم 50/28 الوارد في تقارير 23 نوفمبر التاريخية كان عدّاً غير مطابق؛ أُعيد العد من الصفوف الفعلية في هذه المراجعة.
- فُحصت الروابط الداخلية في حزمة الاستلام، ثم أعيد فحصها بعد تصحيحات الاستلام دون روابط ملفات مكسورة.
- بقي `ADR-0017` بحالة `Proposed`، وبقيت أمثلة المحاكاة الذهبية محفوظة ببصماتها المرجعية.
- تم تسجيل اعتماد المالك لحزمة v0.5 وخط الأساس التقني والتفويض ببدء M0a في `DEC-M0A-01`.

### أدلة التنفيذ المتاحة حتى 2026-11-24 (تاريخية)

- Pytest: **34 passed, 1 skipped**. التفاصيل الدقيقة في `reviews/M0a-implementation-report-2026-11-23.md`.
- `compileall`: PASS.
- `node --check web/assets/app.js`: PASS.
- `sh -n` لجميع سكربتات Shell: PASS.
- تحليل `compose.yaml`: خمس تعريفات (`db`, `migrate`, `api`, `worker`, `proxy`)، أربع عمليات دائمة ومهمة ترحيل one-shot. فقط `db` و`api` لهما healthcheck؛ يعتمد `api/worker` على اكتمال migration، ولا يملك `worker/proxy` healthcheck. الشبكة `idtp-private` ذات `internal: true`، والمنفذ المنشور الوحيد `proxy:8443`; لم يُتحقق runtime لغياب Docker.
- سكربت TLS: PASS؛ شهادة localhost/SAN صالحة للفحص المحلي، المفتاح 0600 والشهادة 0644؛ أزيلت ملفات الاختبار بعد التحقق.
- `nginx -t`: PASS على Nginx المضيف `1.26.3` مع شهادة محلية وupstream بديل؛ لم يختبر صورة Nginx في Compose أو DNS الداخلي.
- سجل رفض الصلاحية `security.authorization_denied` نُفذ واختُبر لمسارات رفض على مستوى المؤسسة والمصنع وسجل التدقيق.
- اختبارا استعادة Admin أُضيفا: نجاح تدوير كلمة المرور وإبطال الجلسات والتدقيق، ورفض غير Admin دون تغيير الحساب.
- اختبارات صلاحية `view_analytics` للأدوار Factory Manager وProcess Engineer / Analyst وData Entry وViewer: PASS على SQLite.

### ما لم يُتحقق منه

- PostgreSQL/migrations/امتيازات الأدوار الخمسة ومشغل append-only: Not Verified.
- اختبار التزامن الفعلي لإنشاء أول Admin وحماية آخر Admin على PostgreSQL: Not Verified؛ اختبار التكامل متخطى.
- Docker Compose وتشغيل الخدمات الخمس/العمليات الأربع الدائمة وفحوص health/network/عدم نشر منافذ داخلية: Not Verified تشغيلياً؛ المتاح تحليل YAML فقط.
- تنزيل/بناء الصور وتثبيت digests وتجربة `docker load` ثم تشغيل `docker compose up --pull never` على مضيف مفصول: Not Verified. سكربت التصدير موجود؛ CI الحالي يتحقق من checksum وtar listing فقط ولا يجرب تثبيت Offline.
- Ruff و`pip-audit` وSBOM وفحص الاعتماديات الانتقالية: Not Run. عُثر يدوياً على FastAPI GHSA، وسُجل تحليل Psycopg في `dependencies.md`.
- CI على GitHub Actions: Not Run. الأرشيف لا يحتوي `.git` ولا يوجد remote؛ وجود `.github/workflows/ci.yml` وحده لا ينشئ checkout ولا يشغّل workflow. Git CLI موجود، لكن مساحة العمل ليست clone. لا يوجد تأكيد اتصال GitHub connector بهذه الجلسة.

## 8. بوابة قبول M0a

**بوابة القرار:** اجتازت بتاريخ 2026-11-23 بعد اعتماد المالك الحزمة وخط الأساس والتفويض ببدء M0a.  
**بوابة التنفيذ:** لم تجتز بعد. الحالة على مستوى المرحلة In Progress وليست Accepted.

### تحقق تنفيذي مكتمل في CI

1. **Backend:** أضيف تحديث حزم Debian أثناء بناء صورة Python، وأُعيد بناء صور API وMigration وWorker. نجح [Run #91](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50070793218).
2. **PostgreSQL:** بُنيت الصورة المشتقة `idtp-postgres:18.7-bookworm-security1` من `postgres:18.7-bookworm`. تم تحديث حزم PAM وlogin/passwd وzlib إلى حدود الإصدارات المصححة، مع تحقق بناء يؤكد بقاء PostgreSQL 18.7. نجح [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571).
3. **Python/Security وPostgreSQL integration:** اجتازت الوظائف اختبارات التطبيق والتدقيق الأمني وRuff، وتهيئة أدوار PostgreSQL وMigration واختبارات التكامل.
4. **Compose وOffline bundle:** نجح بناء الصور وتشغيل الخدمات، والتحقق من الشبكات وHTTPS وreadiness وتهيئة أول Admin؛ ثم تصدير الصور الخمس وإزالتها وإعادة تحميلها من TAR وتشغيلها دون pulls أو builds.
5. **SBOM وGrype:** أُعيد توليد SPDX وSyft JSON للصور الخمس، واكتمل Grype v0.122.1 على قاعدة v6.1.11 صالحة. النتائج الحالية: 1,302 مطابقة خام، و213 CVE IDs فريدة، و579 finding فريداً على مستوى الحزمة/CVE/الإصدار. التوزيع حسب أعلى شدة لكل CVE: 6 Critical و44 High و85 Medium و18 Low و60 Negligible.

### Blockers المتبقية

1. معالجة صورة Nginx/Alpine، خصوصاً نتائج BusyBox التي لها إصدارات إصلاح مسجلة، ثم إعادة الفحص.
2. مراجعة انطباق النتائج الحرجة المتبقية في SQLite وPerl وglibc وlibxml2، ومراجعة نتائج CPE fallback؛ لا تُضاف استثناءات دون دليل.
3. إكمال مراجعة تراخيص الاعتماديات الانتقالية، ومنها LGPL-3.0-only لـ Psycopg، وتوثيق قرار أثر التوزيع قبل اعتماد ADR-0013.
4. تثبيت Docker image digests غير المتحركة لكل صورة إنتاجية، وتسجيل المراجع الثابتة في مسار الإصدار.
5. تنفيذ تجربة تثبيت على جهاز العميل المستهدف مع فصل الشبكة مادياً، وحفظ دليل التنفيذ ونتيجة readiness.

### Important

- استكمال تغطية مصفوفة FR-IAM-03 لكل إجراء متاح ضمن M0a؛ لا تعني اختبارات التكامل الحالية تغطية كل خلية مستقبلية لم تُنفّذ.
- إعادة فحص كامل بعد أي تعديل في صورة أو حزمة أو Driver.
- لا توجد عتبة CVE حاظرة للـ CI حالياً؛ السياسة Report-only إلى حين إغلاق خط أساس الثغرات وفرز النتائج.

### Non-blocking / Future

- RLS مؤجل بموجب ADR-0005، وليس عائقاً على خط الأساس المعتمد لـ M0a.
- DEC-SEC-02 وDEC-OPS-02 مطلوبان قبل/ضمن M0b، لا لإتمام M0a.
- المراجعة الصناعية للقيود الستة في ADR-0017 تخص ادعاء الملاءمة الصناعية والمرحلة M4، لا قبول M0a.

## 9. الخطوة التالية المحددة

المرحلة التالية هي معالجة صورة Nginx/Alpine بصورة مستقلة، مع تحديث حزم BusyBox التي لها إصلاحات موثقة، والتحقق من انطباق CVE-2026-4738 على zlib في هذه الصورة قبل تقرير القابلية. بعد ذلك تُراجع CVEs الحرجة التي لا يظهر لها إصلاح في Bookworm ونتائج CPE fallback. تبقى M0a In Progress حتى مراجعة التراخيص، وتثبيت image digests، وتجربة Offline على مضيف العميل، ومراجعة المالك للأدلة.

## 10. سجل تقدم التنفيذ (لقطة تاريخية حتى 2026-11-24)

| المكون | الحالة | الدليل/القيد |
|---|---|---|
| تسجيل اعتمادات المالك DEC-M0A-01 | Accepted | `decisions/README.md` و`changelog.md` |
| Modular Monolith وCompose | Implemented؛ Verified static؛ runtime Not Verified | `compose.yaml`: 5 service entries؛ 4 عمليات دائمة + `migrate` one-shot؛ 2 healthchecks؛ المنفذ المنشور proxy فقط؛ لا Docker |
| API الهوية/المصادقة/الجلسات | Implemented؛ Tested محلياً | `backend/app/services/auth.py` و`routes.py`؛ اختبارات SQLite |
| صلاحيات المنظمة والمصنع | Implemented؛ Tested جزئياً | اختبارات الأدوار والمسارات المتاحة؛ التغطية الكاملة لكل خلية لم تكتمل |
| عزل النطاق وقيود FK المركبة | Implemented؛ Tested على SQLite | رفض عضوية عابرة للمنظمات؛ PostgreSQL لم يُختبر |
| معالج إعداد أول Admin | Implemented؛ Tested على SQLite | اختبار التكامل المتزامن موجود لكنه PG فقط ومتخطى محلياً |
| استعادة Admin بواسطة Host Operator | Implemented؛ Tested على SQLite | اختبار نجاح/رفض، إبطال جلسات وتسجيل الحدث |
| سجل التدقيق append-only وتنقيح الأسرار ورفض الصلاحية | Implemented؛ Tested على SQLite | مشغلات SQLite واختبارات السجل والرفض؛ PostgreSQL trigger غير متحقق |
| أدوار PostgreSQL الخمسة وMigration | Implemented؛ Not Verified | لا PostgreSQL ولا psql ولا psycopg محلياً |
| Compose وNginx/TLS والشبكة الداخلية | Implemented؛ Verified static جزئياً؛ runtime Not Verified | YAML parsed؛ `nginx -t` على host Nginx 1.26.3 فقط؛ لا Docker DNS أو تشغيل container |
| Offline image export/install | Export script Implemented؛ install Not Verified | سكربت التصدير موجود؛ CI الحالي يتحقق من checksum/listing ولا ينفذ docker load/start offline |
| سجل الاعتماديات | Implemented جزئياً | `dependencies.md` جرد أولي؛ ADR-0013 Proposed وفحص CVE/ترخيص غير مكتمل |
| CI / Ruff / dependency audit / SBOM | Workflow Implemented؛ execution Not Verified | لا `.git` أو remote؛ أدوات Ruff/pip-audit/SBOM غير مثبتة؛ الشبكة غير متاحة |
| ADR-0017 والمراجعة الصناعية | Proposed / Future | ست قيود صناعية مفتوحة؛ لا يتغير ضمن M0a |


## 11. حزم التسليم السابقة

- حزمة المصدر والوثائق: `industrial-digital-twin-platform-M0a-in-progress-2026-11-23.zip` (83 ملفاً بعد استبعاد الأسرار وملفات البيئة والـ caches؛ CRC ناجح).
- حزمة الوثائق فقط: `industrial-digital-twin-docs-v0.5-M0a-progress-2026-11-23.zip` (40 ملفاً؛ CRC ناجح).
- تقرير التنفيذ والاختبار: `reviews/M0a-implementation-report-2026-11-23.md`.
- سجل الاعتماديات الأولي: `dependencies.md`.


## 12. آخر تحديث مستقل تاريخي (2026-11-24)

التقرير المرجعي الحالي: `reviews/M0a-independent-engineering-review-2026-11-24.md`، ويحل محل أي افتراض بأن فحص 2026-11-23 يكفي لإغلاق الموانع. الحالة لا تزال `M0a = In Progress` ولم يصدر قبول من المالك.


## 13. آخر تحديث أمني وتنفيذي (2026-12-17)

- الفرع الحالي: `fix/m0a-postgres-debian-security`.
- معالجة Backend موثقة في commit `bb3d91a`، ومعالجة PostgreSQL واختباراتها موثقة في commit `24ad471`.
- [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571) اكتمل Success في الوظائف الثلاث: `python-quality-security` و`postgres-integration` و`compose-smoke`.
- أُزيلت من نتيجة صورة PostgreSQL ثلاث CVEs بدرجة High بعد تحديث PAM وshadow-utils وzlib: CVE-2025-6020 وCVE-2026-150246 وCVE-2026-85091. بقي إصدار الخادم PostgreSQL 18.7 دون تغيير.
- مقارنة Run #87 بخط الأساس الحالي: انخفضت المطابقات الخام من 1,473 إلى 1,302، وCVE IDs الفريدة من 227 إلى 213، وpackage/CVE/version findings من 718 إلى 579. بقيت 6 CVEs Critical؛ ولا يعني نجاح CI خلو الصور من الثغرات.
- لا توجد ignore rules أو عتبة severity حاظرة؛ السياسة Report-only. ما زالت 30 مطابقة CPE fallback بحاجة إلى مراجعة.
- تقرير الجولة: `reviews/M0a-container-remediation-2026-12-17.md`. نتائج الفرز الأولية محفوظة في `reviews/M0a-container-vulnerability-review-2026-12-17.md`.
- M0a ما زالت `In Progress` وADR-0013 ما زال `Proposed`. لا يبدأ M0b.

