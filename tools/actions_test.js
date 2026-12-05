#!/usr/bin/env node
/* Mocked-fetch tests for actions.js. Does not call GitHub or print tokens. */
"use strict";
const assert = require("assert");
const { EventEmitter } = require("events");
const actions = require("./actions.js");

const ISSUE_HREF =
  "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/new" +
  "?assignees=MortenHoustonLudvigsen&labels=remove" +
  "&title=" + encodeURIComponent("Remove book: Example") +
  "&body=" + encodeURIComponent("```shelf-remove\ntype: book\nauthor: x\n```\n");

class FakeStorage {
  constructor(init) { this.map = Object.assign({}, init || {}); }
  getItem(k) { return Object.prototype.hasOwnProperty.call(this.map, k) ? this.map[k] : null; }
  setItem(k, v) { this.map[k] = String(v); }
  removeItem(k) { delete this.map[k]; }
}

function jsonRes(status, body, statusText) {
  return {
    ok: status >= 200 && status < 300,
    status,
    statusText: statusText || "",
    json: async () => body
  };
}

function fakeAnchor(href, text) {
  const attrs = { href, target: "_blank", rel: "noopener", title: text || "" };
  const el = {
    textContent: text || "Remove",
    attrs,
    parentNode: null,
    nextElementSibling: null,
    nextSibling: null,
    classList: { contains() { return false; } },
    getAttribute(k) { return attrs[k] != null ? attrs[k] : null; },
    setAttribute(k, v) { attrs[k] = String(v); if (k === "href") el.href = String(v); },
    removeAttribute(k) { delete attrs[k]; },
    href
  };
  return el;
}

function fakeDoc() {
  const listeners = {};
  const status = { textContent: "", id: "shelf-token-status" };
  const input = { value: "", id: "shelf-token" };
  const form = {
    id: "shelf-token-form",
    listeners: {},
    addEventListener(type, fn) { this.listeners[type] = fn; }
  };
  const removeBtn = { id: "shelf-token-remove", addEventListener(type, fn) { this._remove = fn; } };
  const testBtn = { id: "shelf-token-test", addEventListener(type, fn) { this._test = fn; } };
  const inserted = [];
  const doc = {
    getElementById(id) {
      return { "shelf-token-form": form, "shelf-token": input, "shelf-token-status": status,
               "shelf-token-remove": removeBtn, "shelf-token-test": testBtn }[id] || null;
    },
    querySelector() { return null; },
    createElement(tag) {
      const node = {
        tagName: tag.toUpperCase(),
        className: "",
        textContent: "",
        child: [],
        classList: { contains(c) { return node.className.split(/\s+/).includes(c); } },
        setAttribute(k, v) { this[k] = v; },
        appendChild(c) { this.child.push(c); if (c.textContent) this.textContent += c.textContent; return c; }
      };
      return node;
    },
    createTextNode(t) { return { textContent: t }; }
  };
  form._input = input; form._status = status; form._remove = removeBtn; form._test = testBtn;
  return { doc, form, input, status, removeBtn, testBtn, inserted };
}

