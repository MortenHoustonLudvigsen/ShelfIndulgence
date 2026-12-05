/* Shelf Indulgence — as-you-type search. Lazy-loads search-index.json on first focus.
   No frameworks, no external requests. Degrades to a plain GET form without JS. */
(function (global) {
  "use strict";

  var MAX_RESULTS = 20;
  var INDEX_NAME = "search-index.json";

  function fold(s) {
    return String(s || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase();
  }

  function tokens(s) {
    return fold(s).replace(/['\u2019]/g, "").split(/[^a-z0-9]+/).filter(Boolean);
  }

  function queryWords(q) {
    return tokens(q);
  }

  function fieldsFor(item, type) {
    if (type === "authors") {
      return [item.name, item.surname];
    }
    if (type === "series") {
      return [item.name, item.author];
    }
    // books and standalones
    return [item.title, item.series, item.author];
  }

  function matches(item, words, type) {
    if (!words.length) return false;
    var toks = [];
    fieldsFor(item, type).forEach(function (f) {
      if (f) tokens(f).forEach(function (t) { toks.push(t); });
    });
    return words.every(function (w) {
      return toks.some(function (t) { return t.indexOf(w) === 0; });
    });
  }

  function score(item, words, type) {
    var folded = fieldsFor(item, type).filter(Boolean).map(fold);
    var toks = [];
    fieldsFor(item, type).forEach(function (f) {
      if (f) tokens(f).forEach(function (t) { toks.push(t); });
    });
    var q = words.join(" ");
    var s = 0;
    if (folded.some(function (f) { return f === q; })) s += 100;
    if (folded.some(function (f) { return f.indexOf(q) === 0; })) s += 50;
    if (words.every(function (w) { return toks.some(function (t) { return t === w; }); })) s += 20;
    if (words.every(function (w) { return toks.some(function (t) { return t.indexOf(w) === 0; }); })) s += 10;
    return s;
  }

  function isOwned(item, type) {
    if (type === "books") return item.owned === true;
    return (item.o || 0) > 0;
  }

  function compareItems(words, type, ownedFirst) {
    return function (a, b) {
      if (ownedFirst) {
        var oa = isOwned(a, type), ob = isOwned(b, type);
        if (oa !== ob) return oa ? -1 : 1;
      }
      var d = score(b, words, type) - score(a, words, type);
      if (d) return d;
      var an = fold(type === "books" ? a.title : a.name);
      var bn = fold(type === "books" ? b.title : b.name);
      if (an < bn) return -1;
      if (an > bn) return 1;
      return 0;
    };
  }

  /* opts.ownedFirst: in the "Books I own" view, owned results rank above unowned ones. */
  function searchIndex(index, query, opts) {
    var ownedFirst = !!(opts && opts.ownedFirst);
    var words = queryWords(query);
    if (!words.length || !index) {
      return { authors: [], series: [], books: [] };
    }
    var authors = (index.authors || []).filter(function (x) { return matches(x, words, "authors"); })
      .sort(compareItems(words, "authors", ownedFirst));
    var series = (index.series || []).filter(function (x) { return matches(x, words, "series"); })
      .sort(compareItems(words, "series", ownedFirst));
    var books = (index.books || []).filter(function (x) { return matches(x, words, "books"); })
      .sort(compareItems(words, "books", ownedFirst));
    var na = Math.min(authors.length, 6);
    var ns = Math.min(series.length, 6);
    var used = na + ns;
    var nb = Math.min(books.length, Math.max(0, MAX_RESULTS - used));
    // If books are scarce, fill leftover slots from other groups (still cap at 20).
    var leftover = MAX_RESULTS - na - ns - nb;
    if (leftover > 0 && authors.length > na) {
      var extra = Math.min(leftover, authors.length - na);
      na += extra; leftover -= extra;
    }
    if (leftover > 0 && series.length > ns) {
      var extraS = Math.min(leftover, series.length - ns);
      ns += extraS; leftover -= extraS;
    }
    if (leftover > 0 && books.length > nb) {
      nb += Math.min(leftover, books.length - nb);
    }
    return {
      authors: authors.slice(0, na),
      series: series.slice(0, ns),
      books: books.slice(0, nb)
    };
  }

  function resultCount(groups) {
    return (groups.authors.length + groups.series.length + groups.books.length);
  }

  function indexUrlFrom(doc) {
    var form = doc.getElementById("site-search");
    var root = (form && form.getAttribute("data-root")) || "";
    var meta = doc.querySelector('meta[name="build"]');
    var build = meta && meta.getAttribute("content");
    return root + INDEX_NAME + (build ? "?v=" + encodeURIComponent(build) : "");
  }

  function resolveUrl(root, url) {
    return (root || "") + url;
  }

  function optionLabel(item, type, showOwned) {
    var tag = showOwned && !isOwned(item, type) ? " \u00b7 not owned" : "";
    var res = labelBits(item, type);
    if (tag) res.sub = (res.sub || "") ? res.sub + tag : "Not owned";
    return res;
  }

  function labelBits(item, type) {
    if (type === "authors") {
      return { title: item.name, sub: item.genre || "" };
    }
    if (type === "series") {
      var sub = item.author || "";
      if (item.year) sub = sub ? (sub + " · " + item.year) : String(item.year);
      return { title: item.name, sub: sub };
    }
    var series = item.series || "";
    if (item.n) series = series ? (series + " " + item.n) : String(item.n);
    var subB = [series, item.author].filter(Boolean).join(" · ");
    if (item.standalone && !series) subB = (item.author ? item.author + " · " : "") + "Standalone";
    return { title: item.title, sub: subB };
  }

  /* Format overlay for a result: K (Kindle) and/or P (paperback). Books carry item.f ("k", "p", "kp");
     series carry the union over their books. Not-owned results get none. */
  function fmtText(code) {
    var k = code.indexOf("k") >= 0, p = code.indexOf("p") >= 0;
    if (k && p) return "Owned: ebook + paperback";
    if (k) return "Owned: ebook";
    return p ? "Owned: paperback" : "";
  }
  function fmtChip(doc, item, type) {
    var code = (type === "books" || type === "series") && typeof item.f === "string" ? item.f : "";
    var text = code ? fmtText(code) : "";
    if (!text) return null;
    var el = doc.createElement("span");
    el.className = "fmt";
    el.setAttribute("data-fmt", code);
    el.setAttribute("role", "img");
    el.setAttribute("aria-label", text);
    el.setAttribute("title", text);
    [["k", "fk", "E"], ["p", "fp", "P"]].forEach(function (c) {
      if (code.indexOf(c[0]) < 0) return;
      var i = doc.createElement("i");
      i.className = c[1]; i.setAttribute("aria-hidden", "true"); i.textContent = c[2];
      el.appendChild(i);
    });
    return el;
  }

  function bindSearch(doc, opts) {
    var form = doc.getElementById("site-search");
    if (!form) return null;
    var input = doc.getElementById("site-search-q");
    var list = doc.getElementById("site-search-list");
    if (!input || !list) return null;
    var fetchFn = (opts && opts.fetchFn) || global.fetch.bind(global);
    var loadUrl = (opts && opts.indexUrl) || indexUrlFrom(doc);
    var root = form.getAttribute("data-root") || "";
    var navigate = (opts && opts.navigate) || function (url) { doc.location.href = url; };
    var state = { index: null, loading: null, groups: null, active: -1, items: [] };

    function setExpanded(open) {
      input.setAttribute("aria-expanded", open ? "true" : "false");
      if (open) list.removeAttribute("hidden");
      else list.setAttribute("hidden", "");
    }

    function clearActive() {
      state.active = -1;
      input.removeAttribute("aria-activedescendant");
      var optsEls = list.querySelectorAll('[role="option"]');
      for (var i = 0; i < optsEls.length; i++) optsEls[i].setAttribute("aria-selected", "false");
    }

    function setActive(i) {
      var optsEls = list.querySelectorAll('[role="option"]');
      if (!optsEls.length) { clearActive(); return; }
      if (i < 0) i = optsEls.length - 1;
      if (i >= optsEls.length) i = 0;
      state.active = i;
      for (var j = 0; j < optsEls.length; j++) {
        optsEls[j].setAttribute("aria-selected", j === i ? "true" : "false");
      }
      var el = optsEls[i];
      input.setAttribute("aria-activedescendant", el.id);
      if (el.scrollIntoView) el.scrollIntoView({ block: "nearest" });
    }

    function render(groups, status) {
      list.textContent = "";
      state.items = [];
      state.groups = groups;
      if (status) {
        var msg = doc.createElement("li");
        msg.className = "site-search-msg";
        msg.setAttribute("role", "presentation");
        msg.textContent = status;
        list.appendChild(msg);
        setExpanded(true);
        clearActive();
        return;
      }
      if (!groups || !resultCount(groups)) {
        if (queryWords(input.value).length) {
          var empty = doc.createElement("li");
          empty.className = "site-search-msg";
          empty.setAttribute("role", "presentation");
          empty.textContent = "No matches";
          list.appendChild(empty);
          setExpanded(true);
        } else {
          setExpanded(false);
        }
        clearActive();
        return;
      }
      var n = 0;
      function addGroup(label, type, items) {
        if (!items.length) return;
        var head = doc.createElement("li");
        head.className = "site-search-group";
        head.setAttribute("role", "presentation");
        head.textContent = label;
        list.appendChild(head);
        items.forEach(function (item) {
          var id = "site-search-opt-" + n;
          var li = doc.createElement("li");
          li.id = id;
          li.className = "site-search-option";
          li.setAttribute("role", "option");
          li.setAttribute("aria-selected", "false");
          var bits = optionLabel(item, type, doc.documentElement.classList.contains("own-only"));
          var t = doc.createElement("span");
          t.className = "site-search-title";
          t.textContent = bits.title;
          var chip = fmtChip(doc, item, type);
          if (chip) t.appendChild(chip);
          li.appendChild(t);
          if (bits.sub) {
            var s = doc.createElement("span");
            s.className = "site-search-sub";
            s.textContent = bits.sub;
            li.appendChild(s);
          }
          var url = resolveUrl(root, item.url);
          li.setAttribute("data-url", url);
          li.addEventListener("mousedown", function (ev) {
            ev.preventDefault();
            navigate(url);
          });
          list.appendChild(li);
          state.items.push({ item: item, type: type, url: url });
          n += 1;
        });
      }
      addGroup("Authors", "authors", groups.authors);
      addGroup("Series", "series", groups.series);
      addGroup("Books", "books", groups.books);
      setExpanded(true);
      clearActive();
    }

    function run() {
      if (!state.index) return;
      render(searchIndex(state.index, input.value, { ownedFirst: doc.documentElement.classList.contains("own-only") }));
    }

    function loadIndex() {
      if (state.index) return Promise.resolve(state.index);
      if (state.loading) return state.loading;
      state.loading = fetchFn(loadUrl, { headers: { "Accept": "application/json" } })
        .then(function (res) {
          if (!res || !res.ok) throw new Error("bad status");
          return res.json();
        })
        .then(function (data) {
          state.index = data;
          return data;
        })
        .catch(function () {
          state.loading = null;
          render(null, "Couldn't load search");
          throw new Error("index load failed");
        });
      return state.loading;
    }

    function onFocus() {
      loadIndex().then(function () {
        if (queryWords(input.value).length) run();
      }).catch(function () {});
    }

    function onInput() {
      if (!state.index) {
        loadIndex().then(run).catch(function () {});
        return;
      }
      run();
    }

    function onKey(ev) {
      var open = input.getAttribute("aria-expanded") === "true";
      if (ev.key === "Escape") {
        ev.preventDefault();
        setExpanded(false);
        clearActive();
        return;
      }
      if (ev.key === "ArrowDown") {
        ev.preventDefault();
        if (!open) { if (state.index) run(); }
        setActive(state.active + 1);
        return;
      }
      if (ev.key === "ArrowUp") {
        ev.preventDefault();
        if (!open) { if (state.index) run(); }
        setActive(state.active < 0 ? -1 : state.active - 1);
        return;
      }
      if (ev.key === "Enter") {
        if (open && state.items.length) {
          ev.preventDefault();
          var i = state.active >= 0 ? state.active : 0;
          var chosen = state.items[i];
          if (chosen) navigate(chosen.url);
        }
      }
    }

    function onSubmit(ev) {
      ev.preventDefault();
      if (!state.items.length) return;
      var i = state.active >= 0 ? state.active : 0;
      navigate(state.items[i].url);
    }

    function onDocClick(ev) {
      if (form.contains(ev.target)) return;
      setExpanded(false);
      clearActive();
    }

    input.addEventListener("focus", onFocus);
    input.addEventListener("input", onInput);
    input.addEventListener("keydown", onKey);
    form.addEventListener("submit", onSubmit);
    doc.addEventListener("click", onDocClick);

    // If the no-JS form landed on this page with ?q=, open results once the index loads.
    try {
      var params = new URLSearchParams(doc.location && doc.location.search || "");
      var preset = params.get("q");
      if (preset && !input.value) input.value = preset;
      if (input.value) onFocus();
    } catch (e) { /* ignore */ }

    return state;
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", function () {
      bindSearch(document, {});
    });
  }

  var api = {
    fold: fold,
    tokens: tokens,
    queryWords: queryWords,
    matches: matches,
    searchIndex: searchIndex,
    isOwned: isOwned,
    indexUrlFrom: indexUrlFrom,
    optionLabel: optionLabel, fmtChip: fmtChip, fmtText: fmtText,
    bindSearch: bindSearch,
    MAX_RESULTS: MAX_RESULTS
  };
  global.ShelfSearch = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
