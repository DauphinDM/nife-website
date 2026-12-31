(function () {
  "use strict";

  function escapeHtml(value) {
    return String(value)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  /* TOC scrollspy */
  var siteHeader = document.querySelector(".site-header");
  var docsToc = document.querySelector(".docs-toc");
  var tocSticky = docsToc ? docsToc.querySelector(".toc-sticky") : null;
  var mobileToc = document.querySelector(".toc-mobile");
  var docsLayout = document.querySelector(".docs-layout");
  var docsFooter = document.querySelector(".docs-footer");
  var docsMain = document.querySelector(".docs-main");
  var docsShell = document.querySelector(".docs-shell");
  var docsSidebar = document.querySelector(".docs-sidebar");
  var sidebarHead = docsSidebar ? docsSidebar.querySelector(".sidebar-head") : null;
  var sidebarNav = docsSidebar ? docsSidebar.querySelector(".sidebar-nav") : null;
  var sidebarRevealFrame = 0;
  var sidebarOpenToken = 0;
  var sidebarUserScrolled = false;
  var sidebarAutoScrollTop = 0;
  var sidebarAutoMaxScroll = 0;
  var sidebarAutoLinkTop = null;
  var sidebarHasAutoScroll = false;
  var sidebarInputPending = false;
  var sidebarInputBaseTop = 0;
  var sidebarInputBaseMax = 0;
  var sidebarInputTimer = 0;
  var sidebarDrawerWasOpen = false;
  var tocClearanceFrame = 0;
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc-link"));
  var tocTargets = [];
  var seenIds = {};
  var activeId = "";
  var activeRoot = null;
  var ticking = false;
  var tocRevealPending = false;
  var initialHash = "";
  var initialHashTarget = null;
  var initialHashLandedY = 0;
  var initialHashBottomClamped = false;
  var initialHashUserScrolled = false;

  function decodeFragment(value) {
    try {
      return decodeURIComponent(value);
    } catch (error) {
      return value;
    }
  }

  function linkTargetId(link) {
    var href = link.getAttribute("href") || "";
    if (href.charAt(0) !== "#") {
      return "";
    }
    return decodeFragment(href.slice(1));
  }

  tocLinks.forEach(function (link) {
    var id = linkTargetId(link);
    if (!id || seenIds[id]) {
      return;
    }
    var element = document.getElementById(id);
    if (element) {
      seenIds[id] = true;
      tocTargets.push({ id: id, element: element });
    }
  });

  function isDisplayed(element) {
    return !!element && window.getComputedStyle(element).display !== "none";
  }

  function updateTocClearance() {
    tocClearanceFrame = 0;
    if (!docsToc || !docsLayout || !docsFooter || !docsMain || !docsShell) {
      return;
    }
    var layoutRect = docsLayout.getBoundingClientRect();
    var footerRect = docsFooter.getBoundingClientRect();
    var gap = footerRect.top - layoutRect.bottom;
    var mainPadding = parseFloat(window.getComputedStyle(docsMain).paddingBottom) || 0;
    var shellPadding = parseFloat(window.getComputedStyle(docsShell).paddingBottom) || 0;
    var clearance = gap + footerRect.height + mainPadding + shellPadding;
    if (!isFinite(clearance) || clearance < 0) {
      clearance = 0;
    }
    document.documentElement.style.setProperty("--toc-footer-clearance", clearance.toFixed(2) + "px");
    tocRevealPending = true;
    requestScrollUpdate();
  }

  function requestTocClearanceUpdate() {
    if (!tocClearanceFrame) {
      tocClearanceFrame = window.requestAnimationFrame(updateTocClearance);
    }
  }

  function tocRoot() {
    if (isDisplayed(mobileToc)) {
      return mobileToc;
    }
    if (isDisplayed(docsToc)) {
      return docsToc;
    }
    return document;
  }

  function scrollOffset() {
    var padding = parseFloat(window.getComputedStyle(document.documentElement).scrollPaddingTop);
    if (!isNaN(padding)) {
      return padding;
    }
    var headerBottom = siteHeader ? siteHeader.getBoundingClientRect().bottom : 78;
    return headerBottom + 26;
  }

  function atScrollEnd() {
    var root = document.documentElement;
    var maxScroll = root.scrollHeight - window.innerHeight;
    var scrollTop = window.scrollY || root.scrollTop || 0;
    return maxScroll > 1 && scrollTop >= maxScroll - 1;
  }

  function applyActive(id) {
    var root = tocRoot();
    if (id === activeId && root === activeRoot) {
      return;
    }
    activeId = id;
    activeRoot = root;
    var activeLink = null;
    tocLinks.forEach(function (link) {
      var isActive = linkTargetId(link) === id && (root === document || root.contains(link));
      link.classList.toggle("is-active", isActive);
      if (isActive) {
        activeLink = link;
        link.setAttribute("aria-current", "location");
      } else {
        link.removeAttribute("aria-current");
      }
    });
    if (root === docsToc && activeLink) {
      revealTocLink(activeLink);
    }
  }

  function hasLayout(element) {
    return !!element && element.getClientRects().length > 0;
  }

  function revealTocLink(link) {
    if (!tocSticky || !link || !tocSticky.contains(link) || !hasLayout(link)) {
      return;
    }
    var target = tocTargetById(linkTargetId(link));
    if (!target || !hasLayout(target)) {
      return;
    }
    var maxScroll = tocSticky.scrollHeight - tocSticky.clientHeight;
    if (maxScroll <= 0) {
      return;
    }
    var linkRect = link.getBoundingClientRect();
    var viewportRect = tocSticky.getBoundingClientRect();
    var padding = 8;
    var delta = 0;
    if (linkRect.top < viewportRect.top + padding) {
      delta = linkRect.top - (viewportRect.top + padding);
    } else if (linkRect.bottom > viewportRect.bottom - padding) {
      delta = linkRect.bottom - (viewportRect.bottom - padding);
    }
    if (!delta) {
      return;
    }
    var next = tocSticky.scrollTop + delta;
    if (next < 0) {
      next = 0;
    } else if (next > maxScroll) {
      next = maxScroll;
    }
    if (next !== tocSticky.scrollTop) {
      tocSticky.scrollTop = next;
    }
  }

  function revealActiveTocLink() {
    if (activeRoot !== docsToc || !activeId || !tocSticky) {
      return;
    }
    for (var i = 0; i < tocLinks.length; i += 1) {
      if (linkTargetId(tocLinks[i]) === activeId && tocSticky.contains(tocLinks[i])) {
        revealTocLink(tocLinks[i]);
        return;
      }
    }
  }

  function updateScrollState() {
    ticking = false;
    if (!tocTargets.length) {
      tocRevealPending = false;
      return;
    }
    var offset = scrollOffset() + 2;
    var current = "";
    for (var i = 0; i < tocTargets.length; i += 1) {
      var target = tocTargets[i];
      if (!hasLayout(target.element)) {
        continue;
      }
      if (!current) {
        current = target.id;
      }
      if (target.element.getBoundingClientRect().top <= offset) {
        current = target.id;
      } else {
        break;
      }
    }
    if (atScrollEnd()) {
      for (var j = tocTargets.length - 1; j >= 0; j -= 1) {
        if (hasLayout(tocTargets[j].element)) {
          current = tocTargets[j].id;
          break;
        }
      }
    }
    applyActive(current);
    if (tocRevealPending) {
      tocRevealPending = false;
      revealActiveTocLink();
    }
  }

  function requestScrollUpdate() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(updateScrollState);
    }
  }

  function sidebarMaxScroll() {
    return Math.max(0, docsSidebar.scrollHeight - docsSidebar.clientHeight);
  }

  function resetSidebarAutoScroll() {
    sidebarHasAutoScroll = false;
    sidebarAutoLinkTop = null;
    if (docsSidebar) {
      sidebarAutoScrollTop = docsSidebar.scrollTop;
      sidebarAutoMaxScroll = sidebarMaxScroll();
    }
  }

  function clearSidebarInputPending() {
    sidebarInputPending = false;
    if (sidebarInputTimer) {
      window.clearTimeout(sidebarInputTimer);
      sidebarInputTimer = 0;
    }
  }

  function armSidebarScrollInput() {
    if (!docsSidebar || sidebarUserScrolled) {
      return;
    }
    var maxScroll = sidebarMaxScroll();
    if (maxScroll <= 0) {
      return;
    }
    if (!sidebarInputPending || sidebarInputBaseMax !== maxScroll) {
      sidebarInputPending = true;
      sidebarInputBaseTop = docsSidebar.scrollTop;
      sidebarInputBaseMax = maxScroll;
    }
    if (sidebarInputTimer) {
      window.clearTimeout(sidebarInputTimer);
    }
    sidebarInputTimer = window.setTimeout(function () {
      sidebarInputTimer = 0;
      sidebarInputPending = false;
    }, 300);
  }

  function sidebarPendingInputMoved() {
    if (!sidebarInputPending) {
      return false;
    }
    if (sidebarMaxScroll() !== sidebarInputBaseMax) {
      clearSidebarInputPending();
      return false;
    }
    return Math.abs(docsSidebar.scrollTop - sidebarInputBaseTop) > 0.5;
  }

  function sidebarLinkOffset(activeLink) {
    if (!docsSidebar || !activeLink || !hasLayout(activeLink)) {
      return null;
    }
    var sidebarRect = docsSidebar.getBoundingClientRect();
    var linkRect = activeLink.getBoundingClientRect();
    return linkRect.top - sidebarRect.top + docsSidebar.scrollTop;
  }

  function sidebarIsVisible() {
    if (!docsSidebar || !hasLayout(docsSidebar)) {
      return false;
    }
    var style = window.getComputedStyle(docsSidebar);
    return style.display !== "none" && style.visibility !== "hidden" && style.visibility !== "collapse" && docsSidebar.clientHeight > 0 && docsSidebar.clientWidth > 0;
  }

  function sidebarActiveLink() {
    if (!docsSidebar) {
      return null;
    }
    return docsSidebar.querySelector('.sidebar-group a.is-active[aria-current="page"]')
      || docsSidebar.querySelector(".sidebar-group a.is-active")
      || docsSidebar.querySelector('.sidebar-group a[aria-current="page"]');
  }

  function sidebarScrolledExternally() {
    if (!sidebarHasAutoScroll || !docsSidebar) {
      return false;
    }
    if (sidebarMaxScroll() !== sidebarAutoMaxScroll) {
      return false;
    }
    if (Math.abs(docsSidebar.scrollTop - sidebarAutoScrollTop) <= 1.5) {
      return false;
    }
    var linkTop = sidebarLinkOffset(sidebarActiveLink());
    if (linkTop !== null && sidebarAutoLinkTop !== null && Math.abs(linkTop - sidebarAutoLinkTop) > 0.5) {
      return false;
    }
    return true;
  }

  function revealActiveSidebarLink() {
    if (!docsSidebar || sidebarUserScrolled) {
      return;
    }
    var visible = sidebarIsVisible();
    var maxScroll = sidebarMaxScroll();
    if (!visible || maxScroll <= 0) {
      resetSidebarAutoScroll();
      clearSidebarInputPending();
      return;
    }
    if (maxScroll !== sidebarAutoMaxScroll) {
      resetSidebarAutoScroll();
    }
    if (sidebarPendingInputMoved()) {
      markSidebarUserScroll();
      return;
    }
    if (sidebarScrolledExternally()) {
      markSidebarUserScroll();
      return;
    }
    var activeLink = sidebarActiveLink();
    if (!activeLink || !hasLayout(activeLink)) {
      return;
    }
    var sidebarRect = docsSidebar.getBoundingClientRect();
    var linkRect = activeLink.getBoundingClientRect();
    var margin = 8;
    var top = sidebarRect.top + margin;
    if (sidebarHead && hasLayout(sidebarHead)) {
      var headStyle = window.getComputedStyle(sidebarHead);
      if (headStyle.position === "sticky" || headStyle.position === "fixed") {
        var headRect = sidebarHead.getBoundingClientRect();
        if (headRect.bottom + margin > top) {
          top = headRect.bottom + margin;
        }
      }
    }
    var bottom = sidebarRect.bottom - margin;
    var delta = 0;
    if (linkRect.top < top) {
      delta = linkRect.top - top;
    } else if (linkRect.bottom > bottom) {
      delta = linkRect.bottom - bottom;
    }
    if (!delta) {
      sidebarAutoScrollTop = docsSidebar.scrollTop;
      sidebarAutoMaxScroll = maxScroll;
      sidebarAutoLinkTop = sidebarLinkOffset(activeLink);
      sidebarHasAutoScroll = true;
      return;
    }
    var next = docsSidebar.scrollTop + delta;
    if (delta > 0) {
      next = Math.ceil(next);
    } else {
      next = Math.floor(next);
    }
    if (next < 0) {
      next = 0;
    } else if (next > maxScroll) {
      next = maxScroll;
    }
    clearSidebarInputPending();
    if (next !== docsSidebar.scrollTop) {
      docsSidebar.scrollTop = next;
    }
    sidebarAutoScrollTop = docsSidebar.scrollTop;
    sidebarAutoMaxScroll = maxScroll;
    sidebarAutoLinkTop = sidebarLinkOffset(activeLink);
    sidebarHasAutoScroll = true;
  }

  function requestSidebarReveal() {
    if (!docsSidebar) {
      return;
    }
    if (!sidebarUserScrolled) {
      var maxScroll = sidebarMaxScroll();
      if (!sidebarIsVisible() || maxScroll <= 0 || maxScroll !== sidebarAutoMaxScroll) {
        resetSidebarAutoScroll();
      }
    }
    if (sidebarRevealFrame) {
      return;
    }
    sidebarRevealFrame = window.requestAnimationFrame(function () {
      sidebarRevealFrame = 0;
      revealActiveSidebarLink();
    });
  }

  function revealSidebarOnOpen() {
    sidebarUserScrolled = false;
    clearSidebarInputPending();
    resetSidebarAutoScroll();
    sidebarOpenToken += 1;
    var token = sidebarOpenToken;
    revealActiveSidebarLink();
    if (typeof window.requestAnimationFrame !== "function") {
      return;
    }
    window.requestAnimationFrame(function () {
      if (token !== sidebarOpenToken || !document.body.classList.contains("nav-open")) {
        return;
      }
      revealActiveSidebarLink();
      window.requestAnimationFrame(function () {
        if (token !== sidebarOpenToken || !document.body.classList.contains("nav-open")) {
          return;
        }
        revealActiveSidebarLink();
      });
    });
  }

  function markSidebarUserScroll() {
    sidebarUserScrolled = true;
    clearSidebarInputPending();
  }

  function isSidebarScrollKey(event) {
    var target = event.target || {};
    var tag = (target.tagName || "").toLowerCase();
    if (tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable) {
      return false;
    }
    var key = event.key;
    return key === "ArrowDown" || key === "ArrowUp" || key === "PageDown" || key === "PageUp" || key === "Home" || key === "End" || key === " " || key === "Spacebar";
  }

  function sidebarScrollbarPointer(event) {
    if (!docsSidebar || event.target !== docsSidebar || sidebarMaxScroll() <= 0) {
      return false;
    }
    var rect = docsSidebar.getBoundingClientRect();
    var style = window.getComputedStyle(docsSidebar);
    var borderLeft = parseFloat(style.borderLeftWidth) || 0;
    var borderRight = parseFloat(style.borderRightWidth) || 0;
    var scrollbarWidth = docsSidebar.offsetWidth - docsSidebar.clientWidth - borderLeft - borderRight;
    var edgeWidth = scrollbarWidth > 0 ? scrollbarWidth : 16;
    return event.clientX >= rect.right - borderRight - edgeWidth;
  }

  function handleSidebarPointerInput(event) {
    if (sidebarScrollbarPointer(event)) {
      armSidebarScrollInput();
    }
  }

  function handleSidebarKeyInput(event) {
    if (!docsSidebar || !docsSidebar.contains(document.activeElement) || sidebarMaxScroll() <= 0) {
      return;
    }
    if (!isSidebarScrollKey(event) || event.defaultPrevented || event.metaKey || event.ctrlKey || event.altKey) {
      return;
    }
    armSidebarScrollInput();
  }

  tocLinks.forEach(function (link) {
    link.addEventListener("click", function (event) {
      if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
        return;
      }
      var id = linkTargetId(link);
      if (seenIds[id] && hasLayout(tocTargetById(id))) {
        applyActive(id);
        var details = link.closest(".toc-mobile");
        if (details) {
          details.open = false;
        }
      }
    });
  });

  function syncHashTarget() {
    clearInitialHashLanding();
    var hash = window.location.hash || "";
    var id = hash.charAt(0) === "#" ? decodeFragment(hash.slice(1)) : "";
    if (id && hasLayout(tocTargetById(id))) {
      applyActive(id);
    }
    requestScrollUpdate();
  }

  function tocTargetById(id) {
    for (var i = 0; i < tocTargets.length; i += 1) {
      if (tocTargets[i].id === id) {
        return tocTargets[i].element;
      }
    }
    return null;
  }

  function clearInitialHashLanding() {
    initialHash = "";
    initialHashTarget = null;
    initialHashLandedY = 0;
    initialHashBottomClamped = false;
    initialHashUserScrolled = false;
  }

  function scrollToTargetInstantly(target) {
    var root = document.documentElement;
    var previousBehavior = root.style.scrollBehavior;
    root.style.scrollBehavior = "auto";
    try {
      target.scrollIntoView({ block: "start" });
    } finally {
      root.style.scrollBehavior = previousBehavior;
    }
  }

  function markInitialHashUserScroll() {
    if (initialHash) {
      initialHashUserScrolled = true;
    }
  }

  function markInitialHashKeyScroll(event) {
    if (!initialHash) {
      return;
    }
    var target = event.target;
    if (target && (target.tagName === "INPUT" || target.tagName === "TEXTAREA" || target.tagName === "SELECT" || target.isContentEditable)) {
      return;
    }
    var key = event.key;
    if (key === "ArrowDown" || key === "ArrowUp" || key === "PageDown" || key === "PageUp" || key === "Home" || key === "End" || key === " " || key === "Spacebar") {
      initialHashUserScrolled = true;
    }
  }

  function markInitialHashScrollbarScroll(event) {
    if (!initialHash) {
      return;
    }
    var root = document.documentElement;
    var scrollbarWidth = window.innerWidth - root.clientWidth;
    var edgeWidth = scrollbarWidth > 0 ? scrollbarWidth : 16;
    if (event.clientX >= window.innerWidth - edgeWidth) {
      initialHashUserScrolled = true;
    }
  }

  function landInitialHashTarget() {
    var hash = window.location.hash || "";
    if (hash.charAt(0) !== "#" || hash.length < 2) {
      return;
    }
    var id = decodeFragment(hash.slice(1));
    var target = tocTargetById(id) || document.getElementById(id);
    if (!target || !hasLayout(target)) {
      return;
    }
    var root = document.documentElement;
    var scrollTop = window.scrollY || root.scrollTop || 0;
    var maxScroll = root.scrollHeight - window.innerHeight;
    var desired = target.getBoundingClientRect().top + scrollTop - scrollOffset();
    initialHashUserScrolled = false;
    scrollToTargetInstantly(target);
    initialHash = hash;
    initialHashTarget = target;
    initialHashLandedY = window.scrollY || root.scrollTop || 0;
    initialHashBottomClamped = desired >= maxScroll - 1;
  }

  function relandInitialHashTarget() {
    if (!initialHash || !initialHashTarget) {
      return;
    }
    if ((window.location.hash || "") !== initialHash) {
      clearInitialHashLanding();
      return;
    }
    if (initialHashUserScrolled) {
      return;
    }
    var target = initialHashTarget;
    if (!target.isConnected || !hasLayout(target)) {
      return;
    }
    var root = document.documentElement;
    var maxScroll = root.scrollHeight - window.innerHeight;
    if (maxScroll <= 1) {
      return;
    }
    var scrollTop = window.scrollY || root.scrollTop || 0;
    var desired = target.getBoundingClientRect().top + scrollTop - scrollOffset();
    var expected = Math.max(0, Math.min(desired, maxScroll));
    var tolerance = initialHashBottomClamped || desired >= maxScroll - 1 ? 32 : 2;
    var nearLanded = Math.abs(scrollTop - initialHashLandedY) <= 2;
    var nearExpected = Math.abs(scrollTop - expected) <= tolerance;
    if (!nearLanded && !nearExpected) {
      return;
    }
    scrollToTargetInstantly(target);
    initialHashLandedY = window.scrollY || root.scrollTop || 0;
    requestScrollUpdate();
  }

  window.addEventListener("scroll", requestScrollUpdate, { passive: true });
  window.addEventListener("wheel", markInitialHashUserScroll, { passive: true });
  window.addEventListener("touchstart", markInitialHashUserScroll, { passive: true });
  window.addEventListener("touchmove", markInitialHashUserScroll, { passive: true });
  window.addEventListener("keydown", markInitialHashKeyScroll);
  window.addEventListener("pointerdown", markInitialHashScrollbarScroll, { passive: true });
  window.addEventListener("mousedown", markInitialHashScrollbarScroll, { passive: true });
  window.addEventListener("resize", function () {
    requestScrollUpdate();
    requestTocClearanceUpdate();
    requestSidebarReveal();
  });
  window.addEventListener("hashchange", syncHashTarget);
  window.addEventListener("load", function () {
    requestScrollUpdate();
    requestTocClearanceUpdate();
    requestSidebarReveal();
  });
  window.addEventListener("pageshow", function () {
    requestScrollUpdate();
    requestTocClearanceUpdate();
    requestSidebarReveal();
  });
  if (typeof ResizeObserver === "function" && docsFooter) {
    new ResizeObserver(requestTocClearanceUpdate).observe(docsFooter);
  }
  if (document.fonts && document.fonts.ready && typeof document.fonts.ready.then === "function") {
    document.fonts.ready.then(function () {
      relandInitialHashTarget();
      requestTocClearanceUpdate();
      requestSidebarReveal();
    });
  }
  updateTocClearance();
  syncHashTarget();
  landInitialHashTarget();
  if (docsSidebar) {
    docsSidebar.addEventListener("wheel", armSidebarScrollInput, { passive: true });
    docsSidebar.addEventListener("touchstart", armSidebarScrollInput, { passive: true });
    docsSidebar.addEventListener("touchmove", armSidebarScrollInput, { passive: true });
    docsSidebar.addEventListener("pointerdown", handleSidebarPointerInput, { passive: true });
    docsSidebar.addEventListener("mousedown", handleSidebarPointerInput, { passive: true });
    docsSidebar.addEventListener("keydown", handleSidebarKeyInput);
    docsSidebar.addEventListener("scroll", function () {
      if (sidebarUserScrolled) {
        return;
      }
      if (sidebarPendingInputMoved()) {
        markSidebarUserScroll();
        return;
      }
      if (sidebarScrolledExternally()) {
        markSidebarUserScroll();
        return;
      }
      clearSidebarInputPending();
      requestSidebarReveal();
    }, { passive: true });
    if (typeof MutationObserver === "function") {
      var sidebarClassObserver = new MutationObserver(function () {
        var open = document.body.classList.contains("nav-open");
        if (open && !sidebarDrawerWasOpen) {
          revealSidebarOnOpen();
        }
        sidebarDrawerWasOpen = open;
      });
      sidebarClassObserver.observe(document.body, { attributes: true, attributeFilter: ["class"] });
    }
    if (typeof ResizeObserver === "function") {
      var sidebarResizeObserver = new ResizeObserver(requestSidebarReveal);
      sidebarResizeObserver.observe(docsSidebar);
      if (sidebarHead) {
        sidebarResizeObserver.observe(sidebarHead);
      }
      if (sidebarNav) {
        sidebarResizeObserver.observe(sidebarNav);
      }
    }
    revealActiveSidebarLink();
  }

  /* Catalog filter */
  var resetCatalogFilter = null;
  var catalogSearch = document.querySelector("[data-catalog-search]");
  if (catalogSearch) {
    var moduleCards = Array.prototype.slice.call(document.querySelectorAll("[data-module-card]"));
    var catalogGroups = Array.prototype.slice.call(document.querySelectorAll("[data-catalog-group]"));
    var catalogStatus = document.querySelector("[data-catalog-status]");
    var catalogEmpty = document.querySelector("[data-catalog-empty]");
    var catalogJumpLinks = Array.prototype.slice.call(document.querySelectorAll(".catalog-jump-link"));
    var catalogInlineGroupLinks = Array.prototype.slice.call(document.querySelectorAll("[data-module-card] a[href^='#group-']"));
    var catalogGroupVisibility = {};
    var guardCatalogGroupClick = function (event) {
      var id = linkTargetId(event.currentTarget);
      if (id && Object.prototype.hasOwnProperty.call(catalogGroupVisibility, id) && !catalogGroupVisibility[id]) {
        event.preventDefault();
      }
    };
    catalogJumpLinks.concat(catalogInlineGroupLinks, tocLinks).forEach(function (link) {
      link.addEventListener("click", guardCatalogGroupClick);
      link.addEventListener("auxclick", guardCatalogGroupClick);
    });

    var filterCatalog = function () {
      var query = catalogSearch.value.trim().toLowerCase();
      var tokens = query.split(/\s+/).filter(Boolean);
      var visible = 0;
      moduleCards.forEach(function (card) {
        var haystack = (card.getAttribute("data-search") || card.textContent || "").toLowerCase();
        var matches = tokens.every(function (token) {
          return haystack.indexOf(token) !== -1;
        });
        card.classList.toggle("is-hidden", !matches);
        if (matches) {
          visible += 1;
        }
      });
      var groupVisibility = {};
      catalogGroups.forEach(function (group) {
        var hasVisible = !!group.querySelector("[data-module-card]:not(.is-hidden)");
        group.classList.toggle("is-hidden", !hasVisible);
        var heading = group.querySelector("h2[id]");
        if (heading) {
          groupVisibility[heading.id] = hasVisible;
        }
      });
      catalogGroupVisibility = groupVisibility;
      var syncGroupLink = function (link) {
        var id = linkTargetId(link);
        if (!id || !Object.prototype.hasOwnProperty.call(groupVisibility, id)) {
          return;
        }
        var hidden = !groupVisibility[id];
        link.hidden = hidden;
        if (hidden) {
          link.setAttribute("aria-hidden", "true");
        } else {
          link.removeAttribute("aria-hidden");
        }
      };
      var syncInlineGroupLink = function (link) {
        var id = linkTargetId(link);
        if (!id || !Object.prototype.hasOwnProperty.call(groupVisibility, id)) {
          return;
        }
        if (groupVisibility[id]) {
          link.removeAttribute("aria-disabled");
          link.removeAttribute("tabindex");
        } else {
          link.setAttribute("aria-disabled", "true");
          link.setAttribute("tabindex", "-1");
        }
      };
      catalogJumpLinks.forEach(syncGroupLink);
      tocLinks.forEach(syncGroupLink);
      catalogInlineGroupLinks.forEach(syncInlineGroupLink);
      if (catalogStatus) {
        catalogStatus.textContent = "Showing " + visible + " of " + moduleCards.length + " modules" + (query ? " matching “" + catalogSearch.value.trim() + "”" : "") + ".";
      }
      if (catalogEmpty) {
        catalogEmpty.classList.toggle("is-visible", visible === 0);
      }
      tocRevealPending = true;
      requestScrollUpdate();
    };

    resetCatalogFilter = function () {
      if (!catalogSearch.value) {
        return;
      }
      catalogSearch.value = "";
      filterCatalog();
    };
    catalogSearch.addEventListener("input", filterCatalog);
    if (window.location.hash && window.location.hash.indexOf("#group-") === 0) {
      filterCatalog();
    }
  }

  /* Search dialog */
  var dialog = document.getElementById("search-dialog");
  if (dialog) {
    var pageRoot = document.body.getAttribute("data-root") || "";
    var searchInput = dialog.querySelector("[data-search-input]");
    var searchForm = dialog.querySelector("[data-search-form]");
    var searchResults = dialog.querySelector("[data-search-results]");
    var searchEmpty = dialog.querySelector("[data-search-empty]");
    var searchStatus = dialog.querySelector("[data-search-status]");
    var searchClose = dialog.querySelector("[data-search-close]");
    var indexData = null;
    var indexPromise = null;
    var indexFailed = false;
    var resultEntries = [];
    var selectedIndex = -1;
    var searchToken = 0;
    var searchScrollLocked = false;
    var searchFocusTimer = 0;
    var searchReturnFocus = null;

    function pageScrollbarWidth() {
      var root = document.documentElement;
      var width = window.innerWidth - root.clientWidth;
      if (width > 0 || root.scrollHeight <= window.innerHeight) {
        return Math.max(0, Math.round(width));
      }
      var probe = document.createElement("div");
      probe.style.cssText = "position:fixed;top:0;left:0;width:100px;height:100px;overflow-y:scroll;visibility:hidden;pointer-events:none;";
      document.body.appendChild(probe);
      width = probe.offsetWidth - probe.clientWidth;
      document.body.removeChild(probe);
      return Math.max(0, Math.round(width));
    }

    function lockPageScroll() {
      if (searchScrollLocked) {
        return;
      }
      searchScrollLocked = true;
      document.body.style.setProperty("--scroll-lock-compensation", pageScrollbarWidth() + "px");
      document.body.classList.add("search-open");
    }

    function unlockPageScroll() {
      if (!searchScrollLocked) {
        return;
      }
      searchScrollLocked = false;
      document.body.classList.remove("search-open");
      if (!document.body.classList.contains("nav-open")) {
        document.body.style.removeProperty("--scroll-lock-compensation");
      }
    }

    function syncDrawerScrollLock() {
      var body = document.body;
      if (body.classList.contains("nav-open")) {
        if (!body.style.getPropertyValue("--scroll-lock-compensation")) {
          body.style.setProperty("--scroll-lock-compensation", pageScrollbarWidth() + "px");
        }
      } else if (!body.classList.contains("search-open")) {
        body.style.removeProperty("--scroll-lock-compensation");
      }
    }

    if (typeof MutationObserver === "function") {
      new MutationObserver(syncDrawerScrollLock).observe(document.body, { attributes: true, attributeFilter: ["class"] });
    }
    syncDrawerScrollLock();

    function focusSearchInput() {
      searchFocusTimer = 0;
      if (!dialog.hasAttribute("open")) {
        return;
      }
      try {
        searchInput.focus({ preventScroll: true });
      } catch (error) {
        searchInput.focus();
      }
      searchInput.select();
    }

    function resetIndexRequest(request) {
      if (indexPromise === request) {
        indexPromise = null;
      }
    }

    function loadIndex() {
      if (indexData) {
        return Promise.resolve(indexData);
      }
      if (!indexPromise) {
        indexFailed = false;
        var request = fetch(pageRoot + "assets/search-index.json")
          .then(function (response) {
            if (!response.ok) {
              throw new Error("HTTP " + response.status);
            }
            return response.json();
          })
          .then(function (data) {
            if (!Array.isArray(data)) {
              throw new Error("Invalid search index");
            }
            return data;
          })
          .then(function (data) {
            indexData = data;
            indexFailed = false;
            resetIndexRequest(request);
            return data;
          }, function (error) {
            resetIndexRequest(request);
            indexData = null;
            indexFailed = true;
            throw error;
          });
        indexPromise = request;
      }
      return indexPromise;
    }

    function indexUnavailableMessage() {
      if (window.location.protocol === "file:") {
        return "Search index unavailable. Serve the site over HTTP (python3 -m http.server -d site 8000) and try again.";
      }
      return "Could not load the search index. Try again.";
    }

    function updateIndexPageCount(entries) {
      var pages = {};
      entries.forEach(function (entry) {
        pages[entry.page] = true;
      });
      searchStatus.textContent = "Search " + Object.keys(pages).length + " docs pages - titles, headings and full text.";
    }

    function showIndexFailure() {
      resultEntries = [];
      selectedIndex = -1;
      searchResults.innerHTML = "";
      searchResults.scrollTop = 0;
      searchInput.removeAttribute("aria-activedescendant");
      searchInput.setAttribute("aria-expanded", "false");
      if (searchEmpty) {
        searchEmpty.hidden = true;
      }
      searchStatus.textContent = indexUnavailableMessage();
    }

    function markRanges(text, tokens) {
      var lower = text.toLowerCase();
      var ranges = [];
      tokens.forEach(function (token) {
        var from = 0;
        var guard = 0;
        while (guard < 24) {
          var index = lower.indexOf(token, from);
          if (index === -1) {
            break;
          }
          ranges.push([index, index + token.length]);
          from = index + token.length;
          guard += 1;
        }
      });
      if (!ranges.length) {
        return escapeHtml(text);
      }
      ranges.sort(function (a, b) {
        return a[0] - b[0];
      });
      var merged = [];
      ranges.forEach(function (range) {
        var lastRange = merged[merged.length - 1];
        if (lastRange && range[0] <= lastRange[1]) {
          lastRange[1] = Math.max(lastRange[1], range[1]);
        } else {
          merged.push(range.slice());
        }
      });
      var html = "";
      var cursor = 0;
      merged.forEach(function (range) {
        if (range[0] > cursor) {
          html += escapeHtml(text.slice(cursor, range[0]));
        }
        html += "<mark>" + escapeHtml(text.slice(range[0], range[1])) + "</mark>";
        cursor = range[1];
      });
      if (cursor < text.length) {
        html += escapeHtml(text.slice(cursor));
      }
      return html;
    }

    function makeSnippet(text, tokens) {
      var lower = text.toLowerCase();
      var first = -1;
      tokens.forEach(function (token) {
        var index = lower.indexOf(token);
        if (index !== -1 && (first === -1 || index < first)) {
          first = index;
        }
      });
      if (first === -1 || text.length <= 230) {
        return markRanges(text, tokens);
      }
      var start = Math.max(0, first - 72);
      var end = Math.min(text.length, start + 220);
      if (end === text.length) {
        start = Math.max(0, end - 220);
      }
      var snippet = text.slice(start, end);
      var prefix = start > 0 ? "…" : "";
      var suffix = end < text.length ? "…" : "";
      return prefix + markRanges(snippet, tokens) + suffix;
    }

    function revealSearchOption(item) {
      var top = 0;
      var node = item;
      while (node && node !== searchResults) {
        top += node.offsetTop;
        node = node.offsetParent;
      }
      if (node !== searchResults) {
        return;
      }
      var bottom = top + item.offsetHeight;
      var margin = 8;
      var viewTop = searchResults.scrollTop;
      var viewBottom = viewTop + searchResults.clientHeight;
      if (top < viewTop + margin) {
        searchResults.scrollTop = Math.max(0, top - margin);
      } else if (bottom > viewBottom - margin) {
        searchResults.scrollTop = bottom + margin - searchResults.clientHeight;
      }
    }

    function updateSelectionDom() {
      if (selectedIndex < 0 || !resultEntries.length) {
        searchInput.removeAttribute("aria-activedescendant");
      }
      Array.prototype.forEach.call(searchResults.children, function (item, index) {
        var selected = index === selectedIndex;
        item.classList.toggle("is-selected", selected);
        item.setAttribute("aria-selected", selected ? "true" : "false");
        if (selected) {
          searchInput.setAttribute("aria-activedescendant", item.id);
          revealSearchOption(item);
        }
      });
    }

    function setSelected(nextIndex) {
      if (!resultEntries.length) {
        selectedIndex = -1;
        searchInput.removeAttribute("aria-activedescendant");
        return;
      }
      var count = resultEntries.length;
      if (nextIndex < 0) {
        nextIndex = count - 1;
      } else if (nextIndex >= count) {
        nextIndex = 0;
      }
      selectedIndex = nextIndex;
      updateSelectionDom();
    }

    function moveSelection(delta) {
      if (!resultEntries.length) {
        return;
      }
      if (selectedIndex === -1) {
        selectedIndex = delta > 0 ? 0 : resultEntries.length - 1;
        updateSelectionDom();
        return;
      }
      setSelected(selectedIndex + delta);
    }

    function samePageNavigationTarget(target) {
      var resolved;
      try {
        resolved = new URL(target, window.location.href);
      } catch (error) {
        return null;
      }
      if (
        resolved.hash.length < 2
        || resolved.pathname !== window.location.pathname
        || resolved.search !== window.location.search
      ) {
        return null;
      }
      var element = document.getElementById(decodeFragment(resolved.hash.slice(1)));
      if (!element) {
        return null;
      }
      if (!hasLayout(element) && resetCatalogFilter) {
        resetCatalogFilter();
      }
      if (!hasLayout(element)) {
        return null;
      }
      return { url: resolved, element: element };
    }

    function focusNavigationTarget(element) {
      if (!element || typeof element.focus !== "function") {
        return;
      }
      if (!element.hasAttribute("tabindex")) {
        element.setAttribute("tabindex", "-1");
      }
      try {
        element.focus({ preventScroll: true });
      } catch (error) {
        element.focus();
      }
    }

    function navigateTo(entry) {
      if (!entry) {
        return;
      }
      var target = pageRoot + entry.url;
      var samePage = samePageNavigationTarget(target);
      closeSearch();
      if (samePage) {
        var sameHash = window.location.hash === samePage.url.hash;
        if (!sameHash) {
          window.location.hash = samePage.url.hash;
        }
        syncHashTarget();
        if (sameHash) {
          scrollToTargetInstantly(samePage.element);
        }
        focusNavigationTarget(samePage.element);
        return;
      }
      window.location.href = target;
    }

    function renderResults(entries, query, tokens) {
      resultEntries = entries;
      selectedIndex = -1;
      searchResults.innerHTML = "";
      searchResults.scrollTop = 0;
      searchInput.removeAttribute("aria-activedescendant");
      if (!entries.length) {
        searchInput.setAttribute("aria-expanded", "false");
        if (searchEmpty) {
          searchEmpty.innerHTML = "No matches for “" + escapeHtml(query) + "”. Try a shorter term, a module name, or a diagnostic code (for example <code>E0373</code>).";
          searchEmpty.hidden = false;
        }
        return;
      }
      searchInput.setAttribute("aria-expanded", "true");
      if (searchEmpty) {
        searchEmpty.hidden = true;
      }
      entries.forEach(function (entry, index) {
        var item = document.createElement("li");
        item.className = "search-result";
        item.id = "search-option-" + index;
        item.setAttribute("role", "option");
        item.setAttribute("aria-selected", "false");
        item.innerHTML =
          '<span class="search-result-top">' +
          '<span class="search-result-title">' + markRanges(entry.title, tokens) + "</span>" +
          '<span class="search-result-section">' + escapeHtml(entry.page) + "</span>" +
          "</span>" +
          '<span class="search-result-snippet">' + makeSnippet(entry.text, tokens) + "</span>";
        item.addEventListener("click", function () {
          navigateTo(entry);
        });
        searchResults.appendChild(item);
      });
    }

    function runSearch(rawQuery) {
      var query = (rawQuery || "").trim();
      var tokenId = ++searchToken;
      if (!query) {
        resultEntries = [];
        selectedIndex = -1;
        searchResults.innerHTML = "";
        searchResults.scrollTop = 0;
        searchInput.removeAttribute("aria-activedescendant");
        searchInput.setAttribute("aria-expanded", "false");
        if (searchEmpty) {
          searchEmpty.hidden = true;
        }
        searchStatus.textContent = "Type to search every docs page - titles, headings and full text.";
        return;
      }
      searchStatus.textContent = "Searching…";
      loadIndex().then(
        function (entries) {
          if (tokenId !== searchToken) {
            return;
          }
          var tokens = query.toLowerCase().split(/\s+/).filter(Boolean);
          var scored = [];
          entries.forEach(function (entry) {
            var title = entry.title.toLowerCase();
            var page = entry.page.toLowerCase();
            var headings = (entry.headings || "").toLowerCase();
            var text = entry.text.toLowerCase();
            var score = 0;
            for (var i = 0; i < tokens.length; i += 1) {
              var token = tokens[i];
              var tokenScore = 0;
              var titleAt = title.indexOf(token);
              var headingAt = headings.indexOf(token);
              var pageAt = page.indexOf(token);
              var textAt = text.indexOf(token);
              if (titleAt !== -1) {
                tokenScore += titleAt === 0 ? 60 : 42;
              }
              if (headingAt !== -1) {
                tokenScore += 18;
              }
              if (pageAt !== -1) {
                tokenScore += 8;
              }
              if (textAt !== -1) {
                tokenScore += 12;
                var occurrences = 0;
                var scan = textAt;
                while (scan !== -1 && occurrences < 12) {
                  occurrences += 1;
                  scan = text.indexOf(token, scan + token.length);
                }
                tokenScore += occurrences * 2;
              }
              if (tokenScore === 0) {
                return;
              }
              score += tokenScore;
            }
            if (title === query.toLowerCase()) {
              score += 80;
            }
            scored.push({ entry: entry, score: score });
          });
          scored.sort(function (a, b) {
            return b.score - a.score || a.entry.url.localeCompare(b.entry.url);
          });
          var top = scored.slice(0, 12).map(function (item) {
            return item.entry;
          });
          renderResults(top, query, tokens);
          searchStatus.textContent = top.length
            ? top.length + (scored.length > top.length ? " of " + scored.length : "") + " result" + (scored.length === 1 ? "" : "s") + " for “" + query + "”."
            : "No matches for “" + query + "”.";
        },
        function () {
          if (tokenId !== searchToken) {
            return;
          }
          showIndexFailure();
        }
      );
    }

    var searchTabFocusableSelector = 'a[href], area[href], button, input, select, textarea, iframe, object, embed, summary, [contenteditable], [tabindex]';

    function searchFocusableControls() {
      var nodes = dialog.querySelectorAll(searchTabFocusableSelector);
      var controls = [];
      for (var i = 0; i < nodes.length; i += 1) {
        var node = nodes[i];
        if (node.disabled || (typeof node.matches === "function" && node.matches(":disabled"))) {
          continue;
        }
        if (node.tabIndex < 0 || node.getClientRects().length === 0) {
          continue;
        }
        var visibility = window.getComputedStyle(node).visibility;
        if (visibility === "hidden" || visibility === "collapse") {
          continue;
        }
        if (typeof node.closest === "function" && node.closest("[inert]")) {
          continue;
        }
        controls.push(node);
      }
      return controls;
    }

    function focusSearchControl(element) {
      try {
        element.focus({ preventScroll: true });
      } catch (error) {
        element.focus();
      }
    }

    function handleSearchTabKeydown(event) {
      if (!dialog.hasAttribute("open") || event.defaultPrevented) {
        return;
      }
      if (
        event.key !== "Tab"
        || event.altKey
        || event.ctrlKey
        || event.metaKey
        || event.isComposing
        || event.keyCode === 229
      ) {
        return;
      }
      var controls = searchFocusableControls();
      if (!controls.length) {
        event.preventDefault();
        if (!dialog.hasAttribute("tabindex")) {
          dialog.setAttribute("tabindex", "-1");
        }
        focusSearchControl(dialog);
        return;
      }
      var current = controls.indexOf(document.activeElement);
      if (event.shiftKey) {
        if (current <= 0) {
          event.preventDefault();
          focusSearchControl(controls[controls.length - 1]);
        }
        return;
      }
      if (current === -1 || current === controls.length - 1) {
        event.preventDefault();
        focusSearchControl(controls[0]);
      }
    }

    function closeOpenDrawer() {
      if (!document.body.classList.contains("nav-open")) {
        return;
      }
      var closers = document.querySelectorAll("[data-nav-close]");
      for (var i = 0; i < closers.length; i += 1) {
        var closer = closers[i];
        if (closer.getClientRects().length > 0 && window.getComputedStyle(closer).visibility !== "hidden") {
          closer.click();
          break;
        }
      }
    }

    function openSearch() {
      var drawerOpen = document.body.classList.contains("nav-open");
      if (drawerOpen) {
        lockPageScroll();
      }
      closeOpenDrawer();
      if (document.body.classList.contains("nav-open")) {
        unlockPageScroll();
        return;
      }
      lockPageScroll();
      if (typeof dialog.showModal === "function") {
        if (!dialog.open) {
          dialog.showModal();
        }
      } else if (!dialog.hasAttribute("open")) {
        searchReturnFocus = document.activeElement;
        dialog.setAttribute("open", "");
      }
      window.clearTimeout(searchFocusTimer);
      searchFocusTimer = window.setTimeout(focusSearchInput, 20);
      if (searchInput.value.trim()) {
        if (indexFailed && !indexPromise) {
          runSearch(searchInput.value);
        }
        return;
      }
      var openToken = ++searchToken;
      if (indexData) {
        updateIndexPageCount(indexData);
        return;
      }
      searchStatus.textContent = "Loading search index…";
      loadIndex().then(
        function (entries) {
          if (openToken !== searchToken || searchInput.value.trim()) {
            return;
          }
          updateIndexPageCount(entries);
        },
        function () {
          if (openToken !== searchToken || searchInput.value.trim()) {
            return;
          }
          showIndexFailure();
        }
      );
    }

    function closeSearch() {
      window.clearTimeout(searchFocusTimer);
      searchFocusTimer = 0;
      if (typeof dialog.close === "function") {
        if (dialog.open) {
          dialog.close();
        }
      } else {
        dialog.removeAttribute("open");
        searchInput.value = "";
        runSearch("");
      }
      unlockPageScroll();
      if (searchReturnFocus) {
        var focusTarget = searchReturnFocus;
        searchReturnFocus = null;
        if (focusTarget && typeof focusTarget.focus === "function" && document.contains(focusTarget)) {
          try {
            focusTarget.focus({ preventScroll: true });
          } catch (error) {
            focusTarget.focus();
          }
        }
      }
    }

    Array.prototype.forEach.call(document.querySelectorAll("[data-search-open]"), function (button) {
      button.addEventListener("click", openSearch);
    });
    if (searchClose) {
      searchClose.addEventListener("click", closeSearch);
    }
    dialog.addEventListener("keydown", handleSearchTabKeydown);
    document.addEventListener("keydown", handleSearchTabKeydown);
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) {
        closeSearch();
      }
    });
    dialog.addEventListener("close", function () {
      if (dialog.open) {
        return;
      }
      unlockPageScroll();
      searchInput.value = "";
      runSearch("");
    });
    dialog.addEventListener("cancel", function () {
      window.clearTimeout(searchFocusTimer);
      searchFocusTimer = 0;
      unlockPageScroll();
      searchInput.value = "";
    });
    searchForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var target = resultEntries[selectedIndex] || resultEntries[0];
      if (target) {
        navigateTo(target);
        return;
      }
      if (searchInput.value.trim()) {
        runSearch(searchInput.value);
      } else if (!indexData) {
        openSearch();
      }
    });
    searchInput.addEventListener("input", function () {
      runSearch(searchInput.value);
    });
    searchInput.addEventListener("keydown", function (event) {
      if (event.key === "Escape") {
        event.preventDefault();
        closeSearch();
      } else if (event.key === "ArrowDown") {
        event.preventDefault();
        moveSelection(1);
      } else if (event.key === "ArrowUp") {
        event.preventDefault();
        moveSelection(-1);
      }
    });

    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && dialog.hasAttribute("open") && typeof dialog.showModal !== "function") {
        event.preventDefault();
        closeSearch();
        return;
      }
      var target = event.target || {};
      var tag = (target.tagName || "").toLowerCase();
      var typing = tag === "input" || tag === "textarea" || tag === "select" || target.isContentEditable;
      if ((event.key === "/" && !typing && !event.metaKey && !event.ctrlKey && !event.altKey) || ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k")) {
        event.preventDefault();
        openSearch();
      }
    });
  }
})();
