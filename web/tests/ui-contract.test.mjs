import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const app = readFileSync(new URL("../assets/app.js", import.meta.url), "utf8");
const board = readFileSync(new URL("../assets/model-board.mjs", import.meta.url), "utf8");
const css = readFileSync(new URL("../assets/app.css", import.meta.url), "utf8");
const nginx = readFileSync(new URL("../../deploy/nginx/default.conf", import.meta.url), "utf8");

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
  assert.match(html, /id="flow-link-form"/);
  assert.match(html, /id="capability-panel"/);
  assert.match(html, /id="factory-demo-notice"/);
  assert.match(html, /type="module" src="\/assets\/app\.js"/);
  assert.match(app, /saveOrReloadBeforeSwitch/);
});

test("all static JavaScript id selectors resolve to an element in the HTML", function () {
  const ids = new Set(
    Array.from(html.matchAll(/\bid="([^"]+)"/g)).map(function (match) { return match[1]; })
  );
  const selectors = Array.from(app.matchAll(/\$\("#([^"]+)"\)/g))
    .map(function (match) { return match[1]; });
  const unresolved = selectors.filter(function (selector) {
    const match = selector.slice(1).match(/^[A-Za-z0-9_-]+/);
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


test("Nginx serves the browser ES module with a JavaScript MIME type", function () {
  assert.ok(nginx.includes(String.raw`location ~* \.mjsimport test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const html = readFileSync(new URL("../index.html", import.meta.url), "utf8");
const app = readFileSync(new URL("../assets/app.js", import.meta.url), "utf8");
const board = readFileSync(new URL("../assets/model-board.mjs", import.meta.url), "utf8");
const css = readFileSync(new URL("../assets/app.css", import.meta.url), "utf8");
const nginx = readFileSync(new URL("../../deploy/nginx/default.conf", import.meta.url), "utf8");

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
  assert.match(html, /id="flow-link-form"/);
  assert.match(html, /id="capability-panel"/);
  assert.match(html, /id="factory-demo-notice"/);
  assert.match(html, /type="module" src="\/assets\/app\.js"/);
  assert.match(app, /saveOrReloadBeforeSwitch/);
});

test("all static JavaScript id selectors resolve to an element in the HTML", function () {
  const ids = new Set(
    Array.from(html.matchAll(/\bid="([^"]+)"/g)).map(function (match) { return match[1]; })
  );
  const selectors = Array.from(app.matchAll(/\$\("#([^"]+)"\)/g))
    .map(function (match) { return match[1]; });
  const unresolved = selectors.filter(function (selector) {
    const match = selector.slice(1).match(/^[A-Za-z0-9_-]+/);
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


test("Nginx serves the browser ES module with a JavaScript MIME type", function () {
  assert.ok(nginx.includes(".mjs$"));
  assert.ok(nginx.includes("default_type application/javascript;"));
});

test("the UI keeps model data separate from markup and retains a responsive SVG board", function () {
  assert.equal(app.includes(".innerHTML"), false);
  assert.equal(/<script(?![^>]*\bsrc=)[^>]*>[\s\S]*?<\/script>/i.test(html), false);
  assert.match(css, /@media\(max-width:760px\)/);
  assert.match(css, /#model-board/);
  assert.match(board, /export function resolveNodePositions/);
});
