(function () {
  var COPY_ICON =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>';
  var CHECK_ICON =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><polyline points="20 6 9 17 4 12"/></svg>';
  var LINK_ICON =
    '<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 13a5 5 0 0 0 7.54.54l3-3a5 5 0 0 0-7.07-7.07l-1.72 1.71"/><path d="M14 11a5 5 0 0 0-7.54-.54l-3 3a5 5 0 0 0 7.07 7.07l1.71-1.71"/></svg>';

  var copyTimers = typeof WeakMap === "function" ? new WeakMap() : null;
  var liveRegion = null;

  function announce(msg) {
    if (!liveRegion) {
      liveRegion = document.createElement("div");
      liveRegion.className = "visually-hidden";
      liveRegion.setAttribute("role", "status");
      liveRegion.setAttribute("aria-live", "polite");
      document.body.appendChild(liveRegion);
    }
    liveRegion.textContent = "";
    window.setTimeout(function () {
      liveRegion.textContent = msg;
    }, 10);
  }

  function copyText(text) {
    if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
      return navigator.clipboard.writeText(text);
    }
    return new Promise(function (resolve, reject) {
      var ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        document.execCommand("copy");
        resolve();
      } catch (err) {
        reject(err);
      } finally {
        document.body.removeChild(ta);
      }
    });
  }

  function setupCodeCopyButtons() {
    var blocks = document.querySelectorAll(".content pre");
    for (var i = 0; i < blocks.length; i += 1) {
      var pre = blocks[i];
      if (pre.closest(".code-block-wrapper, .deck")) continue;
      var code = pre.querySelector("code");
      if (!code || !pre.parentNode) continue;

      var wrap = document.createElement("div");
      wrap.className = "code-block-wrapper";

      var btn = document.createElement("button");
      btn.type = "button";
      btn.className = "code-copy-button";
      btn.setAttribute("aria-label", "Copy code");
      btn.setAttribute("title", "Copy code");
      btn.innerHTML = COPY_ICON;

      pre.parentNode.insertBefore(wrap, pre);
      wrap.appendChild(btn);
      wrap.appendChild(pre);
    }

    document.addEventListener("click", function (event) {
      var target = event.target;
      if (!(target instanceof Element)) return;
      var btn = target.closest(".code-copy-button");
      if (!btn) return;
      var wrap = btn.closest(".code-block-wrapper");
      var code = wrap ? wrap.querySelector("pre code") : null;
      var text = code ? code.textContent || "" : "";
      if (!text) return;

      copyText(text)
        .then(function () {
          if (copyTimers) {
            var prev = copyTimers.get(btn);
            if (prev) window.clearTimeout(prev);
          }
          btn.innerHTML = CHECK_ICON;
          btn.classList.add("is-copied");
          btn.setAttribute("aria-label", "Copied");
          btn.setAttribute("title", "Copied");
          announce("Code copied to clipboard");

          var timer = window.setTimeout(function () {
            btn.innerHTML = COPY_ICON;
            btn.classList.remove("is-copied");
            btn.setAttribute("aria-label", "Copy code");
            btn.setAttribute("title", "Copy code");
            if (copyTimers) copyTimers.delete(btn);
          }, 1500);
          if (copyTimers) copyTimers.set(btn, timer);
        })
        .catch(function () {});
    });
  }

  function slugify(text) {
    return text
      .toLowerCase()
      .replace(/[^a-z0-9\s-]/g, "")
      .trim()
      .replace(/\s+/g, "-")
      .replace(/-+/g, "-");
  }

  function setupHeadingAnchors() {
    var headings = document.querySelectorAll("article.content h2, article.content h3");
    if (!headings.length) return;

    var used = Object.create(null);
    var withId = document.querySelectorAll("[id]");
    for (var j = 0; j < withId.length; j += 1) {
      used[withId[j].id] = true;
    }

    for (var i = 0; i < headings.length; i += 1) {
      var h = headings[i];
      if (h.closest(".deck, .entry") || h.querySelector(".heading-anchor-link")) continue;
      var label = (h.textContent || "").trim().replace(/\s+/g, " ");
      if (!label) continue;

      if (!h.id) {
        var base = slugify(label) || "section-" + (i + 1);
        var id = base;
        var n = 2;
        while (used[id]) {
          id = base + "-" + n;
          n += 1;
        }
        h.id = id;
        used[id] = true;
      }

      var a = document.createElement("a");
      a.className = "heading-anchor-link";
      a.href = "#" + h.id;
      a.setAttribute("aria-label", "Link to " + label);
      a.innerHTML = LINK_ICON;
      h.appendChild(a);
    }
  }

  function openEnclosingDetails(id) {
    if (!id) return null;
    var target = document.getElementById(id);
    if (!target) return null;
    var details = target.closest("details");
    var opened = false;
    while (details) {
      if (!details.open) {
        details.open = true;
        opened = true;
      }
      details = details.parentElement ? details.parentElement.closest("details") : null;
    }
    return opened ? target : null;
  }

  function idFromHash(hash) {
    if (!hash || hash.length <= 1) return "";
    try {
      return decodeURIComponent(hash.slice(1));
    } catch (e) {
      return hash.slice(1);
    }
  }

  function revealHashTarget(hash) {
    var target = openEnclosingDetails(idFromHash(hash));
    if (target) {
      window.requestAnimationFrame(function () {
        target.scrollIntoView();
      });
    }
  }

  function setupHashDetailsReveal() {
    document.addEventListener(
      "click",
      function (event) {
        var target = event.target;
        if (!(target instanceof Element)) return;
        var link = target.closest('a[href^="#"]');
        if (link) {
          revealHashTarget(link.getAttribute("href"));
        }
      },
      true
    );

    window.addEventListener("hashchange", function () {
      revealHashTarget(window.location.hash);
    });

    if (window.location.hash) {
      revealHashTarget(window.location.hash);
    }
  }

  function setupMathOverflowFallback() {
    if (window.CSS && typeof CSS.supports === "function" && CSS.supports("animation-timeline", "scroll()")) {
      return;
    }
    var blocks = document.querySelectorAll(".math");
    if (!blocks.length) return;

    var SLACK = 1;

    function update(el) {
      var max = el.scrollWidth - el.clientWidth;
      var overflows = max > SLACK;
      el.classList.toggle("more-start", overflows && el.scrollLeft > SLACK);
      el.classList.toggle("more-end", overflows && el.scrollLeft < max - SLACK);
    }

    function updateAll() {
      for (var i = 0; i < blocks.length; i += 1) {
        update(blocks[i]);
      }
    }

    if (window.ResizeObserver) {
      var ro = new ResizeObserver(function (entries) {
        for (var i = 0; i < entries.length; i += 1) {
          update(entries[i].target);
        }
      });
      for (var i = 0; i < blocks.length; i += 1) {
        ro.observe(blocks[i]);
      }
    }

    document.addEventListener(
      "scroll",
      function (event) {
        if (event.target instanceof Element && event.target.classList.contains("math")) {
          update(event.target);
        }
      },
      { capture: true, passive: true }
    );

    updateAll();
    if (document.fonts && document.fonts.ready) {
      document.fonts.ready.then(updateAll);
    }
    if (window.MathJax && window.MathJax.startup && window.MathJax.startup.promise) {
      window.MathJax.startup.promise.then(updateAll);
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    if (document.body.classList.contains("is-deck")) return;
    setupCodeCopyButtons();
    setupHeadingAnchors();
    setupHashDetailsReveal();
    setupMathOverflowFallback();
  });
})();
