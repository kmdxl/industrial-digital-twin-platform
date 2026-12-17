# مراجعة معالجة صورة Nginx/Alpine وإعادة الفحص الأمني للصور الخمس

**التاريخ:** 2026-12-17  
**الفرع:** `fix/m0a-nginx-alpine-security`  
**الـ commit:** `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba`  
**CI:** [GitHub Actions Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374)  
**الحالة:** معالجة Nginx/Alpine متحققة في CI؛ M0a ما زالت In Progress وADR-0013 Proposed.

## 1. النطاق والقرار

توثق هذه المراجعة الجولة الثالثة لمعالجة صور النشر بعد Backend وPostgreSQL. الهدف كان تحديث حزم Alpine المستهدفة في صورة Nginx دون تغيير Nginx أو الخروج من Alpine 3.24، مع الحفاظ على إعدادات proxy ومسار التصدير وإعادة التثبيت Offline.

لم تُغيّر صورة Backend أو PostgreSQL في هذه الجولة، ولم تُضف ignore rules، ولم تُفعّل بوابة CVE حاظرة.

## 2. صورة Nginx المشتقة

### التنفيذ

- أضيف `deploy/nginx.Dockerfile` لبناء الصورة المحلية `idtp-nginx:1.30-alpine-security1`.
- صورة الأساس: `nginx:1.30-alpine@sha256:83cc137be6094da4a311e2882a048eb15d463ff06250f4c05dd611d27468bdce`، وهو Multi-platform Index Digest.
- يحافظ Dockerfile على Nginx 1.30.9 وAlpine 3.24.x، ويفشل البناء إذا لم تتحقق الشروط.
- استخدم `apk add --no-cache --upgrade` للحزم المستهدفة فقط، مع فحوص حد أدنى عبر `apk version -t`:
  | الحزمة | الحد الأدنى | الإصدار المسجل في SBOM Run #99 |
  |---|---:|---:|
  | `busybox` | `1.37.0-r34` | `1.37.0-r35` |
  | `busybox-binsh` | `1.37.0-r34` | `1.37.0-r35` |
  | `zlib` | `1.4-r0` | `1.4-r0` |
  | `ssl_client` | لم يُطلب تحديثه صراحةً | `1.37.0-r35` بعد حل التبعيات |
- بقي Nginx على `1.30.9-r1` وAlpine على `3.24.4-r0`. اختبر البناء أيضاً `nginx -t`.
- تغيّر تعريف Compose في خدمة `proxy` فقط. بقيت المنافذ، وmounts، واعتمادية API الصحية، وread-only وtmpfs وno-new-privileges والشبكتان كما كانت.
- عُدّل `scripts/export-offline-images.sh` ليسحب صورة الأساس المثبتة بالـdigest، ويبني الصور المحلية، ويتحقق من وجود صورة Nginx المشتقة في `images.txt` قبل حفظ bundle.

## 3. تحقق CI الفعلي

