#!/usr/bin/env node
/* Node tests for the logic in view.js (no browser, no network). */
"use strict";
const assert = require("assert");
const v = require("./view.js");

class Store {
  constructor(i) { this.m = Object.assign({}, i || {}); }
  getItem(k) { return Object.prototype.hasOwnProperty.call(this.m, k) ? this.m[k] : null; }
  setItem(k, x) { this.m[k] = String(x); }
  removeItem(k) { delete this.m[k]; }
}

// ---- prefs ----
{
  const st = new Store();
  assert.deepStrictEqual(v.readPrefs(st), { own: "owned", hideDone: false, sort: "surname" }, "defaults");
  v.writePref(st, "own", "all"); v.writePref(st, "hideDone", true); v.writePref(st, "sort", "books");
  assert.deepStrictEqual(v.readPrefs(st), { own: "all", hideDone: true, sort: "books" });
  v.writePref(st, "sort", "bogus");
  assert.strictEqual(v.readPrefs(st).sort, "surname", "invalid sort falls back");
  assert.strictEqual(v.readPrefs({ getItem() { throw new Error("denied"); } }).own, "owned", "storage errors are tolerated");
  const cls = new Set();
  const root = { classList: { toggle(c, on) { on ? cls.add(c) : cls.delete(c); } } };
  v.applyClasses(root, { own: "owned", hideDone: true });
  assert.ok(cls.has("own-only") && cls.has("hide-done"));
  v.applyClasses(root, { own: "all", hideDone: false });
  assert.ok(!cls.has("own-only") && !cls.has("hide-done"));
}

// ---- visibility ----
const S = (o, t) => ({ o, t });
const A = (name, genre, series, so, sn) => ({
  sort: name.toLowerCase(), genre, series, so: so || 0, sn: sn || 0,
  o: series.reduce((n, s) => n + s.o, 0) + (so || 0),
  t: series.reduce((n, s) => n + s.t, 0) + (sn || 0)
});
{
  const own = { own: "owned", hideDone: false }, all = { own: "all", hideDone: false };
  assert.ok(v.seriesVisible(S(0, 5), all));
  assert.ok(!v.seriesVisible(S(0, 5), own), "unowned series hidden in owned view");
  assert.ok(v.seriesVisible(S(1, 5), own));
  assert.ok(v.seriesVisible({ o: 0, t: 5, keep: true }, own), "keep overrides");
  assert.ok(v.isDone(S(5, 5)) && !v.isDone(S(0, 0)) && !v.isDone(S(4, 5)));
  const hd = { own: "all", hideDone: true };
  assert.ok(!v.seriesVisible(S(5, 5), hd) && v.seriesVisible(S(4, 5), hd));
  const none = A("a", "SF", [S(0, 3)], 0, 2);
  assert.ok(!v.authorVisible(none, own), "no owned series or standalones: hidden");
  assert.ok(v.authorVisible(none, all));
  assert.ok(v.authorVisible(A("b", "SF", [S(0, 3)], 1, 2), own), "owned standalone keeps the author");
  assert.ok(v.authorVisible(A("c", "SF", [S(2, 3)]), own));
  assert.ok(!v.authorVisible(A("d", "SF", [S(3, 3)]), { own: "all", hideDone: true }), "only completed series: hidden");
  assert.ok(v.authorVisible(A("e", "SF", [S(3, 3)], 0, 1), { own: "all", hideDone: true }), "standalone keeps it");
  assert.ok(!v.authorVisible(A("f", "SF", [S(1, 3)]), { own: "all", hideDone: false, genre: "Fantasy" }), "genre filter");
}

// ---- sorting ----
{
  const list = [
    A("zeta", "Fantasy", [S(1, 3)]), A("alpha", "SF", [S(3, 6), S(0, 2)]), A("mid", "Crime", [S(2, 2)], 0, 0),
    A("beta", "SF", [S(0, 9)])
  ];
  const names = (l) => l.map((a) => a.sort).join(",");
  assert.strictEqual(names(v.sortAuthors(list, "surname", "all")), "alpha,beta,mid,zeta");
  assert.strictEqual(names(v.sortAuthors(list, "genre", "all")), "mid,zeta,alpha,beta");
  assert.strictEqual(names(v.sortAuthors(list, "books", "all")), "beta,alpha,zeta,mid", "books count all");
  assert.strictEqual(names(v.sortAuthors(list, "books", "owned")), "alpha,mid,zeta,beta", "books count owned (ties by surname)");
  assert.strictEqual(list[0].sort, "zeta", "input not mutated");
}

