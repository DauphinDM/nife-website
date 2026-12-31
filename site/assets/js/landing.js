(function () {
  "use strict";

  var body = document.body;
  var toggle = document.querySelector("[data-nav-toggle]");
  var drawer = toggle ? document.getElementById(toggle.getAttribute("aria-controls") || "site-nav") : null;
  var backdrop = document.querySelector("[data-nav-close]");
  var navInertNodes = Array.prototype.slice.call(document.querySelectorAll("[data-nav-inert]"));
  var navLabel = toggle ? toggle.querySelector("[data-nav-label]") : null;
  var reduceMotionQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var backdropHideTimer = 0;
  var lastTrigger = null;

  function setInert(on) {
    navInertNodes.forEach(function (node) {
      if (on) {
        node.setAttribute("inert", "");
        if ("inert" in node) {
          node.inert = true;
        }
      } else {
        node.removeAttribute("inert");
        if ("inert" in node) {
          node.inert = false;
        }
      }
    });
  }

  function focusableIn(container) {
    if (!container) {
      return [];
    }
    var selector = 'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
    return Array.prototype.slice.call(container.querySelectorAll(selector)).filter(function (element) {
      return element.getClientRects().length > 0 && window.getComputedStyle(element).visibility !== "hidden";
    });
  }

  function navScope() {
    return (toggle ? [toggle] : []).concat(focusableIn(drawer));
  }

  function setBackdropVisible(visible) {
    if (!backdrop) {
      return;
    }
    if (backdropHideTimer) {
      window.clearTimeout(backdropHideTimer);
      backdropHideTimer = 0;
    }
    if (visible) {
      backdrop.hidden = false;
      return;
    }
    if (reduceMotionQuery && reduceMotionQuery.matches) {
      backdrop.hidden = true;
      return;
    }
    backdropHideTimer = window.setTimeout(function () {
      backdropHideTimer = 0;
      if (!body.classList.contains("nav-open")) {
        backdrop.hidden = true;
      }
    }, 280);
  }

  function setNav(open, restoreFocus) {
    if (!toggle || !drawer) {
      return;
    }
    if (open) {
      lastTrigger = document.activeElement;
      body.classList.add("nav-open");
      toggle.setAttribute("aria-expanded", "true");
      var closeLabel = toggle.getAttribute("data-label-close");
      if (closeLabel) {
        toggle.setAttribute("aria-label", closeLabel);
      }
      if (navLabel) {
        navLabel.textContent = "Close";
      }
      setBackdropVisible(true);
      setInert(true);
      window.setTimeout(function () {
        if (!body.classList.contains("nav-open")) {
          return;
        }
        var links = focusableIn(drawer);
        var target = links[0] || toggle;
        if (target && typeof target.focus === "function") {
          target.focus();
        }
      }, 0);
    } else {
      body.classList.remove("nav-open");
      toggle.setAttribute("aria-expanded", "false");
      var openLabel = toggle.getAttribute("data-label-open");
      if (openLabel) {
        toggle.setAttribute("aria-label", openLabel);
      }
      if (navLabel) {
        navLabel.textContent = "Menu";
      }
      setBackdropVisible(false);
      setInert(false);
      if (restoreFocus !== false) {
        var restoreTarget = lastTrigger && lastTrigger !== body ? lastTrigger : toggle;
        if (restoreTarget && !restoreTarget.hasAttribute("inert") && typeof restoreTarget.focus === "function" && restoreTarget.getClientRects().length > 0) {
          restoreTarget.focus();
        }
      }
      lastTrigger = null;
    }
  }

  if (toggle && drawer) {
    toggle.addEventListener("click", function () {
      setNav(!body.classList.contains("nav-open"), true);
    });

    if (backdrop) {
      backdrop.addEventListener("click", function () {
        setNav(false, true);
      });
    }

    Array.prototype.forEach.call(drawer.querySelectorAll("a"), function (link) {
      link.addEventListener("click", function () {
        if (body.classList.contains("nav-open")) {
          setNav(false, true);
        }
      });
    });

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
      var scope = navScope();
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

    var breakpoint = parseInt(body.getAttribute("data-nav-breakpoint") || "981", 10);
    var desktopQuery = window.matchMedia("(min-width: " + breakpoint + "px)");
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
      var scope = button.closest("[data-copy-scope]");
      var source = scope ? scope.querySelector("code") : null;
      if (!source) {
        source = button.parentElement ? button.parentElement.querySelector("code") : null;
      }
      if (!source) {
        return;
      }
      var text = source.textContent.replace(/\s+$/, "");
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
        }, 1600);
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

  var targetButtons = Array.prototype.slice.call(document.querySelectorAll("[data-target]"));
  var commandEl = document.querySelector("[data-build-command]");
  var formatEl = document.querySelector("[data-artifact-format]");
  var outputEl = document.querySelector("[data-artifact-output]");
  var runtimeEl = document.querySelector("[data-artifact-runtime]");
  var targets = {
    linux: {
      command: "./build/nifec --target linux-x64 -o bucket match.nife",
      format: "ELF64",
      output: "bucket",
      runtime: "Static, syscall-only"
    },
    windows: {
      command: "./build/nifec --target windows-x64 -o bucket.exe match.nife",
      format: "PE32+",
      output: "bucket.exe",
      runtime: "Console, x86-64"
    }
  };

  function setTarget(name) {
    var data = targets[name];
    if (!data) {
      return;
    }
    targetButtons.forEach(function (button) {
      button.setAttribute("aria-pressed", button.getAttribute("data-target") === name ? "true" : "false");
    });
    if (commandEl) {
      commandEl.textContent = data.command;
      commandEl.scrollLeft = 0;
    }
    if (formatEl) {
      formatEl.textContent = data.format;
    }
    if (outputEl) {
      outputEl.textContent = data.output;
    }
    if (runtimeEl) {
      runtimeEl.textContent = data.runtime;
    }
  }

  if (targetButtons.length) {
    targetButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        setTarget(button.getAttribute("data-target"));
      });
    });
  }

  var stage = document.querySelector(".hero-stage");
  var specimens = stage ? Array.prototype.slice.call(stage.querySelectorAll("[data-specimen]")) : [];
  var finePointer = window.matchMedia("(pointer: fine)");
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  var frame = null;

  function clearSpecimens() {
    if (frame) {
      window.cancelAnimationFrame(frame);
      frame = null;
    }
    specimens.forEach(function (specimen) {
      specimen.style.setProperty("--px", "0");
      specimen.style.setProperty("--py", "0");
    });
  }

  function canParallax() {
    return finePointer.matches && !reducedMotion.matches;
  }

  function updateSpecimens(event) {
    if (!canParallax() || event.pointerType === "touch") {
      return;
    }
    var rect = stage.getBoundingClientRect();
    if (!rect.width || !rect.height) {
      return;
    }
    var x = Math.max(-0.5, Math.min(0.5, (event.clientX - rect.left) / rect.width - 0.5));
    var y = Math.max(-0.5, Math.min(0.5, (event.clientY - rect.top) / rect.height - 0.5));
    if (frame) {
      window.cancelAnimationFrame(frame);
    }
    frame = window.requestAnimationFrame(function () {
      frame = null;
      specimens.forEach(function (specimen) {
        var depth = parseFloat(specimen.getAttribute("data-depth")) || 12;
        specimen.style.setProperty("--px", (x * depth).toFixed(2));
        specimen.style.setProperty("--py", (y * depth).toFixed(2));
      });
    });
  }

  if (stage && specimens.length) {
    stage.addEventListener("pointermove", updateSpecimens);
    stage.addEventListener("pointerleave", clearSpecimens);
    if (typeof reducedMotion.addEventListener === "function") {
      reducedMotion.addEventListener("change", function () {
        if (reducedMotion.matches) {
          clearSpecimens();
        }
      });
    } else if (typeof reducedMotion.addListener === "function") {
      reducedMotion.addListener(function () {
        if (reducedMotion.matches) {
          clearSpecimens();
        }
      });
    }
  }

  /* Platform-aware download recommendation (download.html, progressive). */
  var platformButtons = Array.prototype.slice.call(document.querySelectorAll("[data-platform-select]"));
  var platformPanels = Array.prototype.slice.call(document.querySelectorAll("[data-platform-panel]"));
  var platformStatus = document.querySelector("[data-platform-status]");
  if (platformPanels.length) {
    var setPlatform = function (platform, detected) {
      var valid = platform === "linux" || platform === "windows" || platform === "other";
      var selected = valid ? platform : "other";
      platformPanels.forEach(function (panel) {
        panel.hidden = panel.getAttribute("data-platform-panel") !== selected;
      });
      platformButtons.forEach(function (button) {
        button.setAttribute("aria-pressed", button.getAttribute("data-platform-select") === selected ? "true" : "false");
      });
      if (platformStatus) {
        var prefix = detected ? "Detected " : "Showing ";
        if (selected === "linux") {
          platformStatus.textContent = prefix + "Linux x64. Recommended Linux build first; all Linux packages, Windows and source builds are below.";
        } else if (selected === "windows") {
          platformStatus.textContent = prefix + "Windows x64. Portable ZIP and Installation Manager first; Linux and source builds are below.";
        } else {
          platformStatus.textContent = prefix + "other platform. Nife publishes Linux x64 and Windows x64 builds; all downloads are below.";
        }
      }
    };
    var detectDownloadPlatform = function () {
      var userAgent = navigator.userAgent || "";
      var platformText = navigator.platform || "";
      var architectureText = userAgent + " " + platformText;
      var nonX64 = /\b(?:aarch64|arm64|armv[0-9a-z]*|armhf|armel|i[3-6]86|x86(?![-_]?64)|x86[-_]32|32-bit|wow64|ppc64(?:le)?|ppc|s390x?|riscv(?:64)?|mips(?:64)?(?:el)?|ia64|sparc(?:64)?|loongarch(?:64)?)\b/i;
      var x64 = /\b(?:x86[_-]?64|amd64|x64)\b/i;
      var windowsX64 = /\b(?:Win64|x64|amd64|x86[_-]?64)\b/i;
      if (/Android|iPhone|iPad|iPod|CrOS/i.test(userAgent)) {
        return "other";
      }
      if (nonX64.test(architectureText)) {
        return "other";
      }
      if (/Windows|Win32|Win64/i.test(userAgent)) {
        return windowsX64.test(architectureText) ? "windows" : "other";
      }
      if (/Macintosh|Mac OS X|Darwin/i.test(userAgent)) {
        return "other";
      }
      if (/Linux|X11|Ubuntu|Fedora|Debian|Arch/i.test(userAgent)) {
        return x64.test(architectureText) ? "linux" : "other";
      }
      if (/Win/i.test(platformText)) {
        return windowsX64.test(architectureText) ? "windows" : "other";
      }
      if (/Mac/i.test(platformText)) {
        return "other";
      }
      if (/Linux|X11/i.test(platformText)) {
        return x64.test(architectureText) ? "linux" : "other";
      }
      return "other";
    };
    platformButtons.forEach(function (button) {
      button.addEventListener("click", function () {
        setPlatform(button.getAttribute("data-platform-select"), false);
      });
    });
    setPlatform(detectDownloadPlatform(), true);
  }

})();