اكتمل [Run #99](https://github.com/kmdxl/industrial-digital-twin-platform/actions/runs/50104766374) على commit `bf0aa013f8d64d99a682c40c4aae6c5f169c02ba` بنتيجة **Success** للوظائف الثلاث:

- `python-quality-security`
- `postgres-integration`
- `compose-smoke`

أثبتت وظيفة Compose فعلياً:
- نجاح التحقق من إعداد Compose.
- نجاح بناء وتشغيل الخدمات والصورة المشتقة.
- نجاح فحص نشر HTTPS وعزل الشبكات.
- نجاح HTTPS readiness والصفحة الرئيسية HTTP 200 وتهيئة أول Admin HTTP 201.
- نجاح تصدير الصور الخمس وإزالة مراجعها من Docker daemon ثم إعادة تحميلها من TAR.
- نجاح إعادة تشغيل Compose باستخدام `--pull never --no-build`، ثم فحوص readiness وإعداد Admin.
- نجاح توليد ملفات SPDX وSyft JSON وفحص Grype ورفع التقارير.

هذا تحقق على GitHub-hosted runner. لا يحل محل اختبار تثبيت نهائي على مضيف العميل المستهدف مع فصل الشبكة مادياً.

## 4. مقارنة Nginx قبل وبعد

| المؤشر | Run #97 baseline | Run #99 |
|---|---:|---:|
| المطابقات الخام | 13 | 3 |
| CVE IDs الفريدة | 5 | 1 |
| Raw Critical matches | 1 | 0 |
| Raw High matches | 9 | 0 |
| Raw Medium matches | 3 | 3 |

اختفت من صورة Nginx بعد تحديث الحزم:
- CVE-2026-4738 (Critical)، المطابقة المتعلقة بـzlib.
- CVE-2026-140044 (High).
- CVE-2026-38753 (High).
- CVE-2026-38754 (High).

### النتيجة المتبقية

- **CVE-2025-60876 — Medium**.
- ظهرت ثلاث مطابقات للحزم `busybox` و`busybox-binsh` و`ssl_client`، وكلها بالإصدار `1.37.0-r35`.
- تقرير Grype يضع `fix.versions` فارغة ولا يسجل حالة إصلاح معروفة. لذلك لا تُعد هذه CVE معالجة، ولم تُضف لها ignore rule.
- يلزم إجراء مراجعة applicability/reachability منفصلة قبل أي قرار قبول أو استثناء. Grype وحده لا يثبت أن المسار المصاب قابل للوصول تشغيلياً.

## 5. مقارنة الصور الخمس

| المؤشر | Run #96 | Run #99 |
|---|---:|---:|
| المطابقات الخام | 1,302 | 1,292 |
| CVE IDs الفريدة | 213 | 209 |
| package/CVE/version findings الفريدة | 579 | 569 |
| Critical فريدة | 6 | 5 |
| High فريدة | 44 | 41 |
| Medium فريدة | 85 | 85 |
| Low فريدة | 18 | 18 |
| Negligible فريدة | 60 | 60 |

انخفضت النتائج بمقدار 10 مطابقة خام و4 CVE IDs فريدة و10 package/CVE/version findings. لا يعني ذلك زوال المخاطر الأخرى.

في Run #99:
- عدد صور النشر المفحوصة: 5.
- CPE fallback matches: 30، مع 57 ملاحظة تفصيلية من نوع `cpe-match`.
- ignored matches: صفر.
- Go-module advisories: صفر.
- Grype v0.122.1 وقاعدة v6.1.11؛ قاعدة البيانات `valid=true`.
- سياسة الفحص: Report-only؛ لا توجد عتبة شدة تُفشل CI بسبب CVE.

بقيت خمس CVEs فريدة مصنفة Critical في المجموعة. يحتوي تقرير PostgreSQL على الخمس؛ وتظهر أربع منها أيضاً في صور Backend الثلاث لأن هذه الصور تشترك في قاعدة نظام واحدة. أما CVE-2026-6653 فتظهر في تقرير PostgreSQL فقط ضمن Run #99. يتطلب كل منها مراجعة انطباق ومسارات استخدام، ولا يثبت Grype وحده الوصول التشغيلي أو قابلية الاستغلال.

## 6. Artifacts والبصمات

- **SBOM artifact:** ID `17138314084`، الحجم `5,571,917` bytes، SHA-256 `0fb9368c0b7c3173c6bba9c8fef58e1cffd3a3069c2b4341ea8090e22778487e`. يعرّف manifest صورة Nginx المشتقة بمعرف Docker image ID محلي `sha256:6a47f3a311a11aeb6a9cc7294fc011659e8f5d57c48b5293377f2d9375319a6f`؛ هذا معرّف بناء محلي وليس Registry manifest digest منشوراً.
- **Grype reports artifact:** ID `17141650282`، الحجم `511,354` bytes، SHA-256 `b619d3db325eac0f3c6ea8769b07f46a245def8ee011550280a4af413fd06194`.
- يحتوي SBOM على ملفات SPDX وSyft JSON للصور الخمس. تحتوي تقارير الثغرات على تقرير Grype لكل صورة وملخص قاعدة البيانات وإصدار الأداة.

## 7. القيود وما لم يُغلق

1. CVE-2025-60876 ما زالت موجودة في Nginx بلا fixed version مسجل؛ تتطلب مراجعة applicability/reachability.
2. ما تزال خمس CVEs Critical على مستوى مجموعة الصور، وكلها في PostgreSQL وفق Run #99.
3. ما تزال 30 CPE fallback matches بحاجة إلى مراجعة.
4. لا تزال مراجعة أثر توزيع Psycopg بترخيص `LGPL-3.0-only` مطلوبة قبل التوزيع التجاري؛ هذا التقرير ليس حكماً قانونياً.
5. صورة Nginx upstream base مثبتة بالـdigest، لكن image refs النهائية لبقية صور النشر وسياسة تثبيت production digests ما زالت بحاجة إلى إكمال.
6. لم يُنفذ بعد اختبار قبول على مضيف عميل مفصول مادياً عن الشبكة.
7. نجاح Run #99 لا يعني خلو الصور من الثغرات ولا يمثل قبول M0a.

## 8. القرار والخطوات التالية

تم التحقق من معالجة الحزم ذات الإصدارات المصححة المتاحة في صورة Nginx/Alpine، واجتازت جميع وظائف CI. تبقى M0a **In Progress** وADR-0013 **Proposed**.

الخطوة التالية هي فرز CVE-2025-60876 ونتائج PostgreSQL الحرجة وCPE fallback، ثم استكمال مراجعة التراخيص وتثبيت بقية image digests وتجربة Offline النهائية على مضيف العميل. لا يبدأ M0b قبل إغلاق معايير قبول M0a ومراجعة المالك للأدلة.

