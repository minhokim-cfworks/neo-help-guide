/* Home page search: searches the site's search index in place, under the hero search box. */
(function () {
  var indexPromise = null;
  var pages = null;
  var categories = {};

  function loadIndex(base) {
    if (!indexPromise) {
      indexPromise = fetch(base + "search/search_index.json")
        .then(function (r) { return r.json(); })
        .then(function (data) { pages = buildPages(data.docs); return pages; });
    }
    return indexPromise;
  }

  function strip(html) {
    var d = document.createElement("div");
    d.innerHTML = html;
    return (d.textContent || "").replace(/\s+/g, " ").trim();
  }

  // Merge each page's sections into one entry: title, url, category, full text.
  function buildPages(docs) {
    var byUrl = {};
    var order = [];
    docs.forEach(function (doc) {
      var loc = doc.location || "";
      if (loc === "" || loc.charAt(0) === "#") return; // the home page itself
      var url = loc.split("#")[0];
      if (!byUrl[url]) {
        byUrl[url] = { url: url, title: "", text: "", };
        order.push(url);
      }
      var p = byUrl[url];
      if (loc.indexOf("#") === -1) {
        p.title = strip(doc.title);

      }
      p.text += " " + strip(doc.text);
    });
    // Category name = title of the top-level folder page
    order.forEach(function (url) {
      var parts = url.split("/").filter(Boolean);
      if (parts.length === 1) categories[parts[0]] = byUrl[url].title;
    });
    return order.map(function (url) {
      var p = byUrl[url];
      var top = url.split("/").filter(Boolean)[0];
      p.category = categories[top] || "";
      p.isCategory = url.split("/").filter(Boolean).length === 1;
      p.titleLower = p.title.toLowerCase();
      p.textLower = p.text.toLowerCase();
      return p;
    });
  }

  function terms(q) {
    return q.toLowerCase().split(/[\s\-\/]+/).filter(function (t) { return t.length > 0; });
  }

  function score(p, ts) {
    var s = 0;
    for (var i = 0; i < ts.length; i++) {
      var t = ts[i];
      var inTitle = p.titleLower.indexOf(t);
      var inText = p.textLower.indexOf(t);
      if (inTitle === -1 && inText === -1) return 0; // every word must appear
      if (inTitle !== -1) s += (inTitle === 0 || /\W/.test(p.titleLower.charAt(inTitle - 1))) ? 30 : 15;
      if (inText !== -1) {
        var count = p.textLower.split(t).length - 1;
        s += Math.min(count, 8);
      }
    }
    if (p.isCategory) s *= 0.6;
    s += Math.max(0, 6 - p.title.length / 12); // shorter, more direct titles first
    return s;
  }

  function escapeHtml(s) {
    return s.replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  function highlight(text, ts) {
    var out = escapeHtml(text);
    ts.forEach(function (t) {
      if (t.length < 2) return;
      var re = new RegExp("(" + t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + ")", "ig");
      out = out.replace(re, "<mark>$1</mark>");
    });
    return out;
  }

  function snippet(p, ts) {
    var pos = -1;
    for (var i = 0; i < ts.length && pos === -1; i++) pos = p.textLower.indexOf(ts[i]);
    if (pos === -1) pos = 0;
    var start = Math.max(0, pos - 50);
    if (start > 0) { var sp = p.text.indexOf(" ", start); if (sp !== -1 && sp < pos) start = sp + 1; }
    var s = p.text.substr(start, 150).trim();
    return (start > 0 ? "… " : "") + s + (start + 150 < p.text.length ? " …" : "");
  }

  function init() {
    var box = document.getElementById("neo-hero-search");
    if (!box || box.dataset.ready) return;
    box.dataset.ready = "1";
    var input = box.querySelector("input");
    var list = box.querySelector(".neo-search-results");
    var base = box.dataset.base || "";
    var active = -1;
    var timer = null;

    function close() { list.hidden = true; list.innerHTML = ""; active = -1; box.classList.remove("is-open"); }

    function render(q) {
      var ts = terms(q);
      if (!ts.length) { close(); return; }
      loadIndex(base).then(function (ps) {
        if (input.value !== q) return;
        var hits = ps.map(function (p) { return { p: p, s: score(p, ts) }; })
          .filter(function (h) { return h.s > 0; })
          .sort(function (a, b) { return b.s - a.s; })
          .slice(0, 8);
        active = -1;
        if (!hits.length) {
          list.innerHTML = '<div class="neo-search-empty">No articles found for “' + escapeHtml(q) +
            '”. Try different words, or email <a href="mailto:support@neoclaiming.com.au">support@neoclaiming.com.au</a>.</div>';
        } else {
          list.innerHTML = hits.map(function (h, i) {
            var p = h.p;
            return '<a class="neo-search-hit" role="option" id="neo-hit-' + i + '" href="' + base + p.url + '">' +
              (p.category && !p.isCategory ? '<span class="neo-search-hit__cat">' + escapeHtml(p.category) + "</span>" : '<span class="neo-search-hit__cat">Topic</span>') +
              '<span class="neo-search-hit__title">' + highlight(p.title, ts) + "</span>" +
              '<span class="neo-search-hit__text">' + highlight(snippet(p, ts), ts) + "</span></a>";
          }).join("");
        }
        list.hidden = false;
        box.classList.add("is-open");
      });
    }

    function move(d) {
      var items = list.querySelectorAll(".neo-search-hit");
      if (!items.length) return;
      if (active >= 0) items[active].classList.remove("is-active");
      active = (active + d + items.length) % items.length;
      items[active].classList.add("is-active");
      items[active].scrollIntoView({ block: "nearest" });
      input.setAttribute("aria-activedescendant", items[active].id);
    }

    input.addEventListener("focus", function () { loadIndex(base); if (input.value) render(input.value); });
    input.addEventListener("input", function () {
      clearTimeout(timer);
      var q = input.value;
      timer = setTimeout(function () { render(q); }, 80);
    });
    input.addEventListener("keydown", function (e) {
      if (e.key === "ArrowDown") { e.preventDefault(); move(1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); move(-1); }
      else if (e.key === "Enter") {
        var items = list.querySelectorAll(".neo-search-hit");
        var target = items[active >= 0 ? active : 0];
        if (target) { e.preventDefault(); target.click(); }
      } else if (e.key === "Escape") { close(); input.blur(); }
      e.stopPropagation(); // keep Material's own search shortcuts out of the way
    });
    document.addEventListener("click", function (e) { if (!box.contains(e.target)) close(); });
  }

  // "/" focuses the hero search on the home page
  document.addEventListener("keydown", function (e) {
    var box = document.getElementById("neo-hero-search");
    if (!box || e.key !== "/" ) return;
    var tag = (document.activeElement && document.activeElement.tagName) || "";
    if (tag === "INPUT" || tag === "TEXTAREA") return;
    e.preventDefault(); e.stopPropagation();
    box.querySelector("input").focus();
  }, true);

  if (window.document$ && typeof window.document$.subscribe === "function") {
    window.document$.subscribe(init); // re-run after instant page loads
  } else {
    document.addEventListener("DOMContentLoaded", init);
  }
})();
