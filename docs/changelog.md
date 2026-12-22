## 2026-12-23: owner-approved import-file retention duration (DEC-OPS-05)

- اعتمد Project Owner مدة احتفاظ **12 شهراً تقويمياً** لملف الاستيراد الأصلي، يبدأ احتسابها عند وصول الدفعة إلى حالة نهائية.
- المدة الافتراضية لكل تثبيت، وتدعم override صريحاً من Host Operator على مستوى التثبيت.
- تبقى شروط ADR-0024 كما هي: لا حذف عند success/failure/Void؛ لا cleanup قبل expiry ونسخة احتياطية ناجحة متحقق منها تتضمن الملف ذاته وبصمة SHA-256 المطابقة؛ الفشل في التحقق يعني الاحتفاظ بالملف.
- هذا تحديث قرار وتوثيق فقط؛ مخزن الملفات الخاص، metadata، backup verification وخدمة cleanup لم تنفذ بعد. M0b يبقى مغلقاً.

---

## M2-C3 2026-12-22: durable synthetic generation, provenance guards, and Worker integration (CI pending)

- أُضيفت Migration `0012_m2_measurement_provenance` لإنشاء جداول الدفعات والقياسات مع نطاق المنظمة/المصنع، ومفاتيح أجنبية مركبة تربط القياس بالدفعة ومصدرها، وقيود المصدر والفترات والكميات والبصمات.
- أُضيفت PostgreSQL/SQLite guards: `synthetic` في demo factories فقط؛ `imported_historical` محجوب بـ `M0B_GATE_CLOSED`؛ لا خلط لمصادر القياس داخل المصنع؛ ولا تغيير لـ `is_demo` بعد إنشاء أول دفعة، حتى لو بقيت queued.
- امتيازات `app_runtime` للقياسات append-only. لا UPDATE/DELETE على صفوف القياس، وتحديث الدفعة محدود بأعمدة الحالة والنتيجة والتعدادات المسموحة.
- أضيف API POST/GET لإنشاء طلب توليد وقراءة حالته مع idempotency key، وربط Worker handler واحد `synthetic.generate`. يتحقق العامل من snapshot النموذج المنشور وبصمة الكتالوج قبل التوليد؛ تغير الكتالوج بعد enqueue يفشل الدفعة دون كتابة قياسات. الكتابة تتم في معاملة تحت lease Fencing.
- أُصلح نطاق اختبارات Worker PostgreSQL كي تعمل على organization/factory المقصودتين، بعد أن كانت بعض الاختبارات تلتقط مهمة اصطناعية أخرى من نطاق غير مقصود. Run #351 أثبت 28 PostgreSQL integration tests و187 Python tests ناجحة، لكنه توقف عند Ruff `I001` في imports. أزيلت المسافة الفارغة الزائدة لاحقاً في commit `713d716622ee`.
- صححت قيود نموذج التوقف لتمثيل `reason_code` و`reason_text` كحقول اختيارية وفق قالب البيانات، وأضيفت `category` إلى المفتاح الطبيعي لأحداث التوقف، ووضع حد قاعدة البيانات لـ seed ضمن unsigned 64-bit. أضيف اختباران PostgreSQL لهذه الحالات.
- **CI الحالي:** Runs #352–#356 وRun #357 (المحاولتان 1 و2) وRun #358 فشلت قبل تشغيل أي خطوة؛ سجلات GitHub Jobs تُظهر `runner_id=0` و`steps=[]` لكل الوظائف الأربع. لذلك لم يتحقق CI من كود C3 بعد. Run #358: https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51140033129.
- **الحدود:** هذه ليست واجهة UI ولا مسار استيراد تاريخي. لا تغطية بيانات أو CSV/XLSX أو KPIs/OEE أو محاكاة. يظل M0b مغلقاً.

---

## M2-C2 2026-12-22 (historical snapshot before M2-C3): deterministic preview-only synthetic generator

- أضيف `backend/app/domain/synthetic_data.py` كنواة pure مستقلة؛ لا تستورد محرك المحاكاة أو SQLAlchemy أو ORM أو services، ولا تنفذ أي persistence.
- الملفات التعريفية الأربعة `steady` و`frequent_downtime` و`high_waste` و`bottleneck_station` تولد معاينة سجلات إنتاج وتوقف في الذاكرة، مع فجوات رصد وتباين توضيحي في الكميات والهدر والتوقفات.
- الحتمية تعتمد SHA-256 keyed draws، وتثبت provenance: اسم/إصدار المولد، البذرة، configuration digest، وmodel snapshot digest. إعادة ترتيب assets/products/parameters لا تغير المخرجات.
- المولد يقبل فقط model snapshot schema v2 مع `is_demo=true`، ويتحقق من نطاق المصنع للمنتجات والمعاملات، والفترات نصف المفتوحة، وتغطية slot كاملة بمعامل دورة سارٍ. يحد الفترة إلى 31 يوماً والمعاينة إلى 100,000 candidate rows.
- المخرجات موسومة `preview_only=true` و`data_label=synthetic_preview`. لا تُحفظ في جداول القياسات، ولا تكتب `source_kind`، ولا توجد API/UI أو Worker handler بعد.
- **Run #307** على commit `03071cf276d4cb26cc00939731ccf1add4246f86` نجح 4/4: 182 Python tests، و24 PostgreSQL 18 integration tests، و15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV نجحت. Compose/HTTPS/isolation/offline install/Syft SBOM/Grype report/cleanup نجحت.
- **Hardening بعد Run #307:** أُصلح اختيار محطة `bottleneck_station` ليُحصر بالمحطات التي تملك أزواج آلة/منتج مؤهلة ضمن فترة المعاينة. أضيف اختبار انحدار يثبت أن محطة غير مؤهلة لا تُختار عندما توجد محطة مؤهلة واحدة فقط.
- **Run #308** على code commit `3e5d4167bddc3169dd70e5d8e3079bce913f10ae` نجح 4/4: 183 Python tests، و24 PostgreSQL 18 integration tests، و15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV audits نجحت، وكذلك Compose/HTTPS/isolation/offline install/Syft SBOM/Grype report/cleanup.
- Artifacts Run #308: SBOM `17571516737`؛ Grype reports `17571027780`. Grype report-only: 1,351 matches across five images، و229 vulnerability IDs، و587 package findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible. لا تعني النتائج بمفردها قابلية الاستغلال.
- Artifacts: SBOM `17567087131`؛ تقارير Grype `17568175132`. Grype report-only: 1,351 package/advisory matches عبر خمس صور، ولا تعني المطابقات قابلية استغلال.
- **الحدود:** هذه نواة معاينة وليست تدفق توليد دائم أو محاكاة أو KPI أو قياسات صناعية معايرة. يبقى اعتماد التفاصيل التنفيذية لـ ADR-0006 وحواجز عدم الخلط قبل persistence؛ M2-D/E/F لم تبدأ.

---

## M2-C1 2026-12-22: factory-scoped product catalogue and machine cycle parameters

- أضيفت Migration `0011_m2_products_parameters` بجداول `products` و`machine_product_parameters` مع FKs مركبة للمنظمة/المصنع، قيود المجال والفهارس. machine parameters ترتبط بآلة نشطة من نوع Machine وبمنتج من المصنع نفسه.
- أضيفت طبقة domain لتحويل cycle time باستخدام Decimal إلى integer milliseconds دون float أو rounding، وقراءة التاريخ المحلي عند منتصف الليل ضمن IANA timezone للمصنع، ورفض الوقت المحلي الملتبس/غير الموجود، ورفض دقة أعلى من millisecond.
- أضيفت خدمة وAPI create/list للمنتجات والمعاملات الزمنية. الصلاحية `edit_model`، وتُسجل أحداث الإنشاء في `audit_log`. لا توجد بعد endpoints أو صلاحيات update/delete أو واجهة UI.
- PostgreSQL trigger يمنع تداخل فترات الآلة/المنتج ويثبت رفض التداخلات المتزامنة؛ الفترات نصف مفتوحة وتسمح بالتجاور عند الحد الحصري. اختبارات SQLite وPostgreSQL تغطي الدقة والتوقيت ونطاق المصنع والآلة والتداخل والتزامن.
- **Run #305** على commit `47ccaec792281bf9e7ebc82a71b3b1262f578b37` نجح 4/4: 175 Python tests، 24 PostgreSQL 18 integration tests، و15 Node tests؛ Ruff وFastAPI security floor وPyPA/OSV نجحت. Compose تحقق من البناء وHTTPS والعزل والتثبيت offline وSBOM/Grype والتقارير والتنظيف.
- Artifacts: SBOM `17565975028`؛ Grype reports `17563842660`. Grype report-only: 1,351 package/advisory matches عبر خمس صور، ولا تُفسر هذه المطابقات بمفردها كدليل قابلية استغلال.
- **الحدود عند Run #305:** لم يكن KPI consumption لهذه المعاملات قد نُفذ بعد، ولم تكن جداول قياسات `source_kind` أو handlers أعمال موجودة. كانت M2-C2 هي الخطوة التالية في تلك اللقطة، ثم نُفذت نواة المعاينة في التحديث الأحدث أعلاه. تفاصيل ADR-0006 التنفيذية وADR-0018 تبقيان Proposed؛ بيانات العملاء الحقيقية مغلقة حتى بوابة M0b وقبولها.

---

## M2-B1 verification hardening 2026-12-22: signal shutdown and transactional Fencing (Run #293)

- أضيف اختبار Python لمعالجة إشارات `SIGTERM` و`SIGINT` والتحقق من خروج Worker وتنظيف Engine.
- وسّع اختبار PostgreSQL 18 مسار Fencing ليثبت أن handler المالك الحالي يقفل صف المهمة ويكتب بيانات مجال الأعمال داخل المعاملة نفسها، بينما العامل القديم يظل ممنوعاً.
- **Run #293** على commit `1ae77d1035a611050b99eed9cea0a5e9135bb8b3` نجح 4/4: 170 Python tests، و21 PostgreSQL integration tests، و15 Node tests؛ Ruff وPyPA/OSV وFastAPI security floor؛ Compose/HTTPS/isolation وoffline image install؛ SBOM وGrype reports وcleanup.
- Artifacts: SBOM `17560945402`، Grype reports `17560423044`. Grype report-only: 1,351 package/advisory matches، 229 CVE IDs، 587 package findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible، مع 30 CPE fallback.
- Run #293 يعزز أدلة M2-B1 ولا يغير حدود المرحلة: `JOB_HANDLERS` ما زالت فارغة، ولا توجد import routes أو مولد بيانات فعّال. لا اختبار حمل مستدام أو SLO مقاس.

---

## M2-B1 2026-12-22: PostgreSQL job queue and Worker foundation implemented

- نُفذت Migration `0010_m2_job_queue` وجدول `jobs` مع نطاق منظمة/مصنع، task/status/lease constraints وفهارس الانتظار وانتهاء lease.
- أضيفت خدمة طابور PostgreSQL مع `SKIP LOCKED`، lease token جديد لكل claim، heartbeat، orphan recovery، max attempts/backoff، idempotent enqueue، safe queued cancellation وFencing.
- فُعّل Worker loop مع heartbeat thread وgraceful shutdown، وربط التنفيذ بـ explicit handler registry. **Registry فارغ عمداً**؛ لا handlers أعمال أو مسارات import/synthetic مفعلة بعد.
- سياسة الصلاحيات: `app_runtime` SELECT/INSERT/UPDATE فقط بلا DELETE/TRUNCATE؛ `app_backup` SELECT فقط؛ PUBLIC و`app_maintenance` بلا صلاحيات على `jobs`.
- **Run #292** على commit `6e1dfa353e8ea38a136dfd2f1d3e51a35ad765ce` نجح 4/4: 168 Python tests، 21 PostgreSQL integration tests على PostgreSQL 18، و15 Node tests؛ FastAPI security floor، PyPA/OSV audits، Ruff، Compose/HTTPS/isolation، offline image export/reload/install، Syft SBOM، Grype reports وcleanup.
- اختبارات PostgreSQL تغطي التنافس على مهمة واحدة، 24 مهمة عبر 6 عمال، enqueue idempotency المتزامن، takeover/Fencing، retry/orphan exhaustion، factory scope، handler registry، والامتيازات.
- Artifacts: SBOM `17557773089`، Grype reports `17559417049`. تقرير Grype هو report-only: 1,351 package/advisory matches، 229 CVE IDs، 587 package findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible، مع 30 CPE fallback. لا تعني المطابقات قابلية استغلال.
- ADR-0002 أصبح Accepted بموافقة المالك بعد هذه الأدلة. ADR-0006 التفاصيل التنفيذية وADR-0018 ما زالا Proposed. لا توجد بيانات قياس أو دفعات استيراد أو مولد اصطناعي بعد؛ M2-C هي التالية، بينما M2-D/E/F لم تبدأ.
- M2 overall ما زالت In Progress. M0a acceptance مستقلة ومعلقة، وM0b لم تُقبل؛ بيانات العملاء الحقيقية تبقى محجوبة. لم يُنفذ اختبار حمل مستدام أو تحديد throughput/SLO.

