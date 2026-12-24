# فهرس حزمة الوثائق: Industrial Digital Twin Platform

**الإصدار:** 0.5 · **آخر تحديث:** 2026-11-24
**الحالة:** خط الأساس الوثائقي v0.5 معتمد من المالك؛ `M0a = In Progress` بموجب التفويض الصريح بتاريخ 2026-11-23. آخر تشغيل محلي: 34 ناجحاً واختبار PostgreSQL واحد متخطى؛ القبول النهائي لم يتحقق بعد. التفاصيل في `PROJECT_STATE.md` وتقرير تنفيذ M0a.

## حالة المشروع ومراجعة الاستلام

| الملف | الغرض |
|---|---|
| [PROJECT_STATE.md](PROJECT_STATE.md) | الحالة المرجعية الحالية والقرارات والبوابات والخطوة التالية |
| [reviews/industrial-digital-twin-intake-review-2026-11-23.md](reviews/industrial-digital-twin-intake-review-2026-11-23.md) | تقرير استلام الحزمة ومراجعة جاهزية M0a |

## الوثائق الرئيسية

| الملف | الغرض |
|---|---|
| [requirements.md](requirements.md) | المتطلبات الوظيفية وغير الوظيفية ومعايير القبول والبنود المفتوحة |
| [architecture.md](architecture.md) | المعمارية والوحدات وعقود المحركات ونموذج البيانات والمراحل |
| [simulation-semantics.md](simulation-semantics.md) | دلالات المحاكاة والأمثلة الذهبية G1 إلى G7 |
| [import-templates.md](import-templates.md) | قوالب الاستيراد وقواعد التحقق والتغطية والتقويم |
| [industrial-constraints-and-assumptions.md](industrial-constraints-and-assumptions.md) | تعريفات المؤشرات وقواعد الحدود وحدود ما يجوز قوله |
| [security-and-permissions.md](security-and-permissions.md) | مصفوفة الصلاحيات وحسابات قاعدة البيانات والجلسات والتدقيق |
| [traceability.md](traceability.md) | ربط المتطلبات بمعايير القبول والأدلة الفعلية وحالات التحقق الجزئية |
| [changelog.md](changelog.md) | سجل التغييرات وما أُغلق وما بقي مفتوحاً |
| [dependencies.md](dependencies.md) | سجل الاعتماديات والإصدارات والتراخيص وحالة التحقق |
| [reviews/M0a-implementation-report-2026-11-23.md](reviews/M0a-implementation-report-2026-11-23.md) | تقرير التنفيذ الأولي واختبارات M0a بتاريخ 23 نوفمبر |
| [reviews/M0a-independent-engineering-review-2026-11-24.md](reviews/M0a-independent-engineering-review-2026-11-24.md) | مراجعة مستقلة ومصفوفة تنفيذ/اختبار/تحقق وموانع قبول M0a |

## التشغيل والقرارات

| المسار | المحتوى |
|---|---|
| [runbooks/backup-and-restore.md](runbooks/backup-and-restore.md) | دليل النسخ الاحتياطي والاستعادة وتقييم الأداة |
| [decisions/README.md](decisions/README.md) | فهرس الـ ADR (0001 إلى 0018) وسجل القرارات `DEC-*` |
| `decisions/ADR-*.md` | ثمانية عشر قراراً معمارياً بحالاتها |

## سجلات التحقق والمراجعة

(المسارات من جذر المستودع)

| المسار | المحتوى |
|---|---|
| `docs/verification/independent-verification-G1-G6-G7.md` | تقرير ChatGPT: تحقق حسابي مستقل (PASS) |
| `docs/verification/independent-verification-G2-G5.md` | تقرير ChatGPT: تحقق حسابي مستقل (PASS) |
| `docs/verification/claude-request-verify-G2-G5.md` | طلب التحقق الذي أُرسل إلى ChatGPT |
| `docs/reviews/industrial_digital_twin_document_review.md` | مراجعة ChatGPT للحزمة 0.1 |
| `docs/reviews/industrial_digital_twin_review_v0_2.md` | مراجعة ChatGPT للحزمة 0.2 |
| `docs/reviews/industrial_digital_twin_review_v0_3.md` | مراجعة ChatGPT للحزمة 0.3 (ثمانية ملفات) |
| `docs/reviews/simulation_semantics_owner_decisions_and_claude_instructions.md` | ملف قرارات دلالات المحاكاة (2026-11-17): سلطة القرار والتعليمات. مصدر التفويض كما ورد فيه |

## ملفات مخططة لم تُنشأ بعد (عمداً)

- `data-model.md` و`api.md` و`testing.md` و`roadmap.md`: لا تُنشأ قبل وجود محتوى فعلي. المحتوى الحالي ذو الصلة في `architecture.md` و`traceability.md`.
- `dependencies.md` أُنشئ كجرد أولي للإصدارات والتراخيص وحدود التحقق؛ لا يزال `ADR-0013` مقترحاً، ولم يكتمل فحص الثغرات أو أثر LGPL لتوزيع Psycopg.

## حدود حالة التنفيذ

لا تتضمن هذه الوثائق ادعاء قبول M0a. راجع المراجعة المستقلة بتاريخ 2026-11-24 لنتائج فحص الخدمات والاختبارات وحدود Git/CI وOffline والتبعيات. يجب الرجوع إلى تقرير M0a لمعرفة الفحوص المنفذة فعلياً والاختبارات غير الممكنة بسبب غياب PostgreSQL/Docker في بيئة التنفيذ الحالية. مراجعة المختص الصناعي لدلالات المحاكاة ما زالت معلقة، وقرارات M0b لا تزال مؤجلة.
