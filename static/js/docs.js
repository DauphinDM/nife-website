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
  var tocLinks = Array.prototype.slice.call(document.querySelectorAll(".toc-link"));
  var tocTargets = [];
  var seenIds = {};
  tocLinks.forEach(function (link) {
    var id = decodeURIComponent((link.getAttribute("href") || "").replace(/^#/, ""));
    if (!id || seenIds[id]) {
      return;
    }
    var element = document.getElementById(id);
    if (element) {
      seenIds[id] = true;
      tocTargets.push({ id: id, element: element });
    }
  });
  var activeId = "";
  var ticking = false;

  function updateScrollState() {
    ticking = false;
    if (!tocTargets.length) {
      return;
    }
    var offset = siteHeader ? Math.round(siteHeader.getBoundingClientRect().bottom + 36) : 132;
    var current = tocTargets[0].id;
    for (var i = 0; i < tocTargets.length; i += 1) {
      if (tocTargets[i].element.getBoundingClientRect().top <= offset) {
        current = tocTargets[i].id;
      } else {
        break;
      }
    }
    if (current !== activeId) {
      activeId = current;
      tocLinks.forEach(function (link) {
        var isActive = link.getAttribute("href") === "#" + current;
        link.classList.toggle("is-active", isActive);
        if (isActive) {
          link.setAttribute("aria-current", "location");
        } else {
          link.removeAttribute("aria-current");
        }
      });
    }
  }

  function requestScrollUpdate() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(updateScrollState);
    }
  }

  window.addEventListener("scroll", requestScrollUpdate, { passive: true });
  window.addEventListener("resize", requestScrollUpdate);
  updateScrollState();

  /* Catalog filter */
  var catalogSearch = document.querySelector("[data-catalog-search]");
  if (catalogSearch) {
    var moduleCards = Array.prototype.slice.call(document.querySelectorAll("[data-module-card]"));
    var catalogGroups = Array.prototype.slice.call(document.querySelectorAll("[data-catalog-group]"));
    var catalogStatus = document.querySelector("[data-catalog-status]");
    var catalogEmpty = document.querySelector("[data-catalog-empty]");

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
      catalogGroups.forEach(function (group) {
        var hasVisible = !!group.querySelector("[data-module-card]:not(.is-hidden)");
        group.classList.toggle("is-hidden", !hasVisible);
      });
      if (catalogStatus) {
        catalogStatus.textContent = "Showing " + visible + " of " + moduleCards.length + " modules" + (query ? " matching “" + catalogSearch.value.trim() + "”" : "") + ".";
      }
      if (catalogEmpty) {
        catalogEmpty.classList.toggle("is-visible", visible === 0);
      }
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
    var resultEntries = [];
    var selectedIndex = -1;
    var searchToken = 0;

    function loadIndex() {
      if (indexData) {
        return Promise.resolve(indexData);
      }
      if (!indexPromise) {
        indexPromise = fetch(pageRoot + "assets/search-index.json")
          .then(function (response) {
            if (!response.ok) {
              throw new Error("HTTP " + response.status);
            }
            return response.json();
          })
          .then(function (data) {
            indexData = Array.isArray(data) ? data : [];
            return indexData;
          });
      }
      return indexPromise;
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
          if (typeof item.scrollIntoView === "function") {
            item.scrollIntoView({ block: "nearest" });
          }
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

    function navigateTo(entry) {
      if (!entry) {
        return;
      }
      var target = pageRoot + entry.url;
      if (typeof dialog.close === "function" && dialog.open) {
        dialog.close();
      } else {
        dialog.removeAttribute("open");
      }
      window.location.href = target;
    }

    function renderResults(entries, query, tokens) {
      resultEntries = entries;
      selectedIndex = -1;
      searchResults.innerHTML = "";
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
          searchStatus.textContent = "Search index unavailable. Serve the site over HTTP (python3 -m http.server -d website/site 8000) and try again.";
        }
      );
    }

    function openSearch() {
      if (typeof dialog.showModal === "function") {
        if (!dialog.open) {
          dialog.showModal();
        }
      } else {
        dialog.setAttribute("open", "");
      }
      window.setTimeout(function () {
        searchInput.focus();
        searchInput.select();
      }, 20);
      loadIndex().then(
        function (entries) {
          if (!searchInput.value.trim() && searchStatus.textContent.indexOf("Type to search") === 0) {
            var pages = {};
            entries.forEach(function (entry) {
              pages[entry.page] = true;
            });
            searchStatus.textContent = "Search " + Object.keys(pages).length + " docs pages - titles, headings and full text.";
          }
        },
        function () {
          searchStatus.textContent = "Search index unavailable. Serve the site over HTTP and try again.";
        }
      );
    }

    function closeSearch() {
      if (typeof dialog.close === "function") {
        dialog.close();
      } else {
        dialog.removeAttribute("open");
      }
    }

    Array.prototype.forEach.call(document.querySelectorAll("[data-search-open]"), function (button) {
      button.addEventListener("click", openSearch);
    });
    if (searchClose) {
      searchClose.addEventListener("click", closeSearch);
    }
    dialog.addEventListener("click", function (event) {
      if (event.target === dialog) {
        closeSearch();
      }
    });
    dialog.addEventListener("close", function () {
      searchInput.value = "";
      runSearch("");
    });
    dialog.addEventListener("cancel", function () {
      searchInput.value = "";
    });
    searchForm.addEventListener("submit", function (event) {
      event.preventDefault();
      var target = resultEntries[selectedIndex] || resultEntries[0];
      if (target) {
        navigateTo(target);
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
