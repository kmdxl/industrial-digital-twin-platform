# M2 Implementation Breakdown: Ingestion & Synthetic Data

**Project:** Industrial Digital Twin Platform  
**Working branch:** `feature/mvp-demo-slice`  
**Plan date:** 2026-12-23  
**Plan status:** **Owner-approved (2026-12-22)**; implementation breakdown is the active M2 reference  
**Implementation status:** **In progress** — M2-B1, M2-C1, M2-C2, M2-C3, M2-D0/D1, the development-only XLSX ZIP/XML security spike, and the ADR-0025 ingestion-batch schema slice are implemented and CI-verified ([Run #513766](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51376629669), commit `c1b9d08f28e47ad3d931d7f6919db17e7146a7b7`, 4/4 jobs: 240 Python, 32 PostgreSQL 18, 15 Node). ADR-0018 / DEC-ING-01, ADR-0024 / DEC-OPS-04/05, and ADR-0025 / DEC-ING-02 are owner-accepted; upload API, parser, validation services/handler, and coverage remain unimplemented.
**Entry condition:** M1 accepted by the Project Owner on 2026-12-22. M0a acceptance remains a separate, pending gate.

> هذه الوثيقة خطة تنفيذ تفصيلية وليست تفويضاً تلقائياً لتغيير حالات ADR أو تجاوز بوابات M0a/M0b. لا تُعد أي مرحلة من M2 منفذة لمجرد وجود خطة أو واجهة.

---

## 1. الهدف

تسليم مسار بيانات متكامل يمكن الاعتماد عليه في المنتج الأول: إنشاء بيانات اصطناعية قابلة لإعادة الإنتاج وموسومة بوضوح، واستيراد بيانات المصنع من ملفات CSV/XLSX وفق القوالب الأربعة، مع التحقق المسبق، والتتبّع، وتغطية البيانات، والتدقيق، ومعالجة خلفية موثوقة.

المبدأ الحاكم: **لا نُدخل سجلاً إلى بيانات المصنع قبل معرفة مصدره، ونطاقه، وصحة صفّه، والدفعة التي أنشأته، وحالة تغطيته.** ولا يُفسّر غياب السجل على أنه صفر أو «لا يوجد توقف» دون إعلان تغطية صريح صالح.

## 2. بوابات وحالة المشروع

- **M1:** Accepted بموافقة المالك بتاريخ 2026-12-22. سجل القبول: `docs/reviews/M1-owner-acceptance-2026-12-22.md`.
- **M2:** قيد التنفيذ؛ M2-B1 وM2-C1 وM2-C2 وM2-C3 وشرائح M2-D0/D1 وفاحص XLSX ZIP/XML التطويري وMigration 0014 لدورة ingestion متحققة في Run #513766 (240 Python، 32 PostgreSQL 18، 15 Node؛ 4/4 وظائف ناجحة). فاحص الأرشيف ليس parser إنتاجياً ولا يكتب قياسات. ADR-0018 وADR-0024 وADR-0025 معتمدة؛ خدمات ingestion وupload API وvalidation handler وparser الإنتاجي وcoverage لم تبدأ. M2-E/M2-F لم تبدأ.
- **M0a:** ما زالت In Progress وقبولها النهائي مستقل. لا تسجل هذه الخطة قبولاً لها.
- **M0b:** لم تبدأ/لم تُقبل. يجب أن تبقى بيانات العملاء الحقيقية مغلقة خلف بوابة خادمية حتى تُستوفى متطلبات M0b وتُقبل مرحلتها.
- **M3:** استهلاك التغطية والتقويم في KPIs واللوحات، وحساب OEE، وجودة البيانات على مستوى المؤشرات.
- **M4:** المحاكاة، ورفض الطوبولوجيا غير المدعومة، وحواجز الفترات التقويمية، وربط كل تشغيل بنسخة نموذج منشورة ثابتة.

### بوابة بيانات العملاء الحقيقية

يجب أن يرفض الخادم، لا الواجهة فقط، إنشاء دفعة `imported_historical` أو إدراجها أو تفعيل تغطيتها عندما تكون بوابة بيانات العملاء الحقيقية مغلقة. لا تُفتح هذه البوابة إلا بعد تحقق شروط M0b المسجلة في مصفوفة التتبع، وتشمل على الأقل: تأكيد مفتاح الاسترداد، وتجربة استعادة ناجحة موثقة، واكتمال ضوابط التدقيق ذات الصلة، وقبول M0b من المالك. لا يجوز اعتبار هذا الشرط متحققاً لمجرد نجاح CI.

يمكن تطوير المولد والاختبارات ببيانات اصطناعية داخل مصنع `is_demo=true` دون تحويل ذلك إلى إذن باستيراد بيانات عميل حقيقية. يجب أن يبقى مسار البيانات الاصطناعية منفصلاً وموسوماً.

## 3. النطاق

### داخل M2

| المتطلب | ما يجب تسليمه |
|---|---|
| FR-ING-01 | القوالب الأربعة: `production_records`، `downtime_events`، `machine_parameters`، `shift_calendar`، مع ربط رؤوس العميل بالأسماء القياسية |
| FR-ING-02 | فحص النوع والوحدة والفترة والوقت والتكرار، وأكواد أخطاء مستقرة، ووضع صارم افتراضي، ووضع قبول الصفوف الصالحة بتفعيل صريح |
| FR-ING-03 | إعادة الاستيراد الآمنة، وتجاوز الصف المطابق، ورفض التعارض `CONFLICT_EXISTING` |
| FR-ING-04 | `source_kind` و`import_batch_id` و`received_at` وقيود قاعدة البيانات على سجلات القياس |
| FR-ING-05 | فحص الملفات ومعالجتها في Worker، بما في ذلك حدود الحجم والنوع والمحتوى ورفض خلايا الصيغ |
| FR-ING-06 | إلغاء الدفعة منطقياً (Void) واستبعادها من البيانات الفعالة وحساب التغطية، مع إبقاء أثر التدقيق |
| FR-ING-07 | تغطيتا إنتاج وتوقف منفصلتان، وإعلان صريح ومراجعة/تأكيد مسجل |
| FR-MOD-05 | كتالوج المنتجات ومعاملات زمن الدورة المثالي لكل آلة/منتج وفترات سريانها |
| FR-SYN-01 | مولد اصطناعي مستقل عن المحاكاة، بأربعة ملفات تعريف وبذرة قابلة لإعادة الإنتاج |
| FR-SYN-02 | مصنع تجريبي موسوم وحواجز منع خلط الاصطناعي بالحقيقي وعلامة ظاهرة في كل شاشة تعرض بيانات اصطناعية |
| ADR-0002 | طابور خلفي فعلي واختبارات التنافس وإعادة المحاولة والعامل القديم (Fencing) قبل ربط الاستيراد به |

### خارج M2

- لا تنفيذ لـ KPIs أو OEE أو لوحات المؤشرات أو تفسير أسباب الأداء؛ هذه M3.
- لا محرك محاكاة ولا سجلات تشغيل محاكاة ولا نتائج `result_kind=simulated`؛ هذه M4.
- لا ربط PLC/SCADA ولا قراءة حية ولا أوامر تشغيل للمعدات.
- لا تغيير في دلالات التقويم التي نفذتها M1-D. يستدعي استيراد `shift_calendar` خدمة التقويم الحالية بدلاً من بناء محرك توقيت موازٍ.
- لا إدخال Redis أو خدمة سحابية أو CDN.
- لا توسيع صامت لمتطلبات M0a/M0b ولا إعلان قبول صناعي.

## 4. خط الأساس الفعلي والفجوات

فُحصت ملفات الفرع الحالي، والنتائج ذات الصلة:

| المجال | الحالة المرصودة | نتيجة التخطيط |
|---|---|---|
| Worker | `backend/app/worker.py` يستهلك الطابور مع heartbeat وlease fencing؛ `JOB_HANDLERS` يسمح حالياً بـ `synthetic.generate` فقط | مسار التوليد الاصطناعي يعمل عبر العامل؛ لا يوجد handler للاستيراد، ولا Redis أو خدمة إضافية |
| Compose | Worker يستخدم صورة Backend وحساب `app_runtime`، مع polling/lease/heartbeat؛ لا Redis ولا خدمة إضافية | لا نضيف خدمة تشغيل دائمة جديدة |
| ORM | Migrations 0010–0014 تضيف `jobs` و`products` و`machine_product_parameters` و`import_batches` و`production_records` و`downtime_events` و`data_sources` و`ingestion_batches` و`ingestion_row_issues`؛ لا توجد بعد `coverage` | قياسات التوليد الاصطناعي قائمة؛ `data_sources` هوية ملف أصلية، و`ingestion_batches` تسجل محاولات التحقق/المراجعة مع فصل `ImportBatch` لسجل القياسات الذي ينشأ عند commit فقط؛ schema وحواجز الحالة والنطاق اجتازت SQLite/PostgreSQL في Run #513766 |
| الاستيراد | العقود التفصيلية موجودة في `docs/import-templates.md` فقط | ننفذ parser/domain/persistence على مراحل، لا endpoint يكتب مباشرة |
| التغطية | دلالات ADR-0018 معتمدة (DEC-ING-01)، ولا توجد بعد جداول تغطية | يلزم تنفيذ schema والخدمات والقيود واختبارات التزامن ضمن M2-D |
| المصدر | قيود `source_kind` ودفعات القياس وحواجز PostgreSQL/SQLite منفذة في Migration 0012؛ `imported_historical` مرفوض خادمياً بسبب M0b | فصل synthetic/demo محقق؛ مسار البيانات التاريخية يبقى مغلقاً حتى قبول M0b |
| الواجهة | واجهة ثابتة HTML/CSS/Vanilla JS وقاموسا العربية والإنجليزية | نضيف مسارات M2 مع الحفاظ على البنية الحالية، دون React أو إطار جديد |

المرجع التنفيذي: `backend/app/models.py`، `backend/app/worker.py`، `compose.yaml`، `docs/architecture.md`، `docs/requirements.md`، و`docs/import-templates.md`.

## 5. ثوابت بيانات غير قابلة للتفاوض

1. `source_kind` يخص جداول القياسات فقط: `production_record` و`downtime_event`. قيم MVP المسموحة: `imported_historical` و`synthetic`. القيمتان المحجوزتان `measured` و`manual` مرفوضتان بقيد DB. لا توضع `simulated` في جدول قياسات.
2. نتائج المحاكاة المستقبلية منفصلة، وتستخدم `result_kind` في M4 فقط.
3. `synthetic` لا يُسمح به إلا في مصنع `is_demo=true`. و`imported_historical` يتطلب مصنعاً غير تجريبي وبوابة M0b مفتوحة. لا يوجد خلط بينهما في المصنع نفسه.
4. لا يستطيع أي endpoint أو worker أو transaction التحايل على قواعد الفصل. فحص واجهة المستخدم وحده غير كافٍ.
5. يسجل كل صف قياس `source_kind` و`import_batch_id` و`received_at` إلزامياً. يحتفظ سجل الدفعة ببصمة SHA-256 ونوع القالب ووضع التحقق وهوية الرافع والنطاق والحالة والأعداد والتوقيت.
6. لا يُحذف أثر الدفعة أو سجل التدقيق عند الإلغاء. Void تغيير حالة منطقي، وليس DELETE.
7. تغطية الإنتاج لا تثبت اكتمال التوقفات، والعكس. لا تُستنتج «لا توقف» إلا من ملف توقفات فارغ أُعلن عن تغطيته صراحةً.
8. `machine_parameters` تشير إلى منتج موجود مسبقاً؛ ملفات الاستيراد لا تنشئ كيانات نموذج المصنع ولا منتجات تلقائياً.
9. يجب أن تكون كل معالجة خلفية مقيدة بـ `organization_id` و`factory_id` ويتم التحقق من الصلاحية قبل وضع المهمة في الطابور ثم داخل العامل.
10. لا يقرأ Worker مساراً حراً أو محتوى ملف من payload المهمة. يحمل payload معرفات opaque فقط، ويحل التخزين عبر طبقة موثوقة.

## 6. تقسيم التنفيذ

### M2-A: حسم العقود والقرارات

**الحالة:** جزئي. اعتمد المالك ADR-0002 (Run #292) وتفاصيل ADR-0006 التنفيذية (DEC-DATA-01)، ودلالات ADR-0018 (DEC-ING-01)، ومبدأ ومدة الاحتفاظ في ADR-0024 (DEC-OPS-04/05)، ودورة حياة دفعة الاستيراد في ADR-0025 (DEC-ING-02). اكتمل M2-C3 وتحقق في Run #368. شريحـتا M2-D0/D1 (private volume, storage primitives, immutable `data_sources` metadata) منفذتان ومتحققتان في Run #387؛ أضافت Migration 0014 `ingestion_batches` و`ingestion_row_issues` مع قيود scope/state واختبارات PostgreSQL/SQLite ناجحة في Run #513766. ما زال upload API وorphan reconciliation والتنظيف المتصل بالنسخ الاحتياطية وparser الإنتاجي وcoverage مفتوحة؛ لا يبدأ ingestion الإنتاجي قبل إغلاق البوابات.

**الهدف:** إغلاق القرارات التي تؤثر في مخطط بيانات الاستيراد وحدود الأمان قبل أول migration خاص بالاستيراد.

**المخرجات:**
- **مكتمل:** اعتماد ADR-0002 (طابور PostgreSQL وFencing)؛ سجل القرار في `docs/decisions/ADR-0002-postgres-backed-job-queue.md`.
- مراجعة واعتماد أو تعديل تفاصيل ADR-0006 (الفصل بين `source_kind` و`result_kind`، وقيم CHECK، وقواعد `is_demo`).
- **مكتمل بقرار المالك:** اعتماد ADR-0018 / DEC-ING-01 (تغطية الإنتاج/التوقف، الحالات، التأكيد بعد المراجعة، Void).
- قرار تخزين الملفات الأصلية مؤقتاً/دائماً، سياسة الاحتفاظ والتنظيف والنسخ الاحتياطي، وأذونات volume.
- تجربة تقنية موثقة لاختيار قارئ XLSX قبل إضافة dependency إنتاجية.
- اعتماد state machine للدفعة والطابور، ورموز الأخطاء العامة.

### M2-B: أساس الطابور والعامل

**الحالة: M2-B1 منفذة ومتحققة في Run #293**

**الحالة:** نُفذ أساس الطابور في Migration `0010_m2_job_queue` و`backend/app/services/job_queue.py` وWorker. لا يوجد Redis أو اعتماد إنتاجي جديد.

**العقد المنفذ:**
- `jobs` scoped by organization/factory، مع task allowlist ثابتة وحالات queued/running/succeeded/failed/cancelled وJSON payload/result مقيد بالحجم والعمق.
- `SELECT ... FOR UPDATE SKIP LOCKED`، lease token جديد عند كل claim، heartbeat، orphan recovery، max attempts، exponential backoff، وunique-key idempotency مع رفض اختلاف تعريف المهمة.
- Fencing عبر `lock_current_job_lease()` داخل معاملة كتابة handler، وإرجاع false لعمليات heartbeat/complete/fail من token قديم.
- Registry صريح للمهام؛ لا arbitrary import/callable من payload. Registry ما زال فارغاً عمداً، ولا handlers خاصة باستيراد البيانات أو توليدها مسجلة بعد.
- payload/نتيجة لا يقبلان مسارات ملفات أو محتوى ملفات أو مفاتيح أسرار. `app_runtime` يملك SELECT/INSERT/UPDATE فقط؛ `app_backup` SELECT؛ وPUBLIC/maintenance بلا صلاحيات.
- الإلغاء متاح للمهام queued فقط؛ لا يُدّعى إيقاف handler جارٍ قبل وجود بروتوكول إلغاء تعاوني آمن.

**اختبارات PostgreSQL 18 التي اجتازت Run #293:** عاملان على مهمة واحدة؛ 24 مهمة موزعة دون تكرار على 6 عمال؛ enqueue متزامن بمفتاح واحد؛ takeover بعد انتهاء lease؛ رفض العامل القديم؛ إعادة المحاولة والفشل النهائي بعد exhaustion؛ تحقق النطاق بين المصانع؛ تنفيذ handler مسجل؛ رفض النتيجة غير الآمنة؛ وقفل lease الحالي داخل معاملة كتابة بيانات الأعمال.

**أدلة Run #293:** 170 Python tests (بما فيها اختبارات إيقاف Worker عند SIGTERM وSIGINT)، و21 PostgreSQL integration tests (بما فيها اختبارات التقويم الموجودة)، و15 Node tests؛ Ruff وPyPA/OSV نجحت؛ Compose وHTTPS والعزل وإعادة التثبيت Offline وSBOM/Grype نجحت. Artifacts: SBOM `17560945402` وتقارير Grype `17560423044`.

**الحد:** هذا اختبار تنافس/موثوقية تكاملي محدود وليس اختبار حمل مستداماً ولا مقياس throughput/SLO. يظل قياس الأداء لاحقاً، كما أن عدم تسجيل handlers يعني أن الطابور لا ينفذ مهام أعمال حالياً.

**بوابة الخروج:** اجتازت اختبارات PostgreSQL وFencing المذكورة. M2-B1 مغلقة؛ M2-B لا تشمل بعد توصيل استيراد أو مولد بيانات بها.

### M2-C: كتالوج المنتجات والمولد الاصطناعي

#### M2-C1: كتالوج المنتجات ومعاملات الآلات (Implemented + CI-Verified)

**Run #305** على commit `47ccaec792281bf9e7ebc82a71b3b1262f578b37` نجح في الوظائف الأربع: [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51099697095).

- Migration `0011_m2_products_parameters` أضافت `products` و`machine_product_parameters` مع مفاتيح وفهارس وقيود نطاق المنظمة/المصنع.
- API ثنائية التحقق والصلاحيات: إنشاء/عرض المنتجات، وإنشاء/عرض معاملات زمن الدورة المثالي لكل آلة/منتج، وتتطلب `edit_model`. Data Entry لا يستطيع تعديل الكتالوج.
- الآلة يجب أن تكون من نوع Machine ونشطة وفي المصنع نفسه؛ والمنتج يجب أن ينتمي إلى المصنع نفسه. Trigger في PostgreSQL يحمي هذه الشروط ويمنع تداخل فترات السريان حتى في الإدخالات المتزامنة؛ الفترات نصف مفتوحة وتقبل التجاور عند نهاية حصرية.
- التحويل يستخدم Decimal إلى integer milliseconds دون float أو تقريب؛ `0.0005` ثانية تُرفض و`0.001` ثانية تُقبل. التاريخ وحده يعني منتصف الليل المحلي في منطقة المصنع؛ الأوقات المحلية الملتبسة/غير الموجودة تُرفض دون تخمين، والإزاحة الصريحة تحدد اللحظة.
- سجلات إنشاء المنتج والمعاملات تكتب أحداث تدقيق. واجهة المستخدم ليست ضمن M2-C1 بعد؛ API فقط. واجهات التعديل والحذف غير موجودة، وامتياز `app_runtime` لهذه الجداول محدود بـ SELECT/INSERT. أي مسار تصحيح/تعديل تاريخي يحتاج قراراً وتصميماً منفصلين.
- **Run #305:** 175 Python tests، و24 PostgreSQL integration tests على PostgreSQL 18، و15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV audits نجحت. Compose/HTTPS/isolation/offline image install/Syft SBOM/Grype report/cleanup نجحت. Artifacts: SBOM `17565975028`، Grype reports `17563842660`.
- Grype يظل report-only: 1,351 package/advisory matches عبر خمس صور. هذا ليس إثباتاً لقابلية الاستغلال ولا شهادة خلو من الثغرات.

**حدود C1:** لم تُنفذ حسابات KPI التي تستهلك هذه المعاملات، ولم يتم بعد تطبيق `PARAMETER_MISSING` أو `PARAMETER_BOUNDARY_CROSSED` على سجل الإنتاج داخل محرك الحساب؛ هذه دلالات لاحقة في M3. لم يُنفذ المولد الاصطناعي أو أي كتابة في جداول القياسات، ولم تُسجل handlers أعمال في Worker.

#### M2-C2: المولد الاصطناعي (نواة المعاينة Implemented + CI-Verified؛ تكامل الحفظ Not Started)

**Run #307** على commit `03071cf276d4cb26cc00939731ccf1add4246f86` نجح في الوظائف الأربع: [GitHub Actions](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51104859544).

- أضيف `backend/app/domain/synthetic_data.py` كمكوّن pure مستقل؛ لا يستورد `simulation` أو SQLAlchemy أو ORM أو services، ولا ينفذ أي قراءة/كتابة قاعدة بيانات.
- يدعم الملفات التعريفية الأربعة: `steady` و`frequent_downtime` و`high_waste` و`bottleneck_station`. ينتج تغيّراً توضيحياً في الكميات والهدر والتوقفات وفجوات الرصد لأغراض الاختبار والعرض، وليس نموذجاً معايراً لخط صناعي حقيقي.
- الحتمية مبنية على SHA-256 keyed draws. المخرجات ثابتة مع المدخلات نفسها، حتى عند إعادة ترتيب assets/products/parameters. يحفظ provenance اسم وإصدار المولد والبذرة وconfiguration digest وmodel snapshot digest.
- يقبل فقط لقطة نموذج حالية schema v2 بعلم `is_demo=true`، ومنتجات ومعاملات تنتمي إلى المصنع نفسه. يتحقق من فترات المعاملات، ويصدر فقط slots تغطيها معاملة زمن دورة سارية بالكامل؛ لا يقسم slot عند حد تغيير المعامل. يرفض المدخلات غير الصالحة والتداخلات والفترة الأكبر من 31 يوماً أو معاينة تتجاوز 100,000 candidate rows.
- الناتج يحمل `preview_only=true` و`data_label=synthetic_preview` ويظل في الذاكرة. تتشكل سجلات المعاينة وفق حقول `production_records` و`downtime_events` في قالب الاستيراد، لكنها ليست قياسات محفوظة ولا تغطية بيانات.
- **Run #307:** 182 Python tests، و24 PostgreSQL 18 integration tests، و15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV audits نجحت. Compose/HTTPS/isolation/offline image install/Syft SBOM/Grype report/cleanup نجحت. Artifacts: SBOM `17567087131`، Grype reports `17568175132`. Grype report-only: 1,351 package/advisory matches عبر خمس صور.
- **الحدود:** لا توجد API أو واجهة تشغيل للمولد، ولا handler مسجل في Worker، ولا persistence لجداول القياس أو `source_kind='synthetic'` أو batch/provenance rows. لذلك لا نعتبر FR-SYN-01/02 مكتملين end-to-end. لا تفتح كتابة القياسات قبل اعتماد تفاصيل ADR-0006 وتنفيذ حواجز DB/service للفصل بين demo/non-demo.
- هذه بيانات توضيحية اصطناعية، وليست محاكاة للمصنع أو KPI أو قياسات فعلية أو ادعاء دقة صناعية. استهلاك البيانات في KPIs يبقى M3.

**ملاحظة انتقالية:** اعتُمدت تفاصيل ADR-0006 ونُفذت حواجز المصدر والحفظ في M2-C3 أدناه. تبقى بيانات `imported_historical` محجوبة حتى استيفاء M0b وقبولها صراحةً.

**أولاً: FR-MOD-05**
- إنشاء نموذج منتج مستقل مرتبط بالمصنع/المنظمة وبكود فريد في النطاق المعتمد.
- إضافة معاملات زمن دورة مثالي لكل زوج آلة/منتج مع `effective_from` و`effective_to` ونهاية حصرية.
- رفض القيم غير الموجبة أو الدقة التي لا تمثل ميلي ثانية صحيحة؛ استخدم Decimal ولا تستخدم float.
- رفض الفترات المتداخلة للزوج نفسه، وقبول الفجوات، وتحديد الأهلية من وجود معامل سارٍ.
- استيراد هذا النوع لا ينشئ منتجاً مفقوداً. يجب إنشاؤه من API/واجهة المنتج أولاً.

**ثانياً: FR-SYN-01/02**
- مولد داخل وحدة مستقلة `synthetic` لا تستورد `simulation`، ولا تستدعي محرك المحاكاة أو تنسخ نتائجه.
- أربعة Profiles: `steady`، `frequent_downtime`، `high_waste`، `bottleneck_station`.
- تنوع واقعي لأغراض الاختبار والعرض: تغيّر الكميات، توقفات غير منتظمة، فجوات رصد، نسب هدر مختلفة؛ مع عدم ادعاء مطابقة صناعية.
- نفس (إصدار المولد + profile + seed + configuration digest) ينتج المحتوى والترتيب نفسيهما. يسجل الإصدار والبذرة والبروفايل وبصمة الإعداد في provenance.
- لا يمكن بدء التوليد إلا على مصنع `is_demo=true` وبصلاحية Admin المحددة في مصفوفة الصلاحيات.
- كل القياسات الناتجة `source_kind='synthetic'` وتحمل دفعة توليد قابلة للتتبع، وتُرفض قاعدة البيانات/الخدمة أي محاولة لتوليدها على مصنع غير تجريبي.
- يطبق قيد عدم الخلط على مستوى transaction/DB قدر الإمكان، ويُختبر مع طلبات متزامنة للتغيير/الإدخال.

**بوابة الخروج:** اختبارات بذرة ثابتة، وتغطية الملفات التعريفية الأربعة، وغياب أي import من `simulation`، ووسم تجريبي في واجهة المصنع/قوائم القياسات.

### M2-C3: الحفظ الدائم للتوليد الاصطناعي وWorker (Implemented + CI-Verified; Run #368)

- **المرجع المعماري:** اعتمد المالك ADR-0006 وتفاصيله التنفيذية صراحةً في 2026-12-22 (DEC-DATA-01). لا يفتح القرار M0b أو ADR-0018.
- **Migration 0012:** تنشئ `import_batches` و`production_records` و`downtime_events` مع `source_kind` و`import_batch_id` و`received_at`، ونطاق المنظمة/المصنع عبر FKs مركبة، وقيود المصدر والفترات والكميات والفهارس.
- **حواجز المصدر:** PostgreSQL triggers تتحقق من أن `synthetic` يخص `is_demo=true`، وترفض `imported_historical` بـ `M0B_GATE_CLOSED`، وتمنع خلط المصادر في المصنع، وتطابق القياس مع الدفعة والنطاق والحالة. توجد حواجز SQLite المقابلة لاختبارات الوحدة.
- **قفل طبيعة المصنع:** تغيير `is_demo` يُرفض بعد إنشاء أول دفعة أو قياس. يبدأ الحجز عند الدفعة queued لأن العامل قد ينفذها أو يعيد المحاولة لاحقاً.
- **سلامة السجلات والصلاحيات:** القياسات append-only بالنسبة إلى `app_runtime` (لا UPDATE/DELETE). تحديث الدفعة محدود بحقول النتيجة والحالة والتعدادات المسموحة. حقول lineage نفسها غير قابلة للتغيير.
- **API/Worker:** `POST/GET /api/v1/factories/{factory_id}/synthetic-generations`؛ idempotency key؛ handler allowlist يضم `synthetic.generate` فقط. يعيد العامل توليد البيانات من snapshot منشور وبصمات النموذج والكتالوج، ويكتب القياسات والدفعة داخل معاملة تحت lease Fencing. تغير الكتالوج بعد enqueue يؤدي إلى failed batch دون كتابة قياسات.
- **الاختبارات المضافة:** API enqueue/idempotency ورفض المصنع non-demo؛ PostgreSQL persistence تحت lease، فشل drift، حظر M0b، إغلاق الدفعة بعد اكتمالها، append-only privileges، سبب توقف اختياري، المفتاح الطبيعي، وحد seed ذي 64-bit unsigned.
- **نتائج التشغيل الفعلية:** [Run #368](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51177787598) على commit `2e1269362191cb6ad7cf6f67badb1d287895dd5f` نجح في الوظائف الأربع: `python-quality-security` و`postgres-integration` و`web-quality` و`compose-smoke`. اجتاز 187 اختبار Python، و30 اختبار PostgreSQL 18، و15 اختبار Node؛ كما نجح Ruff وفحص FastAPI security floor وتدقيقات PyPA/OSV الأربعة. اجتازت Compose جميع فحوص البناء والتشغيل والعزل وHTTPS والحزمة غير المتصلة وSBOM/Grype والرفع والتنظيف. Artifacts: SBOM `17597227181` وتقارير Grype `17597362116`. Grype report-only: 1,351 matches، و229 CVE IDs، و587 package findings، و30 CPE fallback؛ ليست هذه الأرقام إثباتاً لقابلية الاستغلال.
- **الحدود:** لا UI لتشغيل التوليد أو عرض القياسات بعد، ولا data coverage، ولا CSV/XLSX intake، ولا imported historical handler. القياسات الاصطناعية توضيحية وليست KPI أو محاكاة أو قياسات صناعية حقيقية.

**الخطوة التالية:** D0/D1 وفاحص ZIP/XML التطويري وMigration 0014 لدورة ingestion متحققة عبر Run #513766. اعتمد المالك ADR-0025، وفصل schema الآن `DataSource` عن `IngestionBatch` وعن `ImportBatch` الذي يمثل قياسات ملتزمة فعلياً. بوابة التنفيذ التالية هي خدمات الإنشاء/idempotency والتحقق/المراجعة/الإلغاء والتدقيق، ثم handler `ingestion.validate` مع اختبارات fencing/retry. يبقى upload orchestration/API مشروطاً بتصميم معالجة الملفات اليتيمة عند فشل DB بعد نشر كائن التخزين؛ كما تبقى تغطية ADR-0018 والتنظيف بعد backup متحقق وحدود parser الإنتاجي مفتوحة. M0b مغلقة ولا تُفتح البيانات التاريخية قبل قبولها بقرار مستقل.

### M2-D: استقبال الملف والتحليل والتحقق

**مسار الاستقبال المقترح:**
1. يتحقق API من هوية المستخدم وصلاحية المصنع والبوابة ونوع الملف والحدود الأولية.
2. يحفظ الملف في مساحة تخزين محلية خاصة/خارج web root باسم opaque غير مشتق من اسم المستخدم، ثم يحسب SHA-256.
3. يحفظ DataSource هوية الملف immutable، ثم ينشئ IngestionBatch مستقلة بحالة queued ويربطها بالمصدر والنطاق؛ لا ينشأ ImportBatch الخاص بالقياسات في هذه المرحلة.
4. مهمة ingestion.validate تجعل Worker يقرأ المصدر عبر DataSource scoped، ويعيد فحص SHA-256 والحجم، ويفحص الحاوية/المحتوى، ثم ينتج تقرير التحقق وحالات الصفوف دون كتابة قياسات.
5. قبل الإدخال، يعرض التقرير عدد الصفوف السليمة والمرفوضة والتحذيرات والتغطية المقترحة؛ لا تُفعل التغطية بمجرد رفع الملف.
6. strict يرفض الدفعة كلها عند أي صف مرفوض؛ accept_valid_rows مع صفوف مرفوضة ينتقل إلى review_pending ولا يصبح جاهزاً إلا بعد تأكيد Factory Manager. بعد ذلك، وفقط إذا كانت بوابة M0b مفتوحة، تُجدول ingestion.commit مستقلة. ينشأ ImportBatch الخاص بالقياسات داخل معاملة commit فقط.

**القوالب الأربعة:**
- `production_records`
- `downtime_events`
- `machine_parameters`
- `shift_calendar`

**CSV:**
- UTF-8 مع قبول BOM، فاصلة `,`، رؤوس canonical snake_case.
- رفض البنية المشوهة، والرؤوس المكررة أو المتعارضة، والحقول الزائدة غير المعلنة.
- ربط أسماء أعمدة العميل بالأسماء القياسية في خطوة مراجعة، ومنع ربط عمودين إلى الحقل نفسه دون قرار واضح.
- لا تخمين للوحدات أو المناطق الزمنية أو الأكواد.

**XLSX:**
- قبول `.xlsx` فقط ضمن عقد MVP، ورفض امتدادات macro-enabled/legacy ما لم يُعتمد غير ذلك.
- يجب أن يثبت الاختبار قدرة القارئ على اكتشاف خلايا الصيغ نفسها، لا الاكتفاء بقيمة cached formula. لا تُنفذ صيغة ولا روابط خارجية.
- قيود على حجم الملف المضغوط وغير المضغوط، ونسبة التمدد، وعدد الأوراق والصفوف والأعمدة والخلايا، مع حماية من XML/ZIP bombs، واستهلاك ذاكرة محدود.
- تجربة قارئين خلف adapter واحد: `python-calamine` و`openpyxl`. لا تُعتمد مكتبة قبل إثبات formula-cell detection، وسلامة XML، والتوافق مع Python 3.13، وتوافر wheel لكل معمارية نشر مدعومة، والترخيص والصيانة وSBOM. خيار openpyxl يتطلب فحص حماية XML (ومنها defusedxml) وتحديد استخدام read-only. خيار python-calamine يحتاج إثباتاً عملياً أن wrapper Python يكشف الصيغ، ولا يكفي وجود واجهة لذلك في مكتبة Rust الأصلية.
- لا يعتمد القرار النهائي على benchmark سرعة فقط؛ سلامة كشف الصيغ وحدود الذاكرة والملفات شرط حاسم.

**قواعد المجال المشتركة:**
- تطبيق كل قواعد `docs/import-templates.md` كما هي: IANA timezone، وUTC offsets، DST، Decimal exact milliseconds، ترتيب الفترات، الأكواد الموجودة، الوحدات، العدّ، التكرار والتداخل.
- لا تعميم لأخطاء timestamps الخاصة بسجلات الأحداث على `shift_calendar`. حدود التقويم تذهب عبر خدمة M1-D وتستخدم `CALENDAR_DST_UNRESOLVED` عند انطباقها.
- التحذير `OFFSET_DIFFERS_FROM_FACTORY_ZONE` ملخص واحد لكل ملف، مع الإجمالي وخمسة أمثلة بحد أقصى، ولا يغير اللحظات أو حالة التغطية.
- الوضع الافتراضي strict: أي صف مرفوض يمنع اعتماد الدفعة كلها. الوضع الجزئي لا يعمل إلا بعد اختيار صريح، ويعرض كل صف مرفوض مع code وسبب مقروء.
- أخطاء الصفوف تحفظ كبيانات منظمة محدودة ومُنقحة؛ لا تسجل محتوى حساساً أو stack traces أو بيانات اعتماد.

**بوابة الخروج:** fixtures سليمة وفاسدة لكل قالب ولكل صيغة، وتغطية لكل error code، واختبار حدود الملفات والذاكرة وفحص الصيغ وDST والوحدات والدقة والتكرار.

### M2-E: المعاملة، المصدر، التغطية والتدقيق

**نماذج البيانات المقترحة (تُراجع ضمن ADR/التصميم قبل الهجرة):**
- data_source: هوية الملف الأصلي immutable، checksum، media/format، الحجم، storage key opaque، الرافع، ونطاق المصنع/المنظمة؛ بلا اسم ملف خام أو مسار.
- ingestion_batch: محاولة تحقق/مراجعة مرتبطة بـ data_source، template/parser versions، mode، idempotency digest، الحالة، counts، report وreview/terminal timestamps.
- import_batch: سجل provenance للقياسات الفعلية التي كتبت عند commit؛ ليس سجل رفع أو تحقق. يلزم فصل حقول synthetic-only من مخططه قبل historical commit دون قيم افتراضية مصطنعة.
- coverage: data type (production أو downtime)، نطاق الأصل/الخط، فترة نصف مفتوحة، الحالة، ومرجع دفعة/تأكيد.
- `production_record` و`downtime_event`: أعمدة typed للحقول التي تقرؤها وحدات الحساب، FK نطاقي، وقيود uniqueness/check المناسبة.
- `product` و`machine_product_parameter`: كتالوج المنتج والمعاملات وفترات السريان.
- `job`: الطابور المحدد في M2-B.

**قواعد الإدخال والتكرار:**
- تجري القراءة والتحقق خارج transaction طويلة. وبعد التأكيد تنفذ الكتابة على دفعات محدودة داخل معاملات ذرية.
- في strict، لا يظهر أي صف من دفعة فاشلة في جداول القياس. لا يُحفظ نصف الدفعة ثم يُترك الأمر غامضاً.
- في accept_valid_rows، لا تُكتب الصفوف أثناء validation؛ تحفظ نتيجة قبول/رفض منظمة، وتصبح الدفعة review_pending والتغطية invalid_rejected_rows حتى مراجعة/تأكيد منفصل من Factory Manager. لا يعيد التأكيد الصفوف المرفوضة.
- الصف المطابق تماماً لمفتاح طبيعي وقيم موجودة يُتخطى ويُحصى. المفتاح نفسه بقيم مختلفة يرفض بـ `CONFLICT_EXISTING`; والتعارضات داخل الملف لها رموزها.
- يجب أن تقاوم قيود DB سباقات الاستيراد المتزامنة، فلا تعتمد صحة التكرار على pre-check منفرد.

**التغطية:**
- الإنتاج والتوقفات مجالان منفصلان ولا يثبت أحدهما الآخر.
- الملف الفارغ للتوقفات صالح فقط عندما يعلن المستخدم صراحة تغطيته للفترة/النطاق، وعندها يعني غياب الحدث «لا توقف» داخل تلك التغطية وحدها.
- الحالات المسموحة: `valid`، `invalid_rejected_rows`، `confirmed_after_review`، `voided`.
- Factory Manager وحده يؤكد التغطية بعد مراجعة الأخطاء؛ يجب أن يسجل audit actor/time/counts.
- اتحاد التغطيات يُحسب من الدفعات الفعالة من النوع نفسه. Void لدفعة إنتاج لا يغير downtime coverage والعكس.
- فتحة إنتاج مخطط بلا سجل تنتج `PRODUCTION_SLOT_MISSING`، ولا تُحوَّل إلى `total_count=0`. سجل صفري صريح يبقى صفراً.
- فحص الفتحات يعاد عند الحساب/تغير التقويم وفق العقد، دون تنفيذ KPI engine في M2.

**تقويم المصنع:**
- `shift_calendar` يمر عبر الخدمة/المجال الموجود في M1-D ويحترم revision وETag/If-Match وأولوية الصفوف وقواعد DST.
- يجب الاتفاق على سلوك الاستيراد المتزامن مع تعديل المستخدم للتقويم: لا overwrite صامت. عند تعارض revision، يعاد خطأ conflict مع تقرير مراجعة وإعادة محاولة واعية.
- صفوف `machine_parameters` لا تنشئ منتجاً، وتخضع لتداخل فترات السريان.

**Void والتدقيق:**
- Void لا يحذف السجلات أو الملف الأصلي أو أحداث التدقيق. يعطل دفعة واحدة ضمن معاملة، ثم يعيد بناء تغطية نوعها من الدفعات غير الملغاة.
- يجب أن تكون إعادة الحساب آمنة عند إعادة تنفيذ المهمة، وأن تمنع التغطية اليتيمة.
- أحداث التدقيق على الأقل: batch created/queued, validation completed, batch committed, failed, voided, coverage confirmed. تتضمن actor/scope/batch/checksum/counts/outcome/time ولا تتضمن محتوى الملف أو الأسرار.
- صلاحية Void: Factory Manager فقط. استيراد/عرض أخطاء الاستيراد حسب مصفوفة الأدوار الحالية.

**بوابة الخروج:** اختبارات PostgreSQL للمعاملات، القيود، التكرار المتزامن، الفصل بين المصادر، حالات coverage/void، audit append-only، وعدم عبور المنظمة أو المصنع.

### M2-F: واجهة ثنائية اللغة وقبول المرحلة

**واجهات مطلوبة:**
- صفحة استيراد تعرض اختيار المصنع والقالب والملف والوضع، ثم mapping، ثم معاينة الأخطاء والتحذيرات، ثم إعلان التغطية والتأكيد.
- صفحة سجل الدفعات تعرض الحالة والبصمة والنوع والرافع والأعداد والتوقيت والتحذيرات، مع عرض الأخطاء بطريقة قابلة للتنزيل/القراءة دون كشف بيانات حساسة.
- إجراء Void ظاهر لـ Factory Manager فقط مع تأكيد صريح وسبب.
- إجراء تأكيد التغطية بعد المراجعة ظاهر لـ Factory Manager فقط.
- واجهة كتالوج المنتجات ومعاملاتها.
- صفحة توليد اصطناعي Admin-only على مصنع تجريبي، تعرض profile وseed وإصدار المولد وبصمة الإعداد.
- شارة واضحة «بيانات اصطناعية/مصنع تجريبي» على كل شاشة أو مكوّن يعرض قياسات اصطناعية؛ لا تعتمد على لون وحده، وتظهر في العربية والإنجليزية.
- حالات queued/running/retry/failed/completed/voided ظاهرة بطريقة مفهومة؛ polling محدود أو تحديث صريح دون polling مكثف.

**قبول M2 لا يعتمد على مظهر الواجهة وحده.** يجب أن تكون كل القيود والتحقق والصلاحيات والعمليات الخلفية مختبرة من جهة الخادم وقاعدة البيانات.

## 7. قرار تقنية XLSX: تجربة قبل اعتماد dependency

المقارنة الأولية في 2026-12-22:
- `python-calamine` إصدار PyPI 0.11.0 منشور في 2026-12-17، بترخيص MIT، ويدعم إصدارات Python الحديثة، لكنه مصنف Beta وله maintainer واحد. يجب إثبات أن غلاف Python يكشف الصيغ بطريقة موثوقة قبل اعتماده.
- `openpyxl` 3.1.5 مستقر وشائع وترخيص MIT، لكن إصداره المنشور منذ 2024-06-28 أقدم، وتذكر صفحة المشروع ضرورة `defusedxml` عند التعامل مع ملفات XML غير موثوقة. يمكن قراءة ملفات read-only وكشف الصيغ عند عدم استخدام data_only values، لكن يلزم اختبار الحدود الفعلية.
- لا تُضاف المكتبتان معاً إلى runtime production بلا حاجة. يبنى adapter واحد ويختار التنفيذ بعد الاختبارات.

**التوصية الحالية:** تجربة قصيرة مع قارئين وعينة XLSX مضبوطة (formula، shared formula إن وجدت، cached value، merged cells، hidden sheets، malformed ZIP/XML، oversized dimensions). تُختار المكتبة التي تحقق الرفض الآمن والدقة وقابلية التوزيع offline، حتى لو لم تكن الأسرع. إذا لم يثبت أيهما متطلبات الكشف/الأمان، لا نفتح استيراد XLSX قبل بديل موثوق.

مراجع تقنية للفحص:
- [python-calamine on PyPI](https://pypi.org/project/python-calamine/) و[Calamine upstream](https://github.com/tafia/calamine)
- [openpyxl on PyPI](https://pypi.org/project/openpyxl/) و[openpyxl security note](https://openpyxl.readthedocs.io/en/stable/#security)
- [PostgreSQL SELECT / SKIP LOCKED](https://www.postgresql.org/docs/current/sql-select.html)

## 8. الاختبار والقبول

### مستويات إلزامية

| المستوى | التغطية |
|---|---|
| Unit/domain | parser rules، decimal precision، timezone/DST، mapping، generator determinism، coverage union، state transitions |
| SQLite | سرعة اختبارات المجال والوحدات فقط؛ لا تُستخدم لإثبات خصائص قفل PostgreSQL أو امتيازاته |
| PostgreSQL 18 integration | migrations من الصفر ومن آخر head، queue locking/lease/fencing، uniqueness، transactions، triggers/constraints، concurrency، audit grants، source isolation |
| API/security | matrix permissions، CSRF/session، cross-org/factory negative tests، upload limits، file staging ownership، M0b gate |
| Worker/Compose | graceful stop، restart، orphan recovery، mounted private storage، app_runtime، read-only/no-new-privileges، one-shot restricted storage initializer only (no additional always-on service) |
| UI/Node | Arabic/English dictionaries، RTL/LTR، forms/errors/warnings/badges، role-specific visibility، no unsafe HTML rendering |
| Supply chain | PyPA/OSV audit، license inventory، SBOM، container scan report، offline wheels/images |

### عينات قبول لا يجوز إسقاطها

- إعادة استيراد الملف مرتين لا تضاعف أي صف.
- تعارض natural key بقيم مختلفة يرفض ولا يستبدل.
- تغيير ملف staged بعد حساب checksum يكشف mismatch ويرفض.
- الصيغة داخل xlsx ترفض بـ `FORMULA_CELL` قبل الإدراج.
- الوقت المحلي الملتبس وغير الموجود يعاد بالرمزين المحددين، والإزاحة الصريحة تحدد اللحظة.
- `0.0005` ثانية ترفض و`0.001` تقبل؛ لا float rounding.
- accept-valid مع صف مرفوض يعطي `invalid_rejected_rows` ولا يفعّل Availability.
- ملف downtime فارغ + تغطية معلنة صراحة صالح لإثبات عدم وجود توقف في النطاق والفترة فقط.
- رفع الإنتاج وحده لا يفعّل downtime coverage.
- Void لدُفعة إنتاج لا يغير downtime coverage، والعكس.
- `PRODUCTION_SLOT_MISSING` لا يتحول إلى صفر.
- المنتج غير الموجود يمنع machine parameter import.
- المصنع التجريبي يرفض imported_historical؛ والمصنع الحقيقي يرفض synthetic.
- بيانات أي منظمة/مصنع لا تُقرأ ولا تُعالج من نطاق آخر، حتى عبر Worker.
- العامل القديم بعد فقد lease لا يستطيع كتابة state أو نتائج.
- لا يدخل أي synthetic generator path في وحدة simulation.
- كل قياس اصطناعي يحمل الشارة في كل شاشة عارضة، ولا يختفي المصدر عند التنقل.

### معيار إغلاق M2

تُغلق M2 فقط بعد:
1. قبول المالك للقرارات المعمارية المطلوبة، وعدم ترك ADR Proposed وكأنه معتمد.
2. جميع FR-ING-01..07 وFR-SYN-01..02 وFR-MOD-05 في حالة Implemented + Verified ضمن حدودها.
3. نجاح CI الكامل وجميع اختبارات PostgreSQL/Compose/الأمن.
4. لا توجد ثغرات P0/P1 مفتوحة في مسار رفع/معالجة/تخزين الملفات دون تخفيف معتمد ومبرر.
5. توثيق runbook لتخزين الملفات وتنظيفها والنسخ/الاستعادة وإعادة المهام الفاشلة.
6. تأكيد أن بوابة M0a/M0b ظلت فعالة ولم تُفتح بيانات العملاء الحقيقية قبل القبول.
7. بقاء KPI/محاكاة خارج M2، وعدم الادعاء بأن البيانات الاصطناعية أو الموديل تم التحقق منهما صناعياً.
8. سجل قبول M2 صريح من المالك.

## 9. القرارات المفتوحة قبل أول هجرة خاصة بالاستيراد

يعرض الجدول الحالة الحالية لكل قرار؛ اعتماد ADR-0002 لا يعتمد القرارات الأخرى ولا يفتح مسارات استيراد البيانات:

| القرار | التوصية | وضعه الحالي |
|---|---|---|
| ADR-0002: الطابور | طابور داخلي على PostgreSQL مع `SKIP LOCKED` وlease/heartbeat/Fencing، بلا Redis | **Accepted by owner 2026-12-22؛ Run #292 verified**. لا اختبار حمل مستدام أو SLO مقاس |
| ADR-0006: مصدر البيانات | اعتماد الفصل بين `source_kind` للقياسات و`result_kind` للنتائج المستقبلية، وقيد DB يسمح فقط بـ `imported_historical` و`synthetic` في MVP، ومنع خلط المصنع | **Accepted by owner 2026-12-22 (DEC-DATA-01)**؛ نُفذت الحواجز في M2-C3 ونجحت في Run #368 |
| ADR-0018: التغطية | اعتماد التغطية المستقلة للإنتاج/التوقف وحالاتها والتأكيد بعد المراجعة وVoid على مستوى الدفعة | Accepted by owner (DEC-ING-01); implementation not started |
| تخزين الملفات | Volume محلي خاص خارج web root، مفتاح opaque من الخادم، SHA-256 metadata، وعدم تخزين الملف داخل job payload؛ الاحتفاظ 12 شهراً تقويمياً بعد terminal state ثم cleanup بعد backup متحقق (ADR-0024) | المبدأ والمدة معتمدان (DEC-OPS-04/05)؛ D0/D1 volume وmetadata CI-verified؛ backup/restore/cleanup غير منفذة |
| XLSX | openpyxl + defusedxml اختبارا formula-cell detection وZIP/XML preflight؛ Calamine لا يكشف الصيغ عبر Python binding الحالية | XLSX archive spike CI-verified في Run #391؛ parser الإنتاجي وحدود الصفوف/الأعمدة/الخلايا/الوقت واعتماد runtime dependency ما زالت مفتوحة |
| بوابة بيانات حقيقية | إبقاء `imported_historical` مغلقاً خادمياً حتى شروط M0b وقبول المالك | متطلب مرحّل قائم |

### الخطوة التالية بعد اكتمال M2-C3 والتحقق منه

وافق المالك على خطة M2 في 2026-12-22، وقُبلت تفاصيل ADR-0006، واعتمد المالك مبدأ احتفاظ ملفات المصدر في ADR-0024 بتاريخ 2026-12-23. **M2-B1 وM2-C1 وM2-C2 وM2-C3 مكتملة من ناحية التنفيذ ومتحققة عبر CI**؛ Run #368 يثبت C3، وRun #373 يثبت خط الأساس واختبارات XLSX spike الثلاثة (190 Python، 30 PostgreSQL 18، 15 Node، 4/4 وظائف).

أساس التخزين الخاص وDataSource metadata وفاحص ZIP/XML التطويري وMigration 0014 أُنجزت وتحققت عبر CI. لا حاجة لإعادة تنفيذ هذه الطبقات. اعتمد المالك ADR-0025، واكتملت قاعدة بيانات lifecycle/source binding باختبارات PostgreSQL/SQLite. الخطوة التالية هي خدمات الإنشاء/idempotency والتحقق والمراجعة والإلغاء والتدقيق، ثم validation handler. يبقى upload orchestration/API مشروطاً بتصميم معالجة الملفات اليتيمة عند فشل DB بعد نشر كائن التخزين؛ كما تبقى coverage ADR-0018 والتنظيف بعد backup متحقق وحدود parser الإنتاجي مفتوحة. M0b مغلقة ولا تُفتح البيانات التاريخية قبل قبولها بقرار مستقل.

## 10. حدود صريحة

- نجاح الاختبارات على SQLite لا يثبت سلوك `SKIP LOCKED` أو امتيازات PostgreSQL.
- اختبار GitHub-hosted Compose لا يعادل اختباراً على جهاز مصنع حقيقي مفصول مادياً.
- نجاح فحص Grype لا يعني خلو الصور من الثغرات؛ يظل report-only حسب السياسة الحالية.
- قارئ XLSX أو CSV لا يجعل الملف موثوقاً؛ يجب أن يظل كل محتوى غير موثوق حتى يمر بكل مراحل التحقق.
- لا يُعرض أي تقرير M2 بوصفه KPI أو نتيجة صناعية معتمدة.
- هذه الخطة لا تغير حالة M0a ولا توافق على ADRs الأخرى ولا تمنح إذناً بإدخال بيانات عملاء حقيقية.

---

**M2 implementation status: In Progress. M2-B1 through M2-C3, the M2-D0/D1 private-storage + metadata foundation, the development-only XLSX ZIP/XML archive-preflight spike, and the Migration 0014 ingestion-batch lifecycle/source-binding schema are implemented and CI-verified ([Run #513766](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51376629669), 4/4 jobs successful; 240 Python, 32 PostgreSQL 18, 15 Node). ADR-0018 / DEC-ING-01, ADR-0024 / DEC-OPS-04/05, and ADR-0025 / DEC-ING-02 are owner-accepted. ADR-0025 separates immutable DataSource records, IngestionBatch validation/review attempts, and ImportBatch measurement provenance created only at commit. No upload API, production parser, ingestion service/validation handler, coverage schema, or historical-data write path is enabled. The approved retention duration is 12 calendar months from the first terminal transition, with explicit per-installation override; later Void must not reset terminal_at. Formula/row/column/cell/time limits, backup-aware cleanup, and coverage services/concurrency tests remain prerequisites for production M2-D. M0b remains closed.
