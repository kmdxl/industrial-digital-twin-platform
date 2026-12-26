import {
  getBoardBounds,
  getFlowNodes,
  resolveNodePositions
} from "./model-board.mjs";

(() => {
  const $ = function (selector) { return document.querySelector(selector); };
  const SVG_NS = "http://www.w3.org/2000/svg";
  const EDIT_ROLES = new Set(["Factory Manager", "Process Engineer / Analyst"]);
  const BOARD_ROLES = new Set(["Factory Manager", "Process Engineer / Analyst", "Viewer"]);

  const state = {
    language: "ar",
    csrfToken: null,
    currentUser: null,
    organization: null,
    factories: [],
    adminFactories: [],
    factory: null,
    mode: "draft",
    draft: null,
    draftEtag: null,
    published: null,
    versions: [],
    selectedLineId: null,
    selectedAssetId: null,
    renderPositions: new Map(),
    renderNodes: [],
    dirty: false,
    dragging: null,
    calendar: null,
    calendarEtag: null,
    calendarLineId: null,
    calendarDirty: false
  };

  const translations = {
    ar: {
      pageTitle: "منصة التوأم الرقمي الصناعي",
      brandSubtitle: "منصة · نموذج المصنع",
      eyebrow: "بيئة تشغيل محلية",
      title: "الأساس الصناعي يبدأ من هنا.",
      intro: "نموذج رقمي قابل للتكوين لخطوط الإنتاج. لا تتصل المنصة بمعدات المصنع ولا ترسل أوامر تحكم.",
      firstRun: "الإعداد الأولي",
      setupTitle: "إنشاء المؤسسة والمسؤول الأول",
      setupHint: "أنشئ رمز الإعداد من سطر أوامر الخادم، ثم أدخله هنا. لا توجد كلمة مرور افتراضية.",
      setupToken: "رمز الإعداد لمرة واحدة",
      orgName: "اسم المؤسسة",
      orgSlug: "معرّف المؤسسة",
      adminName: "اسم المسؤول",
      adminEmail: "البريد الإلكتروني",
      password: "كلمة المرور",
      createAdmin: "إنشاء المسؤول الأول",
      signIn: "الدخول المحلي",
      loginTitle: "تسجيل الدخول",
      signInButton: "دخول",
      sessionActive: "جلسة فعالة",
      changePassword: "تغيير كلمة المرور المؤقتة",
      currentPassword: "كلمة المرور الحالية",
      newPassword: "كلمة المرور الجديدة",
      updatePassword: "تحديث كلمة المرور",
      logout: "تسجيل الخروج",
      needToken: "التثبيت يحتاج رمز إعداد. نفّذ أمر issue-setup-token على الخادم.",
      ready: "الخدمة جاهزة",
      apiUnavailable: "تعذر الاتصال بواجهة الخدمة.",
      setupDone: "الإعداد مكتمل. سجّل الدخول.",
      authError: "تعذر إكمال الطلب. تحقق من البيانات أو الصلاحيات.",
      loginSuccess: "تم تسجيل الدخول.",
      passwordChanged: "تم تحديث كلمة المرور. سجّل الدخول من جديد.",
      loggedOut: "تم تسجيل الخروج.",
      welcome: "مرحباً، ",
      setupSuccess: "تم إنشاء المؤسسة والمسؤول الأول. جارٍ تسجيل الدخول...",
      badConfig: "لم يُهيأ رمز الإعداد بعد.",
      workspaceEyebrow: "نموذج المصنع",
      workspaceTitle: "لوحة نموذج المصنع",
      workspaceIntro: "اعرض تدفق المواد وعدّل مسودة النموذج. النسخ المنشورة ثابتة وتُعرض للقراءة فقط.",
      factory: "المصنع",
      adminSetup: "إدارة المؤسسة",
      createFactoryTitle: "إنشاء مصنع جديد",
      adminFactoryHint: "لا يملك المسؤول وصولاً تلقائياً إلى بيانات المصنع. إنشاء المصنع يتبعه تعيين صريح لدور مدير مصنع لحسابك، وسيُطلب منك تسجيل الدخول مجدداً.",
      factoryName: "اسم المصنع",
      factoryTimezone: "منطقة المصنع الزمنية (IANA)",
      factoryLanguage: "لغة المصنع الافتراضية",
      factoryUnitSystem: "نظام الوحدات",
      languageArabic: "العربية",
      languageEnglish: "الإنجليزية",
      unitMetric: "النظام المتري",
      unitImperial: "النظام الإمبراطوري",
      factorySettingsTitle: "إعدادات عرض المصنع",
      factorySettingsHelp: "تفضيلات المصنع الافتراضية للغة والعرض بوحدات القياس. تغييرها لا يحوّل القيم المخزنة.",
      chooseFactorySettings: "المصنع",
      saveFactorySettings: "حفظ إعدادات المصنع",
      factorySettingsUpdated: "تم حفظ إعدادات المصنع.",
      factorySettingsError: "تعذر حفظ إعدادات المصنع.",
      factoryConfigSummary: "لغة المصنع",
      factoryUnitSummary: "نظام الوحدات",
      timezoneExample: "مثال: Asia/Damascus",
      createFactoryAssign: "إنشاء المصنع وتعيين نفسي مديراً",
      noFactoryAccess: "لا يوجد مصنع متاح لهذا الحساب",
      noFactoryAccessHint: "تحتاج إلى عضوية صريحة بدور مدير مصنع أو مهندس/محلل أو مشاهد للوصول إلى نموذج المصنع.",
      diagramBoard: "لوحة المخطط ثنائية الأبعاد",
      modelView: "العرض",
      productionLine: "خط الإنتاج",
      applyTemplate: "إضافة قالب التعبئة",
      addStation: "إضافة محطة",
      addBuffer: "إضافة مخزن",
      addMachine: "إضافة آلة للمحطة المحددة",
      saveDraft: "حفظ المسودة",
      publishModel: "نشر إصدار",
      reloadDraft: "إعادة تحميل المسودة",
      materialFlow: "تدفق المواد",
      boardHelp: "اسحب المحطة أو المخزن لتغيير موضعه، ثم احفظ المسودة. اتجاه التدفق يبقى من اليسار إلى اليمين.",
      emptyModel: "لا يحتوي النموذج على خط إنتاج بعد. أضف قالب التعبئة أو أنشئ العناصر يدوياً.",
      inspector: "خصائص النموذج",
      selectedAsset: "العنصر المحدد",
      selectNodeHint: "اختر محطة أو مخزناً من اللوحة لعرض خصائصه.",
      assetCode: "الرمز",
      assetName: "الاسم",
      assetAttributes: "خصائص القالب (JSON)",
      assetAttributesHelp: "أدخل كائن JSON فقط. تختلف الحقول حسب نوع العنصر وإصدار القالب، ويتحقق الخادم من الأنواع والقيم والحقول غير المعروفة. اكتب القيم العشرية كسلاسل نصية مثل \"3.5\" للحفاظ على دقة بصمة الإصدارات.",
      invalidAttributesJson: "يجب أن تكون الخصائص كائن JSON صالحاً، لا مصفوفة أو قيمة مفردة.",
      lineEntry: "نقطة دخول الخط",
      parallelPolicy: "سياسة الآلات المتوازية",
      noParallelPolicy: "غير محددة",
      bufferCapacity: "سعة المخزن",
      machineSequence: "تسلسل الآلة داخل المحطة",
      applyAssetChanges: "تطبيق التعديل",
      machinesAtStation: "آلات المحطة",
      addFlowConnection: "إضافة وصلة تدفق",
      sourceNode: "من",
      targetNode: "إلى",
      addConnection: "إضافة الوصلة",
      currentConnections: "وصلات التدفق",
      removeLink: "إزالة",
      capabilityStatus: "توافق النموذج",
      draft: "مسودة",
      publishedVersion: "نسخة منشورة",
      readOnly: "قراءة فقط",
      dirty: "توجد تعديلات غير محفوظة",
      saved: "تم حفظ المسودة",
      staleDraft: "تغيرت المسودة في جلسة أخرى. أعد تحميلها قبل المتابعة.",
      reloadSuccess: "تمت إعادة تحميل أحدث مسودة.",
      loading: "جارٍ تحميل نموذج المصنع...",
      noPublished: "لا توجد نسخة منشورة لهذا المصنع بعد.",
      noLine: "لا يوجد خط إنتاج نشط لعرضه.",
      chooseFactory: "اختر مصنعاً",
      capabilityAfterPublish: "سيظهر تقرير التوافق عند نشر نسخة من النموذج. لا يمنع حفظ المسودة وجود دورة أو حلقة ذاتية.",
      topologySupported: "لا توجد تحذيرات طوبولوجية في النسخة المنشورة.",
      warning: "تحذير",
      entryRequired: "نقطة دخول مطلوبة",
      unreachableNodes: "عقد غير قابلة للوصول",
      flowCycle: "دورة في تدفق المواد",
      selfLoop: "حلقة ذاتية",
      unsupportedEndpoint: "طرف وصلة غير مدعوم",
      crossLineLink: "وصلة بين خطي إنتاج",
      parallelPolicyRequired: "سياسة الآلات المتوازية غير محددة",
      unsupportedParallelPolicy: "سياسة آلات غير مدعومة",
      newStation: "محطة جديدة",
      newBuffer: "مخزن جديد",
      newMachine: "آلة جديدة",
      newNodeCode: "عنصر جديد",
      selectStationFirst: "اختر محطة أولاً لإضافة آلة.",
      duplicateFlowLink: "وصلة التدفق هذه موجودة بالفعل.",
      nodeSavedLocally: "تم تطبيق التعديل محلياً. احفظ المسودة لتثبيته.",
      factoryCreatedReauth: "تم إنشاء المصنع وتعيين دور مدير مصنع لحسابك. انتهت الجلسة الأمنية؛ سجّل الدخول مجدداً.",
      factoryCreatedNoAccess: "تم إنشاء المصنع. لم يتم تعيين عضوية مصنع لهذا الحساب.",
      reauthNotice: "تحتاج إلى تسجيل الدخول مجدداً بعد تحديث عضوية المصنع.",
      requestFailed: "تعذر تنفيذ الطلب.",
      emptyDraft: "المسودة فارغة.",
      roleManager: "مدير مصنع",
      roleAnalyst: "مهندس / محلل",
      roleViewer: "مشاهد",
      roleDataEntry: "إدخال بيانات",
      factoryDemo: "مصنع تجريبي",
      factoryProduction: "مصنع",
      active: "نشط",
      archived: "مؤرشف",
      station: "محطة",
      buffer: "مخزن",
      machine: "آلة",
      department: "قسم",
      production_line: "خط إنتاج",
      machinesCount: "آلة",
      bufferCapacityLabel: "السعة",
      modelDigest: "بصمة النسخة",
      warningCount: "عدد التحذيرات",
      footerBoundary: "محلي وقابل للعمل دون اتصال · لا توجد أوامر تحكم صناعي",
      viewerPublishedOnly: "حساب المشاهد يعرض النسخ المنشورة فقط.",
      dataEntryNoModel: "دور إدخال البيانات لا يتضمن صلاحية عرض أو تحرير نموذج المصنع.",
      modelEmptyForViewer: "لم ينشر مدير المصنع نسخة يمكن عرضها بعد.",
      lineEntryTag: "مدخل",
      machineItem: "آلة",
      layoutSaved: "تم حفظ مواضع المخطط.",
      publishSuccess: "تم نشر نسخة جديدة من النموذج.",
      templateSuccess: "تم تطبيق قالب التعبئة وحفظ المسودة.",
      noSelection: "لا يوجد عنصر محدد.",
      versionPrefix: "نسخة منشورة",
      revisionPrefix: "مراجعة المسودة",
      createFactoryError: "تعذر إنشاء المصنع أو تعيين العضوية.",
      reload: "إعادة تحميل",
      saveFirst: "احفظ التعديلات قبل نشر النسخة.",
      boardA11y: "مخطط تدفق المواد لخط الإنتاج",
      entryWarning: "عيّن نقطة دخول واحدة على الأقل لكل خط إنتاج.",
      lineNoNodes: "لا توجد محطات أو مخازن نشطة في هذا الخط.",
      demoNotice: "بيانات توضيحية فقط، وليست تمثيلاً معتمداً لمصنع حقيقي.",
      saveOrReloadBeforeSwitch: "احفظ المسودة أو أعد تحميلها قبل تبديل المصنع أو النسخة.",
      selectMachine: "تحديد الآلة",
      addLinkHint: "تصل وصلة التدفق بين محطة أو مخزن ومحطة أو مخزن آخر.",
      parent: "العنصر الأب",
      assetKind: "النوع",
      demoNotice: "بيانات توضيحية فقط، وليست تمثيلاً معتمداً لمصنع حقيقي.",
      accountRole: "الدور",
      factoryTimezoneLabel: "المنطقة الزمنية",
      noMachines: "لا توجد آلات مرتبطة بهذه المحطة.",
      calendarEyebrow: "تقويم خط الإنتاج",
      calendarTitle: "تقويم خط الإنتاج",
      calendarHint: "حدد نمط الورديات والاستثناءات والتوقفات المخططة. تستخدم الأوقات المحلية منطقة المصنع الزمنية، وتبقى حدود التوقيت الصيفي غير المحسومة ظاهرة للتحقق.",
      calendarRevision: "إصدار التقويم",
      calendarRowType: "نوع الصف",
      calendarShift: "وردية أسبوعية",
      calendarException: "استثناء بتاريخ",
      calendarPlannedStop: "توقف مخطط",
      calendarShiftCode: "رمز الوردية",
      calendarWeekday: "اليوم",
      monday: "الاثنين",
      tuesday: "الثلاثاء",
      wednesday: "الأربعاء",
      thursday: "الخميس",
      friday: "الجمعة",
      saturday: "السبت",
      sunday: "الأحد",
      calendarDate: "التاريخ",
      calendarExceptionKind: "نوع الاستثناء",
      nonWorking: "غير عامل",
      extraWorking: "عمل إضافي",
      calendarStart: "البداية المحلية",
      calendarEnd: "النهاية المحلية",
      calendarValidFrom: "ساري من",
      calendarValidTo: "ساري حتى",
      calendarStartOffset: "إزاحة البداية",
      calendarEndOffset: "إزاحة النهاية",
      calendarNote: "ملاحظة",
      calendarReason: "السبب",
      calendarAddRow: "إضافة الصف",
      calendarSave: "حفظ التقويم",
      calendarReload: "إعادة تحميل",
      calendarNoRows: "لا توجد ورديات أو استثناءات أو توقفات مخططة لهذا الخط.",
      calendarLoading: "جارٍ تحميل التقويم...",
      calendarReadOnly: "عرض فقط. لا تملك هذه العضوية صلاحية تعديل التقويم.",
      calendarDirty: "توجد تغييرات غير محفوظة في التقويم.",
      calendarSaved: "تم حفظ التقويم.",
      calendarRowAdded: "أضيف الصف محلياً. احفظ التقويم لتثبيته.",
      calendarRowRemoved: "أزيل الصف محلياً. احفظ التقويم لتثبيت التغيير.",
      calendarAddError: "تحقق من الحقول المطلوبة لهذا النوع من الصفوف.",
      calendarOffsetHint: "صيغة الإزاحة المطلوبة: ±HH:MM",
      calendarConflict: "يوجد تعارض في تعريف التقويم.",
      calendarStale: "تغير التقويم في جلسة أخرى. أعد تحميله قبل الحفظ.",
      calendarSaveBeforeSwitch: "احفظ تغييرات التقويم أو أعد تحميله قبل تبديل الخط أو العرض.",
      chooseWeekday: "اختر يوماً",
      calendarEvaluateTitle: "تقييم مدة الإنتاج المخطط",
      calendarEvaluateHint: "أدخل بداية ونهاية الفترة بصيغة ISO 8601 مع إزاحة صريحة، مثل 2026-12-21T06:00:00+03:00.",
      calendarPeriodStart: "بداية الفترة",
      calendarPeriodEnd: "نهاية الفترة",
      calendarEvaluate: "احسب الفترة",
      calendarAvailable: "الفترة قابلة للتقييم",
      calendarUnavailable: "تعذر تقييم الفترة بسبب حد زمني غير محسوم بالتوقيت الصيفي.",
      calendarScheduledDuration: "مدة العمل المجدولة",
      calendarPlannedDuration: "مدة الإنتاج المخطط",
      calendarUnresolvedDate: "حد غير محسوم",
      calendarHours: "ساعة",
      calendarMinutes: "دقيقة",
      calendarSeconds: "ث",
      calendarExtraContained: "العمل الإضافي محتوى بالكامل داخل وردية عادية ولا يزيد مدة الجدول."
    },
    en: {
      pageTitle: "Industrial Digital Twin Platform",
      brandSubtitle: "Platform · Factory Model",
      eyebrow: "LOCAL DEPLOYMENT",
      title: "The industrial foundation starts here.",
      intro: "A configurable digital model for production lines. The platform does not connect to factory equipment or send control commands.",
      firstRun: "FIRST-RUN SETUP",
      setupTitle: "Create the organization and first administrator",
      setupHint: "Issue a one-time setup token from the host command line, then enter it here. No default password exists.",
      setupToken: "One-time setup token",
      orgName: "Organization name",
      orgSlug: "Organization slug",
      adminName: "Administrator name",
      adminEmail: "Email address",
      password: "Password",
      createAdmin: "Create first administrator",
      signIn: "LOCAL SIGN-IN",
      loginTitle: "Sign in",
      signInButton: "Sign in",
      sessionActive: "ACTIVE SESSION",
      changePassword: "Change temporary password",
      currentPassword: "Current password",
      newPassword: "New password",
      updatePassword: "Update password",
      logout: "Sign out",
      needToken: "This installation needs a setup token. Run issue-setup-token on the host.",
      ready: "Service ready",
      apiUnavailable: "The service API is unavailable.",
      setupDone: "Setup complete. Sign in.",
      authError: "The request could not be completed. Check the values or your permissions.",
      loginSuccess: "Signed in.",
      passwordChanged: "Password updated. Please sign in again.",
      loggedOut: "Signed out.",
      welcome: "Welcome, ",
      setupSuccess: "Organization and administrator created. Signing in...",
      badConfig: "The setup token has not been issued yet.",
      workspaceEyebrow: "FACTORY MODEL",
      workspaceTitle: "Factory model board",
      workspaceIntro: "Explore material flow and edit the model draft. Published versions are immutable and read-only.",
      factory: "Factory",
      adminSetup: "ORGANIZATION ADMIN",
      createFactoryTitle: "Create a factory",
      adminFactoryHint: "An organization Admin has no implicit access to factory data. Creating a factory is followed by an explicit Factory Manager assignment to your account; you will need to sign in again.",
      factoryName: "Factory name",
      factoryTimezone: "Factory timezone (IANA)",
      factoryLanguage: "Factory default language",
      factoryUnitSystem: "Unit system",
      languageArabic: "Arabic",
      languageEnglish: "English",
      unitMetric: "Metric",
      unitImperial: "Imperial",
      factorySettingsTitle: "Factory display settings",
      factorySettingsHelp: "Factory defaults for language and displayed measurement units. Changing these settings does not convert stored values.",
      chooseFactorySettings: "Factory",
      saveFactorySettings: "Save factory settings",
      factorySettingsUpdated: "Factory settings saved.",
      factorySettingsError: "Could not save factory settings.",
      factoryConfigSummary: "Factory language",
      factoryUnitSummary: "Unit system",
      timezoneExample: "Example: Asia/Damascus",
      createFactoryAssign: "Create factory and assign me as Manager",
      noFactoryAccess: "No factory is available to this account",
      noFactoryAccessHint: "Explicit Factory Manager, Process Engineer / Analyst, or Viewer membership is required to access a factory model.",
      diagramBoard: "2D MODEL BOARD",
      modelView: "View",
      productionLine: "Production line",
      applyTemplate: "Apply Packaging template",
      addStation: "Add station",
      addBuffer: "Add buffer",
      addMachine: "Add machine to selected station",
      saveDraft: "Save draft",
      publishModel: "Publish version",
      reloadDraft: "Reload draft",
      materialFlow: "Material flow",
      boardHelp: "Drag a station or buffer to reposition it, then save the draft. Material flow remains left to right.",
      emptyModel: "The model has no production line yet. Apply the Packaging template or create assets manually.",
      inspector: "MODEL INSPECTOR",
      selectedAsset: "Selected asset",
      selectNodeHint: "Select a station or buffer on the board to inspect its properties.",
      assetCode: "Code",
      assetName: "Name",
      assetAttributes: "Template attributes (JSON)",
      assetAttributesHelp: "Enter a JSON object. Available fields depend on the asset kind and applied template version; the server validates types, values, and unknown fields. Encode decimal values as strings such as \"3.5\" to preserve published snapshot precision.",
      invalidAttributesJson: "Attributes must be a valid JSON object, not an array or scalar value.",
      lineEntry: "Production-line entry",
      parallelPolicy: "Parallel-machine policy",
      noParallelPolicy: "Not set",
      bufferCapacity: "Buffer capacity",
      machineSequence: "Machine sequence within station",
      applyAssetChanges: "Apply changes",
      machinesAtStation: "Station machines",
      addFlowConnection: "Add flow link",
      sourceNode: "From",
      targetNode: "To",
      addConnection: "Add link",
      currentConnections: "Material-flow links",
      removeLink: "Remove",
      capabilityStatus: "Model capability",
      draft: "Draft",
      publishedVersion: "Published version",
      readOnly: "READ ONLY",
      dirty: "Unsaved changes",
      saved: "Draft saved",
      staleDraft: "The draft changed in another session. Reload it before continuing.",
      reloadSuccess: "The latest draft has been reloaded.",
      loading: "Loading factory model...",
      noPublished: "This factory has no published model version yet.",
      noLine: "There is no active production line to display.",
      chooseFactory: "Choose a factory",
      capabilityAfterPublish: "The capability report is available after publishing a model version. Drafts may contain cycles and self-loops.",
      topologySupported: "No topology warnings were reported for this published version.",
      warning: "Warning",
      entryRequired: "Production-line entry required",
      unreachableNodes: "Unreachable nodes",
      flowCycle: "Material-flow cycle",
      selfLoop: "Self-loop",
      unsupportedEndpoint: "Unsupported link endpoint",
      crossLineLink: "Link crosses production lines",
      parallelPolicyRequired: "Parallel-machine policy missing",
      unsupportedParallelPolicy: "Unsupported parallel-machine policy",
      newStation: "New station",
      newBuffer: "New buffer",
      newMachine: "New machine",
      newNodeCode: "New asset",
      selectStationFirst: "Select a station before adding a machine.",
      duplicateFlowLink: "This material-flow link already exists.",
      nodeSavedLocally: "The change is applied locally. Save the draft to persist it.",
      factoryCreatedReauth: "The factory was created and your account was assigned Factory Manager. Your security session has ended; sign in again.",
      factoryCreatedNoAccess: "The factory was created. No factory membership was assigned to this account.",
      reauthNotice: "Sign in again after the factory membership changes.",
      requestFailed: "The request could not be completed.",
      emptyDraft: "The draft is empty.",
      roleManager: "Factory Manager",
      roleAnalyst: "Process Engineer / Analyst",
      roleViewer: "Viewer",
      roleDataEntry: "Data Entry",
      factoryDemo: "Demo factory",
      factoryProduction: "Factory",
      active: "Active",
      archived: "Archived",
      station: "Station",
      buffer: "Buffer",
      machine: "Machine",
      department: "Department",
      production_line: "Production line",
      machinesCount: "machines",
      bufferCapacityLabel: "Capacity",
      modelDigest: "Version digest",
      warningCount: "Warnings",
      footerBoundary: "Offline-capable · No industrial control commands",
      viewerPublishedOnly: "Viewer accounts can access published versions only.",
      dataEntryNoModel: "The Data Entry role does not include factory-model viewing or editing permissions.",
      modelEmptyForViewer: "The Factory Manager has not published a version for viewing yet.",
      lineEntryTag: "ENTRY",
      machineItem: "Machine",
      layoutSaved: "Board positions saved.",
      publishSuccess: "A new model version was published.",
      templateSuccess: "The Packaging template was applied and the draft was saved.",
      noSelection: "No asset selected.",
      versionPrefix: "Published version",
      revisionPrefix: "Draft revision",
      createFactoryError: "The factory could not be created or the membership could not be assigned.",
      reload: "Reload",
      saveFirst: "Save your changes before publishing.",
      boardA11y: "Production-line material-flow diagram",
      entryWarning: "Set at least one entry node for each production line.",
      lineNoNodes: "This line has no active stations or buffers.",
      demoNotice: "Illustrative data only. It is not a validated representation of a real factory.",
      saveOrReloadBeforeSwitch: "Save or reload the draft before switching factories or versions.",
      selectMachine: "Select machine",
      addLinkHint: "A flow link connects one station or buffer to another.",
      parent: "Parent",
      assetKind: "Kind",
      demoNotice: "Illustrative data only. It is not a validated representation of a real factory.",
      accountRole: "Role",
      factoryTimezoneLabel: "Timezone",
      noMachines: "No machines are attached to this station.",
      calendarEyebrow: "LINE CALENDAR",
      calendarTitle: "Production-line calendar",
      calendarHint: "Define weekly shifts, dated exceptions, and planned stops. Local times use the factory timezone. Unresolved daylight-saving boundaries remain visible for review.",
      calendarRevision: "Calendar revision",
      calendarRowType: "Row type",
      calendarShift: "Weekly shift",
      calendarException: "Dated exception",
      calendarPlannedStop: "Planned stop",
      calendarShiftCode: "Shift code",
      calendarWeekday: "Weekday",
      monday: "Monday",
      tuesday: "Tuesday",
      wednesday: "Wednesday",
      thursday: "Thursday",
      friday: "Friday",
      saturday: "Saturday",
      sunday: "Sunday",
      calendarDate: "Date",
      calendarExceptionKind: "Exception kind",
      nonWorking: "Non-working",
      extraWorking: "Extra working",
      calendarStart: "Local start",
      calendarEnd: "Local end",
      calendarValidFrom: "Valid from",
      calendarValidTo: "Valid to",
      calendarStartOffset: "Start UTC offset",
      calendarEndOffset: "End UTC offset",
      calendarNote: "Note",
      calendarReason: "Reason",
      calendarAddRow: "Add row",
      calendarSave: "Save calendar",
      calendarReload: "Reload",
      calendarNoRows: "This production line has no shifts, exceptions, or planned stops yet.",
      calendarLoading: "Loading calendar...",
      calendarReadOnly: "Read only. This membership cannot edit the calendar.",
      calendarDirty: "The calendar has unsaved changes.",
      calendarSaved: "Calendar saved.",
      calendarRowAdded: "Row added locally. Save the calendar to persist it.",
      calendarRowRemoved: "Row removed locally. Save the calendar to persist the change.",
      calendarAddError: "Check the fields required for this row type.",
      calendarOffsetHint: "Required offset format: ±HH:MM",
      calendarConflict: "The calendar definition contains a conflict.",
      calendarStale: "The calendar changed in another session. Reload it before saving.",
      calendarSaveBeforeSwitch: "Save or reload calendar changes before switching lines or views.",
      chooseWeekday: "Choose a day",
      calendarEvaluateTitle: "Evaluate planned production time",
      calendarEvaluateHint: "Enter the period start and end as ISO 8601 values with explicit offsets, for example 2026-12-21T06:00:00+03:00.",
      calendarPeriodStart: "Period start",
      calendarPeriodEnd: "Period end",
      calendarEvaluate: "Evaluate period",
      calendarAvailable: "The period is available for evaluation",
      calendarUnavailable: "The period cannot be evaluated because a daylight-saving boundary is unresolved.",
      calendarScheduledDuration: "Scheduled time",
      calendarPlannedDuration: "Planned production time",
      calendarUnresolvedDate: "Unresolved boundary",
      calendarHours: "h",
      calendarMinutes: "min",
      calendarSeconds: "s",
      calendarExtraContained: "Extra work is fully contained in a regular shift and does not extend scheduled time."
    }
  };

  function t(key) {
    return translations[state.language][key] || key;
  }

  function show(element, visible) {
    if (typeof element === "string") element = $(element);
    if (element) element.hidden = !visible;
  }

  function setMessage(message, kind) {
    const element = $("#message");
    element.textContent = message;
    element.className = "message " + (kind || "");
  }

  function apiErrorKey(code) {
    const map = {
      DRAFT_REVISION_CONFLICT: "staleDraft",
      IF_MATCH_REQUIRED: "requestFailed",
      INVALID_IF_MATCH: "requestFailed",
      FACTORY_ALREADY_EXISTS: "createFactoryError",
      INVALID_IANA_TIMEZONE: "createFactoryError",
      FORBIDDEN: "noFactoryAccessHint",
      MODEL_VERSION_CONFLICT: "requestFailed",
      MODEL_CONSTRAINT_CONFLICT: "requestFailed",
      CALENDAR_REVISION_CONFLICT: "calendarStale",
      CALENDAR_CONFLICT: "calendarConflict",
      INVALID_CALENDAR_UTC_OFFSET: "calendarOffsetHint",
      OVERLAP_RECORD: "calendarConflict"
    };
    return map[code] || null;
  }

  async function api(path, options) {
    const settings = Object.assign({}, options || {});
    const withMeta = settings.withMeta === true;
    delete settings.withMeta;
    const headers = Object.assign(
      { "Content-Type": "application/json" },
      settings.headers || {}
    );
    if (state.csrfToken && !["GET", "HEAD"].includes((settings.method || "GET").toUpperCase())) {
      headers["X-CSRF-Token"] = state.csrfToken;
    }
    const response = await fetch(path, Object.assign(
      { credentials: "same-origin" },
      settings,
      { headers: headers }
    ));
    let data = null;
    try {
      data = response.status === 204 ? null : await response.json();
    } catch (_) {
      data = null;
    }
    if (!response.ok) {
      const detail = data && data.detail;
      const code = detail && typeof detail === "object" ? detail.code : null;
      const key = apiErrorKey(code);
      const message = key ? t(key) : (detail && detail.message) || t("requestFailed");
      const error = new Error(message);
      error.status = response.status;
      error.code = code;
      throw error;
    }
    return withMeta
      ? { data: data, etag: response.headers.get("ETag") }
      : data;
  }

  function payload(form) {
    return Object.fromEntries(new FormData(form).entries());
  }

  function setLanguage(language) {
    state.language = language;
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach(function (element) {
      element.textContent = t(element.dataset.i18n);
    });
    document.querySelectorAll("[data-i18n-placeholder]").forEach(function (element) {
      element.placeholder = t(element.dataset.i18nPlaceholder);
    });
    $("#language-toggle").textContent = language === "ar" ? "English" : "العربية";
    if (!$("#factory-workspace").hidden) renderWorkspace();
  }

  function roleLabel(role) {
    const map = {
      "Factory Manager": "roleManager",
      "Process Engineer / Analyst": "roleAnalyst",
      "Viewer": "roleViewer",
      "Data Entry": "roleDataEntry"
    };
    return map[role] ? t(map[role]) : role;
  }

  function kindLabel(kind) {
    return t(kind);
  }

  function showAccount(data, requiresPasswordChange) {
    state.currentUser = data.user;
    state.organization = data.organization;
    $("#welcome-heading").textContent = t("welcome") + data.user.full_name;
    $("#account-details").textContent =
      data.organization.name + " · " + data.user.email + " · " +
      data.user.memberships.map(function (membership) {
        return roleLabel(membership.role);
      }).join(", ");
    show("#setup-panel", false);
    show("#login-panel", false);
    $("#account-panel").dataset.authenticated = "true";
    show("#account-panel", false);
    show("#password-change", Boolean(requiresPasswordChange || data.user.must_change_password));
    show("#logout-button", true);
    if (requiresPasswordChange || data.user.must_change_password) {
      show("#factory-workspace", false);
      return Promise.resolve();
    }
    return loadWorkspace(data);
  }

  async function refreshSession() {
    try {
      const me = await api("/api/v1/auth/me");
      const csrf = await api("/api/v1/auth/csrf");
      state.csrfToken = csrf.csrf_token;
      await showAccount(me, me.user.must_change_password);
      return true;
    } catch (_) {
      return false;
    }
  }

  async function login(organizationSlug, email, password) {
    const data = await api("/api/v1/auth/login", {
      method: "POST",
      body: JSON.stringify({
        organization_slug: organizationSlug,
        email: email,
        password: password
      })
    });
    state.csrfToken = data.csrf_token;
    const me = await api("/api/v1/auth/me");
    await showAccount(me, data.requires_password_change);
    setMessage(t("loginSuccess"), "success");
  }

  function setLoginPrefill() {
    const slug = state.organization ? state.organization.slug : "";
    const email = state.currentUser ? state.currentUser.email : "";
    $("#login-form").elements.organizationSlug.value = slug;
    $("#login-form").elements.email.value = email;
    $("#login-form").elements.password.value = "";
  }

  function requireReauthentication(message) {
    state.csrfToken = null;
    state.factories = [];
    state.factory = null;
    state.draft = null;
    state.published = null;
    state.dirty = false;
    $("#account-panel").dataset.authenticated = "false";
    show("#account-panel", false);
    show("#factory-workspace", false);
    show("#password-change", false);
    show("#login-panel", true);
    setLoginPrefill();
    setMessage(message || t("reauthNotice"), "success");
  }

  async function loadWorkspace(me) {
    state.currentUser = me.user;
    state.organization = me.organization;
    show("#factory-workspace", true);
    const isOrgAdmin = me.user.memberships.some(function (membership) {
      return membership.role === "Admin" && membership.scope === "organization";
    });
    show("#admin-factory-panel", isOrgAdmin);
    if (isOrgAdmin) {
      try {
        const adminFactoryData = await api("/api/v1/admin/factories");
        state.adminFactories = adminFactoryData.items || [];
        renderAdminFactorySettings();
      } catch (error) {
        state.adminFactories = [];
        renderAdminFactorySettings();
        setMessage(error.message || t("factorySettingsError"), "error");
      }
    } else {
      state.adminFactories = [];
      renderAdminFactorySettings();
    }

    const eligible = me.user.memberships.filter(function (membership) {
      return membership.factory_id && BOARD_ROLES.has(membership.role);
    });
    const factoryResults = await Promise.all(eligible.map(async function (membership) {
      try {
        const factory = await api("/api/v1/factories/" + encodeURIComponent(membership.factory_id));
        return factory;
      } catch (_) {
        return null;
      }
    }));
    state.factories = factoryResults.filter(Boolean);
    renderFactorySelect();

    if (!state.factories.length) {
      show("#board-panel", false);
      show("#workspace-empty", !isOrgAdmin);
      if (isOrgAdmin) {
        $("#workspace-empty h3").textContent = t("noFactoryAccess");
        $("#workspace-empty p").textContent = t("noFactoryAccessHint");
      } else {
        $("#workspace-empty h3").textContent = t("noFactoryAccess");
        const hasDataEntry = me.user.memberships.some(function (membership) {
          return membership.role === "Data Entry";
        });
        $("#workspace-empty p").textContent = hasDataEntry ? t("dataEntryNoModel") : t("noFactoryAccessHint");
      }
      return;
    }

    show("#workspace-empty", false);
    await loadFactory(state.factories[0].id);
  }

  function renderAdminFactorySettings() {
    const select = $("#admin-factory-select");
    if (!select) return;
    const previous = select.value;
    select.replaceChildren();
    state.adminFactories.forEach(function (factory) {
      const option = document.createElement("option");
      option.value = factory.id;
      option.textContent = factory.name;
      select.appendChild(option);
    });
    const selected = state.adminFactories.find(function (factory) {
      return factory.id === previous;
    }) || state.adminFactories[0] || null;
    if (selected) {
      select.value = selected.id;
      $("#factory-settings-form").elements.language.value = selected.language;
      $("#factory-settings-form").elements.unit_system.value = selected.unit_system;
    }
    select.disabled = state.adminFactories.length < 2;
    $("#factory-settings-form").querySelector('button[type="submit"]').disabled = !selected;
  }

  function updateFactorySettingsSelection() {
    const factory = state.adminFactories.find(function (item) {
      return item.id === $("#admin-factory-select").value;
    });
    if (!factory) return;
    $("#factory-settings-form").elements.language.value = factory.language;
    $("#factory-settings-form").elements.unit_system.value = factory.unit_system;
  }

  async function saveFactorySettings(event) {
    event.preventDefault();
    const form = payload(event.currentTarget);
    if (!form.factory_id) return;
    try {
      const updated = await api(
        "/api/v1/admin/factories/" + encodeURIComponent(form.factory_id) + "/settings",
        {
          method: "PUT",
          body: JSON.stringify({
            language: form.language,
            unit_system: form.unit_system
          })
        }
      );
      state.adminFactories = state.adminFactories.map(function (factory) {
        return factory.id === updated.id ? Object.assign({}, factory, updated) : factory;
      });
      state.factories = state.factories.map(function (factory) {
        return factory.id === updated.id ? Object.assign({}, factory, updated) : factory;
      });
      if (state.factory && state.factory.id === updated.id) {
        state.factory = Object.assign({}, state.factory, updated);
        renderWorkspace();
      }
      renderAdminFactorySettings();
      setMessage(t("factorySettingsUpdated"), "success");
    } catch (error) {
      setMessage(error.message || t("factorySettingsError"), "error");
    }
  }

  function renderFactorySelect() {
    const select = $("#factory-select");
    select.replaceChildren();
    select.setAttribute("aria-label", t("factory"));
    state.factories.forEach(function (factory) {
      const option = document.createElement("option");
      option.value = factory.id;
      option.textContent = factory.name + (factory.is_demo ? " · " + t("factoryDemo") : "");
      select.appendChild(option);
    });
    select.disabled = state.factories.length < 2;
  }

  async function loadFactory(factoryId) {
    setMessage(t("loading"), "");
    state.factory = state.factories.find(function (item) { return item.id === factoryId; }) || null;
    if (!state.factory) return;
    state.draft = null;
    state.published = null;
    state.versions = [];
    state.calendar = null;
    state.calendarEtag = null;
    state.calendarLineId = null;
    state.calendarDirty = false;
    state.selectedAssetId = null;
    state.selectedLineId = null;
    state.dirty = false;
    try {
      const versions = await api("/api/v1/factories/" + encodeURIComponent(factoryId) + "/model-versions");
      state.versions = versions.items || [];
      if (EDIT_ROLES.has(state.factory.your_role)) {
        const draft = await api(
          "/api/v1/factories/" + encodeURIComponent(factoryId) + "/model-draft",
          { withMeta: true }
        );
        state.draft = draft.data;
        state.draftEtag = draft.etag;
        state.mode = "draft";
        show("#board-panel", true);
        renderWorkspace();
      } else {
        state.mode = "published";
        show("#board-panel", true);
        if (state.versions.length) {
          await loadPublishedVersion(state.versions[0].version_number);
        } else {
          state.published = null;
          renderWorkspace();
          $("#board-empty").textContent = t("modelEmptyForViewer");
          show("#board-empty", true);
        }
      }
      await loadCalendar();
      setMessage("", "");
    } catch (error) {
      show("#board-panel", false);
      show("#workspace-empty", true);
      $("#workspace-empty h3").textContent = t("requestFailed");
      $("#workspace-empty p").textContent = error.message;
      setMessage(error.message, "error");
    }
  }

  async function loadPublishedVersion(versionNumber) {
    const result = await api(
      "/api/v1/factories/" + encodeURIComponent(state.factory.id) +
      "/model-versions/" + encodeURIComponent(versionNumber)
    );
    state.published = result;
    state.mode = "published";
    state.selectedAssetId = null;
    state.dirty = false;
    renderWorkspace();
  }

  function getActiveModel() {
    if (state.mode === "draft") return state.draft;
    return state.published ? state.published.snapshot : null;
  }

  function canEdit() {
    return state.mode === "draft" && state.draft && EDIT_ROLES.has(state.factory.your_role);
  }

  function canPublish() {
    return state.mode === "draft" && state.factory && state.factory.your_role === "Factory Manager";
  }

  function renderWorkspace() {
    if (!state.factory) return;
    $("#board-factory-name").textContent = state.factory.name;
    const languageLabel = state.factory.language === "ar" ? t("languageArabic") : t("languageEnglish");
    const unitsLabel = state.factory.unit_system === "metric" ? t("unitMetric") : t("unitImperial");
    $("#factory-config-summary").textContent =
      t("factoryConfigSummary") + ": " + languageLabel + " · " +
      t("factoryUnitSummary") + ": " + unitsLabel;
    show("#factory-demo-notice", state.factory.is_demo === true);
    renderViewSelect();
    renderBoard();
    renderToolbar();
    renderCalendar();
  }

  function renderViewSelect() {
    const select = $("#model-view-select");
    const currentValue = state.mode === "draft"
      ? "draft"
      : "published:" + (state.published ? state.published.version_number : "");
    select.replaceChildren();
    if (EDIT_ROLES.has(state.factory.your_role)) {
      const draftOption = document.createElement("option");
      draftOption.value = "draft";
      draftOption.textContent = t("draft") + " · " + t("revisionPrefix") + " " +
        (state.draft ? state.draft.revision : "0");
      select.appendChild(draftOption);
    }
    state.versions.forEach(function (version) {
      const option = document.createElement("option");
      option.value = "published:" + version.version_number;
      option.textContent = t("versionPrefix") + " " + version.version_number;
      select.appendChild(option);
    });
    if (!EDIT_ROLES.has(state.factory.your_role) && !state.versions.length) {
      const option = document.createElement("option");
      option.value = "";
      option.textContent = t("noPublished");
      select.appendChild(option);
    }
    select.value = currentValue;
    select.disabled = select.options.length < 2;
  }

  function renderToolbar() {
    const editor = canEdit();
    const draftEmpty = state.draft && state.draft.assets.length === 0;
    show("#template-button", editor && draftEmpty);
    show("#add-station-button", editor && Boolean(state.selectedLineId));
    show("#add-buffer-button", editor && Boolean(state.selectedLineId));
    show("#add-machine-button", editor && Boolean(selectedAsset() && selectedAsset().kind === "station"));
    show("#save-draft-button", editor);
    show("#publish-button", canPublish());
    show("#reload-draft-button", editor);
    $("#save-draft-button").disabled = !editor || !state.dirty;
    $("#publish-button").disabled = !canPublish() || state.dirty;
    $("#board-state").textContent = editor
      ? (state.dirty ? t("dirty") : t("revisionPrefix") + " " + state.draft.revision)
      : t("readOnly");
    $("#board-state").className = "board-state" + (state.dirty ? " dirty-indicator" : "");
    $("#add-station-button").disabled = !state.selectedLineId;
    $("#add-buffer-button").disabled = !state.selectedLineId;
    $("#add-machine-button").disabled = !selectedAsset() || selectedAsset().kind !== "station";
  }

  function activeLines(model) {
    return (model && model.assets ? model.assets : [])
      .filter(function (asset) { return asset.kind === "production_line" && asset.status === "active"; })
      .sort(function (a, b) { return String(a.code).localeCompare(String(b.code)); });
  }

  function renderLineSelect(model) {
    const lines = activeLines(model);
    const select = $("#line-select");
    select.replaceChildren();
    lines.forEach(function (line) {
      const option = document.createElement("option");
      option.value = line.id;
      option.textContent = line.name + " · " + line.code;
      select.appendChild(option);
    });
    if (!lines.some(function (line) { return line.id === state.selectedLineId; })) {
      state.selectedLineId = lines.length ? lines[0].id : null;
    }
    select.value = state.selectedLineId || "";
    select.disabled = lines.length < 2;
  }

  function selectedAsset() {
    const model = getActiveModel();
    if (!model || !state.selectedAssetId) return null;
    return model.assets.find(function (asset) { return asset.id === state.selectedAssetId; }) || null;
  }

  function selectedLine() {
    const model = getActiveModel();
    if (!model || !state.selectedLineId) return null;
    return model.assets.find(function (asset) {
      return asset.id === state.selectedLineId && asset.kind === "production_line";
    }) || null;
  }

  function svgElement(name, attributes, parent) {
    const element = document.createElementNS(SVG_NS, name);
    Object.entries(attributes || {}).forEach(function (entry) {
      element.setAttribute(entry[0], String(entry[1]));
    });
    if (parent) parent.appendChild(element);
    return element;
  }

  function svgText(parent, x, y, text, className, anchor) {
    const element = svgElement("text", {
      x: x,
      y: y,
      "class": className || "",
      "text-anchor": anchor || "middle"
    }, parent);
    element.textContent = String(text == null ? "" : text);
    return element;
  }

  function nodeSize(node) {
    return node.kind === "buffer"
      ? { width: 150, height: 82 }
      : { width: 188, height: 116 };
  }

  function renderBoard() {
    const model = getActiveModel();
    renderLineSelect(model);
    const svg = $("#model-board");
    svg.replaceChildren();
    svg.setAttribute("aria-label", t("boardA11y"));
    show("#board-empty", false);
    state.renderPositions = new Map();
    state.renderNodes = [];
    if (!model || !state.selectedLineId) {
      show("#board-empty", true);
      $("#board-empty").textContent = state.factory && state.factory.your_role === "Viewer"
        ? t("modelEmptyForViewer")
        : t("noLine");
      $("#board-node-count").textContent = "";
      renderInspector();
      renderCapability();
      publishModelBoardSnapshot(model, [], [], new Map());
      return;
    }

    const line = selectedLine();
    const nodes = getFlowNodes(model.assets).filter(function (asset) {
      return asset.parent_id === line.id;
    });
    const nodeIds = new Set(nodes.map(function (node) { return node.id; }));
    const links = (model.flow_links || []).filter(function (link) {
      return nodeIds.has(link.source_asset_id) && nodeIds.has(link.target_asset_id);
    });
    const positions = resolveNodePositions(nodes, links);
    state.renderPositions = positions;
    state.renderNodes = nodes;
    $("#board-node-count").textContent = nodes.length + " · " + links.length;
    if (!nodes.length) {
      show("#board-empty", true);
      $("#board-empty").textContent = t("lineNoNodes");
    }

    const bounds = getBoardBounds(nodes, positions);
    const boardWidth = Math.max(920, Math.ceil(bounds.width * 0.85));
    const boardHeight = Math.max(480, Math.ceil(bounds.height * 0.85));
    svg.style.width = boardWidth + "px";
    svg.style.height = boardHeight + "px";
    svg.setAttribute("viewBox", [
      bounds.x, bounds.y, bounds.width, bounds.height
    ].join(" "));
    svg.setAttribute("preserveAspectRatio", "xMinYMin meet");

    const defs = svgElement("defs", {}, svg);
    const marker = svgElement("marker", {
      id: "flow-arrowhead",
      markerWidth: 10,
      markerHeight: 8,
      refX: 8,
      refY: 4,
      orient: "auto",
      markerUnits: "strokeWidth"
    }, defs);
    svgElement("path", { d: "M0,0 L9,4 L0,8 z", "class": "edge-arrow" }, marker);

    const assetsById = new Map(nodes.map(function (node) { return [node.id, node]; }));
    links.forEach(function (link) {
      const source = assetsById.get(link.source_asset_id);
      const target = assetsById.get(link.target_asset_id);
      const sourcePosition = positions.get(source.id);
      const targetPosition = positions.get(target.id);
      const sourceSize = nodeSize(source);
      const targetSize = nodeSize(target);
      let path;
      let isLoop = source.id === target.id || sourcePosition.x >= targetPosition.x;
      if (!isLoop) {
        const startX = sourcePosition.x + sourceSize.width / 2;
        const endX = targetPosition.x - targetSize.width / 2;
        const middleX = (startX + endX) / 2;
        path = "M " + startX + " " + sourcePosition.y +
          " C " + middleX + " " + sourcePosition.y +
          ", " + middleX + " " + targetPosition.y +
          ", " + endX + " " + targetPosition.y;
      } else {
        const startX = sourcePosition.x;
        const startY = sourcePosition.y - sourceSize.height / 2 + 8;
        const endX = targetPosition.x;
        const endY = targetPosition.y - targetSize.height / 2 + 8;
        const arcY = Math.min(startY, endY) - 70 - Math.abs(endX - startX) * 0.12;
        path = "M " + startX + " " + startY +
          " C " + (startX - 70) + " " + arcY +
          ", " + (endX + 70) + " " + arcY +
          ", " + endX + " " + endY;
      }
      svgElement("path", {
        d: path,
        "class": "flow-edge" + (isLoop ? " is-loop" : ""),
        "marker-end": "url(#flow-arrowhead)"
      }, svg);
    });

    nodes.forEach(function (node) {
      drawBoardNode(svg, node, positions.get(node.id), model.assets);
    });
    renderInspector();
    renderCapability();
    renderToolbar();
    publishModelBoardSnapshot(model, nodes, links, positions);
  }

  function publishModelBoardSnapshot(model, nodes, links, positions) {
    const machineCounts = new Map();
    (model && model.assets ? model.assets : []).forEach(function (asset) {
      if (asset.kind === "machine" && asset.status === "active") {
        machineCounts.set(asset.parent_id, (machineCounts.get(asset.parent_id) || 0) + 1);
      }
    });
    const snapshot = {
      lineId: state.selectedLineId || null,
      nodes: nodes.map(function (node) {
        const position = positions.get(node.id) || { x: 0, y: 0 };
        const size = nodeSize(node);
        return {
          id: node.id,
          kind: node.kind,
          code: node.code,
          name: node.name,
          position: { x: position.x, y: position.y },
          width: size.width,
          height: size.height,
          machineCount: machineCounts.get(node.id) || 0,
          bufferCapacity: node.kind === "buffer" && node.buffer_capacity != null
            ? node.buffer_capacity
            : null,
          isLineEntry: node.is_line_entry === true
        };
      }),
      edges: links.map(function (link) {
        return {
          id: link.source_asset_id + "::" + link.target_asset_id,
          source: link.source_asset_id,
          target: link.target_asset_id
        };
      }),
      editable: canEdit() === true,
      selectedAssetId: state.selectedAssetId || null,
      language: state.language === "en" ? "en" : "ar"
    };
    state.lastModelBoardSnapshot = snapshot;
    window.dispatchEvent(new CustomEvent("idtp:model-board-updated", { detail: snapshot }));
  }

  function drawBoardNode(svg, node, position, allAssets) {
    const size = nodeSize(node);
    const group = svgElement("g", {
      "class": "board-node kind-" + node.kind + (state.selectedAssetId === node.id ? " is-selected" : ""),
      transform: "translate(" + position.x + " " + position.y + ")",
      "data-node-id": node.id,
      role: "button",
      tabindex: 0,
      "aria-label": kindLabel(node.kind) + " " + node.code + " " + node.name
    }, svg);
    svgElement("rect", {
      x: -size.width / 2,
      y: -size.height / 2,
      width: size.width,
      height: size.height,
      rx: node.kind === "buffer" ? 22 : 12,
      "class": "node-card"
    }, group);

    if (node.kind === "station") {
      const machines = allAssets.filter(function (asset) {
        return asset.kind === "machine" && asset.parent_id === node.id && asset.status === "active";
      }).sort(function (a, b) {
        return (a.sequence || 0) - (b.sequence || 0);
      });
      svgText(group, 0, -34, t("station").toUpperCase(), "node-kind", "middle");
      svgText(group, 0, -10, node.code, "node-code", "middle");
      svgText(group, 0, 13, node.name, "node-name", "middle");
      svgText(group, 0, 36, machines.length + " " + t("machinesCount"), "node-meta", "middle");
      if (node.is_line_entry) svgText(group, 0, 51, t("lineEntryTag"), "node-entry", "middle");
    } else {
      svgText(group, 0, -17, t("buffer").toUpperCase(), "node-kind", "middle");
      svgText(group, 0, 7, node.code, "node-code", "middle");
      svgText(
        group,
        0,
        29,
        node.name + (node.buffer_capacity ? " · " + t("bufferCapacityLabel") + " " + node.buffer_capacity : ""),
        "node-name",
        "middle"
      );
      if (node.is_line_entry) svgText(group, 0, 44, t("lineEntryTag"), "node-entry", "middle");
    }
    const title = svgElement("title", {}, group);
    title.textContent = kindLabel(node.kind) + ": " + node.name + " (" + node.code + ")";
  }

  function renderInspector() {
    const asset = selectedAsset();
    const editable = canEdit();
    show("#inspector-empty", !asset);
    show("#asset-form", Boolean(asset && editable));
    show("#asset-readonly", Boolean(asset && !editable));
    show("#machine-list-panel", Boolean(asset && asset.kind === "station"));
    show("#flow-link-form", editable && Boolean(state.selectedLineId));
    show("#flow-link-list-panel", Boolean(state.selectedLineId));

    if (!asset) {
      $("#machine-list").replaceChildren();
      renderFlowLinks();
      return;
    }

    if (!editable) {
      const readOnly = $("#asset-readonly");
      readOnly.replaceChildren();
      const values = [
        [t("assetKind"), kindLabel(asset.kind)],
        [t("assetCode"), asset.code],
        [t("assetName"), asset.name],
        [t("parent"), asset.parent_id || "—"]
      ];
      if (Object.keys(asset.attributes || {}).length) {
        values.push([t("assetAttributes"), JSON.stringify(asset.attributes, null, 2)]);
      }
      if (asset.is_line_entry) values.push([t("lineEntry"), t("active")]);
      if (asset.kind === "station" && asset.parallel_policy) {
        values.push([t("parallelPolicy"), asset.parallel_policy]);
      }
      if (asset.kind === "buffer" && asset.buffer_capacity != null) {
        values.push([t("bufferCapacity"), String(asset.buffer_capacity)]);
      }
      values.forEach(function (pair) {
        const row = document.createElement("div");
        const label = document.createElement("span");
        label.textContent = pair[0] + ": ";
        row.appendChild(label);
        row.appendChild(document.createTextNode(pair[1]));
        readOnly.appendChild(row);
      });
    } else {
      const form = $("#asset-form");
      form.elements.code.value = asset.code || "";
      form.elements.name.value = asset.name || "";
      form.elements.attributes.value = JSON.stringify(asset.attributes || {}, null, 2);
      form.elements.is_line_entry.checked = asset.is_line_entry === true;
      form.elements.parallel_policy.value = asset.parallel_policy || "";
      form.elements.buffer_capacity.value = asset.buffer_capacity == null ? "" : String(asset.buffer_capacity);
      form.elements.sequence.value = asset.sequence == null ? "" : String(asset.sequence);
      show("#entry-field", asset.kind === "station" || asset.kind === "buffer");
      show("#parallel-field", asset.kind === "station");
      show("#capacity-field", asset.kind === "buffer");
      show("#sequence-field", asset.kind === "machine");
      const parent = getActiveModel().assets.find(function (item) { return item.id === asset.parent_id; });
      $("#asset-parent").textContent = t("parent") + ": " + (parent ? parent.name + " · " + parent.code : "—");
    }

    renderMachineList(asset);
    renderFlowLinks();
  }

  function renderMachineList(asset) {
    const panel = $("#machine-list");
    panel.replaceChildren();
    if (asset.kind !== "station") return;
    const model = getActiveModel();
    const machines = model.assets.filter(function (item) {
      return item.kind === "machine" && item.parent_id === asset.id && item.status === "active";
    }).sort(function (a, b) { return (a.sequence || 0) - (b.sequence || 0); });
    if (!machines.length) {
      const note = document.createElement("p");
      note.className = "muted";
      note.textContent = t("noMachines");
      panel.appendChild(note);
      return;
    }
    machines.forEach(function (machine) {
      const row = document.createElement("div");
      row.className = "machine-row";
      const label = document.createElement("span");
      label.textContent = machine.code + " · " + machine.name + " · #" + machine.sequence;
      row.appendChild(label);
      if (canEdit()) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "secondary";
        button.textContent = t("selectMachine");
        button.addEventListener("click", function () {
          state.selectedAssetId = machine.id;
          renderBoard();
        });
        row.appendChild(button);
      }
      panel.appendChild(row);
    });
  }

  function renderFlowLinks() {
    const model = getActiveModel();
    const panel = $("#flow-link-list");
    panel.replaceChildren();
    if (!model || !state.selectedLineId) return;
    const nodeIds = new Set(state.renderNodes.map(function (node) { return node.id; }));
    const links = (model.flow_links || []).filter(function (link) {
      return nodeIds.has(link.source_asset_id) && nodeIds.has(link.target_asset_id);
    });
    links.forEach(function (link, index) {
      const source = model.assets.find(function (asset) { return asset.id === link.source_asset_id; });
      const target = model.assets.find(function (asset) { return asset.id === link.target_asset_id; });
      const row = document.createElement("div");
      row.className = "flow-link-row";
      const label = document.createElement("span");
      label.textContent = (source ? source.code : link.source_asset_id) + " → " +
        (target ? target.code : link.target_asset_id);
      row.appendChild(label);
      if (canEdit()) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "secondary";
        button.textContent = t("removeLink");
        button.addEventListener("click", function () {
          const draftLinkIndex = state.draft.flow_links.findIndex(function (candidate) {
            return candidate.source_asset_id === link.source_asset_id &&
              candidate.target_asset_id === link.target_asset_id &&
              candidate.kind === link.kind;
          });
          if (draftLinkIndex >= 0) {
            state.draft.flow_links.splice(draftLinkIndex, 1);
            markDirty();
            renderBoard();
          }
        });
        row.appendChild(button);
      }
      panel.appendChild(row);
    });
    if (canEdit()) {
      const sourceSelect = $("#flow-link-form").elements.source_asset_id;
      const targetSelect = $("#flow-link-form").elements.target_asset_id;
      [sourceSelect, targetSelect].forEach(function (select) {
        const current = select.value;
        select.replaceChildren();
        state.renderNodes.forEach(function (node) {
          const option = document.createElement("option");
          option.value = node.id;
          option.textContent = node.code + " · " + node.name;
          select.appendChild(option);
        });
        if (state.renderNodes.some(function (node) { return node.id === current; })) select.value = current;
      });
    }
  }

  function renderCapability() {
    const panel = $("#capability-panel");
    const list = $("#capability-warnings");
    list.replaceChildren();
    if (state.mode !== "published" || !state.published) {
      const pending = state.mode === "draft" && Boolean(state.draft);
      show(panel, pending);
      panel.classList.toggle("is-pending", pending);
      if (pending) {
        $("#capability-summary").textContent = t("capabilityAfterPublish");
        list.replaceChildren();
      }
      return;
    }
    panel.classList.remove("is-pending");
    const report = state.published.capability_report || {};
    show(panel, true);
    const warnings = report.warnings || [];
    $("#capability-summary").textContent = warnings.length
      ? t("warningCount") + ": " + warnings.length
      : t("topologySupported");
    warnings.forEach(function (warning) {
      const item = document.createElement("li");
      const codeMap = {
        PRODUCTION_LINE_ENTRY_REQUIRED: "entryRequired",
        FLOW_UNREACHABLE_NODES: "unreachableNodes",
        FLOW_CYCLE: "flowCycle",
        FLOW_SELF_LOOP: "selfLoop",
        FLOW_LINK_ENDPOINT_UNSUPPORTED: "unsupportedEndpoint",
        FLOW_LINK_CROSSES_PRODUCTION_LINES: "crossLineLink",
        PARALLEL_POLICY_REQUIRED: "parallelPolicyRequired",
        UNSUPPORTED_PARALLEL_POLICY: "unsupportedParallelPolicy"
      };
      item.textContent = t(codeMap[warning.code] || "warning") + " · " +
        (warning.asset_ids || []).join(", ");
      list.appendChild(item);
    });
  }

  function canEditCalendar() {
    return Boolean(state.factory && EDIT_ROLES.has(state.factory.your_role));
  }

  function calendarApiUrl() {
    if (!state.factory || !state.selectedLineId) return null;
    return "/api/v1/factories/" + encodeURIComponent(state.factory.id) +
      "/production-lines/" + encodeURIComponent(state.selectedLineId) + "/calendar";
  }

  function calendarRowLabel(row) {
    const typeLabel = row.row_type === "shift"
      ? t("calendarShift")
      : row.row_type === "exception"
        ? t("calendarException")
        : t("calendarPlannedStop");
    const parts = [typeLabel];
    if (row.row_type === "shift") {
      parts.push(row.shift_code || "");
      parts.push(t(["", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][row.weekday] || "calendarWeekday"));
    } else {
      if (row.date) parts.push(row.date);
      else if (row.weekday) parts.push(t(["", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][row.weekday] || "calendarWeekday"));
      if (row.exception_kind) parts.push(t(row.exception_kind === "non_working" ? "nonWorking" : "extraWorking"));
    }
    if (row.start_local_time && row.end_local_time) {
      parts.push(row.start_local_time + "–" + row.end_local_time);
    }
    if (row.start_utc_offset || row.end_utc_offset) {
      parts.push([row.start_utc_offset, row.end_utc_offset].filter(Boolean).join(" / "));
    }
    if (row.valid_from || row.valid_to) {
      parts.push([row.valid_from || "…", row.valid_to || "…"].join(" → "));
    }
    if (row.note) parts.push(row.note);
    if (row.reason) parts.push(row.reason);
    return parts.filter(Boolean).join(" · ");
  }

  function renderCalendar() {
    const panel = $("#calendar-panel");
    if (!panel) return;
    const available = Boolean(state.factory && state.selectedLineId);
    show(panel, available);
    if (!available) return;

    $("#calendar-timezone").textContent = t("factoryTimezoneLabel") + ": " + state.factory.timezone;
    const calendar = state.calendar;
    $("#calendar-revision").textContent = t("calendarRevision") + " " + (calendar ? calendar.revision : "…");
    const list = $("#calendar-row-list");
    list.replaceChildren();

    if (!calendar) {
      const loading = document.createElement("p");
      loading.className = "muted";
      loading.textContent = t("calendarLoading");
      list.appendChild(loading);
    } else if (!calendar.rows.length) {
      const empty = document.createElement("p");
      empty.className = "muted";
      empty.textContent = t("calendarNoRows");
      list.appendChild(empty);
    } else {
      calendar.rows.forEach(function (row, index) {
        const item = document.createElement("div");
        item.className = "calendar-row";
        const label = document.createElement("span");
        label.textContent = calendarRowLabel(row);
        item.appendChild(label);
        if (canEditCalendar()) {
          const remove = document.createElement("button");
          remove.type = "button";
          remove.className = "secondary";
          remove.textContent = t("removeLink");
          remove.addEventListener("click", function () {
            state.calendar.rows.splice(index, 1);
            state.calendarDirty = true;
            renderCalendar();
          });
          item.appendChild(remove);
        }
        list.appendChild(item);
      });
    }

    const editable = canEditCalendar() && Boolean(calendar);
    show("#calendar-row-form", editable);
    show("#calendar-save-button", canEditCalendar());
    show("#calendar-reload-button", canEditCalendar());
    $("#calendar-save-button").disabled = !editable || !state.calendarDirty;
    $("#calendar-state").textContent = !calendar
      ? t("calendarLoading")
      : state.calendarDirty
        ? t("calendarDirty")
        : canEditCalendar()
          ? ""
          : t("calendarReadOnly");
    if (editable) updateCalendarFormFields();
  }

  function updateCalendarFormFields() {
    const form = $("#calendar-row-form");
    if (!form) return;
    const type = form.elements.row_type.value;
    const isShift = type === "shift";
    const isException = type === "exception";
    const isStop = type === "planned_stop";
    const isFullDayNonWorking = isException &&
      form.elements.exception_kind.value === "non_working" &&
      !form.elements.start_local_time.value &&
      !form.elements.end_local_time.value;
    form.querySelectorAll(".calendar-shift-only").forEach(function (item) {
      show(item, isShift);
    });
    form.querySelectorAll(".calendar-validity-field").forEach(function (item) {
      show(item, isShift || isStop);
    });
    form.querySelectorAll(".calendar-exception-only").forEach(function (item) {
      show(item, isException);
    });
    form.querySelectorAll(".calendar-weekday-field").forEach(function (item) {
      show(item, isShift || isStop);
    });
    form.querySelectorAll(".calendar-date-field").forEach(function (item) {
      show(item, isException || isStop);
    });
    form.querySelectorAll(".calendar-offset-fields").forEach(function (item) {
      show(item, isException || isStop);
    });
    form.querySelectorAll(".calendar-time-field").forEach(function (item) {
      show(item, isShift || isStop || isException);
    });

    form.elements.shift_code.required = isShift;
    form.elements.weekday.required = isShift;
    form.elements.date.required = isException;
    form.elements.start_local_time.required = isShift || isStop ||
      (isException && form.elements.exception_kind.value === "extra_working");
    form.elements.end_local_time.required = form.elements.start_local_time.required;
    form.elements.exception_kind.required = isException;
    form.elements.start_utc_offset.disabled = isShift || isFullDayNonWorking;
    form.elements.end_utc_offset.disabled = isShift || isFullDayNonWorking;
    if (isShift || isFullDayNonWorking) {
      form.elements.start_utc_offset.value = "";
      form.elements.end_utc_offset.value = "";
    }
  }

  async function loadCalendar() {
    const requestedLineId = state.selectedLineId;
    const url = calendarApiUrl();
    if (!url) {
      state.calendar = null;
      state.calendarEtag = null;
      state.calendarLineId = null;
      state.calendarDirty = false;
      renderCalendar();
      return;
    }
    state.calendar = null;
    state.calendarEtag = null;
    state.calendarLineId = state.selectedLineId;
    renderCalendar();
    try {
      const result = await api(url, { withMeta: true });
      if (requestedLineId !== state.selectedLineId) return;
      state.calendarLineId = requestedLineId;
      state.calendar = result.data;
      state.calendarEtag = result.etag;
      state.calendarDirty = false;
      renderCalendar();
    } catch (error) {
      $("#calendar-state").textContent = error.message;
      setMessage(error.message, "error");
    }
  }

  function addCalendarRow(event) {
    event.preventDefault();
    if (!canEditCalendar() || !state.calendar) return;
    const form = event.currentTarget;
    const raw = payload(form);
    const type = raw.row_type;
    const row = { row_type: type };

    if (type === "shift") {
      if (!raw.shift_code || !raw.start_local_time || !raw.end_local_time) {
        setMessage(t("calendarAddError"), "error");
        return;
      }
      row.shift_code = raw.shift_code.trim();
      row.weekday = Number(raw.weekday);
      row.start_local_time = raw.start_local_time;
      row.end_local_time = raw.end_local_time;
      if (raw.valid_from) row.valid_from = raw.valid_from;
      if (raw.valid_to) row.valid_to = raw.valid_to;
    } else if (type === "exception") {
      const hasStart = Boolean(raw.start_local_time);
      const hasEnd = Boolean(raw.end_local_time);
      if (!raw.date || !raw.exception_kind || hasStart !== hasEnd ||
          (!hasStart && (raw.start_utc_offset || raw.end_utc_offset))) {
        setMessage(t("calendarAddError"), "error");
        return;
      }
      row.date = raw.date;
      row.exception_kind = raw.exception_kind;
      if (hasStart && hasEnd) {
        row.start_local_time = raw.start_local_time;
        row.end_local_time = raw.end_local_time;
      }
      if (raw.start_utc_offset) row.start_utc_offset = raw.start_utc_offset.trim();
      if (raw.end_utc_offset) row.end_utc_offset = raw.end_utc_offset.trim();
    } else {
      if ((!raw.date && !raw.weekday) || (raw.date && raw.weekday) ||
          !raw.start_local_time || !raw.end_local_time) {
        setMessage(t("calendarAddError"), "error");
        return;
      }
      // A planned stop is dated when a date is entered; otherwise it repeats weekly.
      if (raw.date) row.date = raw.date;
      else row.weekday = Number(raw.weekday);
      row.start_local_time = raw.start_local_time;
      row.end_local_time = raw.end_local_time;
      if (raw.valid_from) row.valid_from = raw.valid_from;
      if (raw.valid_to) row.valid_to = raw.valid_to;
      if (raw.start_utc_offset) row.start_utc_offset = raw.start_utc_offset.trim();
      if (raw.end_utc_offset) row.end_utc_offset = raw.end_utc_offset.trim();
    }
    if (raw.note && raw.note.trim()) row.note = raw.note.trim();
    if (raw.reason && raw.reason.trim()) row.reason = raw.reason.trim();

    state.calendar.rows.push(row);
    state.calendarDirty = true;
    form.reset();
    updateCalendarFormFields();
    renderCalendar();
    setMessage(t("calendarRowAdded"), "success");
  }

  function durationLabel(milliseconds) {
    const total = Math.max(0, Math.floor(milliseconds));
    const hours = Math.floor(total / 3_600_000);
    const minutes = Math.floor((total % 3_600_000) / 60_000);
    const seconds = (total % 60_000) / 1000;
    const parts = [];
    if (hours) parts.push(hours + " " + t("calendarHours"));
    if (minutes) parts.push(minutes + " " + t("calendarMinutes"));
    if (seconds || !parts.length) {
      const secondsText = Number.isInteger(seconds) ? String(seconds) : seconds.toFixed(3);
      parts.push(secondsText + " " + t("calendarSeconds"));
    }
    return parts.join(" ");
  }

  async function evaluateCalendar(event) {
    event.preventDefault();
    const url = calendarApiUrl();
    if (!url || !state.calendar) return;
    if (state.calendarDirty) {
      setMessage(t("calendarSaveBeforeSwitch"), "error");
      return;
    }
    const form = payload(event.currentTarget);
    const output = $("#calendar-evaluation");
    output.replaceChildren();
    show(output, false);
    try {
      const result = await api(url + "/evaluate", {
        method: "POST",
        body: JSON.stringify({
          period_start: form.period_start.trim(),
          period_end: form.period_end.trim()
        })
      });
      const heading = document.createElement("p");
      heading.className = result.available ? "calendar-result-success" : "calendar-result-warning";
      heading.textContent = result.available ? t("calendarAvailable") : t("calendarUnavailable");
      output.appendChild(heading);

      if (result.available) {
        const scheduled = document.createElement("p");
        scheduled.textContent = t("calendarScheduledDuration") + ": " +
          durationLabel(result.t_sched_milliseconds);
        output.appendChild(scheduled);
        const planned = document.createElement("p");
        planned.textContent = t("calendarPlannedDuration") + ": " +
          durationLabel(result.t_plan_milliseconds);
        output.appendChild(planned);
      } else {
        const reason = document.createElement("p");
        reason.textContent = result.reason === "CALENDAR_DST_UNRESOLVED"
          ? result.reason
          : String(result.reason || "");
        output.appendChild(reason);
      }
      (result.warnings || []).forEach(function (warning) {
        const item = document.createElement("p");
        item.className = "muted";
        if (warning.code === "EXTRA_WORKING_WITHIN_SHIFT") {
          item.textContent = t("calendarExtraContained") + " · " + warning.date;
        } else {
          item.textContent = t("calendarUnresolvedDate") + ": " +
            warning.date + " · " + warning.field + " · " + warning.reason;
        }
        output.appendChild(item);
      });
      show(output, true);
    } catch (error) {
      const item = document.createElement("p");
      item.className = "calendar-result-warning";
      item.textContent = error.message;
      output.appendChild(item);
      show(output, true);
    }
  }

  async function saveCalendar() {
    const url = calendarApiUrl();
    if (!canEditCalendar() || !state.calendar || !state.calendarDirty || !url) return;
    try {
      const saved = await api(url, {
        method: "PUT",
        headers: { "If-Match": state.calendarEtag },
        body: JSON.stringify({ rows: state.calendar.rows }),
        withMeta: true
      });
      state.calendar = saved.data;
      state.calendarEtag = saved.etag;
      state.calendarDirty = false;
      renderCalendar();
      setMessage(t("calendarSaved"), "success");
    } catch (error) {
      setMessage(error.message, "error");
      if (error.status === 412) $("#calendar-state").textContent = t("calendarStale");
    }
  }

  async function reloadCalendar() {
    if (state.calendarDirty) {
      // Reload is explicit and discards only the unsaved calendar draft.
      state.calendarDirty = false;
    }
    await loadCalendar();
  }

  function markDirty() {
    state.dirty = true;
    renderToolbar();
    renderInspector();
  }

  function cleanDraftPayload() {
    return {
      assets: state.draft.assets.map(function (asset) {
        return {
          id: asset.id,
          kind: asset.kind,
          code: asset.code,
          name: asset.name,
          parent_id: asset.parent_id == null ? null : asset.parent_id,
          status: asset.status || "active",
          is_line_entry: asset.is_line_entry == null ? false : asset.is_line_entry,
          attributes: asset.attributes || {},
          sequence: asset.sequence == null ? null : asset.sequence,
          parallel_policy: asset.parallel_policy == null ? null : asset.parallel_policy,
          buffer_capacity: asset.buffer_capacity == null ? null : asset.buffer_capacity,
          layout_x: asset.layout_x == null ? null : asset.layout_x,
          layout_y: asset.layout_y == null ? null : asset.layout_y
        };
      }),
      flow_links: state.draft.flow_links.map(function (link) {
        return {
          source_asset_id: link.source_asset_id,
          target_asset_id: link.target_asset_id,
          kind: link.kind || "material_flow"
        };
      })
    };
  }

  async function saveDraft() {
    if (!canEdit() || !state.dirty) return;
    try {
      const saved = await api(
        "/api/v1/factories/" + encodeURIComponent(state.factory.id) + "/model-draft",
        {
          method: "PUT",
          headers: { "If-Match": state.draftEtag },
          body: JSON.stringify(cleanDraftPayload()),
          withMeta: true
        }
      );
      state.draft = saved.data;
      state.draftEtag = saved.etag;
      state.dirty = false;
      state.selectedAssetId = null;
      renderWorkspace();
      setMessage(t("saved"), "success");
    } catch (error) {
      setMessage(error.message, "error");
      if (error.status === 412) show("#reload-draft-button", true);
    }
  }

  async function reloadDraft() {
    if (!state.factory || !EDIT_ROLES.has(state.factory.your_role)) return;
    try {
      const loaded = await api(
        "/api/v1/factories/" + encodeURIComponent(state.factory.id) + "/model-draft",
        { withMeta: true }
      );
      state.draft = loaded.data;
      state.draftEtag = loaded.etag;
      state.mode = "draft";
      state.dirty = false;
      state.selectedAssetId = null;
      renderWorkspace();
      setMessage(t("reloadSuccess"), "success");
    } catch (error) {
      setMessage(error.message, "error");
    }
  }

  async function applyTemplate() {
    if (!canEdit() || !state.draft || state.draft.assets.length) return;
    try {
      const result = await api(
        "/api/v1/factories/" + encodeURIComponent(state.factory.id) + "/templates/packaging",
        { method: "POST", body: "{}", withMeta: true }
      );
      state.draft = result.data.draft;
      state.draftEtag = result.etag;
      state.dirty = false;
      state.selectedAssetId = null;
      renderWorkspace();
      setMessage(t("templateSuccess"), "success");
    } catch (error) {
      setMessage(error.message, "error");
    }
  }

  async function publishModel() {
    if (!canPublish()) return;
    if (state.dirty) {
      setMessage(t("saveFirst"), "error");
      return;
    }
    try {
      const published = await api(
        "/api/v1/factories/" + encodeURIComponent(state.factory.id) + "/model-versions",
        { method: "POST", headers: { "If-Match": state.draftEtag } }
      );
      const versions = await api(
        "/api/v1/factories/" + encodeURIComponent(state.factory.id) + "/model-versions"
      );
      state.versions = versions.items || [];
      state.published = published;
      state.mode = "published";
      state.selectedAssetId = null;
      renderWorkspace();
      setMessage(t("publishSuccess"), "success");
    } catch (error) {
      setMessage(error.message, "error");
      if (error.status === 412) show("#reload-draft-button", true);
    }
  }

  function nextCode(prefix) {
    const allCodes = new Set((state.draft.assets || []).map(function (asset) { return asset.code; }));
    let number = 1;
    let code;
    do {
      code = prefix + "-" + String(number).padStart(2, "0");
      number += 1;
    } while (allCodes.has(code));
    return code;
  }

  function addNode(kind) {
    if (!canEdit() || !state.selectedLineId) return;
    const model = state.draft;
    let asset;
    if (kind === "station") {
      asset = {
        id: crypto.randomUUID(),
        kind: "station",
        code: nextCode("ST"),
        name: t("newStation"),
        parent_id: state.selectedLineId,
        status: "active",
        is_line_entry: false,
        attributes: {},
        sequence: null,
        parallel_policy: null,
        buffer_capacity: null,
        layout_x: null,
        layout_y: null
      };
    } else if (kind === "buffer") {
      asset = {
        id: crypto.randomUUID(),
        kind: "buffer",
        code: nextCode("BUF"),
        name: t("newBuffer"),
        parent_id: state.selectedLineId,
        status: "active",
        is_line_entry: false,
        attributes: {},
        sequence: null,
        parallel_policy: null,
        buffer_capacity: 1,
        layout_x: null,
        layout_y: null
      };
    } else {
      const parent = selectedAsset();
      if (!parent || parent.kind !== "station") {
        setMessage(t("selectStationFirst"), "error");
        return;
      }
      const usedSequences = new Set(model.assets.filter(function (item) {
        return item.kind === "machine" && item.parent_id === parent.id && item.status === "active";
      }).map(function (item) { return item.sequence; }));
      let sequence = 1;
      while (usedSequences.has(sequence)) sequence += 1;
      asset = {
        id: crypto.randomUUID(),
        kind: "machine",
        code: nextCode("M"),
        name: t("newMachine"),
        parent_id: parent.id,
        status: "active",
        is_line_entry: false,
        attributes: {},
        sequence: sequence,
        parallel_policy: null,
        buffer_capacity: null,
        layout_x: null,
        layout_y: null
      };
    }
    model.assets.push(asset);
    state.selectedAssetId = asset.id;
    markDirty();
    renderBoard();
    setMessage(t("nodeSavedLocally"), "success");
  }

  function applyAssetForm(event) {
    event.preventDefault();
    if (!canEdit()) return;
    const asset = selectedAsset();
    if (!asset) return;
    const form = payload(event.currentTarget);
    let attributes;
    try {
      attributes = JSON.parse(String(form.attributes || "{}"));
    } catch (_) {
      setMessage(t("invalidAttributesJson"), "error");
      return;
    }
    if (!attributes || typeof attributes !== "object" || Array.isArray(attributes)) {
      setMessage(t("invalidAttributesJson"), "error");
      return;
    }
    asset.code = String(form.code || "").trim();
    asset.name = String(form.name || "").trim();
    asset.attributes = attributes;
    if (asset.kind === "station" || asset.kind === "buffer") {
      asset.is_line_entry = $("#asset-form").elements.is_line_entry.checked;
    }
    if (asset.kind === "station") {
      asset.parallel_policy = form.parallel_policy || null;
    } else if (asset.kind === "buffer") {
      asset.buffer_capacity = form.buffer_capacity === "" ? null : Number(form.buffer_capacity);
    } else if (asset.kind === "machine") {
      asset.sequence = Number(form.sequence);
    }
    markDirty();
    renderBoard();
    setMessage(t("nodeSavedLocally"), "success");
  }

  function addFlowLink(event) {
    event.preventDefault();
    if (!canEdit()) return;
    const form = payload(event.currentTarget);
    const source = form.source_asset_id;
    const target = form.target_asset_id;
    const duplicate = state.draft.flow_links.some(function (link) {
      return link.source_asset_id === source &&
        link.target_asset_id === target &&
        link.kind === "material_flow";
    });
    if (duplicate) {
      setMessage(t("duplicateFlowLink"), "error");
      return;
    }
    state.draft.flow_links.push({
      source_asset_id: source,
      target_asset_id: target,
      kind: "material_flow"
    });
    markDirty();
    renderBoard();
    setMessage(t("nodeSavedLocally"), "success");
  }

  function pointInSvg(event, svg) {
    const point = svg.createSVGPoint();
    point.x = event.clientX;
    point.y = event.clientY;
    const matrix = svg.getScreenCTM();
    if (!matrix) return { x: 0, y: 0 };
    const transformed = point.matrixTransform(matrix.inverse());
    return { x: transformed.x, y: transformed.y };
  }

  function findNodeGroup(svg, id) {
    return Array.from(svg.querySelectorAll("[data-node-id]")).find(function (group) {
      return group.getAttribute("data-node-id") === id;
    }) || null;
  }

  function installBoardPointerEvents() {
    const svg = $("#model-board");
    svg.addEventListener("click", function (event) {
      const group = event.target.closest("[data-node-id]");
      if (!group) return;
      state.selectedAssetId = group.getAttribute("data-node-id");
      renderBoard();
    });
    svg.addEventListener("pointerdown", function (event) {
      if (!canEdit()) return;
      const group = event.target.closest("[data-node-id]");
      if (!group) return;
      const id = group.getAttribute("data-node-id");
      const current = state.renderPositions.get(id);
      if (!current) return;
      const point = pointInSvg(event, svg);
      state.selectedAssetId = id;
      const asset = state.draft.assets.find(function (item) { return item.id === id; });
      state.dragging = {
        id: id,
        pointerId: event.pointerId,
        offsetX: point.x - current.x,
        offsetY: point.y - current.y,
        originalLayoutX: asset ? asset.layout_x : null,
        originalLayoutY: asset ? asset.layout_y : null,
        moved: false
      };
      try { svg.setPointerCapture(event.pointerId); } catch (_) { /* pointer capture may be unavailable */ }
      renderInspector();
    });
    svg.addEventListener("pointermove", function (event) {
      if (!state.dragging || state.dragging.pointerId !== event.pointerId) return;
      const point = pointInSvg(event, svg);
      const x = point.x - state.dragging.offsetX;
      const y = point.y - state.dragging.offsetY;
      const asset = state.draft.assets.find(function (item) { return item.id === state.dragging.id; });
      if (!asset) return;
      asset.layout_x = x;
      asset.layout_y = y;
      state.renderPositions.set(asset.id, { x: x, y: y, stored: true });
      const group = findNodeGroup(svg, asset.id);
      if (group) group.setAttribute("transform", "translate(" + x + " " + y + ")");
      state.dragging.moved = true;
    });
    svg.addEventListener("pointerup", function (event) {
      if (!state.dragging || state.dragging.pointerId !== event.pointerId) return;
      const moved = state.dragging.moved;
      state.dragging = null;
      if (moved) {
        markDirty();
        renderBoard();
      }
    });
    svg.addEventListener("pointercancel", function () {
      if (state.dragging && state.draft) {
        const asset = state.draft.assets.find(function (item) {
          return item.id === state.dragging.id;
        });
        if (asset) {
          asset.layout_x = state.dragging.originalLayoutX;
          asset.layout_y = state.dragging.originalLayoutY;
        }
      }
      state.dragging = null;
      renderBoard();
    });
    svg.addEventListener("keydown", function (event) {
      const group = event.target.closest("[data-node-id]");
      if (!group) return;
      const id = group.getAttribute("data-node-id");
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        state.selectedAssetId = id;
        renderBoard();
        const selectedGroup = findNodeGroup(svg, id);
        if (selectedGroup) selectedGroup.focus();
        return;
      }
      if (!canEdit()) return;
      const movement = {
        ArrowLeft: [-20, 0],
        ArrowRight: [20, 0],
        ArrowUp: [0, -20],
        ArrowDown: [0, 20]
      }[event.key];
      if (!movement) return;
      event.preventDefault();
      const position = state.renderPositions.get(id);
      const asset = state.draft.assets.find(function (item) { return item.id === id; });
      if (!position || !asset) return;
      asset.layout_x = position.x + movement[0];
      asset.layout_y = position.y + movement[1];
      state.selectedAssetId = id;
      markDirty();
      renderBoard();
      const nextGroup = findNodeGroup(svg, id);
      if (nextGroup) nextGroup.focus();
    });
  }

  async function createFactoryAndAssignSelf(event) {
    event.preventDefault();
    if (!state.currentUser) return;
    const form = payload(event.currentTarget);
    try {
      const factory = await api("/api/v1/admin/factories", {
        method: "POST",
        body: JSON.stringify({
          name: form.name,
          timezone: form.timezone,
          language: form.language,
          unit_system: form.unit_system
        })
      });
      await api(
        "/api/v1/admin/users/" + encodeURIComponent(state.currentUser.id) + "/factory-memberships",
        {
          method: "POST",
          body: JSON.stringify({ factory_id: factory.id, role: "Factory Manager" })
        }
      );
      requireReauthentication(t("factoryCreatedReauth"));
    } catch (error) {
      setMessage(error.message || t("createFactoryError"), "error");
    }
  }

  function initializeEvents() {
    $("#language-toggle").addEventListener("click", function () {
      setLanguage(state.language === "ar" ? "en" : "ar");
    });
    $("#setup-form").addEventListener("submit", async function (event) {
      event.preventDefault();
      const form = payload(event.currentTarget);
      try {
        await api("/api/v1/setup/initial-admin", {
          method: "POST",
          headers: { "X-Setup-Token": form.setupToken },
          body: JSON.stringify({
            organization_name: form.organizationName,
            organization_slug: form.organizationSlug,
            admin_name: form.adminName,
            admin_email: form.adminEmail,
            password: form.adminPassword
          })
        });
        setMessage(t("setupSuccess"), "success");
        await login(form.organizationSlug, form.adminEmail, form.adminPassword);
      } catch (error) {
        setMessage(error.message || t("authError"), "error");
      }
    });
    $("#login-form").addEventListener("submit", async function (event) {
      event.preventDefault();
      const form = payload(event.currentTarget);
      try {
        await login(form.organizationSlug, form.email, form.password);
      } catch (error) {
        setMessage(error.message || t("authError"), "error");
      }
    });
    $("#password-form").addEventListener("submit", async function (event) {
      event.preventDefault();
      const form = payload(event.currentTarget);
      try {
        await api("/api/v1/auth/change-password", {
          method: "POST",
          body: JSON.stringify({
            current_password: form.currentPassword,
            new_password: form.newPassword
          })
        });
        state.csrfToken = null;
        $("#account-panel").dataset.authenticated = "false";
        show("#account-panel", false);
        show("#factory-workspace", false);
        show("#login-panel", true);
        setLoginPrefill();
        setMessage(t("passwordChanged"), "success");
      } catch (error) {
        setMessage(error.message || t("authError"), "error");
      }
    });
    $("#logout-button").addEventListener("click", async function () {
      try {
        await api("/api/v1/auth/logout", { method: "POST", body: "{}" });
      } catch (_) {
        /* An expired session is already signed out. */
      }
      state.csrfToken = null;
      $("#account-panel").dataset.authenticated = "false";
      show("#account-panel", false);
      show("#factory-workspace", false);
      show("#login-panel", true);
      setMessage(t("loggedOut"), "success");
    });
    $("#create-factory-form").addEventListener("submit", createFactoryAndAssignSelf);
    $("#factory-settings-form").addEventListener("submit", saveFactorySettings);
    $("#admin-factory-select").addEventListener("change", updateFactorySettingsSelection);
    $("#factory-select").addEventListener("change", function (event) {
      if (state.dirty || state.calendarDirty) {
        event.currentTarget.value = state.factory ? state.factory.id : "";
        setMessage(state.calendarDirty ? t("calendarSaveBeforeSwitch") : t("saveOrReloadBeforeSwitch"), "error");
        return;
      }
      loadFactory(event.currentTarget.value);
    });
    $("#model-view-select").addEventListener("change", async function (event) {
      const value = event.currentTarget.value;
      if (state.calendarDirty) {
        event.currentTarget.value = state.mode === "draft"
          ? "draft"
          : "published:" + (state.published ? state.published.version_number : "");
        setMessage(t("calendarSaveBeforeSwitch"), "error");
        return;
      }
      if (state.dirty && value.indexOf("published:") === 0) {
        event.currentTarget.value = "draft";
        setMessage(t("saveOrReloadBeforeSwitch"), "error");
        return;
      }
      if (value === "draft") {
        state.mode = "draft";
        state.published = null;
        state.selectedAssetId = null;
        renderWorkspace();
      } else if (value.indexOf("published:") === 0) {
        const number = Number(value.split(":")[1]);
        try {
          await loadPublishedVersion(number);
        } catch (error) {
          setMessage(error.message, "error");
        }
      }
    });
    $("#line-select").addEventListener("change", async function (event) {
      if (state.calendarDirty) {
        event.currentTarget.value = state.selectedLineId || "";
        setMessage(t("calendarSaveBeforeSwitch"), "error");
        return;
      }
      state.selectedLineId = event.currentTarget.value;
      state.selectedAssetId = null;
      renderBoard();
      await loadCalendar();
    });
    $("#template-button").addEventListener("click", applyTemplate);
    $("#add-station-button").addEventListener("click", function () { addNode("station"); });
    $("#add-buffer-button").addEventListener("click", function () { addNode("buffer"); });
    $("#add-machine-button").addEventListener("click", function () { addNode("machine"); });
    $("#save-draft-button").addEventListener("click", saveDraft);
    $("#reload-draft-button").addEventListener("click", reloadDraft);
    $("#publish-button").addEventListener("click", publishModel);
    $("#asset-form").addEventListener("submit", applyAssetForm);
    $("#flow-link-form").addEventListener("submit", addFlowLink);
    $("#calendar-row-form").addEventListener("submit", addCalendarRow);
    const calendarRowForm = $("#calendar-row-form");
    calendarRowForm.elements.row_type.addEventListener("change", function () {
      [
        "weekday", "date", "shift_code", "start_local_time", "end_local_time",
        "valid_from", "valid_to", "start_utc_offset", "end_utc_offset", "note", "reason"
      ].forEach(function (name) {
        calendarRowForm.elements[name].value = "";
      });
      calendarRowForm.elements.exception_kind.value = "non_working";
      updateCalendarFormFields();
    });
    calendarRowForm.elements.exception_kind.addEventListener("change", updateCalendarFormFields);
    ["start_local_time", "end_local_time"].forEach(function (name) {
      calendarRowForm.elements[name].addEventListener("input", updateCalendarFormFields);
    });
    $("#calendar-evaluate-form").addEventListener("submit", evaluateCalendar);
    $("#calendar-save-button").addEventListener("click", saveCalendar);
    $("#calendar-reload-button").addEventListener("click", reloadCalendar);
    updateCalendarFormFields();
    installBoardPointerEvents();
  }

  window.IDTPModelBoard = Object.freeze({
    getSnapshot: function () {
      return state.lastModelBoardSnapshot || null;
    },
    selectAsset: function (assetId) {
      if (!state.renderNodes.some(function (node) { return node.id === assetId; })) return false;
      state.selectedAssetId = assetId;
      renderBoard();
      return true;
    },
    updatePosition: function (assetId, x, y) {
      if (!canEdit() || !Number.isFinite(x) || !Number.isFinite(y)) return false;
      if (!state.renderNodes.some(function (node) { return node.id === assetId; })) return false;
      const asset = state.draft.assets.find(function (item) { return item.id === assetId; });
      if (!asset) return false;
      asset.layout_x = x;
      asset.layout_y = y;
      state.selectedAssetId = assetId;
      state.renderPositions.set(assetId, { x: x, y: y, stored: true });
      markDirty();
      renderBoard();
      return true;
    }
  });

  async function initialize() {
    setLanguage("ar");
    initializeEvents();
    const status = await api("/api/v1/setup/status");
    $("#system-status").textContent = t("ready");
    $("#system-status").classList.remove("warn");
    if (await refreshSession()) return;
    show("#login-panel", !status.setup_required);
    show("#setup-panel", status.setup_required);
    if (status.setup_required && !status.setup_token_issued) {
      $("#system-status").textContent = t("needToken");
      $("#system-status").classList.add("warn");
      setMessage(t("badConfig"), "error");
    }
  }

  initialize().catch(function (error) {
    $("#system-status").textContent = t("apiUnavailable");
    $("#system-status").classList.add("warn");
    setMessage(error.message, "error");
  });
})();