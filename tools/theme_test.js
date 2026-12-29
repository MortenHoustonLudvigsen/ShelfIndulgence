#!/usr/bin/env node
/* Node tests for the light/dark switch in view.js (no browser, no network). */
"use strict";
const assert = require("assert");
const fs = require("fs");
const path = require("path");
const v = require("./view.js");

class Store {
  constructor(i) { this.m = Object.assign({}, i || {}); }
  getItem(k) { return Object.prototype.hasOwnProperty.call(this.m, k) ? this.m[k] : null; }
  setItem(k, x) { this.m[k] = String(x); }
  removeItem(k) { delete this.m[k]; }
}
function fakeDoc() {
  const attrs = {};
  const metas = { "theme-color": { content: "#fbfaf8", setAttribute(k, x) { this[k] = x; }, getAttribute(k) { return this[k]; } },
                  "color-scheme": { content: "light dark", setAttribute(k, x) { this[k] = x; }, getAttribute(k) { return this[k]; } } };
  const btn = { hidden: true, attrs: {}, setAttribute(k, x) { this.attrs[k] = x; }, getAttribute(k) { return this.attrs[k]; } };
  return {
    documentElement: { style: {}, setAttribute(k, x) { attrs[k] = x; }, removeAttribute(k) { delete attrs[k]; }, getAttribute(k) { return k in attrs ? attrs[k] : null; } },
    querySelector(sel) { const m = /meta\[name="([^"]+)"\]/.exec(sel); return m ? metas[m[1]] || null : null; },
    getElementById(id) { return id === "theme-toggle" ? btn : null; },
    metas, btn
  };
}

// storage: nothing saved -> follow the device; only light/dark are accepted
{
  const st = new Store();
  assert.strictEqual(v.THEME_KEY, "shelfIndulgenceTheme");
  assert.strictEqual(v.readTheme(st), "", "no choice by default");
  v.writeTheme(st, "dark"); assert.strictEqual(v.readTheme(st), "dark");
  v.writeTheme(st, "light"); assert.strictEqual(v.readTheme(st), "light");
  st.setItem(v.THEME_KEY, "purple"); assert.strictEqual(v.readTheme(st), "", "invalid value ignored");
  v.writeTheme(st, "dark"); v.writeTheme(st, ""); assert.strictEqual(v.readTheme(st), "", "clearing returns to the device setting");
  assert.strictEqual(v.readTheme({ getItem() { throw new Error("denied"); } }), "", "storage errors tolerated");
  assert.strictEqual(v.effectiveTheme("", true), "dark");
  assert.strictEqual(v.effectiveTheme("", false), "light");
  assert.strictEqual(v.effectiveTheme("light", true), "light", "forced light beats a dark device");
  assert.strictEqual(v.effectiveTheme("dark", false), "dark", "forced dark beats a light device");
  assert.strictEqual(v.themeButtonLabel("light"), "Switch to dark mode");
  assert.strictEqual(v.themeButtonLabel("dark"), "Switch to light mode");
}

// applying: attribute, color-scheme and theme-color follow the effective theme
{
  const d = fakeDoc();
  assert.strictEqual(v.applyTheme(d, "", true), "dark");
  assert.strictEqual(d.documentElement.getAttribute("data-theme"), null, "device default leaves no attribute");
  assert.strictEqual(d.metas["theme-color"].content, "#111114");
  assert.strictEqual(d.metas["color-scheme"].content, "light dark");
  assert.strictEqual(v.applyTheme(d, "dark", false), "dark");
  assert.strictEqual(d.documentElement.getAttribute("data-theme"), "dark");
  assert.strictEqual(d.documentElement.style.colorScheme, "dark");
  assert.strictEqual(d.metas["theme-color"].content, "#111114");
  assert.strictEqual(d.metas["color-scheme"].content, "dark");
  v.paintThemeButton(d, "dark");
  assert.strictEqual(d.btn.hidden, false);
  assert.strictEqual(d.btn.getAttribute("aria-label"), "Switch to light mode");
  assert.strictEqual(d.btn.getAttribute("title"), "Switch to light mode");
  assert.strictEqual(v.applyTheme(d, "light", true), "light");
  assert.strictEqual(d.documentElement.getAttribute("data-theme"), "light");
  assert.strictEqual(d.documentElement.style.colorScheme, "light");
  assert.strictEqual(d.metas["theme-color"].content, "#fbfaf8");
  assert.strictEqual(d.metas["color-scheme"].content, "light");
  v.paintThemeButton(d, "light");
  assert.strictEqual(d.btn.getAttribute("aria-label"), "Switch to dark mode");
  v.applyTheme(d, "", false);
  assert.strictEqual(d.documentElement.getAttribute("data-theme"), null);
  assert.strictEqual(d.metas["theme-color"].content, "#fbfaf8");
}

// CSS: every dark-mode rule follows the chosen theme (no bare prefers-color-scheme rule left)
{
  const css = fs.readFileSync(path.join(__dirname, "style.css"), "utf8");
  const blocks = css.split("@media (prefers-color-scheme: dark)");
  for (let i = 1; i < blocks.length; i++) {
    const head = blocks[i].slice(0, 400);
    assert.ok(/:root:not\(\[data-theme="light"\]\)/.test(head), "dark media rule " + i + " must exclude a forced light theme: " + head.slice(0, 80));
  }
  assert.ok(css.includes(':root[data-theme="dark"]'), "explicit dark palette present");
  assert.ok(/\.theme-toggle \{[^}]*position: fixed/.test(css), "toggle is fixed");
}

// HTML: the button is on every page, in the body, with an accessible name
{
  const py = fs.readFileSync(path.join(__dirname, "build_site.py"), "utf8");
  assert.ok(py.includes('id="theme-toggle"'), "toggle in the page template");
  assert.ok(/class="theme-toggle"[^>]*aria-label=/.test(py), "toggle has an aria-label");
}
console.log("OK: theme_test.js passed");
