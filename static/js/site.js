(function () {
  "use strict";

  var body = document.body;

  var navToggles = Array.prototype.slice.call(document.querySelectorAll("[data-nav-toggle]"));
  var navClosers = Array.prototype.slice.call(document.querySelectorAll("[data-nav-close]"));
  var navBackdrops = Array.prototype.slice.call(document.querySelectorAll(".nav-backdrop"));
  var navInertNodes = Array.prototype.slice.call(document.querySelectorAll("[data-nav-inert]"));
  var navToggle = navToggles[0] || null;
  var navDrawer = navToggle ? document.getElementById(navToggle.getAttribute("aria-controls") || "") : null;
  var isDocsNav = body.classList.contains("docs-page");
  var navFocusableSelector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
  var reduceMotionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var navBackdropHideTimer = 0;
  var lastNavTrigger = null;
  var navOpenGeneration = 0;
  var navDrawerTabindexAdded = false;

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

  function setNavBackdropsVisible(visible) {
    if (navBackdropHideTimer) {
      window.clearTimeout(navBackdropHideTimer);
      navBackdropHideTimer = 0;
    }
    if (visible) {
      navBackdrops.forEach(function (backdrop) {
        backdrop.hidden = false;
      });
      return;
    }
    if (reduceMotionQuery && reduceMotionQuery.matches) {
      navBackdrops.forEach(function (backdrop) {
        backdrop.hidden = true;
      });
      return;
    }
    navBackdropHideTimer = window.setTimeout(function () {
      navBackdropHideTimer = 0;
      if (!body.classList.contains("nav-open")) {
        navBackdrops.forEach(function (backdrop) {
          backdrop.hidden = true;
        });
      }
    }, 340);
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

  function fallbackNavFocus() {
    var drawerTarget = initialNavFocus();
    if (drawerTarget && drawerTarget !== navToggle) {
      return drawerTarget;
    }
    if (
      navDrawer
      && navDrawer.getClientRects().length > 0
      && window.getComputedStyle(navDrawer).visibility !== "hidden"
      && !navDrawer.hasAttribute("inert")
      && !navDrawer.closest("[inert]")
    ) {
      if (!navDrawer.hasAttribute("tabindex")) {
        navDrawer.setAttribute("tabindex", "-1");
        navDrawerTabindexAdded = true;
      }
      return navDrawer;
    }
    if (
      navToggle
      && navToggle.getClientRects().length > 0
      && window.getComputedStyle(navToggle).visibility !== "hidden"
      && !navToggle.hasAttribute("inert")
      && !navToggle.closest("[inert]")
    ) {
      return navToggle;
    }
    return null;
  }

  function scheduleInitialNavFocus() {
    var generation = navOpenGeneration;
    var attempts = 0;
    var maxAttempts = 30;
    var frameId = null;
    var timerId = null;

    function clearRetry() {
      if (frameId !== null && typeof window.cancelAnimationFrame === "function") {
        window.cancelAnimationFrame(frameId);
        frameId = null;
      }
      if (timerId !== null) {
        window.clearTimeout(timerId);
        timerId = null;
      }
    }

    function focusTarget(target) {
      if (target && typeof target.focus === "function") {
        target.focus();
      }
    }

    function attempt() {
      clearRetry();
      if (generation !== navOpenGeneration || !body.classList.contains("nav-open")) {
        return;
      }
      var target = initialNavFocus();
      if (target && target !== navToggle) {
        focusTarget(target);
        return;
      }
      attempts += 1;
      if (attempts < maxAttempts) {
        if (typeof window.requestAnimationFrame === "function") {
          frameId = window.requestAnimationFrame(attempt);
          timerId = window.setTimeout(attempt, 50);
        } else {
          timerId = window.setTimeout(attempt, 16);
        }
        return;
      }
      var fallbackTarget = fallbackNavFocus();
      if (fallbackTarget) {
        focusTarget(fallbackTarget);
      }
    }

    attempt();
  }

  function setNav(open, restoreFocus) {
    navOpenGeneration += 1;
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
      if (navDrawerTabindexAdded && navDrawer) {
        navDrawer.removeAttribute("tabindex");
        navDrawerTabindexAdded = false;
      }
    }
    navToggles.forEach(function (button) {
      button.setAttribute("aria-expanded", open ? "true" : "false");
      var label = button.getAttribute(open ? "data-label-close" : "data-label-open");
      if (label) {
        button.setAttribute("aria-label", label);
      }
    });
    setNavBackdropsVisible(open);
    if (open) {
      scheduleInitialNavFocus();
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

  var copyOperation = 0;

  function fallbackCopy(text, trigger, operationId) {
    if (operationId !== copyOperation) {
      return false;
    }
    var active = document.activeElement;
    var selection = typeof window.getSelection === "function" ? window.getSelection() : null;
    var ranges = [];
    if (selection && selection.rangeCount) {
      for (var i = 0; i < selection.rangeCount; i += 1) {
        ranges.push(selection.getRangeAt(i).cloneRange());
      }
    }
    var area = document.createElement("textarea");
    var ok = false;
    area.value = text;
    area.setAttribute("readonly", "");
    area.setAttribute("aria-hidden", "true");
    area.tabIndex = -1;
    area.style.position = "fixed";
    area.style.top = "-9999px";
    area.style.left = "-9999px";
    document.body.appendChild(area);
    try {
      area.focus();
      area.select();
      area.setSelectionRange(0, area.value.length);
      if (operationId === copyOperation) {
        ok = document.execCommand("copy");
      }
    } catch (error) {
      ok = false;
    }
    if (area.parentNode) {
      area.parentNode.removeChild(area);
    }
    if (operationId !== copyOperation) {
      return false;
    }
    var restoreTarget = trigger && typeof trigger.focus === "function" && document.contains(trigger) ? trigger : active;
    if (restoreTarget && typeof restoreTarget.focus === "function" && document.contains(restoreTarget)) {
      try {
        restoreTarget.focus({ preventScroll: true });
      } catch (error) {
        restoreTarget.focus();
      }
    }
    if (selection) {
      try {
        selection.removeAllRanges();
        ranges.forEach(function (range) {
          selection.addRange(range);
        });
      } catch (error) {
        ranges = [];
      }
    }
    return ok;
  }

  function copyText(text, trigger, operationId) {
    return new Promise(function (resolve) {
      var finished = false;
      function finish(ok) {
        if (!finished) {
          finished = true;
          resolve(ok);
        }
      }
      function runFallback() {
        if (operationId !== copyOperation) {
          finish(false);
          return;
        }
        finish(fallbackCopy(text, trigger, operationId));
      }
      if (navigator.clipboard && typeof navigator.clipboard.writeText === "function") {
        try {
          navigator.clipboard.writeText(text).then(function () {
            finish(true);
          }, function () {
            runFallback();
          });
        } catch (error) {
          runFallback();
        }
      } else {
        runFallback();
      }
    });
  }

  var copyStatus = document.querySelector("[data-copy-status]");
  var copyStatusTimer = null;
  var copyStates = {
    copied: { className: "is-copied", label: "Copied" },
    error: { className: "is-copy-error", label: "Failed" }
  };

  function announceCopy(message) {
    if (!copyStatus) {
      return;
    }
    if (copyStatusTimer) {
      window.clearTimeout(copyStatusTimer);
      copyStatusTimer = null;
    }
    if (copyStatus.textContent === message) {
      copyStatus.textContent = "";
      copyStatusTimer = window.setTimeout(function () {
        copyStatusTimer = null;
        copyStatus.textContent = message;
      }, 30);
    } else {
      copyStatus.textContent = message;
    }
  }

  function copyName(original, state) {
    if (state === "copied") {
      return /^Copy\b/i.test(original) ? original.replace(/^Copy\b/i, "Copied") : "Copied: " + original;
    }
    if (state === "error") {
      return /^Copy\b/i.test(original) ? original.replace(/^Copy\b/i, "Failed to copy") : "Copy failed: " + original;
    }
    return original;
  }

  function copyMessage(original, state) {
    var subject = original.replace(/^Copy\s+/i, "");
    if (!subject || subject === original) {
      subject = "text";
    }
    if (state === "copied") {
      return "Copied " + subject + " to clipboard.";
    }
    return "Failed to copy " + subject + ".";
  }

  function initCopyButton(button) {
    var label = button.querySelector(".copy-label") || button.querySelector("span");
    var originalLabel = label ? label.textContent : "";
    var originalName = button.getAttribute("aria-label") || originalLabel || "Copy";
    if (label && !label.hasAttribute("data-original-label")) {
      label.setAttribute("data-original-label", originalLabel);
    }
    var timer = null;
    var stateId = 0;

    function applyState(state) {
      stateId += 1;
      button.classList.remove(copyStates.copied.className, copyStates.error.className);
      if (state) {
        button.classList.add(copyStates[state].className);
        button.setAttribute("data-copy-state", state);
      } else {
        button.removeAttribute("data-copy-state");
      }
      if (label) {
        label.textContent = state ? copyStates[state].label : label.getAttribute("data-original-label") || originalLabel;
      }
      button.setAttribute("aria-label", copyName(originalName, state));
    }

    button.addEventListener("click", function () {
      var scope = button.closest(".code-block, .hero-window, .mini-command-row, .module-using");
      var target = scope ? scope.querySelector("pre code") || scope.querySelector("code") : null;
      if (!target) {
        return;
      }
      var text = target.textContent || "";
      copyOperation += 1;
      var operationId = copyOperation;
      if (timer) {
        window.clearTimeout(timer);
        timer = null;
      }
      applyState(null);
      copyText(text, button, operationId).then(function (ok) {
        if (operationId !== copyOperation) {
          return;
        }
        var state = ok ? "copied" : "error";
        applyState(state);
        var appliedStateId = stateId;
        announceCopy(copyMessage(originalName, state));
        timer = window.setTimeout(function () {
          timer = null;
          if (appliedStateId !== stateId) {
            return;
          }
          applyState(null);
        }, 1700);
      });
    });
  }

  Array.prototype.forEach.call(document.querySelectorAll("[data-copy]"), initCopyButton);

  window.addEventListener("pagehide", function () {
    if (copyStatusTimer) {
      window.clearTimeout(copyStatusTimer);
      copyStatusTimer = null;
    }
  });
})();