// ---- count text parity with the build's own wording ----
{
  const a = A("a", "SF", [S(3, 6), S(0, 2)], 1, 2);
  assert.strictEqual(v.authorMetaText(a, { own: "all", hideDone: true }, false), "2 series \u00b7 3 of 8 books owned");
  assert.strictEqual(v.authorMetaText(a, { own: "owned", hideDone: false }, false), "1 series \u00b7 3 books owned");
  assert.strictEqual(v.authorMetaText(a, { own: "owned", hideDone: false }, true), "1 series \u00b7 I own 3 books");
  const lone = A("l", "SF", [S(0, 2)], 2, 3);
  assert.strictEqual(v.authorMetaText(lone, { own: "owned" }, false), "2 standalone novels owned");
  assert.strictEqual(v.authorMetaText(lone, { own: "owned" }, true), "No owned series \u00b7 I own 2 standalone novels");
  assert.strictEqual(v.authorMetaText(A("n", "SF", [], 1, 1), { own: "owned" }, false), null, "standalone-only keeps static text");
  const list = [a, lone, A("z", "SF", [S(0, 4)])];
  assert.strictEqual(v.tabCountsText(list, { own: "owned" }), "2 authors \u00b7 1 series");
  assert.strictEqual(v.tabCountsText(list, { own: "all" }), "3 authors \u00b7 4 series");
  assert.strictEqual(v.tabCountsText([a], { own: "all" }), "1 author \u00b7 2 series");
  assert.strictEqual(v.seriesStatsText(5, 2, "1990\u20132000", "all"), "5 books \u00b7 1990\u20132000 \u00b7 I own 2");
  assert.strictEqual(v.seriesStatsText(5, 2, "1990\u20132000", "owned"), "2 books I own \u00b7 1990\u20132000");
}

// ---- next in series: sort, filter, counts ----
{
  const R = (over) => Object.assign({
    sort: "weber, david", series: "honor harrington", genre: "military-sf",
    behind: 3, when: 20100101, upcoming: false, outBooks: 3, soonBooks: 0
  }, over || {});
  const out = [
    R({ sort: "weber, david", series: "honor harrington", behind: 8, outBooks: 8, genre: "military-sf" }),
    R({ sort: "pratchett, terry", series: "discworld", behind: 2, outBooks: 2, genre: "fantasy" }),
    R({ sort: "herbert, frank", series: "dune", behind: 5, outBooks: 4, soonBooks: 1, genre: "science-fiction" }),
    R({ sort: "jordan, robert", series: "the wheel of time", behind: 1, outBooks: 1, genre: "fantasy" })
  ];
  const soon = [
    R({ sort: "martin, george r. r.", series: "a song of ice and fire", behind: 2, when: 20270101, upcoming: true, outBooks: 0, soonBooks: 2, genre: "fantasy" }),
    R({ sort: "sanderson, brandon", series: "the stormlight archive", behind: 1, when: 20260901, upcoming: true, outBooks: 0, soonBooks: 1, genre: "fantasy" })
  ];
  const names = (l) => l.map((r) => r.series).join(",");
  assert.strictEqual(names(v.sortNextRows(out, "surname")), "dune,the wheel of time,discworld,honor harrington");
  assert.strictEqual(names(v.sortNextRows(out, "series")), "discworld,dune,honor harrington,the wheel of time");
  assert.strictEqual(names(v.sortNextRows(out, "behind")), "honor harrington,dune,discworld,the wheel of time");
  assert.strictEqual(out[0].series, "honor harrington", "input not mutated");
  assert.strictEqual(names(v.sortComingSoon(soon, "surname")), "the stormlight archive,a song of ice and fire", "default coming soon is soonest first");
  assert.strictEqual(names(v.sortComingSoon(soon, "behind")), "a song of ice and fire,the stormlight archive");
  assert.strictEqual(names(v.sortComingSoon(soon, "series")), "a song of ice and fire,the stormlight archive");
  const all = out.concat(soon);
  assert.deepStrictEqual(v.nextCounts(all, ""), { series: 6, out: 15, soon: 4 });
  assert.deepStrictEqual(v.nextCounts(all, "fantasy"), { series: 4, out: 3, soon: 3 });
  assert.deepStrictEqual(v.nextCounts(all, "military-sf"), { series: 1, out: 8, soon: 0 });
  assert.ok(v.nextVisible(out[0], "") && !v.nextVisible(out[0], "fantasy"));
  assert.strictEqual(v.nextSummaryText({ series: 6, out: 15, soon: 4 }), "6 series \u00b7 15 books out now \u00b7 4 coming soon");
  assert.strictEqual(v.nextSummaryText({ series: 1, out: 1, soon: 0 }), "1 series \u00b7 1 book out now \u00b7 0 coming soon");
  const st = new Store();
  assert.deepStrictEqual(v.readNextPrefs(st), { sort: "surname", genre: "" });
  v.writeNextPref(st, "sort", "behind"); v.writeNextPref(st, "genre", "fantasy");
  assert.deepStrictEqual(v.readNextPrefs(st), { sort: "behind", genre: "fantasy" });
  v.writeNextPref(st, "sort", "bogus"); v.writeNextPref(st, "genre", "");
  assert.deepStrictEqual(v.readNextPrefs(st), { sort: "surname", genre: "" });
}

