(() => {
  const $ = (selector) => document.querySelector(selector);
  const state = { language: "ar", csrfToken: null, translations: {
    ar: {
      eyebrow: "بيئة تشغيل محلية", title: "الأساس الصناعي يبدأ من هنا.",
      intro: "واجهة أولية لإعداد المسؤول وتسجيل الدخول وإدارة جلسة الوصول. لا تتصل المنصة بمعدات المصنع ولا ترسل أوامر تحكم.",
      firstRun: "الإعداد الأولي", setupTitle: "إنشاء المؤسسة والمسؤول الأول",
      setupHint: "أنشئ رمز الإعداد من سطر أوامر الخادم، ثم أدخله هنا. لا توجد كلمة مرور افتراضية.",
      setupToken: "رمز الإعداد لمرة واحدة", orgName: "اسم المؤسسة", orgSlug: "معرّف المؤسسة",
      adminName: "اسم المسؤول", adminEmail: "البريد الإلكتروني", password: "كلمة المرور",
      createAdmin: "إنشاء المسؤول الأول", signIn: "الدخول المحلي", loginTitle: "تسجيل الدخول",
      signInButton: "دخول", sessionActive: "جلسة فعالة", changePassword: "تغيير كلمة المرور المؤقتة",
      currentPassword: "كلمة المرور الحالية", newPassword: "كلمة المرور الجديدة",
      updatePassword: "تحديث كلمة المرور", logout: "تسجيل الخروج",
      needToken: "التثبيت يحتاج رمز إعداد. نفّذ أمر issue-setup-token على الخادم.",
      ready: "الخدمة جاهزة", setupDone: "الإعداد مكتمل. سجّل الدخول.",
      authError: "تعذر إكمال الطلب. تحقق من البيانات أو الصلاحيات.",
      loginSuccess: "تم تسجيل الدخول.", passwordChanged: "تم تحديث كلمة المرور. سجّل الدخول من جديد.",
      loggedOut: "تم تسجيل الخروج.", welcome: "مرحباً، ", setupSuccess: "تم إنشاء المؤسسة والمسؤول الأول. جارٍ تسجيل الدخول...",
      badConfig: "لم يُهيأ رمز الإعداد بعد.",
    },
    en: {
      eyebrow: "LOCAL DEPLOYMENT", title: "The industrial foundation starts here.",
      intro: "Initial interface for first-admin setup, sign-in, and session management. The platform does not connect to machine controllers or send control commands.",
      firstRun: "FIRST-RUN SETUP", setupTitle: "Create the organization and first administrator",
      setupHint: "Issue a one-time setup token from the host command line, then enter it here. No default password exists.",
      setupToken: "One-time setup token", orgName: "Organization name", orgSlug: "Organization slug",
      adminName: "Administrator name", adminEmail: "Email address", password: "Password",
      createAdmin: "Create first administrator", signIn: "LOCAL SIGN-IN", loginTitle: "Sign in",
      signInButton: "Sign in", sessionActive: "ACTIVE SESSION", changePassword: "Change temporary password",
      currentPassword: "Current password", newPassword: "New password", updatePassword: "Update password", logout: "Sign out",
      needToken: "This installation needs a setup token. Run issue-setup-token on the host.",
      ready: "Service ready", setupDone: "Setup complete. Sign in.",
      authError: "The request could not be completed. Check the values or your permissions.",
      loginSuccess: "Signed in.", passwordChanged: "Password updated. Please sign in again.",
      loggedOut: "Signed out.", welcome: "Welcome, ", setupSuccess: "Organization and administrator created. Signing in...",
      badConfig: "The setup token has not been issued yet.",
    }
  }};

  function t(key) { return state.translations[state.language][key] || key; }
  function setMessage(message, kind = "") { const el = $("#message"); el.textContent = message; el.className = `message ${kind}`; }
  function show(el, visible) { el.hidden = !visible; }
  function setLanguage(language) {
    state.language = language;
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ar" ? "rtl" : "ltr";
    document.querySelectorAll("[data-i18n]").forEach(el => { el.textContent = t(el.dataset.i18n); });
    $("#language-toggle").textContent = language === "ar" ? "English" : "العربية";
  }
  function payload(form) { return Object.fromEntries(new FormData(form).entries()); }
  async function api(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (state.csrfToken && !["GET", "HEAD"].includes((options.method || "GET").toUpperCase())) headers["X-CSRF-Token"] = state.csrfToken;
    const response = await fetch(path, { credentials: "same-origin", ...options, headers });
    let data = null;
    try { data = response.status === 204 ? null : await response.json(); } catch (_) { data = null; }
    if (!response.ok) throw new Error(data?.detail?.message || data?.detail?.[0]?.msg || `HTTP ${response.status}`);
    return data;
  }
  async function showAccount(data, requiresPasswordChange = false) {
    show($("#setup-panel"), false); show($("#login-panel"), false); show($("#account-panel"), true);
    $("#welcome-heading").textContent = t("welcome") + data.user.full_name;
    $("#account-details").textContent = `${data.organization.name} · ${data.user.email} · ${data.user.memberships.map(m => m.role).join(", ")}`;
    show($("#password-change"), requiresPasswordChange || data.user.must_change_password);
    show($("#logout-button"), true);
  }
  async function refreshSession() {
    try {
      const me = await api("/api/v1/auth/me");
      const csrf = await api("/api/v1/auth/csrf");
      state.csrfToken = csrf.csrf_token;
      await showAccount(me, me.user.must_change_password);
      return true;
    } catch (_) { return false; }
  }
  async function login(organizationSlug, email, password) {
    const data = await api("/api/v1/auth/login", { method: "POST", body: JSON.stringify({ organization_slug: organizationSlug, email, password }) });
    state.csrfToken = data.csrf_token;
    const me = await api("/api/v1/auth/me");
    await showAccount(me, data.requires_password_change);
    setMessage(t("loginSuccess"), "success");
  }
  async function initialize() {
    setLanguage("ar");
    const status = await api("/api/v1/setup/status");
    $("#system-status").textContent = t("ready");
    $("#system-status").classList.remove("warn");
    if (await refreshSession()) return;
    show($("#login-panel"), !status.setup_required);
    show($("#setup-panel"), status.setup_required);
    if (status.setup_required && !status.setup_token_issued) {
      $("#system-status").textContent = t("needToken");
      $("#system-status").classList.add("warn");
      setMessage(t("badConfig"), "error");
    }
  }

  $("#language-toggle").addEventListener("click", () => setLanguage(state.language === "ar" ? "en" : "ar"));
  $("#setup-form").addEventListener("submit", async (event) => {
    event.preventDefault();
    const form = payload(event.currentTarget);
    try {
      await api("/api/v1/setup/initial-admin", {
        method: "POST", headers: { "X-Setup-Token": form.setupToken },
        body: JSON.stringify({ organization_name: form.organizationName, organization_slug: form.organizationSlug,
          admin_name: form.adminName, admin_email: form.adminEmail, password: form.adminPassword })
      });
      setMessage(t("setupSuccess"), "success");
      await login(form.organizationSlug, form.adminEmail, form.adminPassword);
    } catch (error) { setMessage(error.message || t("authError"), "error"); }
  });
  $("#login-form").addEventListener("submit", async (event) => {
    event.preventDefault(); const form = payload(event.currentTarget);
    try { await login(form.organizationSlug, form.email, form.password); }
    catch (error) { setMessage(error.message || t("authError"), "error"); }
  });
  $("#password-form").addEventListener("submit", async (event) => {
    event.preventDefault(); const form = payload(event.currentTarget);
    try {
      await api("/api/v1/auth/change-password", { method: "POST", body: JSON.stringify({ current_password: form.currentPassword, new_password: form.newPassword }) });
      state.csrfToken = null; show($("#account-panel"), false); show($("#login-panel"), true);
      setMessage(t("passwordChanged"), "success");
    } catch (error) { setMessage(error.message || t("authError"), "error"); }
  });
  $("#logout-button").addEventListener("click", async () => {
    try { await api("/api/v1/auth/logout", { method: "POST", body: "{}" }); }
    catch (_) { /* an expired session is already signed out */ }
    state.csrfToken = null; show($("#account-panel"), false); show($("#login-panel"), true); setMessage(t("loggedOut"), "success");
  });

  initialize().catch(error => { $("#system-status").textContent = "API unavailable"; $("#system-status").classList.add("warn"); setMessage(error.message, "error"); });
})();
