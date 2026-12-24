# PROJECT_STATE.md

**المشروع:** Industrial Digital Twin Platform  
**آخر تحديث:** 2026-12-24  
**المصدر المرجعي:** حزمة الوثائق v0.5 بعد مراجعة الاستلام بتاريخ 2026-11-23، مع تحديثات M1 وM2 اللاحقة.    
**رأس الفرع المتحقق:** `e8df87da48c1623f9e088c7f60e2826f42d857e6` على `feature/mvp-demo-slice`.
**حالة المشروع:** M1 Accepted؛ M2 In Progress. أحدث تشغيل CI على الرأس الحالي هو [Run #406](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51652876704): أربع وظائف ناجحة، 240 اختبار Python، و32 PostgreSQL 18، و16 Node. نجحت أيضاً Ruff وFastAPI security floor وتدقيقات PyPA/OSV الأربعة وCompose/HTTPS/offline-image-install smoke. شمل فحص Grype ست صور ونتائجه تقريرية فقط. M2-B1 وM2-C1 وM2-C2 وM2-C3 وM2-D0/D1 وMigration 0014 وفاحص XLSX ZIP/XML التطويري متحققة عبر CI. خدمات/API/handler/parser/coverage للاستيراد لم تكتمل. قبول M0a النهائي ما زال pending.
**المرحلة الحالية:** أساس M2-D0/D1 للتخزين والmetadata منفذ، وفاحص XLSX ZIP/XML التطويري متحقق، وأضيفت Migration 0014 لربط `DataSource` بمحاولات `IngestionBatch` وسجلات أخطاء الصفوف مع حواجز الحالة والنطاق. المتبقي: خدمات دورة ingestion، handler `ingestion.validate`، upload orchestration/API، قارئ CSV/XLSX الإنتاجي وحدوده، cleanup المتصل بنسخ backup/leases، وتنفيذ coverage. M0b ما زالت مغلقة.
**حالة M0a:** In Progress؛ قبول M0a النهائي ما زال بيد المالك.



## تحقق قبول PostgreSQL المحلي (2026-12-24)

- **البيئة:** Windows 10 development host، خدمة PostgreSQL 18، قاعدة `idtp_mvp`، التطبيق متصل عبر `app_runtime` على `127.0.0.1:8001`. هذا تحقق تشغيل محلي، وليس قبول نشر Production/Compose.
- **جاهزية الخدمة والمصادقة:** `/health/ready` أعاد `{"status":"ready"}`، وتسجيل دخول مدير المؤسسة نجح.
- **الواجهة:** ظهرت لوحة المصنع `IDTP Demo Factory` ومخطط `Standard Packaging Line` وروابط المواد. عُرضت `Version 1` المنشورة بوضع القراءة فقط.
- **مصنع:** `GET /api/v1/admin/factories` أعاد 200 ومصنعاً واحداً بمعرّف `188fe20e-cc16-40a6-b438-b11fcca993c7`.
- **المسودة:** `GET /api/v1/factories/{factory_id}/model-draft` أعاد 200، `revision=2`، 29 أصلاً، و14 وصلة تدفق.
- **المنتج:** `GET /api/v1/factories/{factory_id}/products` أعاد 200 وعنصراً واحداً: `PKG-UNIT-001` / `Standard Packaging Unit` / `pcs`.
- **معاملات الآلات:** `GET /api/v1/factories/{factory_id}/machine-product-parameters` أعاد 200 و12 سجلاً، جميعها مرتبطة بالمنتج نفسه وقيمة `ideal_cycle_time_ms=1250`.
- **حدود الاختبار:** طلبات القراءة أعلاه لا تثبت وجود upload/import UI أو عمليات KPI/OEE أو محاكاة. لا تُفتح بيانات `imported_historical`؛ M0b مغلقة.
- **اختبارات Windows المحلية:** `229 passed, 14 failed, 32 skipped`. الإخفاقات الأربعة عشر محصورة في `tests/test_private_file_storage.py`: 13 بسبب عدم توفر `os.geteuid()` على Windows، وواحد بسبب `WinError 1314` عند إنشاء Symbolic Link. اختبارات Linux المقابلة اجتازت CI في Run #406 الذي شمل 240 اختبار Python. لا تُخفف فحوص ملكية الملفات أو صلاحياتها لمعالجة اختلاف المنصة.

التفاصيل وخطوات العرض في [دليل عرض MVP](runbooks/mvp-demo.md). سجّل الاختبار حدود البيئة المحلية كما جرى استخدامها، ولا يرفع حالة M0a أو M0b إلى Accepted.

---

## 0. سجل تحقق M1 واللقطات التنفيذية اللاحقة (2026-12-22)

- **Run #285 (تحقق M1 وقبولها):** [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51068830054) على commit `3fda667a8ea8052431bc1c43e9cb918f5b0de6e1`؛ نجحت الوظائف الأربع: `python-quality-security` و`postgres-integration` و`web-quality` و`compose-smoke`.
- **Python Quality/Security:** 153 اختباراً ناجحاً؛ فحص حد إصدار FastAPI الأمني نجح؛ تدقيقات PyPA وOSV لتبعيات التشغيل والتطوير نجحت؛ Ruff أعاد `All checks passed!`.
- **PostgreSQL Integration (Run #285):** 10 اختبارات ناجحة على PostgreSQL 18، مع تطبيق الهجرات والتحقق من تكامل المخطط. اختبار قراءة v1 من JSONB بصيغتي `current` و`stored` وعدم تغيير صف النسخة وبصمة المصدر موثق تحديداً في Run #283.
- **Web Quality (Run #285):** 15 اختبار Node ناجحاً، وفحوص صياغة وحدات JavaScript نجحت؛ أضيف اختبار تبديل اللغة وتحديث `lang`/`dir` مع التحقق من الخصائص المنطقية في CSS.
- **Compose Smoke:** بناء الخدمات وتشغيلها، فحوص HTTPS/الجاهزية/العزل، تثبيت الصور من الحزمة غير المتصلة، إنشاء ورفع SBOM، فحص Grype، ورفع التقارير والتنظيف كلها نجحت.
- **FR-MOD-06:** أصبح قارئ اللقطات التاريخية جزءاً من مسار القراءة. يتحقق من إصدار المخطط ومحتوى اللقطة ونطاق المصنع وSHA-256 قبل التحويل؛ يرفع v1 إلى v2 بإضافة `is_line_entry=false` وفق دلالة ترحيل 0006. لا تُحدَّث سجلات JSONB أو بصماتها الأصلية.
- **واجهة القراءة:** `representation=current` يعيد التمثيل الحالي، و`representation=stored` يعيد الشكل المخزن. يحتفظ الرد بإصدار وبصمة المصدر، ويعرض إصدار وبصمة مستقلين للتمثيل المعاد.
- **Grype (تفاصيل Run #283 التاريخية):** تقرير فقط لا بوابة فشل. سجّل آنذاك عبر الصور الخمس 1,351 مطابقة حزم/تنبيه، و229 معرّف CVE فريداً، و587 نتيجة فريدة على مستوى الحزمة والإصدار؛ التوزيع 5 Critical و44 High و102 Medium و18 Low و60 Negligible، مع 30 مطابقة CPE fallback. هذه مطابقات للفحص والتقصّي وليست إثباتاً مستقلاً لقابلية الاستغلال. تقارير Run #285 مرفوعة كـartifact مستقل دون نقل هذه الأرقام إليها.
- **Artifacts:** Run #285: SBOM `17552265134` وتقارير الثغرات `17550838459`. ويظل دليل FR-MOD-06 التفصيلي في Run #283.
- **تحقق شامل تاريخي (قبل Migration 0014):** [Run #391](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51196246074) على commit `fa8ee3a99b69d73a78d9ef56c9f0aec49bf2df47`؛ نجحت الوظائف الأربع: 237 اختبار Python، و31 اختبار PostgreSQL 18، و15 اختبار Node. نجحت فحوص FastAPI security floor، وتدقيقات PyPA/OSV الأربعة، وRuff، وCompose/HTTPS والعزل، والحزمة غير المتصلة، وإنشاء SBOM وفحص Grype ورفع التقارير والتنظيف. شمل Python فاحص XLSX ZIP/XML التطويري واختبارات علاقات OPC الآمنة. Artifacts: SBOM `17603489958` وتقارير Grype `17605877996`.
- **قرار المالك:** قُبلت M1 صراحةً في 2026-12-22؛ سجل القرار `docs/reviews/M1-owner-acceptance-2026-12-22.md`. القبول يغلق بوابة M1 على الأدلة والحدود المسجلة ولا يغيّر حالة ADRs المقترحة تلقائياً.
- **M2:** الخطة التفصيلية معتمدة. M2-B1 وM2-C1 وM2-C2 وM2-C3 منفذة ومتحققة عبر CI. M2-D0/D1 (volume خاص وstorage primitives و`data_sources` metadata schema) وفاحص XLSX ZIP/XML التطويري وMigration 0014 لدورة ingestion متحققة في Run #513766: 240 Python، و32 PostgreSQL 18، و15 Node؛ نجحت الوظائف الأربع. ADR-0018 وADR-0024 وADR-0025 Accepted؛ خدمات ingestion وupload API وvalidation handler وparser الإنتاجي وcoverage لم تبدأ. بيانات `imported_historical` تبقى محجوبة ببوابة M0b.
- **الحدود المرحّلة:** ربط كل simulation run بنسخة نموذج ثابتة وبوابة المحاكاة للطوبولوجيا/الفترات تبقيان M4؛ استهلاك تقويم المصنع في KPIs يبقى M3. لا يُنشأ جدول تشغيل مؤقت ضمن M1.
- **حالات مستقلة:** قبول M0a النهائي ما زال بيد المالك. ADR-0002 وADR-0006 وADR-0018 وADR-0024 Accepted؛ ADR-0003/0004/0008/0022/0023 تبقى على الحالات المسجلة إلى أن تُراجع كل على حدة.

## M2 Execution Snapshot (2026-12-23; D0/D1 + XLSX ZIP/XML spike CI-Verified in Run #391)

- **الخطة:** `docs/roadmap/M2-IMPLEMENTATION-BREAKDOWN.md`، اعتمدها المالك في 2026-12-22.
- **الحالة:** M2 In Progress؛ M2-B1 وM2-C1 وM2-C2 وM2-C3 وM2-D0/D1 وMigration 0014 وXLSX ZIP/XML preflight CI-Verified في Run #513766: 240 Python، 32 PostgreSQL، 15 Node، و4/4 وظائف ناجحة. ADR-0025 معتمد؛ لم تنفذ خدمات/API/handler/parser/coverage بعد، ولا تزال M0b مغلقة. M2-E/M2-F لم تبدأ.
- **Run #293:** [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51089644463) على commit `1ae77d1035a611050b99eed9cea0a5e9135bb8b3`; الوظائف الأربع نجحت.
- **التحقق:** 170 Python tests، و21 PostgreSQL integration tests على PostgreSQL 18، و15 Node tests؛ Ruff وFastAPI security floor وتدقيقات PyPA/OSV نجحت. اختبارات جديدة تثبت إيقاف Worker عند SIGTERM/SIGINT وقفل lease الحالي داخل معاملة كتابة بيانات الأعمال. Compose/HTTPS والعزل وإعادة تثبيت الصور Offline وSyft/Grype والتقارير/التنظيف نجحت.
- **Migration 0010:** جدول `jobs`، scope مركب للمنظمة/المصنع، task/status/lease constraints، وفهارس الطابور. التطبيق `app_runtime` SELECT/INSERT/UPDATE فقط، النسخ `app_backup` SELECT فقط، وPUBLIC/maintenance بلا صلاحيات.
- **Queue contract:** SKIP LOCKED، lease/heartbeat/Fencing، idempotent enqueue، backoff/max attempts، orphan recovery، explicit task registry، ورفض payload/result غير الآمن. اختبارات PostgreSQL غطت 24 مهمة/6 عمال ومنع العامل القديم، وأثبتت قفل lease داخل معاملة كتابة المجال.
- **Artifacts Run #293:** SBOM `17560945402` وتقارير Grype `17560423044`. Grype report-only؛ 1,351 package/advisory matches، و229 CVE IDs، و587 package findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible، مع 30 CPE fallback. هذه نتائج فرز وليست دليلاً على قابلية الاستغلال.
- **حد التحقق (لقطة Run #293):** اختبارات التنافس تكاملية ومحدودة وليست اختبار حمل مستدام أو SLO إنتاجي. كان `JOB_HANDLERS` فارغاً في تلك اللقطة؛ أضيف لاحقاً handler `synthetic.generate` ضمن M2-C3، ولم يضف أي handler للاستيراد.
- **M0a:** قبولها النهائي ما زال مستقلاً وبيد المالك. **M0b:** لم تبدأ/لم تُقبل؛ بيانات العملاء الحقيقية تظل مغلقة خادمياً.
- **ADR-0002:** Accepted بموافقة المالك بعد Run #292، وأعيد تعزيز أدلة التحقق في Run #293. ADR-0006 Accepted صراحةً في 2026-12-22 (DEC-DATA-01). ADR-0018 Accepted في 2026-12-23 (DEC-ING-01)، وADR-0024 Accepted في 2026-12-23 (DEC-OPS-04/05)؛ مدة الاحتفاظ 12 شهراً تقويمياً وقابلة للضبط لكل تثبيت. قبول الدلالات والسياسة لا يعني أن مسارات الاستيراد أو التخزين والتنظيف قد نُفذت.

## M2-C2 Execution Snapshot (2026-12-22)

- **Run #307:** [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51104859544) على code commit `03071cf276d4cb26cc00939731ccf1add4246f86`؛ الوظائف الأربع نجحت.
- **الاختبارات:** 182 Python tests؛ 24 PostgreSQL 18 integration tests؛ 15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV audits نجحت.
- **المكوّن:** `backend/app/domain/synthetic_data.py` pure preview-only، بأربعة profiles، وSHA-256 keyed draws، وprovenance digests. يشترط snapshot v2 مع `is_demo=true` ومنتجات/معاملات من المصنع نفسه.
- **الحد:** المخرجات معاينة في الذاكرة فقط؛ لا DB writes أو `source_kind` أو batch rows أو Worker handler أو API/UI. لا يعد هذا اكتمال FR-SYN-01/02 end-to-end، ولا يمثل KPI أو محاكاة أو قياسات صناعية.
- **Artifacts Run #307:** SBOM `17567087131`؛ Grype reports `17568175132`. Grype report-only؛ 1,351 matches عبر خمس صور، وليست دليلاً منفرداً على قابلية الاستغلال.
- **Run #308 hardening:** أصلح اختيار `bottleneck_station` ليقتصر على المحطات التي تملك أزواج آلة/منتج مؤهلة، وأضيف اختباراً لحالة وجود محطة مؤهلة واحدة فقط. Run #308 نجح 4/4: 183 Python tests، و24 PostgreSQL 18 integration tests، و15 Node tests؛ جميع فحوص Ruff/security/audits وCompose/offline install نجحت.
- **Artifacts Run #308:** SBOM `17571516737`؛ Grype reports `17571027780`. Grype report-only: 1,351 matches عبر خمس صور، و229 vulnerability IDs، و587 package findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible. هذه نتائج فرز وليست إثباتاً لقابلية الاستغلال.

---

## M2-C3 Execution Snapshot (2026-12-23; implemented and CI-verified in Run #368)

- **Verified code head:** `2e1269362191cb6ad7cf6f67badb1d287895dd5f` on `feature/mvp-demo-slice`; it includes the M2-C3 implementation and the Ruff import-order correction.
- **Decision:** ADR-0006 details Accepted by explicit owner approval on 2026-12-22 (DEC-DATA-01). The implementation reserves `is_demo` as soon as a source batch is created, including queued batches, to prevent asynchronous generation from being reclassified.
- **Migration 0012:** creates source-scoped `import_batches`, `production_records`, and `downtime_events`; composite organization/factory/batch/source FKs; source CHECK constraints; digest, period, and count validation.
- **Database guards:** PostgreSQL and SQLite trigger paths reject synthetic writes in non-demo factories, reject `imported_historical` with `M0B_GATE_CLOSED`, reject mismatched batch/source/scope/state, prevent mixed source kinds, and prevent changing factory demo mode after the first batch or measurement. M0b remains closed.
- **API/Worker:** POST and GET synthetic-generation endpoints; idempotent enqueue; explicit `synthetic.generate` handler; worker revalidates the published model snapshot and catalog digest before persisting measurements under the current fenced lease. Catalog drift fails the batch without measurement writes.
- **Append-only boundary:** `app_runtime` has no UPDATE/DELETE on measurement rows; import-batch updates are column-scoped to lifecycle/output fields. Provenance identity fields cannot be changed.
- **Latest executable CI evidence:** [Run #368](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51177787598) executed against `2e1269362191cb6ad7cf6f67badb1d287895dd5f` and passed all four jobs. Python: 187 tests; PostgreSQL 18: 30 integration tests; Web: 15 Node tests. FastAPI security floor, four PyPA/OSV audits, and Ruff all passed. Compose Smoke passed the service build, security/isolation checks, HTTPS/readiness, offline bundle export/reload/install, SPDX/Syft SBOM generation, Grype scan, artifact upload, and cleanup. Artifacts: SBOM `17597227181`; Grype reports `17597362116`.
- **Runner startup failures (historical):** Runs #352–#358 experienced runner-allocation failures on earlier commits. This is superseded by successful runner allocation and full execution in Run #368; it is not the current verification state.
- **Current verification status:** M2-C3 is **CI-Verified** at `2e1269362191cb6ad7cf6f67badb1d287895dd5f` by Run #368 (4/4 jobs successful). This is engineering verification, not M2 stage acceptance; no final M2 acceptance is recorded.
- **Limits:** no synthetic-generation UI, no data coverage, no CSV/XLSX ingestion, and no imported-historical handler. No KPIs, OEE, simulation results, or real industrial measurements are produced.

---

## M2-C1 Execution Snapshot (2026-12-22)

- **Run #305:** [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51099697095) على code commit `47ccaec792281bf9e7ebc82a71b3b1262f578b37`؛ الوظائف الأربع نجحت.
- **الاختبارات:** 175 Python tests؛ 24 PostgreSQL integration tests على PostgreSQL 18؛ 15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV audits نجحت.
- **Migration 0011:** جداول `products` و`machine_product_parameters`؛ scope مركب للمنظمة/المصنع؛ FK للآلة والمنتج؛ قيود positive cycle time وperiod ordering؛ trigger يرفض تداخل فترات السريان حتى مع الإدخالات المتزامنة.
- **Domain/API:** Decimal exact conversion إلى integer milliseconds، parsing لمنطقة المصنع وDST، endpoints لإنشاء/عرض المنتجات والمعاملات، وصلاحية `edit_model` وتدقيق أحداث الإنشاء. API فقط؛ لا واجهة UI أو update/delete endpoints حتى الآن.
- **حد النطاق:** لا توجد بعد حسابات KPI لاستهلاك المعاملات، ولا مولد اصطناعي أو source_kind measurement rows، ولا handlers مسجلة. تفاصيل ADR-0006 التنفيذية وADR-0018 تبقيان Proposed.
- **Artifacts Run #305:** SBOM `17565975028`؛ تقارير Grype `17563842660`. Grype report-only: 1,351 package/advisory matches عبر خمس صور. هذه نتائج فرز وليست إثباتاً لقابلية الاستغلال.

---

## 0.1 سجل M0a الأمني التاريخي (2026-12-19)

- **آخر تحقق كامل:** [Run #115](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50535046938) على commit `31d2b024b4c96a07aa53a514978691fd46f83cbc`، وانتهى Success للوظائف الثلاث: `python-quality-security` (13/13 خطوة، 37 اختباراً ناجحاً)، و`postgres-integration` (15/15)، و`compose-smoke` (24/24). نجح Ruff (`All checks passed!`). كما اكتمل [Run #114](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50534976867) بنجاح كامل 3/3.
- **توسيع تشخيص PostgreSQL XML:** نجحت الفحوص تحت `app_runtime`؛ `can_execute_xml_helper=t` ونتائج اختبار الدالة و`XMLPARSE` والتحويل إلى `xml` كلها `t`. هذا يثبت أن محلّل XML متاح لحساب التشغيل، ولا يثبت وحده وجود مسار HTTP قابل للاستغلال.
- **CVE-2026-6653:** تقرير Grype في Run #103 ما زال يسجل `libxml2 2.9.14+dfsg-1.3~deb12u6` كـ Critical مع `fix.state=wont-fix` ودون نسخة إصلاح. بقيت الثغرة Open / not fixed، دون Ignore rule.
- **CVE-2026-5450:** في Artifact تقارير Run #106، ظهرت 10 مطابقات `exact-indirect-match` لحزم `glibc 2.36-9+deb12u15` عبر صور PostgreSQL وAPI وMigrate وWorker، ولم تظهر في Nginx Alpine. Grype صنفها Critical مع `fix.state=wont-fix`. يسجل Debian Bookworm الحالة Vulnerable مع `no-dsa (Minor issue)`. لم يظهر استخدام مباشر لـ `%mc` في ملفات Python التنفيذية التي تمت مراجعتها أو في بحث المصدر المفهرس لـ PostgreSQL upstream؛ يبقى finding ظاهراً والمخاطر Open دون Ignore أو خلط حزم Bookworm/Trixie. راجع `reviews/M0a-CVE-2026-5450-glibc-scanf-2026-12-19.md`.
- **CVE-2026-151128 وCVE-2026-151129:** مراجعة Perl `Module::Load` موثقة في `reviews/M0a-CVE-2026-151128-151129-perl-module-load-2026-12-19.md`. Run #108 سجل 14 finding على مصدر Perl: 8 في PostgreSQL و6 على `perl-base` في Backend. SBOM يثبت وجود `Module::Load.pm` إصدار 0.36 في PostgreSQL فقط، وغيابه من API/Migrate/Worker. اختبار Compose في Run #110 أكد `available_plperl_extensions=0`، وفشل استيراد الوحدة من صور Backend الثلاث كما هو متوقع، وعدم وجود إحالات في ملفات Python. تبقى الثغرتان Open على صورة PostgreSQL فقط مع عدم العثور على مسار استخدام حالي؛ مطابقات Backend غير منطبقة على محتوى الصور. لا توجد Ignore rules ولا تغيير لحزم Perl.
- **CVE-2025-7458:** مراجعة SQLite موثقة في `reviews/M0a-CVE-2025-7458-sqlite-exposure-2026-12-19.md`. أعاد Run #115 تسجيل أربع مطابقات `exact-indirect-match`، واحدة لكل من PostgreSQL وAPI وMigrate وWorker، على `libsqlite3-0 3.40.1-2+deb12u2`؛ لم تظهر في Nginx. Grype: Critical / CVSS 3.1 9.1 / `fix.state=wont-fix`، دون تجاهل. SBOM يثبت وجود Python `_sqlite3` في صور Backend. رغم أن SQLite مدعومة للتطوير والاختبارات، إعداد الإنتاج يرفضها وCompose الحي أكد أن API وWorker يستخدمان PostgreSQL `app_runtime`؛ لم يظهر SQL اعتباطي قادم من HTTP. Debian Bookworm يسجل `no-dsa (Minor issue)`. تبقى الحزمة Open كمخاطر متبقية، دون إزالة مكتبة أو تغيير صورة أو Ignore rule.
- **مراجعة التعرض:** راجع `reviews/M0a-CVE-2026-6653-postgres-xml-exposure-2026-12-19.md`؛ لم يُعثر على مدخل XML أو SQL حر في ملفات API والخدمات التي تمت مراجعتها، وقاعدة البيانات غير منشورة على منفذ المضيف.
- **الخيار المعماري المحتمل:** بناء PostgreSQL دون دعم libxml/SQL-XML يحتاج ADR واختبارات توافق وصيانة لصورة مخصصة؛ لم يُنفّذ أي تغيير على صورة PostgreSQL أو صلاحيات `app_runtime`.
- **التحقق السابق:** [Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374) على commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba`، وانتهى Success للوظائف الثلاث: `python-quality-security` و`postgres-integration` و`compose-smoke`.
- **Python/Security:** نجح compileall، واختبار التطبيق وعقود النشر، وفحص حد FastAPI الأمني، وتدقيق PyPA، وتدقيق OSV، وRuff.
- **PostgreSQL:** نجحت تهيئة الأدوار، وAlembic migration بصفة `app_migrator`، وتشخيص سياق الدور والمخطط، واختبارات الأدوار والتزامن والتدقيق.
- **Compose والتشغيل:** نجح بناء الصور وتشغيل الخدمات، وعزل الشبكات، وHTTPS readiness، والصفحة الرئيسية HTTP 200، وتهيئة أول Admin (HTTP 201).
- **تثبيت Offline في CI:** صُدّرت الصور الخمس، وأزيلت مراجعها من Docker daemon، وأعيد تحميلها من TAR، ثم أعيد تشغيل Compose باستخدام `--pull never --no-build`. نجحت readiness وعمليات الفحص بعد إعادة التحميل. هذا تحقق على GitHub-hosted runner؛ لا يزال اختبار مضيف العميل المفصول مادياً عن الشبكة مطلوباً.
- **SBOM الصور:** أنشأ Syft v1.57.2 مخرجات SPDX وSyft JSON الأصلية للصور الخمس. في صورة Nginx المشتقة سُجل Nginx `1.30.9-r1` وAlpine `3.24.4-r0` وBusyBox و`busybox-binsh` `1.37.0-r35` وzlib `1.4-r0`. وظهر `ssl_client` أيضاً بإصدار `1.37.0-r35` بعد حل التبعيات.
- **آخر فحص حاويات (Run #115):** Grype v0.122.1 وقاعدة v6.1.11 الصالحة (مبنية في 2026-12-19T06:18:18Z) سجّل 1,316 مطابقة خام و221 CVE فريدة و579 finding فريداً على مستوى CVE والحزمة والإصدار. القيم الفريدة بحسب أعلى شدة: 5 Critical و45 High و93 Medium و18 Low و60 Negligible. توجد 30 مطابقة CPE fallback (60 ملاحظة `cpe-match`)؛ لم تُهمل أي مطابقة. Artifact التقارير `17328876807` (SHA-256: `ef9d8b4c1952d9aad7bbf331c19d81f84a14967d015e659a49a78bc6c19831ce`)، وSBOM Artifact `17327889213` (SHA-256: `e92d6e59e4c04bfc25d2b1b354f496077372f91d4ebba910fa1d658f93cc16b0`).
- **نتيجة Nginx:** انخفضت الصورة المشتقة من 13 مطابقة خام و5 CVEs في Run #97 إلى 3 مطابقة خام وCVE واحدة في Run #99. اختفت CVE-2026-4738 (Critical) وCVE-2026-140044 وCVE-2026-38753 وCVE-2026-38754 (High). بقيت CVE-2025-60876 بدرجة Medium في ثلاث حزم مترابطة: `busybox` و`busybox-binsh` و`ssl_client`، ولا تسجل قاعدة Grype إصداراً مصححاً لها. لم تُضف ignore rules ولم يُدّع إصلاحها.
- **النتائج الحرجة المتبقية في مجموعة الصور:** خمس CVEs Critical فريدة. يسجل تقرير PostgreSQL الخمس، كما تظهر أربع منها أيضاً في صور Backend الثلاث بسبب اشتراكها في قاعدة النظام؛ أما CVE-2026-6653 فتظهر في PostgreSQL فقط ضمن تقارير Run #99. تبقى مراجعة الانطباق ومسارات الاستخدام مطلوبة؛ لا يثبت Grype بمفرده الوصول التشغيلي أو قابلية الاستغلال.
- **سياسة الفحص:** Report-only؛ لا توجد عتبة شدة تُفشل CI عند ظهور CVE. لم تُضف قواعد تجاهل. تبقى CPE fallback بحاجة إلى مراجعة.
- **Artifacts Run #99:** SBOM ID `17138314084`، الحجم 5,571,917 bytes، SHA-256 `0fb9368c0b7c3173c6bba9c8fef58e1cffd3a3069c2b4341ea8090e22778487e`. تقارير Grype ID `17141650282`، الحجم 511,354 bytes، SHA-256 `b619d3db325eac0f3c6ea8769b07f46a245def8ee011550280a4af413fd06194`.
- **ADR-0013** يبقى Proposed: ما زالت مراجعة CVE-2025-60876 ونتائج Critical وCPE fallback، وترخيص Psycopg `LGPL-3.0-only`، وتثبيت image digests لبقية صور النشر، وتجربة Offline على مضيف العميل مطلوبة.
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

1. **Python/Backend:** Run #406 اجتاز 240 اختبار Python، و`compileall`، وRuff، وفحص حد إصدار FastAPI الأمني.
2. **تدقيق اعتماديات Python:** فحوص PyPA وOSV لكل من اعتماديات التشغيل والتطوير اكتملت دون ثغرات Python معروفة في بيانات قواعد الفحص المستخدمة وقت التشغيل.
3. **PostgreSQL 18:** Run #406 اجتاز 32 اختبار تكامل، ومنها فصل الأدوار، تطبيق الهجرات، تقييد `app_runtime`، Append-only لسجل التدقيق، سباق إنشاء المسؤول الأول، وسباق منع خفض آخر مسؤول فعال إلى الصفر.
4. **Compose وOffline bundle:** Run #406 بنى وشغّل الخدمات، واختبر HTTPS وreadiness وتهيئة أول مسؤول، ثم صدّر صور النشر وحمّلها من الحزمة وشغّل Compose دون pulls أو builds. هذا تحقق CI على مضيف GitHub، وليس تجربة فصل شبكة فعلية على جهاز التسليم.
5. **واجهة الويب:** 16 اختبار Node ناجحاً في Run #406؛ أضيف اختبار يمنع تداخل بطاقات المحطات والمخازن عند إحداثيات قالب التعبئة.
6. **SBOM وGrype:** Run #406 أنشأ ستة تقارير SBOM/Grype. سجل Grype 1,623 مطابقة حزم/تنبيه و40 مطابقة CPE fallback. حسب أعلى شدة لمعرفات الثغرات الفريدة: 5 Critical و45 High و102 Medium و18 Low و60 Negligible و1 Unknown. كانت صورة Nginx بلا مطابقات في هذا التشغيل؛ ظهرت 583 مطابقة في صورة PostgreSQL و260 في كل صورة من صور API/Migrate/Storage-init/Worker. هذه نتائج فرز وليست إثباتاً لقابلية الاستغلال، ولا تُعامل كإقرار خلو من الثغرات.

### Blockers المتبقية لقبول M0a

1. **فرز الثغرات:** مراجعة قابلية الانطباق والوصول للمعرفات الحرجة الخمسة، ونتائج PostgreSQL وCPE fallback البالغ عددها 40. لا تضاف استثناءات دون دليل؛ Grype ما زال report-only.
2. **التراخيص وسلسلة التوريد:** إكمال جرد التبعيات الانتقالية ومراجعة أثر `LGPL-3.0-only` المعلن لحزمة Psycopg في طريقة التوزيع المقصودة؛ `ADR-0013` ما زال Proposed. هذه مسألة مراجعة تراخيص وليست حكماً قانونياً في هذا السجل.
3. **ثبات الصور:** تثبيت Docker image digests لكل صور الإصدار وتسجيلها في مسار التسليم؛ نجاح إنشاء SBOM لا يعني أن مراجع الصور الحالية غير متحركة.
4. **اختبار المضيف المستهدف:** تنفيذ تثبيت فعلي على جهاز التسليم بعد فصل الشبكة، والتحقق من readiness وحساب المسؤول، وتوثيق النتيجة. اختبار Offline في CI دليل مهم لكنه لا يحل محل هذا التمرين على المضيف المقصود.
5. **مصفوفة الصلاحيات:** استكمال الخلايا المطلوبة في FR-IAM-03، وتوثيق إجراءات/أدوار API والمهام والتصدير التي لم تُنفذ بعد. سباق المسؤول الأول وآخر مسؤول أصبحا مغطّيين باختبارات PostgreSQL، لكن ذلك لا يثبت اكتمال المصفوفة كلها.

### حدود لا تمنع عرض MVP الجامعي لكنها تمنع ادعاء الجاهزية الإنتاجية

- `M0a` لم تُقبل نهائياً من المالك، و`M0b` لم تبدأ/لم تُقبل.
- النسخ الاحتياطي المشفر والاستعادة الكاملة بمفتاح الاسترداد غير منفذين؛ لذلك لا ترفع بوابة بيانات العملاء الحقيقية.
- لا توجد بعد خدمة Upload/CSV/XLSX إنتاجية أو تغطية بيانات أو إدخال تاريخي؛ بيانات `imported_historical` محجوبة خادمياً.
- مؤشرات KPI/OEE وDashboard تبقى M3؛ محرك المحاكاة M4؛ اكتشاف الاختناقات/التقارير والتصدير مراحل لاحقة.
- لا يوجد تكامل PLC/SCADA أو تحكم بالمعدات، ولا مراجعة صناعية تثبت دقة النموذج.

### Non-blocking / Future

- RLS مؤجل بموجب ADR-0005 وفق خط الأساس المعتمد، وليس عائقاً منفرداً على قبول M0a.
- DEC-SEC-02 وDEC-OPS-02 ومتطلبات النسخ المشفر مطلوبة قبل/ضمن M0b.
- المراجعة الصناعية للقيود في ADR-0017 تخص ادعاء الملاءمة الصناعية والمرحلة M4، لا عرض نموذج المصنع التجريبي.

## 9. الخطوة التالية المحددة

للتسليم الجامعي: ثبّت نطاق العرض على نموذج المصنع والمسودة والنسخة المنشورة وكتالوج المنتج/معاملات الآلات عبر API، وأرفق نتائج Run #406 وحدود النسخة كما هي. لا تعرض استيراد CSV/XLSX أو KPI/OEE أو المحاكاة أو PLC/SCADA على أنها مكتملة. قبل وصف أي تثبيت بأنه إنتاجي، أغلق بنود M0a أعلاه وM0b بشكل مستقل.
 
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


## 13. تحديث أمني سابق: Backend وPostgreSQL (Run #96)

- الفرع الذي نُفذت عليه هذه الجولة: `fix/m0a-postgres-debian-security`.
- معالجة Backend موثقة في commit `bb3d91a`، ومعالجة PostgreSQL واختباراتها موثقة في commit `24ad471`.
- [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571) اكتمل Success في الوظائف الثلاث: `python-quality-security` و`postgres-integration` و`compose-smoke`.
- أُزيلت من نتيجة صورة PostgreSQL ثلاث CVEs بدرجة High بعد تحديث PAM وshadow-utils وzlib: CVE-2025-6020 وCVE-2026-150246 وCVE-2026-85091. بقي إصدار الخادم PostgreSQL 18.7 دون تغيير.
- مقارنة Run #87 بخط الأساس الحالي: انخفضت المطابقات الخام من 1,473 إلى 1,302، وCVE IDs الفريدة من 227 إلى 213، وpackage/CVE/version findings من 718 إلى 579. بقيت 6 CVEs Critical؛ ولا يعني نجاح CI خلو الصور من الثغرات.
- لا توجد ignore rules أو عتبة severity حاظرة؛ السياسة Report-only. ما زالت 30 مطابقة CPE fallback بحاجة إلى مراجعة.
- تقرير الجولة: `reviews/M0a-container-remediation-2026-12-17.md`. نتائج الفرز الأولية محفوظة في `reviews/M0a-container-vulnerability-review-2026-12-17.md`.
- M0a ما زالت `In Progress` وADR-0013 ما زال `Proposed`. لا يبدأ M0b.

## 14. آخر تحديث أمني وتنفيذي: Nginx/Alpine (Run #99)

- الفرع الحالي: `fix/m0a-nginx-alpine-security`.
- أضيف `deploy/nginx.Dockerfile` لصورة النشر المحلية `idtp-nginx:1.30-alpine-security1`، مع تثبيت صورة الأساس متعددة المعماريات بالـdigest `sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`.
- حدّث Compose خدمة `proxy` فقط، وحافظ على منافذ HTTPS، وmounts، والاعتماد على جاهزية API، وقيود read-only وtmpfs وno-new-privileges والشبكتين.
- حدّث سكربت التصدير لسحب صورة Nginx الأساسية المثبتة بالـdigest، ثم بناء الصور المحلية والتحقق من وجود صورة Nginx المشتقة في manifest قبل `docker save`.
- **Run #99** على commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba` اكتمل Success في الوظائف الثلاث، بما فيها بناء جميع الصور، وفحص الشبكات وHTTPS، وتهيئة Admin، وإعادة التثبيت من Offline bundle باستخدام `--pull never --no-build`، وتوليد SBOM وفحص Grype.
- أظهر SBOM الفعلي: Nginx `1.30.9-r1`، Alpine `3.24.4-r0`، BusyBox و`busybox-binsh` `1.37.0-r35`، zlib `1.4-r0`، و`ssl_client` `1.37.0-r35`.
- انخفض تقرير Nginx من 13 raw matches و5 CVEs في Run #97 إلى 3 raw matches وCVE واحدة في Run #99. لم تعد CVE-2026-4738 وCVE-2026-140044 وCVE-2026-38753 وCVE-2026-38754 تظهر في الصورة. بقيت CVE-2025-60876 (Medium) عبر الحزم الثلاث `busybox` و`busybox-binsh` و`ssl_client` دون fixed version مسجل.
- على مستوى الصور الخمس: 1,292 raw matches، و209 CVE IDs فريدة، و569 package/CVE/version findings؛ 5 Critical و41 High و85 Medium و18 Low و60 Negligible. بقيت 30 CPE fallback observations و0 ignored matches. Grype ما زال Report-only.
- Artifact SBOM: `17138314084`; Artifact Grype reports: `17141650282`. التقرير التفصيلي: `reviews/M0a-container-remediation-2026-12-17-run99.md`.
- تبقى مراجعة CVE-2025-60876، و5 Critical المتبقية في PostgreSQL، و30 CPE fallback، وترخيص Psycopg، وتثبيت digests لبقية صور النشر، واختبار Offline على مضيف العميل.
- M0a لا تزال `In Progress` وADR-0013 لا يزال `Proposed`. لا يوجد قبول نهائي ولا بدء لـ M0b.



## M2-D Preflight Decision Snapshot (2026-12-23)

- **ADR-0024 / DEC-OPS-04 — Accepted:** الاحتفاظ بالملف الأصلي immutable طوال معالجة الدفعة ومدة احتفاظها؛ لا حذف عند success/failure/Void؛ التنظيف فقط بعد انقضاء المدة ووجود نسخة احتياطية متحققة تتضمن الملف وبصمته.
- **DEC-OPS-05 — Accepted:** 12 شهراً تقويمياً بعد الحالة النهائية للدفعة؛ القيمة الافتراضية لكل تثبيت ويمكن تغييرها صراحةً بواسطة Host Operator.
- **XLSX ZIP/XML security spike — CI-Verified in Run #391:** 16 dedicated test functions (including parametrized cases) execute in the 237-test Python suite. A valid openpyxl workbook with an OPC root-relative relationship target passes. Tests cover compressed/expanded size, entry count, compression ratio, path traversal/encoding, duplicate names, symlinks, macro/external active content, external relationships, DTD/entities, required parts, CRC and actual expanded lengths. Provisional limits remain development test budgets, not production configuration; the spike does not parse rows or enter the runtime image.
- **Remaining gates:** ingestion-batch lifecycle/linkage، upload API، XLSX reader/formula inspection، row/column/cell/time limits، ZIP/XML preflight calibrated against representative workbooks، retention cleanup wired to verified backups and leases، coverage schema/services/concurrency tests؛ M0b remains closed.
