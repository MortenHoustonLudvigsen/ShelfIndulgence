/* Shelf Indulgence — view preferences, instant ownership flips and freshness.
   Progressive enhancement: without JavaScript every page shows everything.
   Loaded without `defer` on purpose, so the saved view is applied before first paint
   (no flash of unowned books). Only same-origin requests (version.json). Never logs the token. */
(function (global) {
  "use strict";

  var KEYS = { view: "shelfIndulgenceView", done: "shelfIndulgenceHideDone", sort: "shelfIndulgenceSort", pending: "shelfIndulgencePending", nextSort: "shelfIndulgenceNextSort", nextGenre: "shelfIndulgenceNextGenre" };
  var SKEYS = { scroll: "shelfIndulgenceScroll", guard: "shelfIndulgenceReloadGuard" };
  var POLL_MS = 15000;
  var MIN_GAP_MS = 1500;
  var PENDING_TTL_MS = 6 * 60 * 60 * 1000;
  var SCROLL_TTL_MS = 60 * 1000;
  var SORTS = ["surname", "genre", "books"];
  var NEXT_SORTS = ["surname", "series", "behind"];

  /* ---------- storage helpers ---------- */
  function sget(st, k) { try { return st.getItem(k); } catch (e) { return null; } }
  function sset(st, k, v) { try { st.setItem(k, v); } catch (e) { /* private mode */ } }
  function sdel(st, k) { try { st.removeItem(k); } catch (e) { /* ignore */ } }

  function readPrefs(storage) {
    var sort = sget(storage, KEYS.sort);
    return {
      own: sget(storage, KEYS.view) === "all" ? "all" : "owned",
      hideDone: sget(storage, KEYS.done) === "1",
      sort: SORTS.indexOf(sort) >= 0 ? sort : "surname"
    };
  }
  function writePref(storage, name, value) {
    if (name === "own") sset(storage, KEYS.view, value === "all" ? "all" : "owned");
    else if (name === "hideDone") sset(storage, KEYS.done, value ? "1" : "0");
    else if (name === "sort") sset(storage, KEYS.sort, SORTS.indexOf(value) >= 0 ? value : "surname");
  }
  function applyClasses(root, prefs) {
    root.classList.toggle("own-only", prefs.own === "owned");
    root.classList.toggle("hide-done", !!prefs.hideDone);
  }


  /* ---------- light / dark theme ----------
     Until the reader picks a theme the device setting (prefers-color-scheme) decides.
     A click stores "light" or "dark" in localStorage (shelfIndulgenceTheme); the choice is
     written to <html data-theme> and style.css keys every dark rule off that attribute. */
  var THEME_KEY = "shelfIndulgenceTheme";
  var THEME_COLORS = { light: "#fbfaf8", dark: "#111114" };
  function readTheme(storage) {
    var t = sget(storage, THEME_KEY);
    return t === "light" || t === "dark" ? t : "";
  }
  function writeTheme(storage, choice) {
    if (choice === "light" || choice === "dark") sset(storage, THEME_KEY, choice);
    else sdel(storage, THEME_KEY);
  }
  function systemDark(win) {
    try { return !!(win.matchMedia && win.matchMedia("(prefers-color-scheme: dark)").matches); } catch (e) { return false; }
  }
  function effectiveTheme(choice, dark) {
    return choice === "light" || choice === "dark" ? choice : (dark ? "dark" : "light");
  }
  function applyTheme(doc, choice, dark) {
    var root = doc.documentElement;
    if (choice === "light" || choice === "dark") root.setAttribute("data-theme", choice);
    else root.removeAttribute("data-theme");
    var eff = effectiveTheme(choice, dark);
    try { root.style.colorScheme = eff; } catch (e) { /* ignore */ }
    var meta = doc.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute("content", THEME_COLORS[eff]);
    var cs = doc.querySelector('meta[name="color-scheme"]');
    if (cs) cs.setAttribute("content", choice === "light" || choice === "dark" ? choice : "light dark");
    return eff;
  }
  function themeButtonLabel(eff) { return eff === "dark" ? "Switch to light mode" : "Switch to dark mode"; }
  function paintThemeButton(doc, eff) {
    var b = doc.getElementById("theme-toggle");
    if (!b) return;
    var label = themeButtonLabel(eff);
    b.setAttribute("aria-label", label);
    b.setAttribute("title", label);
    b.hidden = false;
  }

  /* Runs immediately (script is in <head>, not deferred): set the classes before the body paints. */
  if (typeof document !== "undefined") {
    try { applyClasses(document.documentElement, readPrefs(global.localStorage)); } catch (e) { /* ignore */ }
    try { applyTheme(document, readTheme(global.localStorage), systemDark(global)); } catch (e) { /* ignore */ }
  }

  /* ---------- pure model: visibility, sorting, counts ---------- */
  function isDone(s) { return s.t > 0 && s.o === s.t; }

  function seriesVisible(s, st) {
    if (s.keep) return true;
    if (st.own === "owned" && s.o === 0) return false;
    if (st.hideDone && isDone(s)) return false;
    return true;
  }
  function visibleSeries(a, st) {
    return a.series.filter(function (s) { return seriesVisible(s, st); });
  }
  function authorVisible(a, st) {
    if (st.genre && a.genre !== st.genre) return false;
    if (visibleSeries(a, st).length) return true;
    return (st.own === "owned" ? a.so : a.sn) > 0;
  }
  function cmpStr(x, y) { return x < y ? -1 : x > y ? 1 : 0; }
  function sortAuthors(list, mode, own) {
    var copy = list.slice();
    copy.sort(function (a, b) {
      if (mode === "books") {
        var ca = own === "owned" ? a.o : a.t, cb = own === "owned" ? b.o : b.t;
        if (ca !== cb) return cb - ca;
      } else if (mode === "genre") {
        var g = cmpStr(String(a.genre).toLowerCase(), String(b.genre).toLowerCase());
        if (g) return g;
      }
      return cmpStr(a.sort, b.sort);
    });
    return copy;
  }
  function readNextPrefs(storage) {
    var sort = sget(storage, KEYS.nextSort);
    var genre = sget(storage, KEYS.nextGenre);
    return {
      sort: NEXT_SORTS.indexOf(sort) >= 0 ? sort : "surname",
      genre: genre || ""
    };
  }
  function writeNextPref(storage, name, value) {
    if (name === "sort") sset(storage, KEYS.nextSort, NEXT_SORTS.indexOf(value) >= 0 ? value : "surname");
    else if (name === "genre") {
      if (value) sset(storage, KEYS.nextGenre, value);
      else sdel(storage, KEYS.nextGenre);
    }
  }
  function sortNextRows(list, mode) {
    var copy = list.slice();
    copy.sort(function (a, b) {
      if (mode === "series") {
        var s = cmpStr(a.series, b.series);
        if (s) return s;
      } else if (mode === "behind") {
        if (a.behind !== b.behind) return b.behind - a.behind;
      }
      var au = cmpStr(a.sort, b.sort);
      if (au) return au;
      return cmpStr(a.series, b.series);
    });
    return copy;
  }
  function sortComingSoon(list, mode) {
    if (mode !== "series" && mode !== "behind") {
      var copy = list.slice();
      copy.sort(function (a, b) {
        var aw = a.when || 99999999, bw = b.when || 99999999;
        if (aw !== bw) return aw - bw;
        var au = cmpStr(a.sort, b.sort);
        if (au) return au;
        return cmpStr(a.series, b.series);
      });
      return copy;
    }
    return sortNextRows(list, mode);
  }
  function nextVisible(r, genre) { return !genre || r.genre === genre; }
  function nextCounts(list, genre) {
    var vis = list.filter(function (r) { return nextVisible(r, genre); });
    var out = 0, soon = 0;
    vis.forEach(function (r) { out += r.outBooks; soon += r.soonBooks; });
    return { series: vis.length, out: out, soon: soon };
  }
  function nextSummaryText(c, kind) {
    if (kind === "unstarted") return c.series + " series";
    if (kind === "new") return c.series + " pick" + (c.series === 1 ? "" : "s");
    return c.series + " series · " + c.out + " book" + (c.out === 1 ? "" : "s") + " out now · " + c.soon + " coming soon";
  }
  function plural(n, w) { return n + " " + w + (n === 1 ? "" : "s"); }
  function tabCountsText(list, st) {
    var vis = list.filter(function (a) { return authorVisible(a, st); });
    var ns = 0;
    vis.forEach(function (a) { ns += visibleSeries(a, st).length; });
    return plural(vis.length, "author") + " \u00b7 " + ns + " series";
  }
  /* Returns null for authors without series (their static text stays as built). */
  function authorMetaText(a, st, page) {
    if (!a.series.length) return null;
    var vs = visibleSeries(a, st), O = 0, T = 0;
    vs.forEach(function (s) { O += s.o; T += s.t; });
    if (st.own === "all") {
      return page ? vs.length + " series \u00b7 I own " + O + " of the " + T + " books"
                  : vs.length + " series \u00b7 " + O + " of " + T + " books owned";
    }
    if (!vs.length && a.so > 0) {
      return page ? "No owned series \u00b7 I own " + a.so + " standalone novels" : a.so + " standalone novels owned";
    }
    return page ? vs.length + " series \u00b7 I own " + O + " books" : vs.length + " series \u00b7 " + O + " books owned";
  }
  function seriesStatsText(total, owned, years, mode) {
    return mode === "all" ? total + " books \u00b7 " + years + " \u00b7 I own " + owned
                          : owned + " books I own \u00b7 " + years;
  }

  /* ---------- ownership flips ---------- */
  var FMT_UI = {
    kindle: { re: /^Mark (?:not )?owned:/, mark: "Mark owned:", unmark: "Mark not owned:", markText: "Mark ebook", unmarkText: "Not ebook", key: "k" },
    paperback: { re: /^(?:Mark|Not) paperback:/, mark: "Mark paperback:", unmark: "Not paperback:", markText: "Mark paperback", unmarkText: "Not paperback", key: "p" }
  };
  function fmtName(fmt) { return fmt === "paperback" ? "paperback" : "kindle"; }
  /* Overlay text for a format pair, e.g. "Owned: ebook + paperback"; "" when neither. */
  function fmtText(k, p) {
    if (k && p) return "Owned: ebook + paperback";
    if (k) return "Owned: ebook";
    if (p) return "Owned: paperback";
    return "";
  }
  function flipIssueUrl(href, wantNew, fmt) {
    var ui = FMT_UI[fmtName(fmt)];
    var u = new URL(href, "https://github.com");
    var title = (u.searchParams.get("title") || "").replace(ui.re, wantNew ? ui.mark : ui.unmark);
    var body = (u.searchParams.get("body") || "");
    body = body.replace(/^owned: (?:true|false)$/m, "owned: " + (wantNew ? "true" : "false"));
    u.searchParams.set("title", title);
    u.searchParams.set("body", body);
    return u.toString();
  }
  function loadPending(storage, now) {
    var raw = {}, out = {};
    try { raw = JSON.parse(sget(storage, KEYS.pending) || "{}") || {}; } catch (e) { raw = {}; }
    Object.keys(raw).forEach(function (id) {
      var e = raw[id];
      if (e && typeof e.want === "boolean" && now - (e.ts || 0) < PENDING_TTL_MS) out[id] = e;
    });
    return out;
  }
  function savePending(storage, map) {
    if (Object.keys(map).length) sset(storage, KEYS.pending, JSON.stringify(map));
    else sdel(storage, KEYS.pending);
  }
  /* Pending flips are keyed by book id (Kindle, as before) or "id#p" (paperback). */
  function pendingKey(id, fmt) { return fmtName(fmt) === "paperback" ? id + "#p" : id; }
  function recordPending(storage, id, want, now, build, fmt) {
    var m = loadPending(storage, now);
    m[pendingKey(id, fmt)] = { want: !!want, ts: now, build: build || "" };
    savePending(storage, m);
    return m;
  }
  /* 'clear' when the rebuilt page already shows the wanted state, otherwise 'apply'. */
  function settlePending(entry, currentOwned) {
    return entry.want === !!currentOwned ? "clear" : "apply";
  }

  /* ---------- freshness: build id polling ---------- */
  function createFresh(d) {
    var st = { inflight: false, last: 0, noted: false };
    function decide(server) {
      if (!server) return "error";
      if (server === d.pageBuild) { d.session.remove(SKEYS.guard); return "same"; }
      if (d.session.get(SKEYS.guard) === server) return "skipped";  // already reloaded for this build; do not loop
      if (d.isBusy()) { st.noted = true; d.showNote(server); return "noted"; }
      d.session.set(SKEYS.guard, server);
      d.saveScroll();
      d.reload();
      return "reload";
    }
    function check(force) {
      var now = d.now();
      if (st.inflight) return Promise.resolve("inflight");
      if (!force && now - st.last < MIN_GAP_MS) return Promise.resolve("throttled");
      st.inflight = true; st.last = now;
      return Promise.resolve()
        .then(function () { return d.fetchFn(d.versionUrl(now), { cache: "no-store" }); })
        .then(function (r) { if (!r || !r.ok) throw new Error("bad status"); return r.json(); })
        .then(function (v) { st.inflight = false; return decide(v && v.build); })
        .catch(function () { st.inflight = false; return "error"; });
    }
    function reloadNow(server) {
      d.session.set(SKEYS.guard, server || "");
      d.saveScroll();
      d.reload();
    }
    return { check: check, decide: decide, reloadNow: reloadNow, state: st };
  }
  function createPoller(d) {
    var timer = null;
    function start() {
      if (timer || !d.isVisible()) return;
      timer = d.setInterval(function () { d.check(); }, d.interval || POLL_MS);
    }
    function stop() { if (timer) { d.clearInterval(timer); timer = null; } }
    return {
      start: start,
      stop: stop,
      running: function () { return !!timer; },
      onVisibility: function () { if (d.isVisible()) { d.check(); start(); } else stop(); },
      onFocus: function () { d.check(); start(); }
    };
  }
  function isTypingElement(el) {
    if (!el || !el.tagName) return false;
    var tag = el.tagName.toUpperCase();
    if (tag === "TEXTAREA") return true;
    if (tag !== "INPUT") return false;
    var type = String(el.type || "text").toLowerCase();
    return ["text", "search", "password", "email", "url", "tel", "number"].indexOf(type) >= 0;
  }

  /* ---------- DOM layer ---------- */
  function qsa(root, sel) { return Array.prototype.slice.call(root.querySelectorAll(sel)); }
  function num(el, name) { return parseInt(el.getAttribute(name) || "0", 10) || 0; }
  function toggleHide(el, hide) { if (el) el.classList.toggle("x-hide", !!hide); }

  /* Replace a dual (all / own) count; remembers the built text so it can be restored. */
  function setDual(el, allText, ownText) {
    if (!el) return;
    var a = el.querySelector(".v-all"), o = el.querySelector(".v-own");
    if (!a || !o) return;
    if (!el._orig) el._orig = { all: a.textContent, own: o.textContent };
    if (allText == null) { a.textContent = el._orig.all; o.textContent = el._orig.own; return; }
    a.textContent = allText; o.textContent = ownText;
  }

  function emptyNote(doc, anchorEl, id, text) {
    var n = doc.getElementById(id);
    if (!n) {
      n = doc.createElement("p");
      n.id = id; n.className = "own-empty"; n.hidden = true;
      n.textContent = text;
      if (anchorEl && anchorEl.parentNode) anchorEl.parentNode.insertBefore(n, anchorEl.nextSibling);
    }
    return n;
  }

  function initTab(doc, storage, getPrefs) {
    var els = qsa(doc, "article.author");
    var flat = doc.querySelector("[data-author-flat]");
    if (!els.length || !flat) return null;
    var sections = qsa(doc, "section.genre");
    var model = els.map(function (el) {
      return {
        el: el, sort: el.getAttribute("data-sort") || "", genre: el.getAttribute("data-genre") || "",
        o: num(el, "data-o"), t: num(el, "data-t"), so: num(el, "data-so"), sn: num(el, "data-sn"),
        series: qsa(el, ".card[data-o]").map(function (c) { return { el: c, o: num(c, "data-o"), t: num(c, "data-t") }; }),
        metaDual: el.querySelector(".meta")      // holds the .v-all / .v-own spans
      };
    });
    var genres = {}; model.forEach(function (a) { genres[a.genre] = true; });
    var multi = Object.keys(genres).length > 1;
    var toolbar = doc.querySelector("[data-toolbar]");
    var sortSel = doc.querySelector("[data-sort-select]");
    var genreSel = doc.querySelector("[data-genre-select]");
    var doneBox = doc.querySelector("[data-hide-done]");
    var counts = doc.querySelector("[data-tab-counts]");
    var empty = emptyNote(doc, toolbar || (counts && counts.parentNode), "own-empty", "No books owned in this tab yet. Choose \u201cAll books\u201d to see everything.");
    var state = { genre: "" };
    function stateFor(prefs, own) { return { own: own, hideDone: prefs.hideDone, genre: state.genre }; }
    function render() {
      var prefs = getPrefs();
      var st = stateFor(prefs, prefs.own);
      var mode = prefs.sort === "genre" ? "surname" : prefs.sort;   // main genre pages always stay grouped by sub-genre
      var order = sortAuthors(model, mode, prefs.own);
      if (multi) {
        order.forEach(function (a) {
          var sec = sections.filter(function (s) { return s.getAttribute("data-genre") === a.genre; })[0];
          if (sec) sec.appendChild(a.el);
        });
        flat.classList.remove("on");
      } else {
        order.forEach(function (a) { flat.appendChild(a.el); });
        flat.classList.add("on");
      }
      var anyVisible = false;
      model.forEach(function (a) {
        var vis = authorVisible(a, st);
        toggleHide(a.el, !vis);
        if (vis) anyVisible = true;
        a.series.forEach(function (s) { toggleHide(s.el, !seriesVisible(s, st)); });
        var plain = !prefs.hideDone;
        var allT = plain ? null : authorMetaText(a, stateFor(prefs, "all"), false);
        var ownT = plain ? null : authorMetaText(a, stateFor(prefs, "owned"), false);
        if (a.metaDual && a.series.length) setDual(a.metaDual, allT, ownT);
      });
      sections.forEach(function (sec) {
        toggleHide(sec, !multi || !qsa(sec, "article.author").some(function (x) { return !x.classList.contains("x-hide"); }));
      });
      var plainCounts = !prefs.hideDone && !state.genre;
      setDual(counts, plainCounts ? null : tabCountsText(model, stateFor(prefs, "all")),
                      plainCounts ? null : tabCountsText(model, stateFor(prefs, "owned")));
      empty.hidden = !(prefs.own === "owned" && !anyVisible);
      if (sortSel) sortSel.value = prefs.sort === "genre" ? "surname" : prefs.sort;
      if (doneBox) doneBox.checked = !!prefs.hideDone;
    }
    if (toolbar) toolbar.hidden = false;
    return {
      render: render,
      bind: function (onPref) {
        if (sortSel) sortSel.addEventListener("change", function () { onPref("sort", sortSel.value); });
        if (genreSel) genreSel.addEventListener("change", function () { state.genre = genreSel.value; render(); });
        if (doneBox) doneBox.addEventListener("change", function () { onPref("hideDone", doneBox.checked); });
      }
    };
  }

  function initAuthor(doc, storage, getPrefs) {
    var rows = qsa(doc, ".srow[data-o]");
    var standalone = qsa(doc, "#standalones li[data-owned]");
    if (!rows.length && !standalone.length) return null;
    var series = rows.map(function (el) { return { el: el, o: num(el, "data-o"), t: num(el, "data-t") }; });
    var stats = doc.querySelector("[data-author-stats]");
    var hero = doc.querySelector("header.hero");
    var toolbar = doc.querySelector("[data-toolbar]");
    var doneBox = doc.querySelector("[data-hide-done]");
    var empty = emptyNote(doc, toolbar || hero, "own-empty", "Nothing owned here yet. Choose \u201cAll books\u201d to see everything.");
    var so = standalone.filter(function (li) { return li.getAttribute("data-owned") === "1"; }).length;
    var model = { series: series, so: so, sn: standalone.length };
    function render() {
      var prefs = getPrefs();
      var st = { own: prefs.own, hideDone: prefs.hideDone };
      var any = false;
      series.forEach(function (s) { var v = seriesVisible(s, st); toggleHide(s.el, !v); if (v) any = true; });
      var sectionsSeen = [];
      series.forEach(function (s) { var sec = s.el.closest("section"); if (sec && sectionsSeen.indexOf(sec) < 0) sectionsSeen.push(sec); });
      sectionsSeen.forEach(function (sec) {
        toggleHide(sec, !qsa(sec, ".srow[data-o]").some(function (r) { return !r.classList.contains("x-hide"); }));
      });
      var stSec = doc.getElementById("standalones");
      if (stSec) {
        var vis = standalone.filter(function (li) { return prefs.own === "all" || li.getAttribute("data-owned") === "1" || li.classList.contains("keep"); }).length;
        toggleHide(stSec, vis === 0);
        if (vis) any = true;
      }
      var plain = !prefs.hideDone;
      var meta = { series: series, so: so, sn: standalone.length };
      setDual(stats, plain ? null : authorMetaText(meta, { own: "all", hideDone: true }, true),
                     plain ? null : authorMetaText(meta, { own: "owned", hideDone: true }, true));
      empty.hidden = !(prefs.own === "owned" && !any);
      if (doneBox) doneBox.checked = !!prefs.hideDone;
    }
    if (toolbar) toolbar.hidden = false;
    return {
      render: render,
      bind: function (onPref) { if (doneBox) doneBox.addEventListener("change", function () { onPref("hideDone", doneBox.checked); }); }
    };
  }

  function recountSeries(doc) {
    var stats = doc.querySelector("[data-stats]");
    if (!stats) return;
    var books = qsa(doc, "li.book[data-owned]");
    var owned = books.filter(function (li) { return li.getAttribute("data-owned") === "1"; }).length;
    var years = stats.getAttribute("data-years") || "";
    setDual(stats, seriesStatsText(books.length, owned, years, "all"), seriesStatsText(books.length, owned, years, "owned"));
  }

  function initSeries(doc, storage, getPrefs) {
    var books = qsa(doc, "li.book[data-owned]");
    if (!books.length) return null;
    var empty = emptyNote(doc, doc.querySelector("header.hero"), "own-empty", "No books owned in this series yet. Choose \u201cAll books\u201d to see them.");
    var holders = [];
    qsa(doc, "[data-owned]").forEach(function (it) {
      var sec = it.closest("section");
      if (sec && holders.indexOf(sec) < 0) holders.push(sec);
    });
    function render() {
      var prefs = getPrefs();
      var anyBook = false;
      holders.forEach(function (sec) {
        var items = qsa(sec, "[data-owned]");
        var vis = items.some(function (it) { return prefs.own === "all" || it.getAttribute("data-owned") === "1" || it.classList.contains("keep"); });
        toggleHide(sec, !vis);
      });
      books.forEach(function (li) { if (prefs.own === "all" || li.getAttribute("data-owned") === "1" || li.classList.contains("keep")) anyBook = true; });
      empty.hidden = !(prefs.own === "owned" && !anyBook);
    }
    return { render: render, bind: function () {} };
  }

  /* Reveal a book the user navigated to (for example from search) even if the owned view hides it. */
  function revealHash(doc, loc) {
    var id = "";
    try { id = decodeURIComponent((loc.hash || "").slice(1)); } catch (e) { id = ""; }
    if (!id) return null;
    var el = doc.getElementById(id);
    if (el && el.getAttribute("data-owned") === "0") { el.classList.add("keep"); return el; }
    return el || null;
  }

  function cssAttr(v) { return String(v).replace(/["\\]/g, "\\$&"); }

  function flagOf(el, name) { return el.getAttribute(name) === "1"; }
  /* Redraw a corner overlay (.fmt) from the k/p flags. */
  function paintOverlay(doc, el, k, p) {
    var code = (k ? "k" : "") + (p ? "p" : ""), text = fmtText(k, p);
    el.setAttribute("data-fmt", code);
    el.textContent = "";
    if (!code) {
      el.removeAttribute("title"); el.removeAttribute("role"); el.removeAttribute("aria-label");
      el.setAttribute("aria-hidden", "true");
      return;
    }
    el.removeAttribute("aria-hidden");
    el.setAttribute("role", "img");
    el.setAttribute("aria-label", text);
    el.setAttribute("title", text);
    [["k", k, "fk", "E"], ["p", p, "fp", "P"]].forEach(function (c) {
      if (!c[1]) return;
      var i = doc.createElement("i");
      i.className = c[2]; i.setAttribute("aria-hidden", "true"); i.textContent = c[3];
      el.appendChild(i);
    });
  }

  /* Apply one format's owned / not owned state to every row for this book id on the page.
     fmt is "kindle" (default) or "paperback". 'Owned' (data-owned) means any format. */
  function applyOwnState(doc, id, want, opts) {
    opts = opts || {};
    var fmt = fmtName(opts.fmt), ui = FMT_UI[fmt], flag = "data-" + ui.key;
    var rows = qsa(doc, '[data-book="' + cssAttr(id) + '"]');
    rows.forEach(function (row) {
      var hasState = row.hasAttribute("data-k") || row.hasAttribute("data-p");
      if (hasState) row.setAttribute(flag, want ? "1" : "0");
      var k = hasState ? flagOf(row, "data-k") : false, p = hasState ? flagOf(row, "data-p") : false;
      var any = hasState ? (k || p) : !!want;
      if (row.hasAttribute("data-owned")) {
        row.setAttribute("data-owned", any ? "1" : "0");
        if (opts.instant) { row.classList.add("keep"); row.classList.add("flipped"); }
      }
      qsa(row, ".badge.own, .badge.no").forEach(function (b) {
        b.className = any ? "badge own" : "badge no";
        b.textContent = any ? (fmtText(k, p) || "Owned") : "Not owned";
      });
      qsa(row, ".fmt").forEach(function (el) { if (el.closest("[data-book]") === row) paintOverlay(doc, el, k, p); });
      if (row.classList.contains("rrow")) row.classList.toggle("own-done", any);
      qsa(row, "a.own-toggle[data-own]").forEach(function (a) {
        if (fmtName(a.getAttribute("data-fmt")) !== fmt) return;
        var newWant = !want;
        a.setAttribute("data-want", newWant ? "1" : "0");
        a.textContent = newWant ? ui.markText : ui.unmarkText;
        a.setAttribute("href", flipIssueUrl(a.getAttribute("href"), newWant, fmt));
        a.setAttribute("title", (a.getAttribute("title") || "").replace(ui.re, newWant ? ui.mark : ui.unmark));
        a.removeAttribute("data-shelf-sent");
      });
    });
    if (opts.instant && opts.anchor && opts.number != null) {
      var chip = doc.createElement("a");
      chip.className = "sent-note";
      chip.setAttribute("href", opts.url || ("https://github.com/MortenHoustonLudvigsen/ShelfIndulgence/issues/" + opts.number));
      chip.setAttribute("target", "_blank");
      chip.setAttribute("rel", "noopener");
      chip.textContent = "Sent \u2713 #" + opts.number;
      if (opts.anchor.parentNode) opts.anchor.parentNode.insertBefore(chip, opts.anchor.nextSibling);
    }
    recountSeries(doc);
    return rows.length;
  }

  function applyPending(doc, storage, now) {
    var map = loadPending(storage, now), changed = false;
    savePending(storage, map);                       // drop expired entries
    Object.keys(map).forEach(function (key) {
      var fmt = /#p$/.test(key) ? "paperback" : "kindle";
      var id = key.replace(/#p$/, "");
      var rows = qsa(doc, '[data-book="' + cssAttr(id) + '"]');
      if (!rows.length) return;
      var row = rows[0], cur;
      if (row.hasAttribute("data-k") || row.hasAttribute("data-p")) cur = flagOf(row, "data-" + FMT_UI[fmt].key);
      else cur = row.hasAttribute("data-owned") ? row.getAttribute("data-owned") === "1" : false;
      if (settlePending(map[key], cur) === "clear") { delete map[key]; changed = true; }
      else applyOwnState(doc, id, map[key].want, { instant: false, fmt: fmt });
    });
    if (changed) savePending(storage, map);
  }

  /* ---------- freshness wiring ---------- */
  function rootOf(doc) {
    var f = doc.getElementById("site-search");
    var r = f && f.getAttribute("data-root");
    return r == null ? "" : r;
  }
  function showUpdateNote(doc, onReload) {
    if (doc.getElementById("update-note")) return;
    var n = doc.createElement("div");
    n.id = "update-note"; n.className = "update-note"; n.setAttribute("role", "status");
    var b = doc.createElement("button");
    b.type = "button"; b.textContent = "Updated \u2014 reload";
    b.addEventListener("click", onReload);
    n.appendChild(b);
    doc.body.appendChild(n);
  }
  function saveScrollTo(session, win) {
    sset(session, SKEYS.scroll, JSON.stringify({ u: win.location.pathname + win.location.search, y: win.pageYOffset || 0, t: Date.now() }));
  }
  function restoreScroll(session, win, now) {
    var raw = sget(session, SKEYS.scroll);
    if (!raw) return false;
    sdel(session, SKEYS.scroll);
    try {
      var s = JSON.parse(raw);
      if (s && s.u === win.location.pathname + win.location.search && now - (s.t || 0) < SCROLL_TTL_MS) {
        win.scrollTo(0, s.y || 0);
        return true;
      }
    } catch (e) { /* ignore */ }
    return false;
  }

  function initNext(doc, storage) {
    var root = doc.querySelector("[data-recs-page]");
    if (!root) return null;
    var kind = root.getAttribute("data-recs-kind") || "next";
    var toolbar = root.querySelector("[data-next-toolbar]");
    var sortSel = root.querySelector("[data-next-sort]");
    var chips = qsa(root, "[data-next-chips] button[data-next-genre]");
    var summary = doc.querySelector("[data-next-summary]");
    var summaryBase = summary ? summary.textContent : "";
    var empty = emptyNote(doc, toolbar || summary, "next-empty", "No series in this genre.");
    var allSec = root.querySelector('[data-next-section="all"]');
    var sections = allSec ? { all: allSec } : {
      out: root.querySelector('[data-next-section="out"]'),
      soon: root.querySelector('[data-next-section="soon"]')
    };
    var lists = {};
    Object.keys(sections).forEach(function (k) {
      lists[k] = sections[k] && sections[k].querySelector(".nlist");
    });
    var sectionOrder = allSec ? ["all"] : ["out", "soon"];
    function rowModel(el) {
      return {
        el: el,
        genre: el.getAttribute("data-genre") || "",
        sort: el.getAttribute("data-sort") || "",
        series: el.getAttribute("data-series") || "",
        behind: num(el, "data-behind"),
        when: num(el, "data-when"),
        upcoming: el.getAttribute("data-upcoming") === "1",
        outBooks: num(el, "data-out-books"),
        soonBooks: num(el, "data-soon-books")
      };
    }
    var allRows = qsa(root, "[data-next-row]").map(rowModel);
    var groups = {};
    if (allSec) groups.all = allRows;
    else {
      groups.out = allRows.filter(function (r) { return !r.upcoming; });
      groups.soon = allRows.filter(function (r) { return r.upcoming; });
    }
    var state = readNextPrefs(storage);
    function paintChips() {
      chips.forEach(function (b) {
        b.setAttribute("aria-pressed", (b.getAttribute("data-next-genre") || "") === state.genre ? "true" : "false");
      });
    }
    function render() {
      var genre = state.genre;
      var any = false;
      sectionOrder.forEach(function (secKind) {
        var list = lists[secKind];
        var sec = sections[secKind];
        var ordered = (secKind === "soon" ? sortComingSoon : sortNextRows)(groups[secKind] || [], state.sort);
        var visible = 0;
        ordered.forEach(function (r) {
          var vis = nextVisible(r, genre);
          toggleHide(r.el, !vis);
          if (vis) {
            visible++;
            any = true;
            if (list) list.appendChild(r.el);
          }
        });
        if (sec) toggleHide(sec, visible === 0);
      });
      if (summary) {
        if (!genre) summary.textContent = summaryBase;
        else {
          var c = nextCounts(allRows, genre);
          var lab = "";
          chips.forEach(function (b) {
            if ((b.getAttribute("data-next-genre") || "") === genre) lab = b.textContent;
          });
          summary.textContent = nextSummaryText(c, kind) + (lab ? " in " + lab : "") + ".";
        }
      }
      empty.hidden = any || !genre;
      if (sortSel) sortSel.value = state.sort;
      paintChips();
    }
    if (toolbar) toolbar.hidden = false;
    return {
      render: render,
      bind: function () {
        if (sortSel) {
          sortSel.addEventListener("change", function () {
            state.sort = NEXT_SORTS.indexOf(sortSel.value) >= 0 ? sortSel.value : "surname";
            writeNextPref(storage, "sort", state.sort);
            render();
          });
        }
        chips.forEach(function (b) {
          b.addEventListener("click", function () {
            state.genre = b.getAttribute("data-next-genre") || "";
            writeNextPref(storage, "genre", state.genre);
            render();
          });
        });
      }
    };
  }

  function init(doc, win) {
    var storage = win.localStorage, session = win.sessionStorage;
    var prefs = readPrefs(storage);
    function getPrefs() { return prefs; }
    var kind = (doc.body && doc.body.getAttribute("data-page")) || "";
    var page = null;
    if (kind === "tab") page = initTab(doc, storage, getPrefs);
    else if (kind === "author") page = initAuthor(doc, storage, getPrefs);
    else if (kind === "series") page = initSeries(doc, storage, getPrefs);
    else if (kind === "recs") page = initNext(doc, storage);
    else if (kind === "home") page = { render: function () {}, bind: function () {} };

    function paintToggle() {
      qsa(doc, ".view-toggle button[data-view]").forEach(function (b) {
        b.setAttribute("aria-pressed", b.getAttribute("data-view") === prefs.own ? "true" : "false");
      });
    }
    function onPref(name, value) {
      prefs[name] = value;
      writePref(storage, name, value);
      applyClasses(doc.documentElement, prefs);
      paintToggle();
      if (page) page.render();
    }
    var toggle = doc.querySelector(".view-toggle");
    if (toggle) {
      toggle.hidden = false;
      qsa(toggle, "button[data-view]").forEach(function (b) {
        b.addEventListener("click", function () { onPref("own", b.getAttribute("data-view")); });
      });
    }
    paintToggle();
    // ----- light / dark switch (icon fixed top right) -----
    var themeMq = null;
    try { themeMq = win.matchMedia ? win.matchMedia("(prefers-color-scheme: dark)") : null; } catch (e) { themeMq = null; }
    function refreshTheme() {
      var eff = applyTheme(doc, readTheme(storage), !!(themeMq && themeMq.matches));
      paintThemeButton(doc, eff);
      return eff;
    }
    var themeBtn = doc.getElementById("theme-toggle");
    if (themeBtn) {
      themeBtn.addEventListener("click", function () {
        var eff = effectiveTheme(readTheme(storage), !!(themeMq && themeMq.matches));
        writeTheme(storage, eff === "dark" ? "light" : "dark");
        refreshTheme();
      });
    }
    if (themeMq) {
      var onScheme = function () { refreshTheme(); };
      if (themeMq.addEventListener) themeMq.addEventListener("change", onScheme);
      else if (themeMq.addListener) themeMq.addListener(onScheme);
    }
    refreshTheme();
    if (page) page.bind(onPref);
    applyPending(doc, storage, Date.now());
    var target = revealHash(doc, win.location);
    if (page) page.render();
    if (target && target.scrollIntoView && target.offsetParent !== null) target.scrollIntoView({ block: "start" });
    win.addEventListener("storage", function (ev) {
      if (!ev.key || ev.key.indexOf("shelfIndulgence") !== 0) return;
      if (ev.key === THEME_KEY) refreshTheme();
      prefs = readPrefs(storage);
      applyClasses(doc.documentElement, prefs);
      paintToggle();
      if (page) page.render();
    });

    // ----- freshness -----
    var meta = doc.querySelector('meta[name="build"]');
    var pageBuild = meta ? meta.getAttribute("content") : "";
    var root = rootOf(doc);
    function isBusy() {
      return isTypingElement(doc.activeElement) || !!doc.querySelector("[data-shelf-busy]");
    }
    var fresh = createFresh({
      pageBuild: pageBuild,
      fetchFn: function (u, o) { return win.fetch(u, o); },
      versionUrl: function (now) { return root + "version.json?t=" + now; },
      session: { get: function (k) { return sget(session, k); }, set: function (k, v) { sset(session, k, v); }, remove: function (k) { sdel(session, k); } },
      isBusy: isBusy,
      now: function () { return Date.now(); },
      saveScroll: function () { saveScrollTo(session, win); },
      reload: function () { win.location.reload(); },
      showNote: function (server) { showUpdateNote(doc, function () { fresh.reloadNow(server); }); }
    });
    var poller = createPoller({
      check: function () { return fresh.check(false); },
      isVisible: function () { return doc.visibilityState !== "hidden"; },
      setInterval: function (f, ms) { return win.setInterval(f, ms); },
      clearInterval: function (t) { win.clearInterval(t); },
      interval: POLL_MS
    });
    if (pageBuild) {
      var restored = restoreScroll(session, win, Date.now());
      if (!restored) { /* nothing to restore */ }
      fresh.check(true);
      poller.start();
      doc.addEventListener("visibilitychange", poller.onVisibility);
      win.addEventListener("focus", poller.onFocus);
    }
    return { page: page, fresh: fresh, poller: poller, prefs: prefs };
  }

  var instance = null;
  function onSent(info) {
    var a = info.anchor;
    var id = a.getAttribute("data-own");
    if (!id) return false;
    var want = a.getAttribute("data-want") === "1";
    var fmt = fmtName(a.getAttribute("data-fmt"));
    var doc = a.ownerDocument;
    var meta = doc.querySelector('meta[name="build"]');
    recordPending(global.localStorage, id, want, Date.now(), meta ? meta.getAttribute("content") : "", fmt);
    applyOwnState(doc, id, want, { instant: true, anchor: a, number: info.number, url: info.url, fmt: fmt });
    if (instance && instance.page) instance.page.render();
    return true;
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", function () { instance = init(document, global); });
  }

  var api = {
    KEYS: KEYS, SKEYS: SKEYS, POLL_MS: POLL_MS,
    readPrefs: readPrefs, writePref: writePref, applyClasses: applyClasses,
    THEME_KEY: THEME_KEY, THEME_COLORS: THEME_COLORS, readTheme: readTheme, writeTheme: writeTheme,
    systemDark: systemDark, effectiveTheme: effectiveTheme, applyTheme: applyTheme, themeButtonLabel: themeButtonLabel, paintThemeButton: paintThemeButton,
    isDone: isDone, seriesVisible: seriesVisible, authorVisible: authorVisible, sortAuthors: sortAuthors,
    NEXT_SORTS: NEXT_SORTS, readNextPrefs: readNextPrefs, writeNextPref: writeNextPref,
    sortNextRows: sortNextRows, sortComingSoon: sortComingSoon, nextVisible: nextVisible,
    nextCounts: nextCounts, nextSummaryText: nextSummaryText,
    tabCountsText: tabCountsText, authorMetaText: authorMetaText, seriesStatsText: seriesStatsText,
    flipIssueUrl: flipIssueUrl, fmtText: fmtText, pendingKey: pendingKey, loadPending: loadPending, recordPending: recordPending, settlePending: settlePending,
    createFresh: createFresh, createPoller: createPoller, isTypingElement: isTypingElement,
    revealHash: revealHash, applyOwnState: applyOwnState, applyPending: applyPending,
    restoreScroll: restoreScroll, saveScrollTo: saveScrollTo, onSent: onSent, init: init
  };
  global.ShelfView = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