---

## سجل تخطيط M2 الأولي 2026-12-22 (لقطة قبل بدء M2-B1؛ مستبدل بتحديث M2-B1 أعلاه)

- يسجل هذا المقطع لقطة الخطة الأولية قبل اعتماد المالك وبدء التنفيذ: كانت الخطة موثقة بانتظار المراجعة ولم يبدأ التنفيذ آنذاك. اعتمد المالك الخطة لاحقاً في 2026-12-22؛ الحالة الحالية وتقدم M2-B1 موثقان في مدخلي Run #292 وRun #293 أعلاه.
- قُسمت المرحلة إلى M2-A القرارات والعقود، M2-B طابور PostgreSQL والعامل مع Fencing، M2-C المنتجات والمعاملات والمولد الاصطناعي، M2-D استقبال CSV/XLSX والتحقق، M2-E إدخال ذري ومصدر وتغطية وVoid وتدقيق، وM2-F الواجهة والقبول.
- تحقق خط الأساس من أن Worker ما زال خاملاً، وأن ORM لا يحتوي بعد على جداول الطابور والاستيراد والتغطية والقياسات والمنتجات/المعاملات؛ لم يتغير أي كود تشغيل أو migration في هذا التحديث.
- التوصية الأولية هي طابور داخلي على PostgreSQL دون Redis، مع عدم اعتماد قارئ XLSX قبل تجربة كشف الصيغ وسلامة XML/ZIP والتوافق مع Python 3.13 وتوافر حزم offline.
- M0a بقيت In Progress وقبولها مستقل، وM0b بقيت غير مقبولة. يجب أن تظل بيانات العملاء الحقيقية ممنوعة خادمياً حتى تحقق بوابة M0b وقبولها.
- ADR-0002 وADR-0018 بقيتا Proposed، وتفاصيل ADR-0006 التنفيذية لم تعتمد تلقائياً. لا يتضمن هذا التحديث قبول ADR أو تنفيذ متطلبات M2.

---

## قرار المالك 2026-12-22: قبول مرحلة M1

