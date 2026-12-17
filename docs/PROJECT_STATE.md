# PROJECT_STATE.md

**المشروع:** Industrial Digital Twin Platform  
**آخر تحديث:** 2026-12-17  
**المصدر المرجعي:** حزمة الوثائق v0.5 بعد مراجعة الاستلام بتاريخ 2026-11-23  
**حالة المشروع:** تنفيذ M0a قيد العمل  
**المرحلة الحالية:** M0a  
**حالة M0a:** In Progress؛ لا يوجد قبول نهائي للمرحلة من المالك.

## 0. آخر تحقق تنفيذي (2026-12-17)

- **التقنيات المثبتة حالياً:** FastAPI `0.168.1` وStarlette `1.10.0`. الإصدار المصحح من FastAPI للتنبيه `GHSA-f56c-v883-vx8r` يبدأ من `0.163.2`؛ يوجد فحص CI مستقل يمنع خفض pin دون حد الإصلاح ويتحقق من تطابق النسخة المثبتة مع ملف المتطلبات.
- **Run #82** على commit `dc8e548`: اكتمل بنجاح في 2026-12-17 مع نجاح الوظائف الثلاث `python-quality-security` و`postgres-integration` و`compose-smoke`. يشمل التشغيل توليد SBOM والتحقق منه ورفع artifact، إضافة إلى فحوص Python وPostgreSQL وCompose.
- **Python والأمن:** `31 passed, 1 warning` في Run #82. نجح `compileall` وفحص الحد الأمني و`pip-audit` عبر PyPA وOSV (كلاهما أبلغ عن عدم وجود ثغرات معروفة في اعتماديات Python التشغيلية المفحوصة) وRuff. التحذير غير حاجب من Starlette حول تكامل HTTPX القديم في `TestClient`.
- **PostgreSQL:** نجح تشغيل الحاوية بعد إعداد المرآة؛ نجحت تهيئة الأدوار، وتطبيق Alembic بصفة `app_migrator`، وتشخيص سياق المخطط/الدور، واختبار التكامل الخاص بأدوار PostgreSQL والتزامن والتدقيق.
- **Compose والتشغيل المعتاد:** نجح بناء وتشغيل خدمات M0a؛ نجح التحقق من ربط proxy بشبكتي `idtp-private` و`idtp-edge` ومن بقاء `api/db/worker/migrate` على الشبكة الداخلية فقط؛ نجحت فحوص HTTPS وAPI وتهيئة أول Admin (HTTP 201).
- **دورة حزمة الصور Offline في Run #82:** صُدّرت الصور الخمس مع manifest وSHA-256، ثم أزيلت مراجع الصور من Docker daemon وتحقق CI من غيابها، وأُعيد تحميل الصور الخمس باستخدام `docker load` من ملف TAR. بعد ذلك أعيد تشغيل Compose باستخدام `--pull never --no-build`، ونجحت readiness عبر HTTPS والصفحة الرئيسية وتهيئة أول Admin (HTTP 201). وأكد Run #82 إعادة الاختبار بنجاح بعد إصلاح فحص المرآة.
- **تنزيل صور Docker في CI:** عولج التقييد المتقطع من Docker Hub بتكوين Docker daemon الخاص بـ GitHub-hosted runners لاستخدام Google Artifact Registry public cache قبل الرجوع إلى Docker Hub عند غياب الصورة من الذاكرة. الإعداد يخص CI فقط؛ لم تتغير أسماء صور المنتج أو معمارية النشر المحلي أو شرط Offline-capable.
- **حدود ما تثبته النتائج:** تم تحضير الحزمة على GitHub-hosted runner متصل بالشبكة؛ لكن مرحلة إعادة التثبيت استخدمت الصور المحملة محلياً ومنعت السحب والبناء صراحةً. هذا يثبت دورة export/checksum/remove/load/deploy دون تنزيل الصور أثناء التثبيت، لكنه لا يثبت اختبار مضيف عميل فعلي مفصول مادياً عن الشبكة. يبقى اختبار هدف النشر الفعلي بند تحقق قبل الاعتماد النهائي.
- **SBOM صور التشغيل:** في Run #82 أنشأ Syft v1.57.2 خمسة ملفات SPDX JSON تغطي صور api وmigrate وworker وnginx وpostgres. فُحصت بنية SPDX ووجود الحزم، وأُنشئ manifest يربط كل تقرير بالـ commit ومعرّف صورة Docker وRepoDigests المتاحة وSHA-256 لملف SBOM. سجّل الفحص 628 مدخلاً للحزم عبر التقارير الخمسة (ليس 628 حزمة فريدة)، منها 599 مدخلاً مع بيانات ترخيص. رُفعت الحزمة كـ GitHub Actions artifact لمدة 90 يوماً وتنتهي في 2027-03-17.
- **إعادة التحقق من SBOM:** Run #83 على commit `6b9e39f` اكتمل بنجاح بجميع الوظائف الثلاث، وأعاد التحقق من بناء الصور والتقارير الخمسة ورفع artifact جديد باسم `m0a-container-sboms-6b9e39f4a80bd8e8742e76658a563e7d09e31c38` (artifact ID `17104079720`، ينتهي في 2027-03-17).
- **فحص ثغرات الصور:** أضيف إلى CI فحص تقارير SPDX الخمسة باستخدام Anchore Grype `v0.122.1` بعد تثبيت إجراء التنزيل على commit `11983a512817154c80a9db660c1a184be7513ed6`. ينتج الفحص تقرير JSON لكل صورة، مع ملخص مجمّع وبيانات إصدار الأداة وقاعدة بيانات الثغرات، وتُرفع المخرجات لمدة 90 يوماً. هذا التعديل يفعّل فحصاً تقريرياً فقط؛ لا توجد عتبة شدة تحظر CI حتى تتم مراجعة خط الأساس وفرز النتائج. نتيجة تشغيل هذا التعديل لا تزال Pending إلى حين اكتمال GitHub Actions.
- **حدود SBOM والفحص:** نطاق Syft هو squashed، أي نظام الملفات النهائي الذي يشغله كل container. SBOM ليس قراراً قانونياً، كما أن Grype يعتمد على قاعدة بيانات الثغرات المتاحة وقت الفحص ولا يضمن اكتشاف كل مشكلة أو إثبات خلو الصورة من الثغرات. تبقى مراجعة التراخيص، ومنها LGPL-3.0-only الخاصة بـ Psycopg، وRepoDigests غير المتاحة لبعض الصور المحلية وتثبيت image digests الصالحة للنشر، بنوداً مفتوحة.
- **ADR-0013** يبقى Proposed: اكتمل توليد SBOM، وأصبح فحص CVE لصور التشغيل ضمن CI بانتظار نتائج baseline ومراجعتها؛ وتبقى مراجعة LGPL-3.0-only الخاصة بـ Psycopg وأثر التوزيع وتثبيت image digests بنوداً مفتوحة.
- **الحالة تبقى M0a = In Progress**؛ نجاح CI لا يعادل قبول المرحلة من المالك. لا يبدأ M0b ولا يصدر قبول المرحلة قبل استكمال جميع معايير القبول ومراجعة المالك للأدلة.

  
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
**بوابة التنفيذ:** لم تجتز بعد. الحالة على مستوى المرحلة `In Progress` وليست `Accepted`.