// ---- flipping the issue URL ----
{
  const base = "https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/new?labels=owned&title=" +
    encodeURIComponent("Mark owned: Dune") + "&body=" + encodeURIComponent("```shelf-owned\ntype: book\nowned: true\n```\n");
  const flipped = new URL(v.flipIssueUrl(base, false));
  assert.strictEqual(flipped.searchParams.get("title"), "Mark not owned: Dune");
  assert.ok(/^owned: false$/m.test(flipped.searchParams.get("body")));
  assert.strictEqual(flipped.searchParams.get("labels"), "owned");
  const back = new URL(v.flipIssueUrl(flipped.toString(), true));
  assert.strictEqual(back.searchParams.get("title"), "Mark owned: Dune");
  assert.ok(/^owned: true$/m.test(back.searchParams.get("body")));
}

// ---- pending state ----
{
  const st = new Store();
  const t0 = 1000000;
  v.recordPending(st, "a/b/1", true, t0, "b1");
  v.recordPending(st, "a/b/2", false, t0, "b1");
  assert.strictEqual(Object.keys(v.loadPending(st, t0 + 1)).length, 2);
  assert.strictEqual(v.settlePending({ want: true }, true), "clear");
  assert.strictEqual(v.settlePending({ want: true }, false), "apply");
  assert.strictEqual(v.settlePending({ want: false }, false), "clear");
  assert.strictEqual(Object.keys(v.loadPending(st, t0 + 7 * 3600 * 1000)).length, 0, "expires after a few hours");
  st.setItem(v.KEYS.pending, "{not json");
  assert.deepStrictEqual(v.loadPending(st, t0), {}, "corrupt storage tolerated");
}

// ---- typing detection ----
{
  assert.ok(v.isTypingElement({ tagName: "INPUT", type: "search" }));
  assert.ok(v.isTypingElement({ tagName: "textarea" }));
  assert.ok(!v.isTypingElement({ tagName: "INPUT", type: "checkbox" }));
  assert.ok(!v.isTypingElement({ tagName: "SELECT" }));
  assert.ok(!v.isTypingElement(null));
}

