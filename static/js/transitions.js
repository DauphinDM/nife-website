(function () {
  "use strict";

  var root = document.documentElement;
  var reduceQuery = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)") : null;
  var nativeCrossDocument = "onpagereveal" in window && typeof document.startViewTransition === "function";

  if (nativeCrossDocument) {
    return;
  }

  var ENTER_MS = 320;
  var LEAVE_MS = 200;
  var leaveTimer = 0;
  var enterTimer = 0;
  var leaving = false;

  function prefersReduced() {
    return !!(reduceQuery && reduceQuery.matches);
  }

  function clearTimers() {
    if (leaveTimer) {
      window.clearTimeout(leaveTimer);
      leaveTimer = 0;
    }
    if (enterTimer) {
      window.clearTimeout(enterTimer);
      enterTimer = 0;
    }
  }

  function playEnter() {
    if (prefersReduced()) {
      return;
    }
    root.classList.remove("nife-page-enter");
    void root.offsetWidth;
    root.classList.add("nife-page-enter");
    enterTimer = window.setTimeout(function () {
      enterTimer = 0;
      root.classList.remove("nife-page-enter");
    }, ENTER_MS);
  }

  function isEligibleLink(anchor, event) {
    if (!anchor || event.defaultPrevented || event.button !== 0) {
      return null;
    }
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
      return null;
    }
    if (anchor.hasAttribute("download")) {
      return null;
    }
    var target = anchor.getAttribute("target");
    if (target && target !== "_self") {
      return null;
    }
    var rawHref = anchor.getAttribute("href");
    if (!rawHref || rawHref.charAt(0) === "#") {
      return null;
    }
    if (/^(?:mailto|tel|javascript|data):/i.test(rawHref)) {
      return null;
    }
    var url;
    try {
      url = new URL(anchor.href, window.location.href);
    } catch (error) {
      return null;
    }
    if (url.origin !== window.location.origin) {
      return null;
    }
    if (url.protocol !== "http:" && url.protocol !== "https:") {
      return null;
    }
    if (url.pathname === window.location.pathname && url.search === window.location.search) {
      return null;
    }
    return url;
  }

  document.addEventListener("click", function (event) {
    if (prefersReduced()) {
      return;
    }
    if (leaving) {
      event.preventDefault();
      return;
    }
    var anchor = event.target && event.target.closest ? event.target.closest("a[href]") : null;
    var url = isEligibleLink(anchor, event);
    if (!url) {
      return;
    }
    event.preventDefault();
    leaving = true;
    clearTimers();
    root.classList.remove("nife-page-enter");
    root.classList.add("nife-page-leave");
    var navigated = false;
    function go() {
      if (navigated) {
        return;
      }
      navigated = true;
      window.location.assign(url.href);
    }
    function onAnimationEnd(animationEvent) {
      if (!animationEvent.target || !animationEvent.target.matches || !animationEvent.target.matches("main, .docs-shell, .site-footer")) {
        return;
      }
      root.removeEventListener("animationend", onAnimationEnd);
      go();
    }
    root.addEventListener("animationend", onAnimationEnd);
    leaveTimer = window.setTimeout(go, LEAVE_MS + 40);
  });

  window.addEventListener("pageshow", function (event) {
    root.classList.remove("nife-page-leave");
    leaving = false;
    clearTimers();
    if (event.persisted) {
      playEnter();
    }
  });

  window.addEventListener("pagehide", function () {
    clearTimers();
    leaving = false;
    root.classList.remove("nife-page-leave", "nife-page-enter");
  });

  playEnter();
})();