### Blocker

1. تشغيل PostgreSQL migration واختبار صلاحيات `app_owner/app_migrator/app_runtime/app_backup/app_maintenance` ومشغل audit فعلياً.
2. تشغيل اختبار تكامل PostgreSQL بما فيه تزامن إنشاء أول Admin وحماية آخر Admin.
3. تشغيل Docker Compose ذي خمسة تعريفات (أربع عمليات دائمة ومهمة migrate one-shot)، والتحقق من readiness والاتصال الداخلي وعدم نشر منافذ DB/API/Worker، مع تقرير وضع health checks للخدمات التي لا تملكها.
4. اختبار تجهيز صور Offline ونقلها والتحقق من checksum وتحميلها وتشغيل النظام دون اتصال.
5. استكمال فحص الاعتماديات والثغرات والتراخيص، بما فيه تقييم `LGPL-3.0-only` لـ Psycopg، قبل اعتماد `ADR-0013` والتوزيع التجاري.

### Important

- تشغيل Ruff وCI بعد توفير clone حقيقي مع Git metadata وremote وتفويض GitHub Actions؛ workflow موجود لكنه لم يُشغّل.
- استكمال تغطية مصفوفة FR-IAM-03 لكل إجراء متاح ضمن M0a؛ لم يُختبر كل بند مستقبلي لم يُنفذ بعد.
- تثبيت بصمات Docker image digests بعد سحب الصور واعتمادها.
- إعادة فحص كامل بعد أي تعديل في صورة أو حزمة أو Driver.

### Non-blocking / Future

- RLS مؤجل بموجب ADR-0005، وليس عائقاً على خط الأساس المعتمد لـ M0a.
- DEC-SEC-02 وDEC-OPS-02 مطلوبان قبل/ضمن M0b، لا لإتمام M0a.
- المراجعة الصناعية للقيود الستة في ADR-0017 تخص ادعاء الملاءمة الصناعية والمرحلة M4، لا قبول M0a.

## 9. الخطوة التالية المحددة

استكمال الأعمال والاختبارات الناقصة في M0a، وتوفير/تشغيل بيئة PostgreSQL وDocker للتحقق من المهاجرات وصلاحيات الأدوار وCompose. تبقى M0a `In Progress` حتى استيفاء جميع معايير القبول وعرض الأدلة على المالك.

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
