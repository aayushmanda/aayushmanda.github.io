(function () {
  var darkQuery = window.matchMedia("(prefers-color-scheme: dark)");

  function systemTheme() {
    return darkQuery.matches ? "dark" : "light";
  }

  function currentTheme() {
    var stored = document.documentElement.getAttribute("data-theme");
    return stored === "dark" || stored === "light" ? stored : systemTheme();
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
    window.dispatchEvent(new CustomEvent("themechange"));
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
        applyTheme(null);
      } else {
        try {
          localStorage.setItem("theme", target);
        } catch (e) {}
        applyTheme(target);
      }
    });
  });

  window.addEventListener("storage", function (event) {
    if (event.key !== "theme") return;
    applyTheme(event.newValue);
  });
})();