// ---- freshness ----
async function run() {
  function mk(over) {
    const log = { reloads: 0, notes: [], scrolls: 0, fetches: [] };
    const sess = new Store();
    let now = 100000;
    let server = "b2";
    const d = Object.assign({
      pageBuild: "b1",
      fetchFn: async (url, o) => { log.fetches.push({ url, o }); return { ok: true, json: async () => ({ build: server }) }; },
      versionUrl: (n) => "version.json?t=" + n,
      session: { get: (k) => sess.getItem(k), set: (k, x) => sess.setItem(k, x), remove: (k) => sess.removeItem(k) },
      isBusy: () => false,
      now: () => now,
      saveScroll: () => { log.scrolls++; },
      reload: () => { log.reloads++; },
      showNote: (b) => { log.notes.push(b); }
    }, over || {});
    return { f: v.createFresh(d), log, sess, setServer: (s) => { server = s; }, tick: (ms) => { now += ms; }, d };
  }
  // differs -> reload once, no-store, scroll saved
  let m = mk();
  assert.strictEqual(await m.f.check(true), "reload");
  assert.strictEqual(m.log.reloads, 1);
  assert.strictEqual(m.log.scrolls, 1);
  assert.strictEqual(m.log.fetches[0].o.cache, "no-store");
  // loop guard: same server build again -> no second reload
  m.tick(5000);
  assert.strictEqual(await m.f.check(false), "skipped");
  assert.strictEqual(m.log.reloads, 1, "loop guard stops a reload loop");
  // a newer build later reloads again
  m.setServer("b3"); m.tick(5000);
  assert.strictEqual(await m.f.check(false), "reload");
  assert.strictEqual(m.log.reloads, 2);
  // same build -> nothing, guard cleared
  m = mk({ pageBuild: "b2" });
  assert.strictEqual(await m.f.check(true), "same");
  assert.strictEqual(m.log.reloads, 0);
  // busy -> note instead of reload
  m = mk({ isBusy: () => true });
  assert.strictEqual(await m.f.check(true), "noted");
  assert.deepStrictEqual(m.log.notes, ["b2"]);
  assert.strictEqual(m.log.reloads, 0);
  // throttle + in-flight
  m = mk({ pageBuild: "b2" });
  await m.f.check(false);
  assert.strictEqual(await m.f.check(false), "throttled");
  const slow = mk({ pageBuild: "b2", fetchFn: () => new Promise(() => {}) });
  slow.f.check(true);
  assert.strictEqual(await slow.f.check(true), "inflight");
  // network error is quiet
  m = mk({ fetchFn: async () => { throw new Error("offline"); } });
  assert.strictEqual(await m.f.check(true), "error");
  assert.strictEqual(m.log.reloads, 0);
  m = mk({ fetchFn: async () => ({ ok: false, status: 404, json: async () => ({}) }) });
  assert.strictEqual(await m.f.check(true), "error");
  // reloadNow from the note
  m = mk({ isBusy: () => true });
  m.f.reloadNow("b2");
  assert.strictEqual(m.log.reloads, 1);

  // ---- poller: 15 s, visible only, focus/visibility checks ----
  {
    let visible = true, checks = 0, nextId = 1;
    const timers = {};
    const d = {
      check: () => { checks++; },
      isVisible: () => visible,
      setInterval: (f, ms) => { const id = nextId++; timers[id] = { f, ms }; return id; },
      clearInterval: (id) => { delete timers[id]; },
      interval: v.POLL_MS
    };
    const p = v.createPoller(d);
    assert.strictEqual(v.POLL_MS, 15000);
    p.start(); p.start();
    assert.strictEqual(Object.keys(timers).length, 1, "single timer");
    assert.strictEqual(timers[1].ms, 15000);
    timers[1].f(); assert.strictEqual(checks, 1);
    visible = false; p.onVisibility();
    assert.strictEqual(Object.keys(timers).length, 0, "paused while hidden");
    p.start();
    assert.strictEqual(Object.keys(timers).length, 0, "does not start while hidden");
    visible = true; p.onVisibility();
    assert.strictEqual(checks, 2, "immediate check when visible again");
    assert.strictEqual(Object.keys(timers).length, 1);
    p.onFocus(); assert.strictEqual(checks, 3);
    assert.strictEqual(Object.keys(timers).length, 1, "focus does not double the timer");
  }

  // ---- scroll save / restore ----
  {
    const sess = new Store();
    const win = { location: { pathname: "/x/", search: "" }, pageYOffset: 321, scrolled: null, scrollTo(x, y) { this.scrolled = y; } };
    v.saveScrollTo(sess, win);
    assert.strictEqual(v.restoreScroll(sess, win, Date.now()), true);
    assert.strictEqual(win.scrolled, 321);
    assert.strictEqual(v.restoreScroll(sess, win, Date.now()), false, "one-shot");
    v.saveScrollTo(sess, win);
    win.location.pathname = "/other/";
    assert.strictEqual(v.restoreScroll(sess, win, Date.now()), false, "other page ignored");
    v.saveScrollTo(sess, win);
    assert.strictEqual(v.restoreScroll(sess, win, Date.now() + 120000), false, "stale ignored");
  }
  console.log("OK: view_test.js passed");
}
run().catch((e) => { console.error("FAIL:", e && e.stack || e); process.exit(1); });
