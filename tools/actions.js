/* Shelf Indulgence — one-click GitHub issue actions and the Settings token form.
   Progressive enhancement: with no token, issue links behave as ordinary new-tab links.
   Never log the token. */
(function (global) {
  "use strict";

  var TOKEN_KEY = "shelfIndulgenceToken";
  var REPO = "MortenHoustonLudvigsen/ShelfIndulgence";
  var ISSUE_API = "https://api.github.com/repos/" + REPO + "/issues";
  var REPO_API = "https://api.github.com/repos/" + REPO;
  var ISSUE_NEW_PATH = "/MortenHoustonLudvigsen/ShelfIndulgence/issues/new";
  var DEFAULT_ASSIGNEE = "MortenHoustonLudvigsen";
  var API_HEADERS_BASE = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2022-11-28"
  };

  function apiHeaders(token, withJson) {
    var h = {
      "Authorization": "Bearer " + token,
      "Accept": API_HEADERS_BASE.Accept,
      "X-GitHub-Api-Version": API_HEADERS_BASE["X-GitHub-Api-Version"]
    };
    if (withJson) h["Content-Type"] = "application/json";
    return h;
  }

  function parseIssueUrl(href) {
    var u;
    try { u = new URL(href, "https://github.com"); }
    catch (e) { return null; }
    if (u.protocol !== "https:" || u.hostname !== "github.com") return null;
    var path = u.pathname.replace(/\/+$/, "") || "/";
    if (path !== ISSUE_NEW_PATH) return null;
    var q = u.searchParams;
    var title = (q.get("title") || "").trim();
    var body = q.get("body") || "";
    var labels = String(q.get("labels") || "").split(",").map(function (s) { return s.trim(); }).filter(Boolean);
    var assignees = String(q.get("assignees") || DEFAULT_ASSIGNEE).split(",").map(function (s) { return s.trim(); }).filter(Boolean);
    if (!assignees.length) assignees = [DEFAULT_ASSIGNEE];
    if (!title) return null;
    return { title: title, body: body, labels: labels, assignees: assignees };
  }

  function isIssueNewUrl(href) {
    return !!parseIssueUrl(href);
  }

  async function createIssue(token, parsed, fetchFn) {
    var post = function (payload) {
      return fetchFn(ISSUE_API, {
        method: "POST",
        headers: apiHeaders(token, true),
        body: JSON.stringify(payload)
      });
    };
    var withLabels = {
      title: parsed.title,
      body: parsed.body,
      labels: parsed.labels,
      assignees: parsed.assignees
    };
    var res = await post(withLabels);
    if (res && (res.status === 422 || res.status === 403)) {
      res = await post({
        title: parsed.title,
        body: parsed.body,
        assignees: parsed.assignees
      });
    }
    return res;
  }

  function settingsHref(doc) {
    var script = doc.querySelector('script[src*="assets/actions.js"]');
    if (script) {
      var src = script.getAttribute("src") || "";
      if (src) return src.replace(/assets\/actions\.js(?:\?.*)?$/, "settings.html");
    }
    var foot = doc.querySelector('.foot a[href$="settings.html"]');
    if (foot) return foot.getAttribute("href");
    return "settings.html";
  }

  function setStatus(el, text) {
    if (el) el.textContent = text;
  }

  function markSent(a, number, htmlUrl) {
    var url = htmlUrl || ("https://github.com/" + REPO + "/issues/" + number);
    a.setAttribute("data-shelf-sent", String(number));
    a.textContent = "Sent ✓ #" + number;
    a.setAttribute("href", url);
    a.setAttribute("target", "_blank");
    a.setAttribute("rel", "noopener");
    a.setAttribute("title", "Issue #" + number);
  }

  function showTokenRejected(a, doc) {
    var next = a.nextElementSibling;
    if (!next || !next.classList.contains("shelf-token-msg")) {
      var msg = doc.createElement("span");
      msg.className = "shelf-token-msg";
      msg.appendChild(doc.createTextNode("Token rejected; "));
      var link = doc.createElement("a");
      link.setAttribute("href", settingsHref(doc));
      link.textContent = "open Settings";
      msg.appendChild(link);
      a.parentNode.insertBefore(msg, a.nextSibling);
    }
  }

  function openFallback(href, openFn) {
    try { openFn(href, "_blank", "noopener"); }
    catch (e) { /* ignore */ }
  }

  async function handleActionClick(opts) {
    var a = opts.anchor;
    var token = opts.token;
    var fetchFn = opts.fetchFn;
    var openFn = opts.openFn;
    var doc = opts.document;
    if (a.getAttribute("data-shelf-sent")) return { status: "already-sent" };
    if (a.getAttribute("data-shelf-busy")) return { status: "busy" };
    var href = a.getAttribute("href") || "";
    var parsed = parseIssueUrl(href);
    if (!parsed) return { status: "not-issue" };
    a.setAttribute("data-shelf-busy", "1");
    try {
      var res = await createIssue(token, parsed, fetchFn);
      if (res && res.ok) {
        var data = {};
        try { data = await res.json(); } catch (e) { data = {}; }
        var n = data.number;
        if (n == null) {
          openFallback(href, openFn);
          return { status: "fallback", reason: "no-number" };
        }
        // Ownership toggles flip the row instantly (assets/view.js) instead of showing "Sent".
        var view = global.ShelfView;
        if (a.getAttribute("data-own") && view && typeof view.onSent === "function") {
          view.onSent({ anchor: a, number: n, url: data.html_url });
          return { status: "sent", number: n, own: true };
        }
        markSent(a, n, data.html_url);
        return { status: "sent", number: n };
      }
      var code = res ? res.status : 0;
      if (code === 401 || code === 403) {
        showTokenRejected(a, doc);
        openFallback(href, openFn);
        return { status: "token-rejected", http: code };
      }
      openFallback(href, openFn);
      return { status: "fallback", http: code };
    } catch (e) {
      openFallback(href, openFn);
      return { status: "network-error" };
    } finally {
      a.removeAttribute("data-shelf-busy");
    }
  }

  function bindActions(doc, storage, fetchFn, openFn) {
    doc.addEventListener("click", function (ev) {
      if (ev.defaultPrevented) return;
      if (ev.button != null && ev.button !== 0) return;
      if (ev.metaKey || ev.ctrlKey || ev.shiftKey || ev.altKey) return;
      var a = ev.target && ev.target.closest ? ev.target.closest("a[href]") : null;
      if (!a) return;
      if (!isIssueNewUrl(a.getAttribute("href"))) return;
      var token = storage.getItem(TOKEN_KEY);
      if (!token) return;
      ev.preventDefault();
      ev.stopPropagation();
      handleActionClick({
        anchor: a,
        token: token,
        fetchFn: fetchFn,
        openFn: openFn,
        document: doc
      });
    });
  }

  function bindSettings(doc, storage, fetchFn) {
    var form = doc.getElementById("shelf-token-form");
    if (!form) return;
    var input = doc.getElementById("shelf-token");
    var status = doc.getElementById("shelf-token-status");
    var removeBtn = doc.getElementById("shelf-token-remove");
    var testBtn = doc.getElementById("shelf-token-test");

    if (storage.getItem(TOKEN_KEY)) {
      setStatus(status, "A token is saved in this browser.");
    }

    form.addEventListener("submit", function (ev) {
      ev.preventDefault();
      var val = ((input && input.value) || "").trim();
      if (!val) {
        setStatus(status, "Paste a token first.");
        return;
      }
      storage.setItem(TOKEN_KEY, val);
      if (input) input.value = "";
      setStatus(status, "Token saved in this browser.");
    });

    if (removeBtn) {
      removeBtn.addEventListener("click", function () {
        storage.removeItem(TOKEN_KEY);
        if (input) input.value = "";
        setStatus(status, "Token removed from this browser.");
      });
    }

    if (testBtn) {
      testBtn.addEventListener("click", function () {
        var typed = ((input && input.value) || "").trim();
        var token = typed || storage.getItem(TOKEN_KEY);
        if (!token) {
          setStatus(status, "No token to test. Paste one and Save, or paste and Test.");
          return;
        }
        fetchFn(REPO_API, { headers: apiHeaders(token, false) }).then(function (res) {
          if (res && res.ok) setStatus(status, "OK: the token can read the repository.");
          else setStatus(status, "Test failed: " + (res ? (res.status + " " + (res.statusText || "")).trim() : "unknown error"));
        }).catch(function () {
          setStatus(status, "Test failed: network error.");
        });
      });
    }
  }

  function init(doc, storage, fetchFn, openFn) {
    bindSettings(doc, storage, fetchFn);
    bindActions(doc, storage, fetchFn, openFn);
  }

  if (typeof document !== "undefined") {
    document.addEventListener("DOMContentLoaded", function () {
      init(document, global.localStorage, global.fetch.bind(global), function (url, target, features) {
        return global.open(url, target, features);
      });
    });
  }

  var api = {
    TOKEN_KEY: TOKEN_KEY,
    REPO: REPO,
    ISSUE_API: ISSUE_API,
    REPO_API: REPO_API,
    parseIssueUrl: parseIssueUrl,
    isIssueNewUrl: isIssueNewUrl,
    createIssue: createIssue,
    handleActionClick: handleActionClick,
    markSent: markSent,
    showTokenRejected: showTokenRejected,
    bindSettings: bindSettings,
    bindActions: bindActions,
    init: init,
    settingsHref: settingsHref,
    apiHeaders: apiHeaders
  };
  global.ShelfActions = api;
  if (typeof module !== "undefined" && module.exports) module.exports = api;
})(typeof window !== "undefined" ? window : globalThis);
