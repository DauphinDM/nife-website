(function () {
  "use strict";

  var root = document.documentElement;
  var body = document.body;
  var themeToggles = Array.prototype.slice.call(document.querySelectorAll("[data-theme-toggle]"));
  var themeMeta = document.querySelector('meta[name="theme-color"]');

  function currentTheme() {
    return root.getAttribute("data-theme") === "light" ? "light" : "dark";
  }

  function syncThemeControls(theme) {
    themeToggles.forEach(function (button) {
      var next = theme === "dark" ? "light" : "dark";
      button.setAttribute("aria-label", "Switch to " + next + " theme");
      button.setAttribute("title", "Switch to " + next + " theme");
      button.setAttribute("aria-pressed", theme === "light" ? "true" : "false");
    });
    if (themeMeta) {
      themeMeta.setAttribute("content", theme === "light" ? "#f5f8fc" : "#060911");
    }
  }

  function setTheme(theme, persist) {
    root.setAttribute("data-theme", theme);
    syncThemeControls(theme);
    if (persist) {
      try {
        window.localStorage.setItem("nife-theme", theme);
      } catch (error) {
        /* Storage can be unavailable in private contexts. */
      }
    }
  }

  syncThemeControls(currentTheme());

  themeToggles.forEach(function (button) {
    button.addEventListener("click", function () {
      setTheme(currentTheme() === "dark" ? "light" : "dark", true);
    });
  });

  var navToggles = Array.prototype.slice.call(document.querySelectorAll("[data-nav-toggle]"));
  var navClosers = Array.prototype.slice.call(document.querySelectorAll("[data-nav-close]"));
  var navBackdrops = Array.prototype.slice.call(document.querySelectorAll(".nav-backdrop"));

  function setNav(open) {
    body.classList.toggle("nav-open", open);
    navToggles.forEach(function (button) {
      button.setAttribute("aria-expanded", open ? "true" : "false");
    });
    navBackdrops.forEach(function (backdrop) {
      backdrop.hidden = !open;
    });
  }

  navToggles.forEach(function (button) {
    button.addEventListener("click", function () {
      setNav(!body.classList.contains("nav-open"));
    });
  });

  navClosers.forEach(function (closer) {
    closer.addEventListener("click", function () {
      setNav(false);
    });
  });

  Array.prototype.forEach.call(
    document.querySelectorAll(".site-nav a, .docs-sidebar a"),
    function (link) {
      link.addEventListener("click", function () {
        if (body.classList.contains("nav-open")) {
          setNav(false);
        }
      });
    }
  );

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && body.classList.contains("nav-open")) {
      setNav(false);
      var toggle = navToggles[0];
      if (toggle && typeof toggle.focus === "function") {
        toggle.focus();
      }
    }
  });

  var desktopQuery = window.matchMedia("(min-width: 1041px)");
  function handleDesktopChange(event) {
    if (event.matches && body.classList.contains("nav-open")) {
      setNav(false);
    }
  }
  if (typeof desktopQuery.addEventListener === "function") {
    desktopQuery.addEventListener("change", handleDesktopChange);
  } else if (typeof desktopQuery.addListener === "function") {
    desktopQuery.addListener(handleDesktopChange);
  }

  function fallbackCopy(text) {
    var area = document.createElement("textarea");
    area.value = text;
    area.setAttribute("readonly", "");
    area.style.position = "fixed";
    area.style.top = "-1000px";
    area.style.opacity = "0";
    document.body.appendChild(area);
    area.select();
    var ok = false;
    try {
      ok = document.execCommand("copy");
    } catch (error) {
      ok = false;
    }
    document.body.removeChild(area);
    return ok;
  }

  function copyText(text) {
    if (navigator.clipboard && window.isSecureContext) {
      return navigator.clipboard.writeText(text).catch(function () {
        if (!fallbackCopy(text)) {
          throw new Error("copy failed");
        }
      });
    }
    return new Promise(function (resolve, reject) {
      if (fallbackCopy(text)) {
        resolve();
      } else {
        reject(new Error("copy failed"));
      }
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), function (button) {
    var timer = 0;
    button.addEventListener("click", function () {
      var scope = button.closest(".code-block, .hero-window, .mini-command-row, .module-using");
      var target = scope ? scope.querySelector("pre code") || scope.querySelector("code") : null;
      if (!target) {
        return;
      }
      var label = button.querySelector("span");
      copyText(target.textContent || "").then(
        function () {
          button.classList.add("is-copied");
          if (label) {
            label.textContent = "Copied";
          }
          window.clearTimeout(timer);
          timer = window.setTimeout(function () {
            button.classList.remove("is-copied");
            if (label) {
              label.textContent = "Copy";
            }
          }, 1700);
        },
        function () {
          button.classList.add("is-copied");
          if (label) {
            label.textContent = "Failed";
          }
          window.clearTimeout(timer);
          timer = window.setTimeout(function () {
            button.classList.remove("is-copied");
            if (label) {
              label.textContent = "Copy";
            }
          }, 1700);
        }
      );
    });
  });
})();
