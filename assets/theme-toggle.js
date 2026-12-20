(function () {
  var LIGHT_BG = "#ffffff";
  var DARK_BG = "#101319";
  var darkQuery = window.matchMedia("(prefers-color-scheme: dark)");
  var motionQuery = window.matchMedia("(prefers-reduced-motion: reduce)");

  function systemTheme() {
    return darkQuery.matches ? "dark" : "light";
  }

  function currentTheme() {
    var stored = document.documentElement.getAttribute("data-theme");
    return stored === "dark" || stored === "light" ? stored : systemTheme();
  }

  function syncThemeColorMeta(theme) {
    var metas = document.querySelectorAll('meta[name="theme-color"]');
    for (var i = 0; i < metas.length; i += 1) {
      var m = metas[i];
      if (theme === "dark") {
        m.setAttribute("content", DARK_BG);
      } else if (theme === "light") {
        m.setAttribute("content", LIGHT_BG);
      } else {
        var media = m.getAttribute("media") || "";
        m.setAttribute("content", media.indexOf("dark") !== -1 ? DARK_BG : LIGHT_BG);
      }
    }
  }

  function applyTheme(theme) {
    var meta = document.querySelector('meta[name="color-scheme"]');
    if (theme === "dark" || theme === "light") {
      document.documentElement.setAttribute("data-theme", theme);
      if (meta) meta.setAttribute("content", theme);
    } else {
      document.documentElement.removeAttribute("data-theme");
      if (meta) meta.setAttribute("content", "light dark");
    }
    syncThemeColorMeta(theme);
    window.dispatchEvent(new CustomEvent("themechange"));
  }

  function transitionTheme(theme) {
    var html = document.documentElement;
    if (!document.startViewTransition || motionQuery.matches) {
      applyTheme(theme);
      return;
    }
    html.setAttribute("data-theme-changing", "");
    var transition = document.startViewTransition(function () {
      applyTheme(theme);
    });
    if (transition && transition.finished && typeof transition.finished.finally === "function") {
      transition.finished.finally(function () {
        html.removeAttribute("data-theme-changing");
      });
    } else {
      html.removeAttribute("data-theme-changing");
    }
  }

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.querySelector(".theme-toggle");
    if (!btn) return;
    btn.addEventListener("click", function () {
      var target = currentTheme() === "dark" ? "light" : "dark";
      if (target === systemTheme()) {
        try {
          localStorage.removeItem("theme");
        } catch (e) {}
        transitionTheme(null);
      } else {
        try {
          localStorage.setItem("theme", target);
        } catch (e) {}
        transitionTheme(target);
      }
    });
  });

  window.addEventListener("storage", function (event) {
    if (event.key !== "theme") return;
    applyTheme(event.newValue);
  });
})();
