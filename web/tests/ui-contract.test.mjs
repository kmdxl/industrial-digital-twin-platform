import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const app = readFileSync(new URL("../assets/app.js", import.meta.url), "utf8");
const board = readFileSync(new URL("../assets/model-board.mjs", import.meta.url), "utf8");
const css = readFileSync(new URL("../assets/app.css", import.meta.url), "utf8");
const nginx = readFileSync(new URL("../../deploy/nginx/default.conf", import.meta.url), "utf8");
const shell = readFileSync(new URL("../src/DashboardApp.tsx", import.meta.url), "utf8");
const viteEntry = readFileSync(new URL("../src/main.tsx", import.meta.url), "utf8");
const flow = readFileSync(new URL("../src/FactoryFlow.tsx", import.meta.url), "utf8");
const packageJson = readFileSync(new URL("../package.json", import.meta.url), "utf8");
const appStyles = readFileSync(new URL("../src/styles.css", import.meta.url), "utf8");

function extractTranslationKeys(source) {
  return new Set(
    Array.from(source.matchAll(/^\s*([A-Za-z][A-Za-z0-9_]*):\s*"/gm))
      .map(function (match) { return match[1]; })
  );
}

function translationSections() {
  const start = app.indexOf("const translations = {");
  const end = app.indexOf("\n  };", start);
  assert.ok(start >= 0 && end > start, "translation dictionaries must be declared");
  const block = app.slice(start, end);
  const arabicStart = block.indexOf("ar: {");
  const englishStart = block.indexOf("en: {");
  assert.ok(arabicStart >= 0 && englishStart > arabicStart);
  return {
    ar: extractTranslationKeys(block.slice(arabicStart + 5, englishStart)),
    en: extractTranslationKeys(block.slice(englishStart + 5))
  };
}

test("the model board is part of the static accessible workspace", function () {
  assert.match(html, /<section id="factory-workspace"/);
  assert.match(html, /<svg id="model-board"/);
  assert.match(html, /<div class="board-scroll" dir="ltr">/);
  assert.match(html, /id="asset-form"/);
  assert.match(html, /name="attributes"/);
  assert.match(html, /id="asset-attributes-help"/);
  assert.match(app, /JSON\.parse\(String\(form\.attributes/);
  assert.match(html, /id="flow-link-form"/);
  assert.match(html, /id="capability-panel"/);
  assert.match(html, /id="factory-demo-notice"/);
  assert.match(html, /type="module" src="\/src\/main\.tsx"/);
  assert.match(app, /saveOrReloadBeforeSwitch/);
});

test("all static JavaScript id selectors resolve to an element in the HTML", function () {
  const ids = new Set(
    Array.from(html.matchAll(/\bid="([^"]+)"/g)).map(function (match) { return match[1]; })
  );
  const selectors = Array.from(app.matchAll(/\$\("#([^"]+)"\)/g))
    .map(function (match) { return match[1]; });
  const unresolved = selectors.filter(function (selector) {
    const match = selector.match(/^[A-Za-z0-9_-]+/);
    return !match || !ids.has(match[0]);
  });
  assert.deepEqual(Array.from(new Set(unresolved)), []);
});

test("HTML and JavaScript translation keys exist in both Arabic and English", function () {
  const dictionaries = translationSections();
  const htmlKeys = new Set(
    Array.from(html.matchAll(/data-i18n(?:-placeholder)?="([^"]+)"/g))
      .map(function (match) { return match[1]; })
  );
  const appKeys = new Set(
    Array.from(app.matchAll(/\bt\("([^"]+)"\)/g))
      .map(function (match) { return match[1]; })
  );
  const expected = new Set([...htmlKeys, ...appKeys]);
  const missingArabic = Array.from(expected).filter(function (key) { return !dictionaries.ar.has(key); });
  const missingEnglish = Array.from(expected).filter(function (key) { return !dictionaries.en.has(key); });
  assert.deepEqual(missingArabic, []);
  assert.deepEqual(missingEnglish, []);
});

test("language switching updates document direction and keeps inline CSS logical", function () {
  assert.match(html, /id="language-toggle"/);
  assert.match(app, /\$\("#language-toggle"\)\.addEventListener\("click", function \(\) \{\s*setLanguage\(state\.language === "ar" \? "en" : "ar"\);/);
  assert.match(app, /document\.documentElement\.lang = language;/);
  assert.match(app, /document\.documentElement\.dir = language === "ar" \? "rtl" : "ltr";/);
  assert.match(css, /padding-inline-start:/);
  assert.doesNotMatch(css, /\b(?:margin|padding|border)-(?:left|right)\s*:/i);
  assert.doesNotMatch(css, /text-align\s*:\s*(?:left|right)\s*;/i);
});

test("Nginx serves the browser ES module with a JavaScript MIME type", function () {
  const moduleLocation = "location ~* " + String.fromCharCode(92) + ".mjs$";
  assert.ok(nginx.includes(moduleLocation));
  assert.ok(nginx.includes("default_type application/javascript;"));
});

test("the UI keeps model data separate from markup and retains a responsive SVG board", function () {
  assert.equal(app.includes(".innerHTML"), false);
  assert.equal(/<script(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/i.test(html), false);
  assert.match(css, /@media\(max-width:760px\)/);
  assert.match(css, /#model-board/);
  assert.match(board, /export function resolveNodePositions/);
});

test("the production calendar UI exposes weekly shifts, exceptions, planned stops, and DST evaluation", function () {
  assert.match(html, /id="calendar-panel"/);
  assert.match(html, /id="calendar-row-form"/);
  assert.match(html, /id="calendar-evaluate-form"/);
  assert.match(html, /id="calendar-evaluation"/);
  assert.match(html, /name="start_utc_offset"/);
  assert.match(html, /name="end_utc_offset"/);
  assert.match(html, /class="two-col calendar-validity-field"/);
  assert.match(html, /name="reason"/);
  assert.match(html, /value="planned_stop"/);
  assert.match(app, /CALENDAR_REVISION_CONFLICT/);
  assert.match(app, /CALENDAR_DST_UNRESOLVED/);
  assert.match(app, /EXTRA_WORKING_WITHIN_SHIFT/);
  assert.match(app, /isFullDayNonWorking/);
  assert.match(app, /start_utc_offset\.disabled = isShift \|\| isFullDayNonWorking/);
  assert.match(app, /headers: \{ "If-Match": state\.calendarEtag \}/);
  assert.match(css, /\.calendar-panel/);
});


test("factory creation and organization-admin settings expose locale and unit profile", function () {
  assert.match(html, /name="language"/);
  assert.match(html, /name="unit_system"/);
  assert.match(html, /id="admin-factory-select"/);
  assert.match(html, /id="factory-config-summary"/);
  assert.match(app, /\/api\/v1\/admin\/factories/);
  assert.match(app, /factorySettingsUpdated/);
  assert.match(app, /unitImperial/);
  assert.match(css, /\.admin-factory-settings/);
});


test("React shell boots while preserving the factory editor and truthful model counts", function () {
  assert.match(html, /id="app-root"/);
  assert.match(html, /id="legacy-staging" hidden/);
  assert.match(viteEntry, /import "\.\.\/assets\/app\.js"/);
  assert.match(shell, /move\("#factory-workspace"/);
  assert.match(shell, /move\("#board-panel \.inspector"/);
  assert.match(shell, /querySelectorAll<SVGGElement>\("\.board-node"\)/);
  assert.match(shell, /Structural data, not operating telemetry/);
});


test("React Flow renders the saved model snapshot and returns drag positions to the existing draft engine", function () {
  assert.match(html, /id="react-flow-root"/);
  assert.match(viteEntry, /createRoot\(flowMount\)\.render\(<FactoryFlow \/>\)/);
  assert.match(app, /window\.IDTPModelBoard = Object\.freeze/);
  assert.match(app, /publishModelBoardSnapshot\(model, nodes, links, positions\)/);
  assert.match(app, /updatePosition: function \(assetId, x, y\)/);
  assert.match(flow, /changes\.applyTo\(current\)/);
  assert.match(flow, /onNodeDragStop/);
  assert.match(flow, /updatePosition\(/);
  assert.match(flow, /nodesDraggable=\{editable\}/);
  assert.match(flow, /nodeOrigin=\{\[0\.5, 0\.5\]\}/);
  assert.match(packageJson, /"@xyflow\/react": "13\.1\.0"/);
  assert.match(appStyles, /@import "@xyflow\/react\/style\.css"/);
  assert.match(appStyles, /#model-board \{ display: none !important; \}/);
});


test("the authenticated account panel is a dismissible header popover", function () {
  assert.match(html, /id="account-panel"[^>]*data-authenticated="false"[^>]*role="dialog"/);
  assert.match(app, /\$\("#account-panel"\)\.dataset\.authenticated = "true";/);
  assert.equal((app.match(/dataset\.authenticated = "false"/g) || []).length, 3);
  assert.match(shell, /isAuthenticated: accountPanel\?\.getAttribute\("data-authenticated"\) === "true"/);
  assert.match(shell, /aria-haspopup="dialog"/);
  assert.match(shell, /event\.key !== "Escape"/);
  assert.match(shell, /anchor\.contains\(event\.target\)/);
  assert.match(appStyles, /\.account-anchor \{ position:relative; z-index:60;/);
  assert.match(appStyles, /top:calc\(100% \+ 9px\); inset-inline-end:0;/);
  assert.doesNotMatch(appStyles, /top:56px; inset-inline-end:18px;/);
});