- وافق Project Owner صراحةً على إغلاق M1 بعد مراجعة أدلة التنفيذ وحدود التحقق؛ سجل القبول التفصيلي في `docs/reviews/M1-owner-acceptance-2026-12-22.md`.
- دليل التكامل الأخير: [Run #285](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51068830054)، أربع وظائف ناجحة؛ 153 Python و10 PostgreSQL و15 Node، وRuff وPyPA/OSV وCompose وSBOM/Grype artifacts.
- يشمل القرار إبقاء استهلاك التقويم في KPIs ضمن M3، وربط كل simulation run بنسخة نموذج ثابتة وبوابات المحاكاة ضمن M4. لا ينشئ القرار جدول تشغيل مبكراً ولا يعلن صحة صناعية معتمدة.
- لا يغيّر القرار حالة M0a أو حالات ADR-0003/0004/0008/0022/0023؛ هذه مسائل قبول مستقلة. M2 هو التالي للتخطيط، ولم يبدأ تنفيذه بعد.

---

## تحديث 2026-12-22: عقد الواجهة العربية/الإنجليزية واتجاه الصفحة (FR-I18N-01)

- أضيف اختبار عقد صريح لتبديل اللغة والتحقق من تحديث `<html lang>` و`dir` بين `ar/rtl` و`en/ltr`، إلى جانب اختبار اكتمال جميع مفاتيح القواميس المستخدمة في HTML وJavaScript.
- أزيلت محاذاة CSS الفيزيائية `text-align: left` من حقل ISO؛ أصبح الحقل يحتفظ باتجاه قيمة LTR ويستخدم `text-align: start` المنطقي. الاختبار يتحقق كذلك من غياب خصائص `margin/padding/border-left/right` و`text-align: left/right` الفيزيائية.
- لا dependency جديدة. **Run #285** على commit `3fda667a8ea8052431bc1c43e9cb918f5b0de6e1` نجح 4/4: 153 Python، و10 PostgreSQL، و15 Node، وRuff، وتدقيقات PyPA/OSV، وCompose/HTTPS، والتثبيت غير المتصل، وSyft SBOM، ورفع تقرير Grype والتنظيف.
- Artifacts في Run #285: SBOM `17552265134` وتقارير الثغرات `17550838459`. Grype report-only؛ لا تعني المطابقات تلقائياً قابلية الاستغلال.
- FR-I18N-01 أصبح منفذاً ومتحققاً ضمن عقود الواجهة؛ لا يدعي هذا التحقق وجود مصفوفة E2E بصرية شاملة لكل متصفح وجهاز. M1 يبقى بانتظار مراجعة وقبول المالك.

---

## تحديث 2026-12-22: قراءة اللقطات التاريخية وحماية بصمة المصدر (FR-MOD-06)

- أضيفت طبقة نقية بلا dependency جديدة `backend/app/services/snapshot_upcasting.py` مع registry صريح لإصدارات اللقطات المدعومة. التحقق صارم: إصدار قاعدة البيانات والإصدار المضمّن، شكل الجذر والأصول والروابط، أنواع JSON المعيارية، نطاق المصنع، وبصمة SHA-256.
- أضيف upcaster v1→v2؛ لأن Migration 0006 ملأت `is_line_entry=false` للأصول القديمة، يضيف القارئ القيمة نفسها إلى deep copy فقط. لا يحدث أي UPDATE للصف المنشور أو `snapshot_schema_version` أو `snapshot_digest`.
- يدعم API قراءة النسخة بصيغتي `representation=current` و`representation=stored`. يحتفظ الرد بإصدار وبصمة المصدر، ويفصل عنهما إصدار وبصمة التمثيل المعاد.
- أضيف fixture تاريخي ثابت `backend/tests/fixtures/snapshots/schema_v1_minimal.json` ببصمة ذهبية، واختبارات للترقية دون تغيير المصدر، ورفض الإصدار المجهول/المخالف، والحقول الزائدة، والقيم العشرية float، واختلاف digest. يختبر PostgreSQL 18 السلوك فوق JSONB.
- **Run #283** على commit `c2ff6c740cc1116ddcb5dd61b4db7a098f5f64ea` نجح في الوظائف الأربع: 153 Python، و10 PostgreSQL، و14 Node، وجميع تدقيقات PyPA/OSV، وRuff، وCompose، والتثبيت غير المتصل، وSyft/Grype ورفع التقارير والتنظيف.
- Grype report-only: 1,351 package/advisory matches؛ 229 CVE IDs فريدة؛ 587 package/version findings؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible؛ و30 CPE fallback. هذه نتائج فحص للتقصّي ولا تثبت قابلية الاستغلال.
- FR-MOD-06: مسار snapshot history/upcasting أصبح متحققاً؛ ربط كل simulation run بنسخة النموذج سيضاف في M4 عند إدخال run aggregate. ADR-0003 يبقى Proposed بانتظار مراجعة واعتماد المالك. M1 لم يُعلن مقبولاً تلقائياً.

---

## تحديث 2026-12-22: مخططات خصائص الأصول المرتبطة بإصدار القالب (FR-MOD-03)

- أضيفت Migration `0009_m1_asset_attrs` وجدول `asset_type_template_schemas` لتسجيل مخططات JSON Schema المملوكة للنظام والمربوطة بـ`template_key` و`template_version` و`kind`. هُيئت مخططات Packaging `1.1.0` للأنواع الخمسة.
- اختير المخطط من سجل تطبيق القالب الثابت للمصنع، لا من قيمة يرسلها العميل. المصنع بلا قالب يستخدم مخطط النوع الأساسي المغلق؛ نقص السجل أو تضاربه يفشل مغلقاً.
- أصبح Draft PUT يتحقق من كل `attributes` قبل الحفظ، ويعيد مسار النشر التحقق من البيانات المخزنة قبل تكوين النسخة المنشورة. تُرفض الحقول غير المعروفة وأنواع/وحدات القيم غير المطابقة.
- تُحفظ الكسور العشرية في الخصائص بصيغة نصية معيارية (مثال `"3.5"`) بدلاً من JSON float، اتساقاً مع canonical snapshot rules في ADR-0003. أضيف محرر JSON ثنائي اللغة إلى asset inspector، مع بقاء التحقق الحاسم على الخادم.
- سجل المخططات غير قابل للتعديل: SQLite triggers تمنع UPDATE/DELETE؛ PostgreSQL trigger يمنعها وصلاحيات `app_runtime` و`app_backup` هي SELECT فقط. Migration 0009 forward-only وتتحقق من مساري fresh install والترقية من 0008.
- **Run #281** على commit `4d066b18d335e5fe47ce1f2616f3d20b5bf861b1` نجح في الوظائف الأربع: 146 Python tests، 9 PostgreSQL integration tests، 14 Node tests، Ruff، تدقيقات PyPA/OSV، Compose/offline image install، Syft SBOM، Grype report upload والتنظيف.
- تقرير Grype report-only: 1,351 package/advisory matches؛ 229 CVE IDs فريدة؛ 587 findings فريدة على مستوى الحزمة والإصدار؛ 5 Critical و44 High و102 Medium و18 Low و60 Negligible، مع 30 CPE fallback. لا تمثل المطابقات وحدها إثباتاً لقابلية الاستغلال.
- أضيف ADR-0023 بصفته Proposed بانتظار مراجعة واعتماد المالك. FR-MOD-03 أصبح منفذاً ومتحققاً؛ FR-MOD-06 upcaster acceptance ما زال مفتوحاً، لذا M1 لم يُغلق.

---

## تحديث 2026-12-22: إعدادات لغة المصنع ونظام وحدات العرض (FR-ORG-01)

- أضيفت الحقول `factories.language` (`ar/en`) و`factories.unit_system` (`metric/imperial`) في Migration 0008، مع قيود CHECK وقيم ترحيل توافقية للسجلات الحالية.
- أصبح إنشاء المصنع عبر API يتطلب القيمتين صراحةً. أضيفت واجهتا مسؤول المؤسسة لسرد بيانات تعريف المصانع وتحديث ملف اللغة/الوحدات، مع تقييد الاستعلامات بـ `organization_id` وعدم منح Admin وصولاً ضمنياً للنموذج أو التقويم.
- أعضاء المصنع يقرؤون القيم عبر مسار المصنع المصرح. تسجل تغييرات الإعدادات في التدقيق، ولا تسجل الكتابة التي لا تغير القيم حدثاً مكرراً. تغيير الملف لا يغير المنطقة الزمنية أو `is_demo`.
- أضيف محرر ثنائي اللغة إلى لوحة الإدارة وإنشاء المصنع؛ يبقى تبديل لغة الواجهة تفضيلاً للمستخدم. لا يجري هذا التحديث تحويل وحدات أو إعادة كتابة قيم مخزنة؛ التحويل الكمي يخص مستهلكي M2/M3. العملة مؤجلة حتى ظهور KPI/تقرير مالي.
- الاختبارات: 137 Python، و9 PostgreSQL، و14 Node؛ Ruff وتدقيق PyPA/OSV وفحص Compose نجحت في [Run #275](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51050689075) على commit `bb1c063cf3c355ed12ebaea358d119ac75ab7116`.
- Grype تقرير فقط؛ تقارير الصور الخمس تضمنت 229 معرّف ثغرة فريداً (5 Critical، 44 High، 102 Medium، 18 Low، 60 Negligible)، وتحتاج النتائج إلى triage ولا تثبت قابلية الاستغلال.
- ADR-0022 يسجل دلالات التنفيذ المقترحة وبقي Proposed بانتظار اعتماد المالك. FR-MOD-03 أصبح منفذاً ومتحققاً في Run #281، ثم اكتمل قارئ اللقطات FR-MOD-06 في Run #283. M1 جاهز لمراجعة قبول المالك، ولا يُعلن مقبولاً قبل قراره الصريح.

---

## تحديث 2026-12-17 (ح): معالجة Nginx/Alpine وإعادة فحص الصور الخمس

- أضيف `deploy/nginx.Dockerfile` لبناء `idtp-nginx:1.30-alpine-security1` من صورة Nginx 1.30 Alpine المثبتة بالـMulti-platform Index Digest `sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`.
- حافظت الصورة على Nginx `1.30.9-r1` وAlpine `3.24.4-r0`، ورفعت BusyBox و`busybox-binsh` إلى `1.37.0-r35` وzlib إلى `1.4-r0`. أظهر SBOM `ssl_client` بالإصدار `1.37.0-r35` أيضاً بعد حل التبعيات.
- تغيّر Compose خدمة `proxy` فقط، وأُعيد تصميم offline exporter لسحب base المثبت بالـdigest ثم بناء الصور محلياً وإدراج الصورة المشتقة في manifest.
- **Run #99** على commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba` اكتمل Success في Python/Security وPostgreSQL integration وCompose smoke. نجح البناء، وفحص HTTPS والشبكات، وإعادة التثبيت من TAR باستخدام `--pull never --no-build`، وإنشاء SBOM وفحص Grype.
- انخفضت نتائج Nginx من 13 raw matches و5 CVEs في Run #97 إلى 3 raw matches وCVE واحدة في Run #99. لم تعد CVE-2026-4738 وCVE-2026-140044 وCVE-2026-38753 وCVE-2026-38754 تظهر في الصورة.
- بقيت CVE-2025-60876 بدرجة Medium عبر `busybox` و`busybox-binsh` و`ssl_client`، دون fixed version مسجل. لم تُضف ignore rules ولا يُدّعى إصلاحها.
- نتيجة الصور الخمس: 1,292 raw matches و209 CVE IDs و569 package/CVE/version findings؛ 5 Critical و41 High و85 Medium و18 Low و60 Negligible. بقيت 30 CPE fallback matches، وعدد ignored matches صفر. الفحص Report-only.
- **الحالة:** M0a In Progress وADR-0013 Proposed. ما زالت مراجعة CVE-2025-60876 والنتائج الحرجة المتبقية وCPE fallback والتراخيص وتثبيت digests لبقية الصور وتجربة مضيف العميل Offline مفتوحة.

التقرير: `reviews/M0a-container-remediation-2026-12-17-run99.md`. الدليل: [Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374).

---

## تحديث 2026-12-17 (ز): معالجة Backend وPostgreSQL وإعادة فحص الصور

- عولجت حزم Debian في صورة Backend عبر تحديث حزم Bookworm أثناء البناء؛ نجح [Run #91](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50070793218).
- أضيفت صورة مشتقة `idtp-postgres:18.7-bookworm-security1` من `postgres:18.7-bookworm`، مع تحديث PAM وlogin/passwd وzlib فقط إلى حدود الإصدارات المصححة والتحقق من بقاء PostgreSQL 18.7. لم تُمس بيانات volume.
- عُدّل سكربت Offline export لسحب Nginx فقط من Registry وبناء صور Backend وPostgreSQL محلياً قبل التصدير.
- أضيفت اختبارات عقود لتثبيت اسم الصورة المشتقة وحدود الإصدارات وحماية مسار التصدير دون اتصال.
- **Run #96** على commit `24ad471` اكتمل Success في الوظائف الثلاث. نجح بناء وتشغيل Compose، وفحص الشبكات وHTTPS وتهيئة Admin، وإعادة التثبيت من Offline bundle، وتوليد SBOM وGrype.
- انخفضت نتائج الصور الخمس من 1,314 مطابقة خام و218 CVE IDs و607 package findings في Run #91 إلى 1,302 مطابقة خام و213 CVE IDs و579 package findings في Run #96.
- اختفت من صورة PostgreSQL CVE-2025-6020 وCVE-2026-150246 وCVE-2026-85091 بعد تحديث PAM وshadow-utils وzlib.
- بقيت 6 CVEs Critical على مستوى الصور الخمس؛ ما زال الفحص Report-only، ولم تُضف أي ignore rules.
- **الحالة:** M0a In Progress؛ ADR-0013 Proposed. ما زالت معالجة Nginx ومراجعة الانطباق والتراخيص وتثبيت image digests وتجربة مضيف العميل Offline مفتوحة.

التقرير: `reviews/M0a-container-remediation-2026-12-17.md`. الدليل: [Run #96](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50075607571).

---

## تحديث 2026-12-17 (و): إعادة تحقق CI بعد توثيق خط الأساس الأمني

- اكتمل [Run #88](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50051982104) على commit de52e7c76dab20c97b29a590bf689a7ac1d03bf3 بنتيجة Success لجميع الوظائف الثلاث.
- أعاد التشغيل تنفيذ فحوص Python/Security وPostgreSQL وCompose، وإعادة تثبيت Offline من الصور المحملة محلياً، وتوليد SPDX وSyft JSON، وفحص Grype.
- أعاد Grype v0.122.1 النتائج نفسها التي ظهرت في Run #87: 1,473 مطابقة خام، و227 CVE IDs فريدة، و718 package/CVE/version findings، و6 Critical و50 High و91 Medium و20 Low و60 Negligible، وصفر Go-module matches.
- تأكدت إعادة إنتاج تقارير SBOM وGrype بعد تعديل الوثائق. Artifacts Run #88: SBOM ID 17115954087؛ vulnerability reports ID 17115713185؛ تنتهي الصلاحية في 2027-03-17.

**القرار:** لا تغيير في خط الأساس أو صور المنتج؛ يبقى M0a In Progress وADR-0013 Proposed حتى معالجة نتائج الثغرات ومراجعة التراخيص وتثبيت image digests وتجربة Offline على مضيف العميل.

---

## تحديث 2026-12-17 (هـ): نتائج فحص صور الحاويات وتصحيح مطابقة Go

**النطاق:** توثيق خط الأساس الأمني لصور M0a بعد نجاح فحص Grype على Syft JSON الأصلي. لا يتضمن هذا التحديث ترقية صور المنتج أو قبول M0a.

**التغييرات المنفذة قبل هذا التشغيل:**

- الاحتفاظ بمخرج SPDX JSON لكل صورة لمراجعة المكونات والتراخيص، وإضافة مخرج Syft JSON الأصلي الذي يحتفظ ببيانات الرموز.
- ضبط SYFT_GOLANG_CAPTURE_SYMBOLS=all، والتحقق من وجود الرموز وعددها في manifest.
- تحويل مدخل Grype إلى Syft JSON الأصلي؛ بقي SPDX مخرجاً معيارياً موازياً.
- إضافة إحصاءات CVE IDs الفريدة، وunique package findings، وCPE fallback، وبيانات image manifest digests.

**التحقق الفعلي:**

- Run #87 على commit 13bda9e اكتمل Success في الوظائف الثلاث: Python/Security وPostgreSQL وCompose.
- Python/Security: 31 passed وwarning واحد غير حاجب؛ فحص FastAPI الأمني وRuff وتدقيقا PyPA وOSV نجحت. لم يجد تدقيق Python runtime vulnerabilities معروفة.
- PostgreSQL integration نجح، وCompose نجح بما فيه إعادة تثبيت الصور من TAR باستخدام --pull never --no-build، ونجاح HTTPS readiness وHTTP 200 للصفحة الرئيسية وHTTP 201 لإعداد أول Admin.
- Syft: 5 أزواج SPDX + Syft JSON صالحة؛ 628 package entries و599 مع license metadata. التقطت صورة PostgreSQL أربعة Go binaries و2,884 symbols.
- Grype v0.122.1 وقاعدة v6.1.11 صالحة: 1,473 مطابقة خام، 227 CVE IDs فريدة، 718 package/CVE/version findings فريدة. التوزيع الفريد حسب أعلى شدة: 6 Critical و50 High و91 Medium و20 Low و60 Negligible.
- لم تظهر Go-module matches في Run #87، بعد أن كانت الجولة الأولى على SPDX وحده تسجل 66 Go advisories وتحذير غياب الرموز. هذا خفّض المطابقات الواسعة، ولا يعني أن CVEs النظام قد عولجت.
- سجل الفحص 30 CPE-fallback matches؛ لم تُهمل أي نتيجة. توجد 27 CVE فريدة ذات fix versions مسجلة بدرجات مختلفة، لكن الصور لم تُحدّث بعد.

**الحدود والقرار:**

- النتائج ليست إثباتاً لقابلية استغلال كل مطابقة؛ CPE fallback ومسارات التطبيق تحتاج review.
- لا توجد عتبة severity تحظر CI حتى استكمال triage ومعالجة الصور.
- بقيت LGPL-3.0-only لـ Psycopg ومثبتات image digests وتجربة Offline على مضيف عميل فعلي مفتوحة.
- M0a تظل In Progress، وADR-0013 يبقى Proposed. لا يبدأ M0b.

**الدليل:** [GitHub Actions Run #87](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50049216357). تقرير الفرز: reviews/M0a-container-vulnerability-review-2026-12-17.md.

---

## تحديث 2026-12-17 (د): إضافة فحص ثغرات صور الحاويات

**النطاق:** إضافة فحص أولي لثغرات مكونات صور Compose الخمس بعد بناء الصور والتحقق من SBOM.

**التنفيذ الأولي:**

- أضيف Anchore Grype v0.122.1 عبر anchore/scan-action/download-grype المثبت على commit SHA 11983a512817154c80a9db660c1a184be7513ed6.
- كانت الجولة الأولية تفحص SPDX JSON. أظهر ذلك مشكلة في مطابقة Go binary metadata، وتم تصحيحها لاحقاً في التحديث (هـ) باستخدام Syft JSON الأصلي مع الحفاظ على SPDX للجرد والترخيص.
- رُفعت تقارير JSON منفصلة لكل صورة مع إصدار الأداة وحالة قاعدة البيانات والملخص.
- السياسة Report-only؛ لا توجد عتبة severity تفشل CI بسبب وجود CVE. فشل الأداة أو قاعدة البيانات أو التحقق من المخرجات يظل فشلاً تقنياً.

**الدليل:** Run #84 على commit b1fda40، ثم التصحيح والتحقق النهائي في Run #87. لا تُستخدم أرقام Run #84 كخط الأساس النهائي بسبب محدودية SPDX في حفظ رموز Go.

**الحالة:** يبقى ADR-0013 Proposed وM0a In Progress حتى فرز النتائج ومعالجتها ومراجعة التراخيص وتثبيت image digests.

---



## تحديث 2026-12-17 (ج): إنشاء SBOM لصور النشر

**النطاق:** توليد قائمة مكونات برمجية قابلة للمراجعة لكل صورة Docker في نشر M0a، دون تغيير صور المنتج أو معمارية التشغيل.

**التنفيذ:**

- إضافة Syft v1.57.2 إلى وظيفة `compose-smoke` عبر إجراء تنزيل مثبت على commit SHA.
- بعد إنشاء حزمة Offline وإعادة تحميلها والتحقق من تشغيلها، ينشئ CI خمسة تقارير SPDX JSON مستقلة للصور `api` و`migrate` و`worker` و`nginx` و`postgres`.
- يتحقق CI من بنية SPDX وقائمة الحزم، ويولد `sbom-manifest.json` مع commit وDocker image IDs وRepoDigests المتاحة وSHA-256 لكل SBOM.
- يرفع CI جميع التقارير والـ manifest في artifact واحد لمدة 90 يوماً.

**نتائج التحقق الفعلية:**

- **Run #82** على commit `dc8e548`: الوظائف الثلاث جميعها **Success**.
- سجّلت الصور الخمس 628 package entries إجمالاً عبر التقارير، منها 599 مع بيانات ترخيص. هذه ليست بالضرورة مكونات فريدة، وبيانات الترخيص المستخرجة ليست حكماً قانونياً.
- artifact: `m0a-container-sboms-dc8e548b054756b7e948417b26f9b04bfc6b36f0`, ID `17104426473`, expires `2027-03-17`.

**حدود الاستنتاج:**

- نطاق التقارير هو محتويات نظام الملفات النهائي لكل image؛ ولا تشمل أدوات CI المضيفة أو أدوات بناء غير موجودة في الصور النهائية.
- SBOM inventory ليس فحص CVE ولا إغلاقاً لمراجعة تراخيص Psycopg `LGPL-3.0-only`.
- فحص ثغرات صور الحاويات، والتحليل القانوني للتراخيص، وتثبيت image digests تبقى بنوداً مفتوحة في ADR-0013.

**النتيجة:** تم إنشاء SBOM للصور الخمس الحالية والتحقق منها ورفعها. تبقى `M0a = In Progress` ولا يبدأ M0b قبل إغلاق البوابات المتبقية وموافقة المالك.

رابط الدليل: [GitHub Actions Run #82](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50029822487)

---

## تحديث 2026-12-17 (ب): إصلاح فحص مرآة Docker وتأكيد CI

**المشكلة:** Run #79 أخفق في خطوة إعداد مرآة Docker رغم أن `docker info` أظهر المرآة بشكل صحيح. كان السبب فحص `grep -q` داخل pipeline مع `pipefail`، ما سمح بحدوث `SIGPIPE` ونتيجة سلبية زائفة.

**التغيير:** عدّل `scripts/configure-ci-docker-mirror.sh` لالتقاط مخرجات `docker info` في متغير، ثم فحص النص المخزن. لم يتغير إعداد المنتج أو أسماء الصور أو بيئة تشغيل العميل.

**التحقق:** Run #80 على commit `7d6264a` اكتمل **Success** بكل الوظائف الثلاث: Python/Security وPostgreSQL وCompose. في Compose نجحت دورة تصدير الصور الخمس وإزالة مراجعها وإعادة تحميلها من TAR ثم تشغيل الخدمات باستخدام `--pull never --no-build`؛ وصلت الخدمة إلى `{"status":"ready"}` ونجحت تهيئة Admin برمز HTTP 201.

**الحالة:** بقيت M0a `In Progress`. لم يتغير وضع SBOM أو فحص الصور أو تراخيص Psycopg أو تثبيت image digests؛ تظل بنوداً مفتوحة.

رابط الدليل: [GitHub Actions Run #80](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50027433206)

---

## تحديث 2026-12-17: اختبار دورة تثبيت حزمة الصور Offline

**النطاق:** توسيع CI للتحقق من تحميل حزمة صور Docker ونشر المنصة منها دون الاعتماد على registry أو إعادة بناء الصور أثناء التثبيت. لا تغيير في معمارية Modular Monolith أو صورة الخدمات أو قاعدة البيانات أو متطلبات اتصال المنتج.

**تعديل CI:**

- تحديث خطوة `compose-smoke` لتصدير صور Compose الخمس والتحقق من SHA-256 وأرشيف TAR.
- بعد إيقاف البيئة وحذف الحاويات والشبكات والـ volume، يحذف CI مراجع الصور الخمس من Docker daemon ويتحقق من اختفائها.
- تحميل الصور من الأرشيف باستخدام `docker load` والتحقق من توفر كل مرجع محلياً.
- إعادة تشغيل Compose باستخدام `--pull never --no-build`، ثم فحص HTTPS readiness والصفحة الرئيسية وتهيئة أول Admin.

**نتائج التحقق الفعلية:**

- **Run #78** على commit `55d3161`: الوظائف الثلاث جميعها **Success**.
- Python/Security: `31 passed, 1 warning`؛ نجح فحص FastAPI الأمني وتدقيق PyPA وOSV وRuff.
- PostgreSQL: نجحت تهيئة الأدوار وMigration بصفة `app_migrator` واختبارات تكامل الأدوار والتزامن والتدقيق.
- Offline bundle: أزيلت مراجع الصور الخمس ثم أُعيد تحميلها من TAR؛ بدأ Compose دون سحب أو بناء، ونجحت readiness وتهيئة Admin (HTTP 201).

**حدود الاستنتاج:**

- جرى تجهيز الحزمة على GitHub-hosted runner متصل بالشبكة؛ مرحلة التثبيت نفسها استخدمت الصور المحلية ومنعت السحب والبناء.
- لا يمثل ذلك اختباراً على جهاز عميل معزول مادياً عن الشبكة. يجب إتمام تجربة هدف النشر الفعلي قبل إغلاق متطلب Offline-capable.
- SBOM الكامل، وفحص الحاويات وحزم نظام التشغيل، ومراجعة LGPL-3.0-only لـ Psycopg، وتثبيت image digests ما زالت مفتوحة ضمن ADR-0013.

**النتيجة:** أصبح مسار إعادة تحميل الحزمة ونشر الخدمات من الصور المحلية مثبتاً آلياً في CI. تبقى `M0a = In Progress` ولا يبدأ M0b قبل استكمال بوابات القبول وموافقة المالك.

رابط الدليل: [GitHub Actions Run #78](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50026478284)

---

## تحديث 2026-12-16: معالجة FastAPI وإغلاق تحقق CI التقني

**النطاق:** معالجة التنبيه `GHSA-f56c-v883-vx8r`، تقوية تدقيق الاعتماديات، وإزالة عائق سحب صور Docker من GitHub Actions. لا تغيير في Modular Monolith أو PostgreSQL أو نطاق المنتج أو نمط نشر العملاء.

**التغييرات البرمجية وCI:**

- ترقية FastAPI من `0.134.0` إلى `0.168.1` وStarlette من `1.3.1` إلى `1.10.0`. هذا يتجاوز حد الإصلاح المعلن للتنبيه FastAPI `0.163.2`.
- إضافة `scripts/check_fastapi_security_floor.py` لفحص pin النسخة والنسخة المثبتة ومنع الرجوع دون حد الإصلاح.
- تشغيل `pip-audit` بمصدري PyPA وOSV، وإدراج سكربت الحماية في Ruff.
- فصل CI إلى وظائف مستقلة للأمن/Python، وتكامل PostgreSQL، وCompose Smoke.
- إضافة `scripts/configure-ci-docker-mirror.sh` لتكوين Google Artifact Registry public cache على Docker daemon في GitHub-hosted runners فقط. أزيل بدء PostgreSQL التلقائي من `services:` وأصبحت الحاوية تبدأ بعد تهيئة المرآة. لم تتغير أسماء الصور أو بنية نشر المنتج.
- تحديث `TECH_STACK.md` و`README.md` و`PROJECT_STATE.md` و`dependencies.md` لتسجيل الحالة والأدلة الحالية.

**نتائج التحقق الفعلية:**

- **Run #76** على commit `fa4cb7e`: الوظائف الثلاث جميعها **Success**.
- Python/Security: `31 passed, 1 warning`؛ نجح فحص حد FastAPI وتدقيق PyPA وتدقيق OSV وRuff. كلا تدقيقي الاعتماديات أبلغ عن عدم وجود ثغرات معروفة في اعتماديات Python التشغيلية المفحوصة. التحذير الوحيد من Starlette حول تكامل HTTPX القديم في `TestClient`، ولا يفشل الاختبارات.
- PostgreSQL: تهيئة الأدوار، وAlembic migration بصفة `app_migrator`، واختبارات PostgreSQL للأدوار والتزامن والتدقيق: PASS.
- Compose: build/start، وعزل الشبكات، وHTTPS readiness، وAPI root، وإعداد أول Admin (HTTP 201)، وتصدير حزمة الصور والتحقق من checksum/archive: PASS.

**حدود الاستنتاج:**

- نتائج `pip-audit` تخص اعتماديات Python التشغيلية ولا تمثل SBOM كاملاً أو فحصاً لصور الحاويات ونظام التشغيل.
- مراجعة ترخيص Psycopg `LGPL-3.0-only`، وSBOM الكامل، وفحص صور النظام، وتثبيت image digests تبقى مفتوحة ضمن ADR-0013.
- تصدير bundle والتحقق من checksum لا يثبتان وحدهما تثبيتاً كاملاً على مضيف Air-gapped.

**النتيجة:** حُققت مسارات Python والأمن وPostgreSQL وCompose على الاعتماديات الجديدة. تبقى `M0a = In Progress` حتى مراجعة جميع معايير القبول وموافقة المالك؛ لم يبدأ M0b.

---

## تحديث 2026-11-23 (ب): تنفيذ واختبار M0a

**سلطة التنفيذ:** التفويض الصريح من المالك في 2026-11-23 بعد اعتماد `DEC-M0A-01`. لا يتضمن هذا المدخل تفويضاً ببدء M0b أو تغييراً في الرؤية أو نطاق المنتج.

**التغييرات البرمجية في هذه الجولة:**

- إضافة تسجيل `security.authorization_denied` لمسارات رفض صلاحيات المنظمة والمصنع وطلب سجل التدقيق دون نطاق؛ مع metadata محدودة ورد 404 موحد عند تعذر الوصول إلى مصنع.
- إضافة اختبارات لاستعادة Admin من أمر Host Operator: تدوير كلمة المرور، فرض تغييرها، إبطال الجلسات، تسجيل الحدث، ورفض هدف غير Admin دون تعديل حسابه.
- إضافة اختبارات صلاحية `view_analytics` للأدوار الأربعة على نقطة قراءة المصنع.
- تصحيح وسم صورة Nginx من `nginx:1.30.8-alpine` غير المثبت توفره إلى `nginx:1.30-alpine` الذي ظهر في Docker Hub الرسمي؛ لم تُسحب الصورة أو تُشغّل.

**نتائج الاختبار الفعلية:**

- Pytest: `34 passed, 1 skipped`. الاختبار المتخطى هو اختبار تكامل PostgreSQL لعدم توفر متغيري اتصال اختبار PostgreSQL.
- `compileall`: PASS؛ `node --check`: PASS؛ `sh -n` لسكربتات Shell: PASS.
- تحليل YAML لـ `compose.yaml`: PASS.
- سكربت شهادة TLS المحلية: PASS، مع التحقق من SAN والصلاحيات ثم إزالة ملفات الاختبار.
- `nginx -t`: PASS باستخدام مسارات الشهادة المحلية وupstream بديل؛ لم يُختبر Docker DNS أو تشغيل Nginx ضمن Compose.

**التوثيق:** إنشاء `dependencies.md` كجرد أولي، وإنشاء هذا التقرير التفصيلي في `reviews/M0a-implementation-report-2026-11-23.md`، وتحديث `PROJECT_STATE.md` و`README.md` و`architecture.md` وADR-0013 وrunbook النسخ.

**ما بقي:** PostgreSQL الفعلي، Compose end-to-end، إنشاء/تحميل صور Offline، Ruff وpip-audit وSBOM، حسم أثر ترخيص Psycopg `LGPL-3.0-only`، وتنفيذ CI. لذلك تبقى M0a `In Progress` ولا تُعد `Accepted`، ولا يبدأ M0b.


## تحديث 2026-11-23 (أ): اعتماد خط الأساس وبدء M0a

**سلطة القرار:** موافقة المالك الصريحة بتاريخ 2026-11-23 على اعتماد حزمة الوثائق المصححة v0.5 وخط الأساس التقني الموصى به في تقرير الاستلام، مع تفويض بدء M0a. سُجّل ذلك في `DEC-M0A-01` داخل `decisions/README.md`.

**ما اعتمد:** Modular Monolith وخدمات `proxy/api/worker/db`؛ عزل `organization_id` ونطاق التطبيق مع RLS مؤجل؛ إعدادات المصادقة والجلسات المحددة في `security-and-permissions.md` §4؛ وفصل حسابات قاعدة البيانات الخمسة وصلاحياتها في §3. كما ثُبّتت حزمة v0.5 المصححة خطاً أساسياً وثائقياً.

**ما بقي خارج القرار:** DEC-SEC-02 ومدة الاحتفاظ بالتدقيق قبل M0b؛ النسخ المشفر والاستعادة M0b؛ طابور المهام M2؛ وRLS مؤجل. لم تتغير `ADR-0017` أو دلالات المحاكاة أو أمثلتها الذهبية.

**حالة التنفيذ عند هذا التحديث:** M0a = In Progress. هذا السجل يثبت الاعتماد والتفويض فقط، ولا يثبت اكتمال التنفيذ أو نجاح الاختبارات.

## تحديث 2026-11-23 (ي): مراجعة الاستلام وتصحيح اتساق الحالة

**النطاق:** مراجعة فعلية لحزمة `industrial-digital-twin-docs-v0.5-2026-11-22.zip` وتقارير DEC-IAM-01 وDEC-DEP-01 والمراجعة السابقة. تحديث توثيقي فقط؛ لا تغيير في قرار هندسي جديد ولا تنفيذ برمجي.

- وُحِّد رقم الإصدار في `README.md` إلى `0.5` ليتوافق مع اسم حزمة التسليم، مع تحديث تاريخ الفهرس.
- صُحح عنوان مصفوفة الصلاحيات في `security-and-permissions.md` ليعكس اعتمادها الفعلي ضمن DEC-IAM-01.
- صُحح وصف حالة حوكمة الإدارة في ADR-0016 وصف ADR-0016 في فهرس القرارات؛ بقيت حسابات قاعدة البيانات وقيم الجلسات وتفاصيل التصدير ضمن النطاقات المقترحة غير المعتمدة.
- أُضيف `PROJECT_STATE.md` ليكون سجل الحالة المستقل عن المحادثة، وأُضيف تقرير مراجعة الاستلام في `reviews/`.
- تقرير المراجعة السابق المرفق يعكس الحالة قبل اعتماد DEC-IAM-01 وDEC-DEP-01؛ يُحتفظ به كسجل تاريخي ولا يُستخدم بوصفه الحالة الحالية.
- فُحصت الروابط النسبية والمتطلبات وسجل القرارات وبصمات الملفات المحددة؛ التفاصيل والحدود في تقرير الاستلام.
- لا كود تطبيق، ولا Migration، ولا اختبارات تطبيق جديدة، ولم تبدأ M0a.

**ملاحظة قراءة السجل:** التحديثات أدناه مرتبة من الأحدث إلى الأقدم. كل مدخل تاريخي يصف الحالة وقت إعداده؛ إذا تعارضت عبارة قديمة مثل «مقترح» أو «حاجز مفتوح» مع تحديث أحدث في أعلى الملف أو مع سجل القرارات الحالي، فالحالة الحالية هي الأحدث، ولا تُحذف العبارة القديمة لأنها جزء من تاريخ التغيير.

## تحديث 2026-11-22 (ط): اعتماد DEC-DEP-01

**النطاق:** اعتماد المالك نمط التشغيل المحلي دون إنترنت دائم (Offline-capable) للإصدار الأول، وعدم اشتراط Air-gapped كامل في MVP.

- تعمل الوظائف الأساسية محلياً دون اتصال مستمر، ولا تعتمد على خدمة سحابية خارجية.
- تُتاح صور الحاويات والاعتماديات محلياً، ويجب دعم التثبيت والترقية بحزم موثوقة قابلة للنقل دون اتصال.
- لا اتصالات تلقائية غير موثقة ولا telemetry/phone-home في MVP؛ وأي تكامل خارجي اختياري مستقبلي موثق ومعطل افتراضياً وقابل للتعطيل.
- لا CDN عند التشغيل، والموارد اللازمة مضمّنة محلياً.
- لا يفرض القرار Air-gapped على العميل، ولا يمنعه من فرضه على مستوى بنيته التحتية.
- حُذف DEC-DEP-01 من القرارات المفتوحة والحواجز غير المحسومة أمام M0a. تفاصيل إدارة الاعتماديات والإصدارات والتراخيص تبقى ضمن ADR-0013.
- تحديث توثيقي فقط؛ لم يبدأ التنفيذ البرمجي ولم تُكتب أو تُشغّل اختبارات.

## تحديث 2026-11-22 (ح): اعتماد DEC-IAM-01

**النطاق:** قرار المالك باعتماد مصفوفة الصلاحيات وقواعد حوكمة الإدارة في `security-and-permissions.md` §2 و§2.1، بناءً على توصية ChatGPT وطلبه تنفيذها.

- اعتُمدت الأدوار الخمسة ومصفوفة الصلاحيات كما هي، بما في ذلك إدارة عضويات المصانع، وتسجيل تعيين Admin دور مصنع لنفسه بعلامة `self_assignment`، ومنع Factory Manager من إدارة العضويات، وحماية آخر Admin فعّال بمعاملة متزامنة.
- أُقرّ صراحةً أن عدم منح Admin وصولاً ضمنياً إلى بيانات المصانع هو فصل قائم على الشفافية والتدقيق، وليس حاجز منع تقنياً؛ فـ Admin يستطيع تعيين دور مصنع لنفسه ويُسجَّل ذلك.
- تبقى الاستعادة والترقية واستعادة حساب المسؤول من الخادم فقط، بواسطة Host Operator.
- لا يشمل الاعتماد قيم الجلسات في §4، أو مدة الاحتفاظ بسجل التدقيق في §5 (DEC-SEC-02)، أو تفاصيل حسابات قاعدة البيانات في §3؛ ولا يُعد اعتماداً لـ DEC-DEP-01.
- أُزيل DEC-IAM-01 من قائمة القرارات المفتوحة. يبقى DEC-DEP-01 حاجزاً قبل بدء M0a.
- تحديثات الوثائق فقط؛ لم يبدأ التنفيذ ولم تُكتب أو تُشغّل اختبارات.

# سجل التغييرات

## تحديث 2026-11-24: مراجعة هندسية مستقلة لخطة إغلاق M0a

**النطاق:** مراجعة ملفات التنفيذ الفعلية وتشغيل الاختبارات الممكنة، وتصحيح التوثيق وسجل التتبع فقط. لا تغيير في المعمارية أو نطاق المنتج أو برنامج تشغيل قاعدة البيانات، ولا بدء M0b.

- أُعيد تشغيل Pytest من جذر `backend`: `34 passed, 1 skipped`. الاختبار المتخطى هو اختبار تكامل PostgreSQL، بسبب غياب `IDTP_POSTGRES_TEST_URL` و`IDTP_MIGRATION_DATABASE_URL`.
- أُعيد اجتياز `compileall` و`node --check` و`sh -n` وتحليل YAML؛ واجتاز Nginx host `1.26.3` اختبار `nginx -t` باستخدام شهادة محلية وupstream بديل. هذا ليس اختباراً لصورة Nginx داخل Docker.
- تم التحقق من أن `compose.yaml` يحتوي خمسة تعريفات خدمة (`db`, `migrate`, `api`, `worker`, `proxy`): أربع عمليات دائمة ومهمة ترحيل one-shot. فقط `db` و`api` لهما healthcheck معرف؛ يعتمد `api/worker` على اكتمال `migrate`، ولا يوجد healthcheck مستقل لـ `worker` أو `proxy`.
- يوجد منفذ منشور واحد في التعريف (`proxy` على 8443)؛ لا توجد منافذ host لـ PostgreSQL أو API أو Worker. الشبكة `idtp-private` موسومة `internal: true`. بقي التحقق التشغيلي غير ممكن لغياب Docker/Compose.
- لم توجد metadata لـ Git (`.git`) أو remote في الأرشيف/مساحة العمل. ملف workflow حاضر لكنه لم يُشغّل على GitHub Actions. حساب GitHub/التكامل لا ينشئ clone محلياً تلقائياً.
- تجربة Offline الحالية لا تزال تصديراً/تحققاً للأرشيف فقط؛ خطوة CI تفحص checksum وtar listing ولا تنفذ `docker load` أو تثبيتاً على مضيف مفصول عن الشبكة.
- أضيف في سجل الاعتماديات تنبيه FastAPI `GHSA-f56c-v883-vx8r` الذي يشمل النسخة المثبتة 0.128.2 ومسار `/audit` الذي يستقبل Query parameter؛ بقي الإصلاح مفتوحاً ولم تتغير الحزم بسبب غياب بيئة البناء/الاختبار.
- وُثّق تقييم LGPL لـ Psycopg وخيار `pg8000` البديل دون تغيير driver أو إصدار حكم قانوني.
- عُدلت مصفوفة التتبع لتُظهر الاختبارات الجزئية على SQLite والفحوص الثابتة وتبقي تكامل PostgreSQL/Compose/Offline/الاعتماديات غير متحقق منها.

**النتيجة:** `M0a = In Progress`؛ لم يُعلن قبول المرحلة. `M0b` لم يبدأ.


## تحديث 2026-11-22 (ز): إغلاق قرارات CAL/TZ/SEQ وتوحيد قواعد التقويم

**النطاق:** تحديث توثيقي فقط بناءً على التكليف الموحّد بتاريخ 2026-11-22. القرارات الثلاثة أُغلقت بوصفها توصيات هندسية مفوَّضة وافق المستخدم على اعتمادها في هذه الجولة؛ لا تُسجَّل كموافقة مالك صريحة على كل تفصيل.

### القرارات

| المعرّف | الحالة والتفصيل |
|---|---|
| **DEC-CAL-01** | مغلق بتوصية مفوَّضة: عدم الحسم بسبب DST مرتبط بالحد الزمني الفعلي المطلوب لتقييم الفترة. يصدر `CALENDAR_DST_UNRESOLVED`، ويُمنع الحساب/المحاكاة للفترة التي تتطلب الحد غير المحسوم فقط؛ لا تعميم على صفوف أو أنواع أو فترات غير متأثرة. عولجت استثناءات `non_working` ثم `extra_working` وحقول الإزاحة في `import-templates.md` §3.4. |
| **DEC-TZ-01** | مغلق بتوصية مفوَّضة: الطوابع الصريحة في بيانات الأحداث والسجلات تُقبل بوصفها لحظات دقيقة؛ اختلاف الإزاحة غير UTC ينتج تحذيراً معلوماتياً مجمّعاً مرة لكل ملف (العدد الكلي وخمسة أمثلة كحد أقصى). لا تحذير لحقول إزاحة التقويم المقدمة لحسم حد ملتبس لمجرد اختلافها عن إزاحة المصنع. |
| **DEC-SEQ-01** | مغلق بتوصية هندسية مفوَّضة وافق المستخدم على اعتمادها في هذه الجولة: تفرد `sequence` بين الآلات غير المؤرشفة داخل المحطة نفسها فقط؛ لا تفرد على مستوى المصنع؛ المؤرشفة مستبعدة؛ إعادة التفعيل المتعارضة تُرفض ولا إعادة ترقيم تلقائية. |
| **DEC-IAM-01** | ما زال مفتوحاً وبانتظار المالك، لكنه حاجب **قبل بدء M0a**. وُحّدت هذه الصياغة في سجل القرارات والمتطلبات لتتفق مع اعتماد المرحلة في `architecture.md`. لم تُخترع خيارات أو تفاصيل جديدة للقرار. |

### الملفات المعدلة وسبب كل تعديل

| الملف | التعديل |
|---|---|
| `import-templates.md` | فصل قواعد الطوابع الزمنية للأحداث عن حدود التقويم؛ توثيق صيغة الإزاحة والتحقق منها والتحذير المجمّع؛ إضافة حقلي `start_utc_offset` و`end_utc_offset` في `exception` و`planned_stop` فقط؛ توثيق `CALENDAR_DST_UNRESOLVED` وحدود أثره. |
| `industrial-constraints-and-assumptions.md` | إضافة القاعدة 14 لحصر منع الحساب في الفترة التي تتطلب الحد غير المحسوم، مع التصريح بأنها قاعدة دلالية/تقنية وليست تحققاً صناعياً؛ تحديث افتراضات الوقت. |
| `traceability.md` | إضافة حالات اختبار مخططة لـ `FR-MOD-01` و`FR-CAL-01` و`FR-ING-02` و`FR-KPI-02`، تشمل إعادة التفعيل، DST، الإزاحات، التحذير المجمّع، والفترات غير المتأثرة. |
| `decisions/ADR-0017-simulation-semantics.md` | تحديث إغلاق `DEC-CAL-01` و`DEC-TZ-01` وإزالة وصفهما كنقطتين مفتوحتين؛ الحالة بقيت `Proposed`. |
| `decisions/README.md` | نقل `DEC-CAL-01` و`DEC-TZ-01` إلى القرارات المفوضة المغلقة، وإضافة `DEC-SEQ-01` ومصدر التفويض؛ إبقاء `DEC-IAM-01` مفتوحاً وحاجباً قبل `M0a`. |
| `README.md` | تحديث تاريخ آخر تحديث فقط. |
| `changelog.md` | إضافة هذا المدخل الموحد للجولة. |
| `requirements.md` | توضيح نطاق `FR-CAL-01` و`FR-ING-02`، وتسجيل `DEC-SEQ-01`، وتصحيح توقيت حاجز `DEC-IAM-01` إلى ما قبل بدء `M0a`. هذا تعديل اتساق لازم لأن المتطلبات كانت أوسع/أقدم من القرار المفوض. |
| `decisions/ADR-0004-typed-columns-plus-jsonb-attributes.md` | تحديث نسبة مصدر `DEC-SEQ-01` لتوثيق موافقة المستخدم على التوصية المفوضة في هذه الجولة، دون وصفها كموافقة مالك صريحة. |

### أسئلة بقيت مفتوحة

- لم تحدد القرارات سلوك حقل إزاحة يُقدَّم لحد تقويمي غير ملتبس.
- لم تحدد كيفية التعامل مع إزاحة لا تقابل لحظة صالحة في منطقة IANA لذلك الحد.
- مصفوفة الصلاحيات موجودة في `security-and-permissions.md` §2، لكنها ما تزال مقترحة وبانتظار اعتماد المالك. لذلك يبقى `DEC-IAM-01` مفتوحاً وحاجباً قبل بدء `M0a`؛ لا تُعد هذه الجولة اعتماداً للمصفوفة.

### ما لم يتغير

- لم يُعدَّل `simulation-semantics.md`، وبقي القسم 8 والأمثلة G1 إلى G7 كما هي.
- لم يُعدَّل أي من تقريري التحقق المستقل.
- بقيت جميع حالات `traceability.md` **مخططة**؛ لم تُكتب اختبارات ولم تُشغَّل.
- لم يُكتب كود تطبيق، ولم يُنشأ Migration، ولم يتغير مخطط قاعدة البيانات، ولم تبدأ أي مرحلة من M0 إلى M4.
- بقي `ADR-0017` بحالة `Proposed`، ولم يُغيَّر نطاق النموذج A.
- لا يمثل هذا التحديث تحققاً صناعياً، ولا اجتيازاً لاختبارات التطبيق.

---

## تحديث 2026-11-18 (و): إغلاق نقاط الاتساق الأربع قبل M4

**المصدر:** طلب المتابعة التوثيقي من ChatGPT بعد مراجعة حزمة قرارات دلالات المحاكاة (نتيجتها PASS مشروط). يغلق **نقاط (هـ) 1 إلى 4** (`sequence`، IANA، الوقت الملتبس، تحذير الاقتطاع).

**السلطة:** توضيحات توثيقية بتوجيه ChatGPT ضمن التفويض المسجَّل في (هـ) كما ورد، **ولم يُؤكَّد من المالك بعبارته لهذه التفاصيل تحديداً**. لم يُغيَّر نطاق الخيار A ولا أي دلالة معتمدة.

### كيف أُغلقت النقاط

| النقطة | الإغلاق | المواضع |
|---|---|---|
| **O-1 `sequence`** | تعريف: ترتيب تشغيلي ثابت للآلة داخل محطتها، عدد صحيح ≥ 1 إلزامي، فريد **داخل المحطة** لا على مستوى المصنع، عمود مكتوب النوع، غير مستورد. أُضيف إلى نموذج البيانات كـ**تحديث توثيقي مقترح** | `architecture.md` §5 · ADR-0004 (قسم جديد) · FR-MOD-01 · `simulation-semantics.md` §2 |
| **O-2 IANA** | وُحِّد المصطلح: اسم IANA صالح صريح، لا اختصار ثابت (`UTC+3`) ولا إزاحة وحدها، ولا قيمة افتراضية. الأسماء المذكورة أمثلة على شكل الاسم فقط | FR-ORG-01 · FR-CAL-01 · NFR البيانات والافتراضات §7 · `architecture.md` §4 و§5 · `import-templates.md` §1.1 و§3.3 و§3.4 · `industrial-constraints-and-assumptions.md` §8 · `simulation-semantics.md` §3.1 |
| **O-3 الوقت الملتبس** | طابع ISO 8601 **بإزاحة رقمية** هو الطريق الوحيد للتحديد الصريح (لا عمود إزاحة جديد في القوالب). الملتبس بلا إزاحة `AMBIGUOUS_LOCAL_TIME`، وغير الموجود `NONEXISTENT_LOCAL_TIME`، ولا تخمين ولا تطبيع. أُضيفت **أمثلة تحقق** (منطقة توضيحية تطبق التوقيت الصيفي) ورسائل خطأ مقترحة | `import-templates.md` §1.1 و§1 · FR-ING-02 |
| **O-4 الاقتطاع عند `H`** | القاعدة بلا تغيير. أُضيف تحذير `STOP_WINDOW_CLIPPED_AT_HORIZON` (الآلة، النافذة الأصلية والفعلية، `H`) دون رفض، وتحذير `STOP_WINDOW_STARTS_AT_OR_AFTER_HORIZON` لما يبدأ عند `H` أو بعده. ومثال توضيحي ليس ذهبياً | `simulation-semantics.md` §6.1 · `architecture.md` §4 (`warnings`) · FR-SIM-03 وFR-SIM-04 |

### سبب تعديل كل ملف

| الملف | السبب |
|---|---|
| `simulation-semantics.md` | تعريف `sequence`، وقواعد طبقة التقويم، وتحذيرات §6.1، وصف سلطة التوضيحات. **§8 لم يُمس** |
| `decisions/ADR-0017-simulation-semantics.md` | قسم إغلاق النقاط، وما يمنع قبول الـ ADR. **ما زال Proposed** |
| `decisions/ADR-0004-typed-columns-plus-jsonb-attributes.md` | `sequence` عمود مكتوب النوع وتعريفه ونطاق تفرده |
| `architecture.md` | `sequence` وIANA في نموذج البيانات، و`warnings` في مخرجات المحاكاة |
| `requirements.md` | FR-MOD-01 وFR-ORG-01 وFR-ING-02 وFR-CAL-01 وFR-SIM-03 وFR-SIM-04، وصياغة IANA في NFR والافتراضات، وصفّان مفتوحان في §9 |
| `import-templates.md` | §1.1 الجديد (المنطقة، الحالات، الأمثلة، الرسائل)، وتحديث §1 و§3.3 و§3.4 |
| `industrial-constraints-and-assumptions.md` | توحيد صياغة المنطقة الزمنية في الافتراضات |
| `traceability.md` | اختبارات **مخططة** إضافية لسبعة متطلبات. كل الحالات "مخطط" |
| `decisions/README.md` | صفّا القرارين المفتوحين، وتاريخ الفهرس |

### ما لم يُحسم (قرار مطلوب)

| المعرّف | البند | توصيتي |
|---|---|---|
| **DEC-CAL-01** | صفوف `shift_calendar` أوقات محلية بلا إزاحة. لا آلية صريحة لتحديد المرة المقصودة لوردية تبدأ في لحظة ملتبسة (والاستثناء نفسه أوقات محلية). لم أخمّن حلاً | إزاحة اختيارية في صفوف `exception` و`planned_stop`، ورفض الوردية الأسبوعية الملتبسة حتى تُعالَج باستثناء بإزاحة |
| **DEC-TZ-01** | هل تُحذَّر الإزاحة الرقمية المخالفة لإزاحات المنطقة؟ المطبَّق حالياً: تُقبل لحظةً دقيقة بلا مقارنة (لأن مصادر كثيرة تصدّر بـ `Z`) | قبول مع تحذير معلوماتي |

الاثنتان تمسان الإدخال وقوالبه لا دلالات المحاكاة، ولا تحجبان G1 إلى G7.

### ملاحظات

- أسماء المناطق (`Asia/Damascus`، `Europe/Berlin`) أمثلة على شكل الاسم فقط. أمثلة التوقيت الصيفي استخدمتُ لها `Europe/Berlin` ولم أستخدم `Asia/Damascus`، ولا تعني أي سوق أو مصنع. وفُحصت لحظات الأمثلة بقاعدة المناطق في بيئة التحقق (لم أسجّل إصدارها).
- رموز التحذير (`STOP_WINDOW_*`) **أسماء مقترحة** تُحسم عند التنفيذ.

### ما لم يُمس (حسب التعليمات)

- **القسم 8** من `simulation-semantics.md` (G1 إلى G7 وقيمها وجداول تتبعها) بالتجزئة نفسها قبل التعديل وبعده، وتقريرا التحقق المستقل.
- ADR-0017 ما زال **Proposed**. ونطاق الخيار A ودلالات المحاكاة المعتمدة.
- حالات الاختبارات كلها **"مخطط"**. لم يُكتب كود ولا اختبارات، ولم يُنفَّذ Migration ولم يُغيَّر مخطط قاعدة بيانات، ولم تبدأ M4.
- لم أدّعِ تحققاً صناعياً.

---

## تحديث 2026-11-17 (هـ): تضمين قرارات دلالات المحاكاة وتسجيل سلطة كل قرار

**المصدر:** ملف قرارات مراجعة دلالات المحاكاة وتعليمات التنفيذ (`docs/reviews/simulation_semantics_owner_decisions_and_claude_instructions.md`). حُفظ في `docs/reviews/` ليكون مصدر كل قرار قابلاً للتتبع.

**ما فُعل (توثيق فقط):**

| الملف | التعديل |
|---|---|
| `simulation-semantics.md` | أُضيف **§0 سجل سلطة القرار** (أربعة أنواع لا تُخلط) مع جدول لسلطة كل موضع. وسُجِّلت ملاحظات القرارات المفوَّضة (سياسة اختيار الآلة حتمية بلا موازنة حمل، لا Blocking Before Service، `H` عدد صحيح موجب). وأُضيف **§3.1 الفرق بين فجوات التقويم ونوافذ توقف السيناريو** وتوصية طبقة التقويم (IANA/DST). وأُعيدت صياغة **§9** بالبنود الصناعية الستة وقائمة المؤجل. **§8 لم يُمس** |
| `decisions/ADR-0017-simulation-semantics.md` | أُضيفت أقسام: سلطة القرار، القيود الصناعية المفتوحة، ما لا يعنيه الـ ADR، وما يبقى قبل التنفيذ وبعده. **الحالة ما زالت Proposed** |
| `decisions/README.md` | صف ADR-0017 وسجل القرارات: DEC-SIM-01 (موافقة صريحة) وDEC-SIM-02 (بالتفويض) في جدول مستقل |
| `requirements.md` | معيار قبول FR-SIM-07: لوحة الافتراضات تعرض سياسة اختيار الآلة وتجميد الفجوات وبنود المراجعة الستة |
| `traceability.md` | أُضيفت اختبارات **مخططة** إلى FR-SIM-01 وFR-SIM-03 وFR-SIM-07 وFR-CAL-01. **كل الحالات ما زالت "مخطط"** |
| `README.md` (فهرس docs) | صف للملف المصدر في جدول السجلات |

**سلطة القرار كما سُجِّلت:**
- **موافقة صريحة من المالك:** نطاق النموذج A فقط.
- **توصية هندسية بموجب تفويض المالك:** بقية القرارات التفصيلية. **ليست موافقة صريحة على كل تفصيل.**
- **قيد يحتاج مراجعة صناعية:** ستة بنود مفتوحة.
- **تحقق حسابي مستقل:** G1 إلى G7 (PASS)، وليس اختباراً للكود ولا تحققاً صناعياً.

**ملاحظة صريحة عن التفويض:** سجّلتُ الموافقة الصريحة على الخيار A والتفويض **كما وردا في الملف المرفوع**. لم أتحقق منهما من مصدر مستقل داخل هذه المحادثة. وأنصح بأن يؤكدهما المالك بعبارته في السجل.

**نقاط اتساق اكتُشفت ولم تُحسم (للمراجعة من ChatGPT، دون تعديل أي دلالة):**
1. **`sequence` غير مذكور في نظرة نموذج البيانات** (`architecture.md` §5 وADR-0004) مع أن الدلالات تعتمد عليه في الاختيار وكسر التعادل. لم أضف الحقل لأن ذلك تعديل على نموذج البيانات.
2. **IANA:** المتطلبات (FR-ORG-01) وقوالب الاستيراد تقول "منطقة زمنية" عامة. توصية IANA مسجلة في الدلالات فقط ولم تُنقل إليها.
3. **الوقت الملتبس:** قوالب الاستيراد تُرفض اللحظة الملتبسة (`AMBIGUOUS_LOCAL_TIME`). القرار يطلب "تحديداً صريحاً"، وهو متسق إن كان التحديد بتزويد إزاحة ISO، لكن النص لا يذكر ذلك طريقاً للحل. لم أعدّل قوالب الاستيراد.
4. **اقتطاع نافذة تتجاوز الأفق:** النص يقتطعها عند `H` ولا يحدد هل يصدر تحذير. لم أضف سلوكاً جديداً.

**ما لم يُمس (حسب التعليمات):**
- الأمثلة الذهبية G1 إلى G7 وقيمها وجداول تتبعها (القسم 8 بالتجزئة نفسها قبل التعديل وبعده).
- تقريرا التحقق المستقل.
- ADR-0017 ما زال **Proposed**، ولا وثيقة سُجِّلت معتمدة.
- حالات الاختبارات "مخطط"، وM4 لم تبدأ، ولم يُكتب كود ولا اختبارات، ولم يُغيَّر مخطط قاعدة بيانات.
- لم يُوسَّع نطاق MVP ولم تُضف ميزة.

**ما يبقى:** مراجعة حزمة `docs` كاملة قبل السماح ببدء أي تنفيذ، ومراجعة المختص الصناعي، وكتابة الاختبارات الذهبية وتشغيلها، وتنفيذ M4.

---

## تحديث 2026-11-17 (د): تنظيف عبارة المراجعة القديمة بعد مراجعة الحزمة الكاملة

**المصدر:** تقرير ChatGPT لمراجعة الحزمة الكاملة (2026-11-17) وطلب التنظيف المرافق له.

**التسلسل الزمني الدقيق:**
1. مراجعة 0.3 الأولى (ChatGPT، 2026-11-17) كانت على **أرشيف جزئي** من ثمانية ملفات.
2. سُلِّم بعدها مجلد `docs` **كاملاً** (35 ملفاً) في أرشيف ZIP واحد، مع فهرس `docs/README.md` (التحديث (ج)).
3. **فُحصت الحزمة الكاملة** (بنيتها وإحالاتها والوثائق المحورية) في مراجعة لاحقة بالتاريخ نفسه (2026-11-17). حكمها: الملفات المفقودة سُلِّمت، ومسارا تقريري التحقق موحدان، ولا روابط Markdown مكسورة، ولا حاجة لإعادة حساب G1 إلى G7 أو تغيير الدلالات. وبقيت ملاحظة واحدة: صياغة قديمة في ثلاثة ملفات كانت توحي بأن مراجعة الحزمة الكاملة لم تحدث بعد.

**ما عُدِّل في هذا التحديث (ثلاثة ملفات فقط):**

| الملف | التعديل |
|---|---|
| `simulation-semantics.md` | استُبدلت العبارة القديمة بالتسلسل الزمني أعلاه، مع نص صريح أن المراجعات وثائقية فقط |
| `decisions/ADR-0017-simulation-semantics.md` | الاستبدال نفسه. الحالة ما زالت **Proposed** |
| `changelog.md` | صُحِّحت صياغة صف (ج) ليكون تاريخياً، وأُضيف هذا التحديث |

**طبيعة المراجعات الوثائقية:** هي مراجعات اتساق ومسارات ومحتوى من ChatGPT. **ليست** اعتماداً من المالك، ولا تحققاً صناعياً لدلالات المحاكاة، ولا اختباراً لمحرك المحاكاة (الذي لم يُكتب).

**ما لم يُمس (حسب التعليمات):**
- لم تتغير أي دلالة أو قيمة أو جدول أو قاعدة في الأمثلة الذهبية G1 إلى G7 (القسم 8 من `simulation-semantics.md` بالتجزئة نفسها قبل التعديل وبعده).
- ADR-0017 ما زال **Proposed**، ولم يُسجَّل اعتماد لأي وثيقة.
- حالات الاختبارات في `traceability.md` ما زالت **"مخطط"**، وM4 لم تبدأ.
- تقريرا التحقق المستقل لم يُعدَّلا.
- لم يُكتب كود ولا اختبار.

**ما يبقى مفتوحاً:** اعتماد المالك للحزمة وADR-0017، ومراجعة المختص الصناعي لدلالات المحاكاة، وكتابة الاختبارات الذهبية وتشغيلها على المحرك، وتنفيذ M4، وفحص سلوك Excel وتقييم أداة التشفير وفحص التراخيص.

---

## تحديث 2026-11-17 (ج): تنظيف التوثيق بعد مراجعة الحزمة 0.3

**المصدر:** `docs/reviews/industrial_digital_twin_review_v0_3.md` (مراجعة ChatGPT لثمانية ملفات من الحزمة).

**حكم المراجعة:** التحديث صحيح في جوهره، ولا تعارض جديد يغيّر نتائج التحقق الحسابي. والمطلوب تنظيف التوثيق ومسارات الملفات فقط.

| ملاحظة المراجعة | ما فُعل |
|---|---|
| **P1: الأرشيف المرفوع جزئي** (ثمانية ملفات) | أُعيد تسليم مجلد `docs` **كاملاً** ببنيته، مع `docs/README.md` فهرساً له، وأرشيف مضغوط واحد |
| **P2: عبارة "بانتظار مراجعة ChatGPT" قديمة** | استُبدلت وقتها بتسجيل مراجعة الاتساق الوثائقي (2026-11-17) على الأرشيف الجزئي المكوَّن من ثمانية ملفات، مع النص الصريح أنها **ليست اعتماداً من المالك ولا تحققاً صناعياً**. وقد حُدِّثت صياغتها لاحقاً في التحديث (د) بعد مراجعة الحزمة الكاملة (`simulation-semantics.md` وADR-0017) |
| **P2: مسارا تقريري التحقق** | وُحِّدا حرفياً على `docs/verification/independent-verification-G1-G6-G7.md` و`docs/verification/independent-verification-G2-G5.md` في كل الوثائق، والملفان موجودان فعلاً في ذلك المسار |
| **P2: تاريخ فهرس القرارات** | حُدِّث إلى 2026-11-17. وأُضيف "آخر تحديث: 2026-11-17" للملفات المعدَّلة اليوم بدل تغيير تاريخ إصدارها |
| **فحص الروابط** | فُحصت كل إحالات `.md` في مجلد الوثائق. المكسور كان: تقريرا التحقق (مسار غير موحد)، وملفات مراجعات ChatGPT (خارج المجلد، فنُسخت إلى `docs/reviews/`)، وطلب التحقق (نُقل إلى `docs/verification/`)، و`dependencies.md` (**مخطط ولم يُنشأ بعد**، وُضِّح ذلك في ADR-0013 ودليل النسخ) |

**ما لم يُمس (حسب التعليمات):**
- قيم الأمثلة الذهبية وجداول التتبع ودلالات المحاكاة: **لم تتغير** (فُحص بتجزئة نص القسم 8 قبل التعديل وبعده).
- ADR-0017 ما زال **Proposed**.
- حالات الاختبارات في `traceability.md` ما زالت **"مخطط"**، ولم يُذكر أن M4 بدأت.

---

## تحديث 2026-11-17 (ب): إغلاق التحقق المستقل من الأمثلة الذهبية

**المصدر:** `docs/verification/independent-verification-G2-G5.md` (تقرير ChatGPT)، مع التقرير السابق `docs/verification/independent-verification-G1-G6-G7.md`.

| المثال | الحكم |
|---|---|
| G1 وG6 (وحالتها القصيرة) وG7 | PASS (تقرير سابق) |
| G2 | PASS |
| G3a وG3b وG3c | PASS |
| G4 | PASS |
| G5 | PASS |

**النتيجة:** **شرط التحقق المستقل من قيم الأمثلة G1 إلى G7 اكتمل.** لم يُعثر على أي اختلاف في القيم أو جداول التتبع (ومنها التي ولّدتُها لـ G2 وG3 وG4 وG5 من الحساب المؤقت).

**ما حُدِّث:** حالة التحقق في `simulation-semantics.md` وADR-0017 وFR-SIM-01 ومصفوفة التتبع وفهرس الـ ADR وصف M4 في `architecture.md`. وأُغلق طلب التحقق `docs/verification/claude-request-verify-G2-G5.md`.

**ما لا يغلقه التقرير (يبقى معلقاً):**
- اختبارات المحرك لم تُكتب ولم تُشغَّل، والمصفوفة ما زالت "مخطط". M4 لم تبدأ.
- مراجعة مختص صناعي لدلالات المحاكاة (`simulation-semantics.md` §9) قبل أي ادعاء.
- اعتماد المالك لـ ADR-0017 والوثيقة (حالتهما Proposed).
- صلاحية النموذج خارج الطوبولوجيا المحدودة (تفرع، دفعات، تباين، أعطال عشوائية).
- ChatGPT مستقل عن اشتقاقي لا عن المشروع، وعمل بالتتبع اليدوي.

---

## تحديث 2026-11-17: تسجيل التحقق المستقل من الأمثلة الذهبية

**المصدر:** `docs/verification/independent-verification-G1-G6-G7.md` (تقرير ChatGPT).

| البند | الحالة |
|---|---|
| G1 | **PASS** (الناتج، أزمنة التفريغ، حالات الآلات، المخزن ومتوسطه، WIP، حفظ الوحدات) |
| G6 وحالتها القصيرة H=35 | **PASS** |
| G7 | **PASS** |
| G2 وG3a وG3b وG3c وG4 وG5 | **لم يُتحقق منها بعد** |

**ما فُعل في الوثائق:** حُفظ التقرير في `docs/verification/`، وحُدِّثت حالة التحقق في `simulation-semantics.md` وADR-0017 وFR-SIM-01 ومصفوفة التتبع وفهرس الـ ADR، **وأُضيفت جداول تتبع** لـ G2 وG3a وG3b وG3c وG4 وG5 ليتحقق منها مراجع بالقلم.

**حدود:**
- التحقق حسابي لقيم الأمثلة وفق الدلالات المكتوبة. **ليس اختباراً للمحرك ولا تحققاً صناعياً** من ملاءمة الدلالات.
- المراجع (ChatGPT) مستقل عن اشتقاقي لا عن المشروع، وعمل بالتتبع اليدوي. ولا يغني ذلك عن مراجعة مختص صناعي للدلالات (`simulation-semantics.md` §9).
- شرط M4 **لا يُعدّ مغلقاً** إلا بعد التحقق من بقية الأمثلة (طلب التحقق في `docs/verification/claude-request-verify-G2-G5.md`).
- جداول التتبع المضافة لبقية الأمثلة ولّدتُها من الحساب المؤقت نفسه الذي لم يُختلف مع التحقق المستقل في G1 وG6 وG7، وهي بنفس الدلالات، لكنها لم تُراجَع بعد.

---

## الإصدار 0.3 (2026-11-16): معالجة مراجعة الإصدار 0.2

**الأساس:** `docs/reviews/industrial_digital_twin_review_v0_2.md` (مراجعة ChatGPT للحزمة 0.2).
**الحالة:** لم يُكتب أي كود، وكل الاختبارات في `traceability.md` ما زالت "مخطط".

### الملفات

**أُعيدت كتابتها:** `simulation-semantics.md` · `import-templates.md` · `industrial-constraints-and-assumptions.md` · `decisions/README.md` (أعمدة "المعتمد" و"المقترح")

**عُدِّلت:** `requirements.md` · `architecture.md` · `security-and-permissions.md` · `runbooks/backup-and-restore.md` · `traceability.md` · ADR-0006 وADR-0009 وADR-0011 وADR-0014 وADR-0016 وADR-0017 وADR-0018

### معالجة النقاط

| البند | ما فُعل | أين | الحالة |
|---|---|---|---|
| **P0 زمن الإنتاج المخطط:** التباس خصم التوقفات المخططة | فُصل `T_sched` (المجدول الخام) عن `T_plan = T_sched − PS`. التوقفات المخططة مطروحة منه أصلاً فلا تُخصم مرتين. وحُدِّد ما يكوّن `PS` للآلة وللخط | constraints §1، §2.1 (3) | تم |
| **P0 نوعا التغطية** | `production_coverage` و`downtime_coverage` مستقلان. رفع إنتاج وحده لا يعني "لا توقف". ملف توقفات فارغ معلَن يثبت ذلك | import-templates §2، ADR-0018 | تم |
| **P0 الصفوف المرفوضة في وضع "اقبل الصالح"** | تصبح التغطية `invalid_rejected_rows` تلقائياً ولا تصلح لـ Availability. تأكيد صريح منفصل لـ Factory Manager ينقلها إلى `confirmed_after_review` ويُسجَّل | import-templates §2، FR-ING-07 | تم (الخياران معاً) |
| **P0 ترتيب بداية النافذة عند لحظة متزامنة** | **تغيَّر الترتيب:** نهايات النوافذ ← بدايات النوافذ ← الإنجازات ← التسوية. الآلة Down ابتداءً من لحظة البداية، فلا تفرّغ ولا تبدأ. أُضيف G6 وG7 | simulation-semantics §5، §8، ADR-0017 | تم. G1 إلى G5 لم تتغير نتائجها |
| **P0 تحديد زمن سريان المعاملات** | `effective_from/to` بطابع زمني (التاريخ وحده `00:00` محلي، والنهاية حصرية). سجل إنتاج تعبر فترته لحظة تغيير المعامل: `PARAMETER_BOUNDARY_CROSSED` غير قابل للحساب، دون تقسيم ولا تخمين | import-templates §3.3، constraints §2.1 (12) | تم |
| **P1 OEE الخط ومنتجات متعددة** | **اخترتُ القيد المحافِظ:** منتج واحد في فترة التقرير للخط، وإلا `MULTI_PRODUCT_LINE`. بدل اختراع قاعدة تخصيص زمن. OEE الآلة متعدد المنتجات يبقى | constraints §3، ADR-0009 | تم. **يحتاج مراجعة مختص** |
| **P1 اكتمال الإنتاج** | فحص فتحات (آلة × فترة إنتاج مخطط) عند الحساب. الفتحة بلا سجل تُسرد ولا تُحتسب صفراً | import-templates §2، constraints §2.1 (13) | تم |
| **P1 قواعد التقويم** | ترتيب تطبيق وأولوية: الاستثناءات تغلب النمط، `extra_working` اتحاد، `non_working` بوقت وبلا وقت، `CALENDAR_CONFLICT`، التكرار، التوقفات المخططة المتداخلة والعابرة لمنتصف الليل | import-templates §3.4 | تم |
| **P1 حوكمة الإدارة** | Admin يعيّن أدوار المصانع ولنفسه بتسجيل مميز، وFactory Manager لا يدير العضويات، وحماية آخر Admin بمعاملة بقفل | security §2.1، FR-IAM-07 | تم. **بانتظار المالك (DEC-IAM-01)** |
| **P1 تقييم أداة النسخ** | قائمة فحص عملية (8 بنود) قبل أي ADR أداة، ولا يُعتمد FR-OPS-01/02 قبلها | runbook §11 | تم |
| **P1 المفتاح في ذاكرة الخادم** | لم أعد بحذف مضمون. وُثِّق تقليل التعرض، وأُضيف خيار التوليد والتأكيد في المتصفح بحيث لا يصل المفتاح الخاص إلى الخادم، مع حدّه | runbook §4، ADR-0011 | تم، **والخيار يتبع الأداة** |
| **P1 توحيد الدقة** | قاعدة واحدة: حساب عشري دقيق، والمرفوض لا يُقرَّب، `PRECISION_EXCEEDED`، حد أدنى 1 ميلي ثانية | import-templates §1، constraints §2.3 | تم |
| **P1 حالات الأمثلة** | أُضيف لكل مثال: WIP عند الأفق (مخازن + آلات)، والحالة النهائية، ومستوى المخزن النهائي، وما بدأته S1 وفحص حفظ الوحدات | simulation-semantics §8 | تم |
| **P1 تقسيم M0** | **M0a** (الأساس والهوية والعزل) و**M0b** (النسخ والاستعادة والتدقيق الكامل). بوابة: لا بيانات عميل حقيقية قبل M0b | architecture §13، requirements §5 | تم |

### نقاط الاتساق

| البند | ما فُعل |
|---|---|
| فصل المبدأ المعتمد عن التفصيل المقترح | عمودان في فهرس الـ ADR، وسطران في ADR-0006 وADR-0009 وADR-0011 وADR-0016. موافقة المالك على المبدأ لا تُحمَّل على كل تفصيل |
| **التحقق المستقل من الأمثلة الذهبية** | صار **شرطاً لبدء M4**. أضفتُ جداول تتبع (G1 وG6 وG7) ليتحقق منها مراجع بالقلم. وأقرّ أنني الكاتب والمحقق الوحيد حتى الآن |
| مرجع زمن النوافذ | المحرك لا يرى UTC ولا التقويم. النوافذ والأفق إزاحات ms على ساعة الإنتاج، والتحويل في طبقة التطبيق |
| نموذج التغطية | `data_type` و`state` و`confirmed_by` في كيان `coverage` |
| قيد `source_kind` | CHECK يسمح بـ `imported_historical` و`synthetic` فقط في الـ MVP، والمحجوزتان تُرفضان تقنياً |
| مرحلة اختبارات الطابور | الطابور يُبنى في M2 (أول مستهلك الاستيراد)، واتساقاً مع مصفوفة التتبع |
| قاعدة بيانات الاستعادة | الأمر ينشئ قاعدة جديدة بحساب إدارة يقدمه المشغّل، ويرفض الموجود، وتُعاد استخدام أدوار الخادم (PostgreSQL أدوارها على مستوى الخادم) |

### ما أضفتُه ويحتاج انتباهك

| الإضافة | السبب |
|---|---|
| السماح لـ Admin بتعيين نفسه دور مصنع | لازم لتثبيت بشخص واحد. وأقررتُ صراحة أن "عدم الوصول الضمني" فصل قائم على **الشفافية لا المنع**؛ المنع الفعلي يحتاج Dual Control خارج الـ MVP |
| `M0b` كبوابة أمان | يتيح رؤية منتج أبكر دون السماح ببيانات عملاء قبل النسخ والاستعادة |
| فحص فتحات الإنتاج عند الحساب | بدونه "تغطية الإنتاج" إعلان بلا تحقق |

### ما يحتاج قراراً منك

| المعرّف | البند | متى | توصيتي |
|---|---|---|---|
| DEC-IAM-01 | المصفوفة وحوكمة الإدارة | قبل نهاية M0a | اعتماد المقترح مع قبول فصل الشفافية |
| DEC-DEP-01 | محلي دون إنترنت دائم أم Air-gapped | قبل M0a | الأول مع حزمة تحديث غير متصلة |
| DEC-SEC-02 | الاحتفاظ بالتدقيق | قبل نهاية M0b | 24 شهراً قابلة للضبط |
| DEC-UX-01 | الأجهزة | قبل M1 | مكتبي أولاً مع تجاوب |
| DEC-OPS-03 | تكرار النسخ والاحتفاظ ومكانها | قبل M6 | يومي، و7/4/3، ووسط منفصل، وربع سنوي |

### حدود هذه الجولة

- لا كود، ولا اختبار مشغَّل.
- **قيم الأمثلة الذهبية لم يتحقق منها طرف مستقل.** أعدتُ كتابة الحساب المؤقت بالترتيب الجديد فجاءت G1 إلى G5 كما كانت، وG6 وG7 جديدتان. هذا يطابق اشتقاقي اليدوي فقط.
- أعمدة القوالب وقواعد التقويم لم تُجرَّب على بيانات مصنع.
- لم أتحقق من أي أداة تشفير أو مكتبة متصفح، ولا من سلوك Excel.
- القيم العددية للجلسات والتقييد والاحتفاظ مقترحات قابلة للضبط.

---

# من 0.1 إلى 0.2

**التاريخ:** 2026-11-16
**الأساس:** `docs/reviews/industrial_digital_twin_document_review.md` (مراجعة ChatGPT للحزمة 0.1).
**الحالة:** لم يُكتب أي كود. كل الاختبارات في `traceability.md` ما زالت "مخطط".

---

## 1. الملفات

**جديدة:** `simulation-semantics.md` · `import-templates.md` · `security-and-permissions.md` · `runbooks/backup-and-restore.md` · `changelog.md` · `decisions/ADR-0017-simulation-semantics.md` · `decisions/ADR-0018-declared-data-coverage.md`

**أُعيدت كتابتها:** `requirements.md` · `industrial-constraints-and-assumptions.md` · `traceability.md` · `decisions/README.md` (أصبح فهرساً وسجل قرارات)

**عُدِّلت:** `architecture.md` · ADR-0002 وADR-0003 وADR-0006 وADR-0009 وADR-0010 وADR-0011 وADR-0012 وADR-0014 وADR-0015 وADR-0016

---

## 2. معالجة نقاط المراجعة

### P0 (حاجبة)

| البند | ما فُعل | أين | الحالة |
|---|---|---|---|
| P0-1 قوالب الاستيراد | ملحق بأسماء الملفات الأربعة وأعمدتها وأنواعها ومفاتيحها وقواعد التحقق ورموز الأخطاء، وسياسة CSV/Excel، ومطابقة الأكواد، والتكرار والتعارض | `import-templates.md`، FR-ING-01 | تم. **الأعمدة من تصميمنا وتحتاج تجربة على بيانات مصنع** |
| P0-2 دلالات المحاكاة | قرارات للأسئلة العشرة، وترتيب الأحداث، ونوافذ التوقف، وساعة الإنتاج، وخمسة أمثلة ذهبية بقيم متوقعة | `simulation-semantics.md`، ADR-0017 | تم. **يحتاج مراجعة مختص صناعي** |
| P0-3 حالات حدود OEE | 11 قاعدة حدود، تعريف جودة البيانات، سياسة التقريب والوحدات، وإعلان التغطية لتمييز "لا توقف" من "مجهول" | `industrial-constraints-and-assumptions.md` §2، ADR-0018 | تم |
| P0-4 دليل النسخ والاستعادة | دليل كامل: النطاق، اتساق اللقطة، تدفق المفتاح وتأكيده، إغلاق الصفحة، الاستعادة على خادم بديل، التدوير، واختبارات الفشل | `runbooks/backup-and-restore.md` | تم. **FR-OPS-01/02 تبقى مشروطة بقرار الأداة** |
| P0-5 تعريف القراءة فقط | اعتماد صياغتك حرفياً في المتطلبات والمعمارية وADR-0016 والقيود الصناعية | عدة ملفات | تم |

### P1

| البند | ما فُعل | الحالة |
|---|---|---|
| P1-1 الآلات المتوازية | شرط الأهلية (وجود `ct` ساري)، وسياسة `shared_queue` الوحيدة المدعومة، ووسم "تقدير نظري"، واختبارات لآلات غير متطابقة وغير مؤهلة، والمثال G5 | تم (ADR-0009) |
| P1-2 ترميز المحاكاة | `source_kind` لجداول القياسات فقط، و`result_kind` مستقل لجداول النتائج، ولا `simulated` في `source_kind` | تم (ADR-0006) |
| P1-3 بيانات التدفق الفعلية | **اخترت** إخراج تحليل WIP والانسداد والتجويع الفعلي من الـ MVP وجعله محاكاة فقط، بدل إضافة قالب خامس | تم. وإن أردت قالباً اختيارياً فهو قرار لاحق |
| P1-4 مصفوفة الصلاحيات | مصفوفة دور × إجراء × نطاق (16 إجراءً) | **مقترحة، بانتظار المالك (DEC-IAM-01)** |
| P1-5 الجلسات | `Secure` و`SameSite=Strict` و`__Host-`، تدوير المعرّف، بصمة الرمز، إبطال، قيم الخمول والمدة، رمز إعداد لمرة واحدة، منع سباق المسؤول الأول، استعادة المسؤول | تم كقيم افتراضية مقترحة قابلة للضبط |
| P1-6 التدقيق | قائمة أحداث، وحقول، وما يُحجب، واحتفاظ بتقسيم شهري | **المدة بانتظار المالك (DEC-SEC-02)** |
| P1-7 حسابات قاعدة البيانات | خمسة حسابات بصلاحياتها، واختبارات عزل تشمل المهام والتقارير والتصدير | تم (`security-and-permissions.md` §3، §7) |
| P1-8 العامل القديم | `lease_token` (Fencing) على كل كتابة، واختبار السيناريو | تم (ADR-0002، `architecture.md` §9) |
| P1-9 التصدير الآمن | قواعد تتجاوز أول حرف، وحالات اختبار، والحماية في طبقة التصدير وحدها | تم. **سلوك Excel الفعلي لم يُختبر** |
| P1-10 الأجهزة | افتراض مبدئي: مكتبي أولاً مع تجاوب لأجهزة لوحية، واختبار لوحة المخطط على الدقتين قبل M1 | تم كافتراض، **والقرار بانتظار المالك (DEC-UX-01)** |

### الاتساق والتحرير

| البند | ما فُعل |
|---|---|
| 1 إحالة E1 | استُبدلت بإحالة إلى `import-templates.md` |
| 2 معرّفات القرارات | معرّفات `DEC-*` موحدة في `decisions/README.md` تحل محل D1 وD-1 وQ10 وغيرها |
| 3 رموز الصيغ | `T_plan,m` و`T_plan,line` و`ct_{m,p}` و`R_{s,p}`، وفُصل رمز المنتج `p` عن الزمن |
| 4 فئات المتطلبات | عمود "الفئة": أساسي / مشروط بالبيانات / مشروط بالمحرك / مشروط بقرار أداة |
| 5 Offline مقابل Air-gapped | عبارتان معرّفتان وموحدتان في كل الملفات |
| 6 محطات مقابل آلات | الصيغة: "خط من 6 إلى 8 محطات، وبعض المحطات فيها آلات متوازية" |
| 7 تجزئة لا تشفير | صُحّح وصف Argon2id في المتطلبات وADR-0012 والوثيقة الأمنية |
| 8 توقيت المؤجل | أُعيدت صياغة مواعيد إعادة النظر بحسب الحاجة لا السحابة فقط |

### ملاحظات المعمارية

| الملاحظة | الأثر |
|---|---|
| البصمة على JSON قياسي وإصدار مخطط اللقطة وقراءة القديم | ADR-0003 |
| ألا تكون المكتبة الرسومية شرطاً لصحة النموذج | `architecture.md` §7، FR-MOD-08 |
| مراقبة TimescaleDB بقياسات | `requirements.md` §5 |
| JSONB دون ترك حقول المحرك بلا أنواع | ADR-0004 (قائم) |
| SimPy: الدلالات والاختبارات الذهبية قبل التثبيت | M4 يبدأ بالاختبارات الذهبية، وتثبيت SimPy ما زال مشروطاً بالفحص (ADR-0013) |

---

## 3. ما أضفتُه ولم يطلبه التقرير صراحة

| الإضافة | السبب |
|---|---|
| **مفتاح الاسترداد هو المفتاح الخاص لزوج مفاتيح، والخادم يحتفظ بالعام فقط** | كتابة الدليل كشفت أنه بدون هذا لا يمكن للخادم أن يشفّر النسخ الدورية دون تخزين المفتاح، فيتناقض مع Q12. وبناءً عليه **استُبعد restic مبدئياً** من مرشحات الأداة (ADR-0011) |
| إلغاء دفعة الاستيراد منطقياً (FR-ING-06) | دفعة خاطئة تلوث المؤشرات دائماً بدونه، والاستيراد المتكرر يمنع إعادة رفع ملف مصحَّح |
| رمز إعداد لمرة واحدة للمعالج الأول | يمنع أي طرف على الشبكة من المطالبة بحساب المسؤول الأول |
| Admin بلا وصول ضمني للبيانات، والاستعادة والترقية من الخادم لا الويب | تقليل أثر جلسة مسؤول مخترقة. **يحتاج موافقتك ضمن DEC-IAM-01** |
| `app_maintenance` وتقسيم التدقيق شهرياً | لتحقيق الاحتفاظ المحدود دون منح حساب التطبيق صلاحية الحذف |
| تبسيط ساعة الإنتاج (تجميد الآلات عبر الفجوات)، وسعة مخزن ≥ 1، وبداية باردة بلا إحماء | لإبقاء المحرك الأول قابلاً للتحقق. **قيود معلنة تحتاج مراجعة مختص** |

---

## 4. ما يحتاج قراراً منك

| المعرّف | البند | متى | توصيتي |
|---|---|---|---|
| DEC-IAM-01 | مصفوفة الصلاحيات والأدوار | قبل نهاية M0 | اعتماد المقترحة |
| DEC-SEC-02 | مدة الاحتفاظ بالتدقيق | قبل نهاية M0 | 24 شهراً قابلة للضبط |
| DEC-DEP-01 | تشغيل محلي دون إنترنت دائم أم Air-gapped | قبل M0 | الأول، مع حزمة تحديث غير متصلة |
| DEC-UX-01 | الأجهزة | قبل M1 | مكتبي أولاً مع تجاوب |
| DEC-OPS-03 | تكرار النسخ والاحتفاظ ومكانها واختبار الاستعادة الدوري | قبل M6 | يومي، و7/4/3، ووسط منفصل، وربع سنوي |

---

## 5. حدود هذه الجولة

- لا كود، ولا اختبار مشغَّل. مصفوفة التتبع كلها "مخطط".
- قيم الأمثلة الذهبية اشتُقت يدوياً ثم قورنت بحساب مؤقت مستقل **خارج المشروع**. هذا فحص لاتساق اشتقاقي مع الدلالات التي كتبتها، لا إثبات أن الدلالات تطابق مصنعاً حقيقياً.
- أعمدة قوالب الاستيراد لم تُجرَّب على بيانات مصنع.
- لم أتحقق من سلوك Excel مع حقن الصيغ، ولا من أي إصدار أو ترخيص (SimPy وReact Flow وأداة التشفير وغيرها).
- القيم العددية للجلسات والتقييد والاحتفاظ مقترحات قابلة للضبط.
- ما زال تاريخ ملفات 0.1 مختوماً بـ 2026-11-15.
- لم يُجرَ بحث سوقي.
