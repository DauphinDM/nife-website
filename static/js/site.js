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
  var navInertNodes = Array.prototype.slice.call(document.querySelectorAll("[data-nav-inert]"));
  var navToggle = navToggles[0] || null;
  var navDrawer = navToggle ? document.getElementById(navToggle.getAttribute("aria-controls") || "") : null;
  var isDocsNav = body.classList.contains("docs-page");
  var navFocusableSelector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  var lastNavTrigger = null;

  function visibleFocusable(container) {
    if (!container) {
      return [];
    }
    return Array.prototype.slice.call(container.querySelectorAll(navFocusableSelector)).filter(function (element) {
      return element.getClientRects().length > 0 && window.getComputedStyle(element).visibility !== "hidden";
    });
  }

  function navFocusScope() {
    var scope = [];
    if (!isDocsNav && navToggle) {
      scope.push(navToggle);
    }
    return scope.concat(visibleFocusable(navDrawer));
  }

  function initialNavFocus() {
    if (!navDrawer) {
      return navToggle;
    }
    var drawerElements = visibleFocusable(navDrawer);
    var closeButton = navDrawer.querySelector("[data-nav-close]");
    if (closeButton && drawerElements.indexOf(closeButton) !== -1) {
      return closeButton;
    }
    return drawerElements[0] || navToggle;
  }

  function setNav(open, restoreFocus) {
    if (open) {
      lastNavTrigger = navToggle || document.activeElement;
      body.classList.add("nav-open");
      navInertNodes.forEach(function (node) {
        node.setAttribute("inert", "");
        if ("inert" in node) {
          node.inert = true;
        }
      });
      if (isDocsNav && navToggle) {
        navToggle.setAttribute("inert", "");
        if ("inert" in navToggle) {
          navToggle.inert = true;
        }
      }
    } else {
      body.classList.remove("nav-open");
      navInertNodes.forEach(function (node) {
        node.removeAttribute("inert");
        if ("inert" in node) {
          node.inert = false;
        }
      });
      if (navToggle) {
        navToggle.removeAttribute("inert");
        if ("inert" in navToggle) {
          navToggle.inert = false;
        }
      }
    }
    navToggles.forEach(function (button) {
      button.setAttribute("aria-expanded", open ? "true" : "false");
      var label = button.getAttribute(open ? "data-label-close" : "data-label-open");
      if (label) {
        button.setAttribute("aria-label", label);
      }
    });
    navBackdrops.forEach(function (backdrop) {
      backdrop.hidden = !open;
    });
    if (open) {
      window.setTimeout(function () {
        if (!body.classList.contains("nav-open")) {
          return;
        }
        var target = initialNavFocus();
        if (target && typeof target.focus === "function") {
          target.focus();
        }
      }, 0);
    } else if (restoreFocus !== false) {
      var restoreTarget = lastNavTrigger || navToggle;
      if (restoreTarget && !restoreTarget.hasAttribute("inert") && typeof restoreTarget.focus === "function" && restoreTarget.getClientRects().length > 0) {
        restoreTarget.focus();
      }
      lastNavTrigger = null;
    }
  }

  navToggles.forEach(function (button) {
    button.addEventListener("click", function () {
      setNav(!body.classList.contains("nav-open"), true);
    });
  });

  navClosers.forEach(function (closer) {
    closer.addEventListener("click", function () {
      setNav(false, true);
    });
  });

  Array.prototype.forEach.call(
    document.querySelectorAll(".site-nav a, .docs-sidebar a"),
    function (link) {
      link.addEventListener("click", function () {
        if (body.classList.contains("nav-open")) {
          setNav(false, true);
        }
      });
    }
  );

  document.addEventListener("keydown", function (event) {
    if (!body.classList.contains("nav-open")) {
      return;
    }
    if (event.key === "Escape") {
      event.preventDefault();
      setNav(false, true);
      return;
    }
    if (event.key !== "Tab") {
      return;
    }
    var scope = navFocusScope();
    if (!scope.length) {
      event.preventDefault();
      return;
    }
    var current = scope.indexOf(document.activeElement);
    var nextIndex;
    if (current === -1) {
      nextIndex = event.shiftKey ? scope.length - 1 : 0;
    } else if (event.shiftKey) {
      nextIndex = current === 0 ? scope.length - 1 : current - 1;
    } else {
      nextIndex = current === scope.length - 1 ? 0 : current + 1;
    }
    event.preventDefault();
    scope[nextIndex].focus();
  });

  var navBreakpoint = parseInt(body.getAttribute("data-nav-breakpoint") || (isDocsNav ? "1041" : "981"), 10);
  var desktopQuery = window.matchMedia("(min-width: " + navBreakpoint + "px)");
  function handleDesktopChange(event) {
    if (event.matches && body.classList.contains("nav-open")) {
      setNav(false, false);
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
