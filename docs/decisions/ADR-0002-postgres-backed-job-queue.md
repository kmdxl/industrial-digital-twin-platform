# ADR-0002: طابور مهام على PostgreSQL

**الحالة:** **Accepted by Project Owner (2026-12-22)**؛ نُفذ الأساس واُختبر في Run #292.  
**التاريخ الأصلي:** 2026-11-15 · **آخر تحديث:** 2026-12-22  
**المتطلبات:** FR-ING-05، FR-SIM-04، الاعتمادية في القسم 5 من المتطلبات

## السياق

الاستيراد والمحاكاة مهام خلفية، لكن إضافة Redis تزيد خدمة وتعقيداً في كل تثبيت On-premise/Offline-capable. يتضمن النشر الحالي PostgreSQL 18 وخدمة Worker قائمة؛ لذلك يكون الطابور الداخلي على قاعدة البيانات أقل اعتماداً خارجياً، ما دام يثبت سلوك التنافس وإعادة المحاولة وFencing.

## القرار المعتمد

تنفيذ طابور مخصص صغير على PostgreSQL، دون Redis أو مكتبة طابور خارجية، وفق العقد التالي:

- جدول `jobs` بنطاق إلزامي `organization_id` و`factory_id`، وأنواع مهام مسموحة بقائمة ثابتة، وpayload JSON محدود ومتحقق، والحالات `queued/running/succeeded/failed/cancelled`.
- التقاط ذري لمهمة واحدة عبر `SELECT ... FOR UPDATE SKIP LOCKED`، وفق `run_after`، مع lease وheartbeat وحد محاولات وbackoff.
- إصدار `lease_token` جديد في كل claim. كل انتقال حالة أو نتيجة نهائية مشروط بالرمز الحالي وبصلاحية lease.
- حماية كتابة handler نفسها عبر `lock_current_job_lease()`: تقفل صف المهمة وتتحقق من lease داخل معاملة كتابة مجال الأعمال نفسها، ويجب إبقاء القفل حتى commit/rollback.
- Idempotency عبر handler ومفتاح تفرّد scoped؛ إعادة استخدام المفتاح مع تعريف مختلف ترفض. Idempotency لا تحل محل Fencing.
- Registry صريح للـ handlers؛ لا تنفذ أسماء دوال أو import paths يرسلها العميل. payload لا يحمل أسراراً أو محتوى ملفات أو مسارات filesystem.
- Worker الحالي يستخدم `app_runtime` فقط. امتيازات `jobs`: التطبيق SELECT/INSERT/UPDATE بلا DELETE أو TRUNCATE، و`app_backup` SELECT فقط، ولا امتيازات لـ PUBLIC أو `app_maintenance`.
- الإلغاء في هذا الأساس مسموح للمهام `queued` فقط. لا تعلن مهمة `running` ملغاة ما لم يُنفذ بروتوكول إيقاف تعاوني آمن في handler لاحق.

**حدود أنواع المهام في الأساس:** `synthetic.generate` و`ingestion.validate` و`ingestion.commit` محجوزة في allowlist، لكن لم تُسجل handlers أعمال بعد. لا توجد واجهات استيراد أو توليد بيانات مفعلة بهذا القرار وحده.

## البدائل

- **Celery + Redis:** يضيف خدمة واعتمادية تشغيلية لا تبررها متطلبات MVP الحالية.
- **RQ/Arq:** تعتمدان Redis أيضاً.
- **مكتبة طابور PostgreSQL خارجية:** لم تُضف؛ التنفيذ المخصص يغطي العقد الحالي دون dependency إنتاجية إضافية.

## الأدلة

Run #292 على commit `6e1dfa353e8ea38a136dfd2f1d3e51a35ad765ce` نجح في الوظائف الأربع:

- 168 اختبار Python، مع نجاح Ruff وفحوص FastAPI الأمنية وتدقيقات PyPA/OSV.
- 21 اختبار PostgreSQL عبر تكامل الطابور والتقويم، مع نجاح Migration 0010 على PostgreSQL 18. تغطي اختبارات الطابور التنافس بين عاملين على مهمة واحدة، وتوزيع 24 مهمة على 6 عمال، وتفرّد enqueue المتزامن، واستعادة lease منتهية، ومنع العامل القديم، وإعادة المحاولة، ونطاق المصنع وصلاحيات الأدوار.
- 15 اختبار Node.
- Compose: بناء الخدمات، HTTPS/readiness والعزل، وتصدير/إزالة/إعادة تحميل/تثبيت صور Offline، وتوليد SBOM وفحص Grype ورفع التقارير.

روابط الأدلة:
- [Run #292](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51086156326)
- [Implementation commit](https://github.com/kmdxl/industrial-digital-twin-platform/commit/6e1dfa353e8ea38a136dfd2f1d3e51a35ad765ce)

## إعادة تحقق لاحقة (Run #293)

[Run #293](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/51089644463) على commit `1ae77d1035a611050b99eed9cea0a5e9135bb8b3` أعاد التحقق من الوظائف الأربع بعد توسيع الاختبارات: 170 Python، و21 PostgreSQL، و15 Node. أضاف الاختبار إثباتاً لكتابة بيانات handler داخل معاملة تقفل lease الحالية، واختبارات إيقاف Worker عند `SIGTERM` و`SIGINT`. نجحت Ruff وPyPA/OSV وCompose وoffline image install وSBOM/Grype أيضاً.

Artifacts Run #293: SBOM `17560945402`، وتقارير Grype `17560423044`. ظلت نتائج Grype report-only ولم تُعامل كإثبات لقابلية الاستغلال أو انعدام الثغرات.

## النتائج والحدود المتبقية

- لا حاجة إلى Redis أو خدمة إضافية؛ يبقى Worker ضمن Compose الحالي.
- اختبار التنافس الموثق هو اختبار تكامل محدود (24 مهمة/6 عمال)، وليس اختبار حمل مستدام أو تحديد throughput/SLO إنتاجي. يُقاس الأداء عند إعداد خط أساس الأداء؛ لا تُدّعى سعة إنتاجية غير مقاسة.
- لا تزال handlers فارغة؛ ولا تُعتبر M2-C أو M2-D أو M2-E أو M2-F منفذة.
- قرار الطابور لا يفتح بوابة بيانات العملاء الحقيقية. تظل بيانات `imported_historical` محجوبة حتى استيفاء شروط M0b وقبولها.
- قبول ADR-0002 لا يعتمد التفاصيل التنفيذية المقترحة في ADR-0006 ولا ADR-0018.

## الحماية من العامل القديم (Fencing)

العامل الذي انتهت ملكية lease الخاصة به لا يستطيع تمديد النبض أو حفظ النتيجة أو تغيير الحالة برمزه القديم. واختبار PostgreSQL يثبت أن محاولة العامل الأول بعد takeover تؤثر في صفر صفوف، بينما يستطيع العامل الثاني إتمام المهمة. أما أي كتابة لبيانات أعمال داخل handler فيجب أن تسبقها `lock_current_job_lease()` ضمن المعاملة نفسها؛ لا يكفي فحص token منفصل قبل الكتابة.