async function run() {
  // parse
  const parsed = actions.parseIssueUrl(ISSUE_HREF);
  assert.ok(parsed, "parseIssueUrl should accept a well-formed issues/new URL");
  assert.strictEqual(parsed.title, "Remove book: Example");
  assert.ok(parsed.body.includes("shelf-remove"));
  assert.deepStrictEqual(parsed.labels, ["remove"]);
  assert.deepStrictEqual(parsed.assignees, ["MortenHoustonLudvigsen"]);
  assert.strictEqual(actions.parseIssueUrl("https://github.com/other/repo/issues/new?title=x"), null);
  assert.strictEqual(actions.parseIssueUrl("https://example.com/"), null);
  assert.ok(!actions.isIssueNewUrl("https://amazon.com/foo"));

  // createIssue: success posts title, body, labels, assignees and the right headers
  const posts = [];
  const fetchOk = async (url, opts) => {
    posts.push({ url, opts });
    return jsonRes(201, { number: 42, html_url: "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/42" });
  };
  const res = await actions.createIssue("tok-secret", parsed, fetchOk);
  assert.strictEqual(res.status, 201);
  assert.strictEqual(posts.length, 1);
  assert.strictEqual(posts[0].url, actions.ISSUE_API);
  assert.strictEqual(posts[0].opts.method, "POST");
  const hdrs = posts[0].opts.headers;
  assert.strictEqual(hdrs.Authorization, "Bearer tok-secret");
  assert.strictEqual(hdrs.Accept, "application/vnd.github+json");
  assert.strictEqual(hdrs["Content-Type"], "application/json");
  const body = JSON.parse(posts[0].opts.body);
  assert.strictEqual(body.title, "Remove book: Example");
  assert.ok(body.body.includes("shelf-remove"));
  assert.deepStrictEqual(body.labels, ["remove"]);
  assert.deepStrictEqual(body.assignees, ["MortenHoustonLudvigsen"]);
  assert.ok(!JSON.stringify(posts).includes("console"), "no stray logging");

  // 422 on labels → retry without labels, then success
  const seq = [];
  const fetch422then201 = async (url, opts) => {
    const b = JSON.parse(opts.body);
    seq.push(b);
    if (b.labels) return jsonRes(422, { message: "Validation Failed" }, "Unprocessable Entity");
    return jsonRes(201, { number: 9, html_url: "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/9" });
  };
  const res2 = await actions.createIssue("tok", parsed, fetch422then201);
  assert.strictEqual(res2.status, 201);
  assert.strictEqual(seq.length, 2);
  assert.deepStrictEqual(seq[0].labels, ["remove"]);
  assert.ok(!("labels" in seq[1]));
  assert.deepStrictEqual(seq[1].assignees, ["MortenHoustonLudvigsen"]);

  // 403 then 403 → still 403 after retry (token rejected by caller)
  const fetch403 = async (url, opts) => jsonRes(403, { message: "Forbidden" }, "Forbidden");
  const res3 = await actions.createIssue("tok", parsed, fetch403);
  assert.strictEqual(res3.status, 403);

  // handleActionClick: success replaces the link
  const a = fakeAnchor(ISSUE_HREF, "Remove");
  const parent = { insertBefore() {} };
  a.parentNode = parent;
  const opened = [];
  const result = await actions.handleActionClick({
    anchor: a,
    token: "tok",
    fetchFn: fetchOk,
    openFn: (url) => opened.push(url),
    document: { createElement() { return { setAttribute() {}, appendChild() {}, className: "", classList: { contains() { return false; } } }; }, createTextNode(t) { return { textContent: t }; }, querySelector() { return null; } }
  });
  assert.strictEqual(result.status, "sent");
  assert.strictEqual(result.number, 42);
  assert.strictEqual(a.textContent, "Sent ✓ #42");
  assert.strictEqual(a.getAttribute("href"), "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/42");
  assert.strictEqual(a.getAttribute("target"), "_blank");
  assert.strictEqual(a.getAttribute("rel"), "noopener");
  assert.strictEqual(a.getAttribute("data-shelf-sent"), "42");
  assert.deepStrictEqual(opened, []);

  // 401 → token rejected + fallback open of the original URL
  const a401 = fakeAnchor(ISSUE_HREF, "Remove");
  const inserted = [];
  a401.parentNode = { insertBefore(node, ref) { inserted.push(node); a401.nextElementSibling = node; } };
  const opened401 = [];
  const doc401 = {
    querySelector() { return { getAttribute() { return "settings.html"; } }; },
    createElement(tag) {
      const n = { tagName: tag, className: "", textContent: "", child: [], classList: { contains(c) { return n.className.split(/\s+/).includes(c); } }, setAttribute(k, v) { n[k] = v; }, appendChild(c) { n.child.push(c); n.textContent += (c.textContent || ""); return c; } };
      return n;
    },
    createTextNode(t) { return { textContent: t }; }
  };
  const r401 = await actions.handleActionClick({
    anchor: a401, token: "bad",
    fetchFn: async () => jsonRes(401, {}, "Unauthorized"),
    openFn: (url) => opened401.push(url),
    document: doc401
  });
  assert.strictEqual(r401.status, "token-rejected");
  assert.strictEqual(opened401[0], ISSUE_HREF);
  assert.ok(inserted.length === 1, "shows a rejection message");
  assert.ok(String(inserted[0].textContent).indexOf("Token rejected") !== -1);
  assert.ok(String(inserted[0].textContent).indexOf("open Settings") !== -1);

  // 403 after retry → token rejected + fallback
  const a403 = fakeAnchor(ISSUE_HREF, "Remove");
  a403.parentNode = { insertBefore(node) { a403.nextElementSibling = node; } };
  const opened403 = [];
  const r403 = await actions.handleActionClick({
    anchor: a403, token: "bad",
    fetchFn: async () => jsonRes(403, {}, "Forbidden"),
    openFn: (url) => opened403.push(url),
    document: doc401
  });
  assert.strictEqual(r403.status, "token-rejected");
  assert.strictEqual(opened403[0], ISSUE_HREF);

  // network error → fallback, no throw
  const aNet = fakeAnchor(ISSUE_HREF, "Remove");
  const openedNet = [];
  const rNet = await actions.handleActionClick({
    anchor: aNet, token: "tok",
    fetchFn: async () => { throw new Error("network down"); },
    openFn: (url) => openedNet.push(url),
    document: doc401
  });
  assert.strictEqual(rNet.status, "network-error");
  assert.strictEqual(openedNet[0], ISSUE_HREF);
  assert.strictEqual(aNet.textContent, "Remove");

  // already sent is a no-op
  const aSent = fakeAnchor(ISSUE_HREF, "Sent ✓ #1");
  aSent.setAttribute("data-shelf-sent", "1");
  let called = 0;
  const rSent = await actions.handleActionClick({
    anchor: aSent, token: "tok",
    fetchFn: async () => { called++; return jsonRes(201, { number: 2 }); },
    openFn() {}, document: doc401
  });
  assert.strictEqual(rSent.status, "already-sent");
  assert.strictEqual(called, 0);

  // bindActions: no token → click not prevented
  const { doc } = (function () {
    const listeners = {};
    const d = {
      addEventListener(type, fn) { listeners[type] = fn; },
      _listeners: listeners,
      querySelector() { return null; }
    };
    return { doc: d };
  })();
  const storageEmpty = new FakeStorage();
  let prevented = false;
  actions.bindActions(doc, storageEmpty, async () => jsonRes(201, { number: 1 }), () => {});
  const ev = {
    defaultPrevented: false, button: 0,
    target: { closest() { return fakeAnchor(ISSUE_HREF, "Remove"); } },
    preventDefault() { prevented = true; },
    stopPropagation() {}
  };
  doc._listeners.click(ev);
  assert.strictEqual(prevented, false, "without a token, the click is left alone");

  // with a token, preventDefault and POST
  const storageTok = new FakeStorage({ [actions.TOKEN_KEY]: "tok" });
  const listeners2 = {};
  const doc2 = { addEventListener(type, fn) { listeners2[type] = fn; }, querySelector() { return null; },
    createElement() { return { setAttribute() {}, appendChild() {}, className: "", classList: { contains() { return false; } } }; },
    createTextNode(t) { return { textContent: t }; } };
  const posts2 = [];
  actions.bindActions(doc2, storageTok, async (url, opts) => { posts2.push(opts); return jsonRes(201, { number: 8, html_url: "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/8" }); }, () => {});
  const aClick = fakeAnchor(ISSUE_HREF, "Remove");
  aClick.parentNode = { insertBefore() {} };
  let prevented2 = false;
  listeners2.click({
    defaultPrevented: false, button: 0,
    target: { closest() { return aClick; } },
    preventDefault() { prevented2 = true; },
    stopPropagation() {}
  });
  // handleActionClick is async; give it a tick
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  assert.strictEqual(prevented2, true, "with a token, the click is intercepted");
  assert.ok(posts2.length >= 1, "POSTs the issue");
  assert.strictEqual(aClick.textContent, "Sent ✓ #8");

  // Settings: Save, Remove, Test (GET repo). Status must never include the token.
  const fx = fakeDoc();
  const store = new FakeStorage();
  const gets = [];
  actions.bindSettings(fx.doc, store, async (url, opts) => {
    gets.push({ url, opts });
    return jsonRes(200, { full_name: "MortenHoustonLudvigsen/ShelfIndulgence" }, "OK");
  });
  fx.input.value = "ghp_not_a_real_token_value";
  fx.form.listeners.submit({ preventDefault() {} });
  assert.strictEqual(store.getItem(actions.TOKEN_KEY), "ghp_not_a_real_token_value");
  assert.strictEqual(fx.input.value, "", "clears the field after save");
  assert.strictEqual(fx.status.textContent, "Token saved in this browser.");
  assert.ok(!fx.status.textContent.includes("ghp_"), "status must not echo the token");
  fx.removeBtn._remove();
  assert.strictEqual(store.getItem(actions.TOKEN_KEY), null);
  assert.strictEqual(fx.status.textContent, "Token removed from this browser.");
  store.setItem(actions.TOKEN_KEY, "saved-token-xyz");
  await new Promise((resolve, reject) => {
    // Test uses saved token
    const orig = gets.length;
    fx.testBtn._test();
    setImmediate(() => {
      try {
        assert.ok(gets.length > orig, "Test GETs the repo");
        assert.strictEqual(gets[gets.length - 1].url, actions.REPO_API);
        assert.strictEqual(gets[gets.length - 1].opts.headers.Authorization, "Bearer saved-token-xyz");
        assert.strictEqual(fx.status.textContent, "OK: the token can read the repository.");
        assert.ok(!fx.status.textContent.includes("saved-token"), "status must not echo the token");
        resolve();
      } catch (e) { reject(e); }
    });
  });

  // Test failure message uses status, not the token
  const fx2 = fakeDoc();
  const store2 = new FakeStorage({ [actions.TOKEN_KEY]: "secret-fail" });
  actions.bindSettings(fx2.doc, store2, async () => jsonRes(401, {}, "Unauthorized"));
  await new Promise((resolve, reject) => {
    fx2.testBtn._test();
    setImmediate(() => {
      try {
        assert.strictEqual(fx2.status.textContent, "Test failed: 401 Unauthorized");
        assert.ok(!fx2.status.textContent.includes("secret-fail"));
        resolve();
      } catch (e) { reject(e); }
    });
  });

  // ownership toggle: success calls ShelfView.onSent (instant flip) instead of markSent
  {
    const calls = [];
    global.ShelfView = { onSent(info) { calls.push(info); return true; } };
    const own = fakeAnchor(ISSUE_HREF, "Mark owned");
    own.attrs["data-own"] = "x/y/1";
    own.attrs["data-want"] = "1";
    const fx = fakeDoc();
    const r = await actions.handleActionClick({
      anchor: own, token: "t", document: fx.doc, openFn() { throw new Error("must not open"); },
      fetchFn: async () => jsonRes(201, { number: 7, html_url: "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/7" })
    });
    assert.strictEqual(r.status, "sent");
    assert.strictEqual(r.own, true);
    assert.strictEqual(calls.length, 1);
    assert.strictEqual(calls[0].number, 7);
    assert.strictEqual(calls[0].anchor, own);
    assert.ok(!own.attrs["data-shelf-sent"], "no Sent marker: the row flips instead");
    assert.ok(!own.attrs["data-shelf-busy"], "busy cleared");
    // non-ownership actions still use markSent
    delete global.ShelfView;
    const rm = fakeAnchor(ISSUE_HREF, "Remove");
    const fx3 = fakeDoc();
    const r3 = await actions.handleActionClick({
      anchor: rm, token: "t", document: fx3.doc, openFn() {},
      fetchFn: async () => jsonRes(201, { number: 8, html_url: "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/8" })
    });
    assert.strictEqual(r3.status, "sent");
    assert.ok(!r3.own);
  }

  console.log("OK: " + module.filename.split("/").pop() + " passed");
}

run().catch((e) => {
  console.error("FAIL:", e && e.stack || e);
  process.exit(1);
});
