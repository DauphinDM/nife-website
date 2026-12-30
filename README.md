# Nife Website

Standalone static website for Nife: a Cobalt Night multi-page marketing site and a full documentation site generated from the Nife repository's real Markdown, library catalog, official logo lockups and screenshots.

This repository is self-contained. The complete deployable output is committed under `site/`, so it can be served or deployed without a Nife checkout. Regenerating docs is optional and reads Nife sources from `--nife-dir` (default `../nife`).

## Preview

Serve the committed output with any static file server:

```sh
python3 -m http.server -d site 8000
```

Open `http://localhost:8000/` for the short home page, `/download.html` for platform-aware downloads, `/language.html`, `/libraries.html`, `/performance.html`, `/examples.html` for the split overview pages, and `/docs/` for the docs home.

No external CDN, fonts, scripts or services are used. Familjen Grotesk and IBM Plex Mono ship as local WOFF2 files with their OFL licenses under `static/fonts/` (copied to `site/assets/fonts/`). The site uses the real Nife logo cropped from the repository lockups (`static/img/nife-logo-{dark,light}.png`) and an icon cropped from the blue mark (`static/favicon.png`). Search runs client-side against `site/assets/search-index.json`. Every page carries canonical, Open Graph and Twitter Card metadata, and `/sitemap.xml` plus `/robots.txt` publish all 29 public pages for crawlers.

## Rebuild

Requirements: Python 3.10+ (standard library only, no pip packages) and a Nife source checkout.

```sh
# Default: looks for ../nife next to this repository
python3 build.py

# Explicit source location
python3 build.py --nife-dir /path/to/nife

# Write to a different output directory (still staged and atomically replaced)
python3 build.py --nife-dir /path/to/nife --output /tmp/nife-site
```

`build.py` reads:

- `VERSION`
- `README.md`, `lib/README.md`, `lib/catalog.json`
- `examples/README.md`, `engine/README.md`, `packaging/README.md`, `packaging/linux/README.md`, `packaging/windows/README.md`
- `tests/README.md`, `src/README.md`, `CHANGELOG.md`, `RELEASE_GUIDE.md`
- `tools/neat/README.md`, `shaders/README.md`
- `assets/nife-lockup-{dark,light}.png`, `assets/screenshots/*.png`

It builds into a hidden temporary sibling directory and atomically replaces the output directory only after every file has been copied and generated successfully. If any fallible step fails (missing Nife checkout, missing asset, template error), the existing `site/` output is preserved. If `--nife-dir` does not exist or is missing required files, it exits with a clear error before touching `site/`; the committed `site/` output remains usable on its own. Builds contain no timestamps or random values.

The same staging pass writes deterministic `sitemap.xml` (all 29 public pages as sorted absolute URLs, with `index.html` canonicalized to the site root) and `robots.txt` (allows crawling and points to the absolute sitemap URL). Marketing and docs templates receive `CANONICAL_URL`, `OG_*` and `TWITTER_*` values from `build.py`, with HTML-attribute-escaped titles/descriptions and the self-contained `assets/img/screenshots/landscape.png` share image.

The generated site targets the version read from `<nife-dir>/VERSION`; release links and download filenames follow that value, and every generated page records it in `data-nife-version` and `<meta name="nife-version">` (the build log prints the exact `VERSION` path). The committed `site/` was regenerated from a clean stable Nife `main` archive (`0.9.0`). The GitHub Pages workflow checks out stable Nife `main`, so it only deploys a published stable release; after Nife publishes a release, update `main` and rebuild from that stable checkout.

## Validate

```sh
python3 check.py
```

`check.py` validates the committed `site/` and, when a Nife source checkout is available, checks source coverage and a byte-identical rebuild:

- six marketing pages (short home with hero, brief, Installation Manager promo and explore directory; focused Language, Libraries, Performance, Examples and Download pages), Cobalt Night ink/bone/cobalt/tangerine/lime rooms, real logo artwork in every header/footer, compile-target switch, specimen parallax/reduced-motion hooks, local fonts, server-rendered `aria-current="page"` on the matching header navigation (both Download controls on `download.html`, none on home) and no legacy eyebrow/badge/theme-toggle markup
- Language page cobalt room contrast: `check.py` parses `landing.css` and `pages.css` in load order, resolves the cascade by importance, specificity, source order and per-node custom-property inheritance, and evaluates the base context plus every conditional at-rule context separately with the minimum across contexts; it alpha-composites foreground and background layers over `#2845ff` and inline code backgrounds and reports unsupported color syntax as a validation error instead of crashing. It requires at least 4.5:1 for section text, headings, lead/body copy, facts, inline code, code labels, selection text and interactive link/button/copy states (normal, hover, focus-visible, active, copied/error) and at least 3:1 for focus rings and selection highlight visibility, including button selection on bone/lime surfaces; headings and links use bone, lead/body copy 94% bone, mono facts 92% bone, inline code bone on a 20% ink chip, cobalt selection uses lime with ink text, and `.btn-bone::selection` uses blue with bone text
- marketing syntax-token comment contrast: `check.py` reuses the same `landing.css` + `pages.css` cascade, custom-property, opacity, conditional-context and alpha-compositing helpers for seven static cascade targets. One target matches the rendered Examples `.code-sheet` comment chain; the others cover latent `.code-sheet` contexts in Language, Libraries and Performance, synthetic direct `.section-ink` ink and `.section-ink` ink-soft code-head palette probes, and the latent hero `.source-code` sheet (including `.hero-body`; only Examples currently renders a `.tok-com`). Each target resolves the comment, `.tok-op` and full code text from the same ancestor chain, composites chain opacity into foreground alpha, requires at least 4.5:1 for `.tok-com` (5.79:1 for 56% bone on ink, 5.55:1 on ink-soft, 5.32:1 for 62% ink on bone-light), and caps comments at 85% of the operator and full-code contrast ratios so they stay subordinate to code. Mutation self-tests show old 46% bone (4.25:1 on ink, 4.18:1 on ink-soft), old 52% ink (3.80:1), wrong sheet/section/source backgrounds, full-brightness comments (high contrast but failing hierarchy), `opacity: 0.5` on `.tok-com`/`.code-sheet`/`.specimen-card`/`.source-code`, and each later `pages.css` `.code-sheet`/`.section-ink`/`.source-code` override separately fail
- download page platform detection (`data-platform-panel` linux/windows/other plus manual `data-platform-select`), all seven exact release links concentrated there, every Linux package, portable Windows ZIP, source archive, Installation Manager promotion, signed repository fingerprint, package-manager commands and Windows/Wine caveats
- shared `syntax.js` Nife/shell tokenizer applied to every `pre code[class*="language-"]` on marketing pages and docs, with light paper and dark sheet token palettes
- accessible copy-action feedback on every marketing and docs page: persistent `.copy-status` `role="status"`/`aria-live="polite"` region, `copy-label` and `aria-label` state updates, distinct `.is-copied`/`.is-copy-error` states and error icons, icon-only catalog button labels, fallback focus/selection restoration, page-wide stale-operation/fallback guards and stale-timer guards in `landing.js`/`site.js`
- version provenance (`data-nife-version`/meta/banner), release tag consistency across marketing pages, bold Nife snippets, screenshots, library groups and performance/parity numbers
- `robots.txt` allows crawling and names the absolute sitemap URL; `sitemap.xml` parses with stdlib `xml.etree`, lists exactly the 29 sorted canonical page URLs under `https://dauphindm.github.io/nife-website/`, and has no missing, extra or duplicate entries
- canonical, Open Graph and Twitter Card metadata on every marketing and docs page: absolute canonical/`og:url`, matching `og:title`/`og:description`/`twitter:title`/`twitter:description`, `og:type` (`website` for marketing, `article` for docs), `og:site_name`, `summary_large_image` card and absolute `og:image`/`twitter:image` pointing at the self-contained share screenshot
- all 23 docs pages, real header logo/favicon, links to split marketing pages and manager, fixed Cobalt Night ink night reading room (ink capsule header, ink-soft sticky sidebar rail with lime active state, bone prose, light-blue links, tangerine editorial accents), paper code sheets with light-sheet token colors, quiet hairline callouts/notes, editorial docs-home (`docs-home`, `docs-home-meta`, 17-row `doc-index`, `source-list` with per-source GitHub blob links), catalog (`catalog-intro`, `catalog-jump`, `module-list`/`module-entry`, plain mono metadata) and performance (`fact-list`) markup, breadcrumb/sidebar/TOC/prev-next state, a single global docs anchor scroll offset with no duplicate target margins and scrollspy tokens for computed landing offset, true-max bottom fallback and font-settled initial hash re-land, CSS/JS guards for the stretched sticky desktop TOC (anchored declarations, measured footer clearance, internal scroll with active-link reveal on active and reflow changes and 1180px/520px mobile TOC swap), active docs sidebar page-link reveal (minimal `.docs-sidebar.scrollTop` with 8px margin and clamping, sticky mobile `.sidebar-head` inset, hidden/no-layout skip, manual wheel/touch/scroll-key/pointer/scrollbar input persistence, init/fonts/drawer-open/resize/ResizeObserver hooks, no `scrollIntoView`/window-scroll/focus changes, with checker mutation self-tests), viewport-fit search dialog with short-height/mobile chrome and `vh`/`dvh` fallbacks, start-packed natural-height result rows, fixed header/input/status/footer, shrinkable result-only scrolling, scroll reset on result replacement and result-only keyboard selection reveal, search combobox/listbox ARIA attributes, mobile dark ink drawer with inert/focus markers, synchronous reduced-motion sidebar visibility (`transition: none !important` on the sidebar and descendants), generation-guarded initial-focus retry contract (rAF/timeout, close-first ordering, rendered visible non-inert drawer-container or toggle fallback only while open, retry cleanup and tabindex removal, Escape focus restore) and absence of theme toggle/`theme.js`/back-to-top/eyebrow/source-badge/badge-chip-card chrome
- docs search dialog contrast: `check.py` resolves `::placeholder` (explicit color or Chromium UA `#757575` fallback, with resolved opacity composited into foreground alpha), normal and hover result marks (alpha-compositing the hover row and mark backgrounds), selected title/section/snippet/marks and selected-plus-hover combinations through the CSS cascade with attribute selectors ranked as class-level specificity, requires at least 4.5:1 for every state, and runs mutation self-tests showing the old placeholder (3.565:1), deleted placeholder UA fallback (4.339:1), opacity-0.5 placeholder (2.109:1), hovered blue mark (4.182:1) and 80% selected snippet (4.004:1) fail, an attribute-only selected rule beats `:hover` through class-level specificity (4.984:1), and fixed values pass (placeholder 5.71:1 via `--muted-light`, marks 5.61:1 normal and 5.16:1 hovered via scoped `#1e37e6`, selected snippet 4.98:1 via 94% bone)
- catalog search placeholder contrast: `check.py` resolves `.catalog-search-input::placeholder` through the real `base.css` + `docs.css` cascade without matching `.search-form input::placeholder`, composites the 4.5% bone input background over both ink and ink-soft and the placeholder color plus resolved opacity over that, and requires at least 4.5:1 on both (0.56 bone gives 5.63:1 on ink and 5.23:1 on ink-soft). Mutation self-tests show old 0.48 (4.48:1/4.24:1), opacity 0.5 (2.37:1) and the deleted rule's UA `#757575` fallback (3.84:1/3.33:1) fail while the 0.52 boundary (5.03:1/4.72:1) passes, and selector parsing proves the catalog rule does not match the search-form placeholder selector
- every internal `href`/`src` and fragment, unique IDs, no root-absolute URLs
- HTML tag balance on every generated marketing and docs page (stray, mismatched or unclosed tags fail validation)
- full source coverage: every heading, paragraph/list block, table cell, fenced code block and image alt text from the README files, `lib/README.md`, examples, engine, packaging, tests, compiler, changelog, Neat and shader docs must appear in the rendered page text; visible unconsumed Markdown reference definitions/link syntax are rejected
- docs image dimensions: every generated docs `<img>` carries positive `width`/`height`; lazy images on every page (marketing templates and docs, including every generated Markdown screenshot) must match the referenced local PNG's intrinsic IHDR dimensions exactly, while eager sanitized raw HTML images may use aspect-ratio-preserving resized dimensions within 1px rounding. Example assertions are keyed to the canonical `assets/img/screenshots/<name>` path with exactly one element each, covering the 560x216 brand logo and landscape 800x450, orbit 640x360, prism 800x500, vulkan 800x600; every lazy image reserves its box and `.prose img` keeps `max-width: 100%` with `height: auto`
- PNG validation self-tests: both `build.py` and `check.py` walk every PNG chunk, requiring the PNG signature, first-chunk IHDR with length 13, CRC32 for every chunk, in-bounds chunk lengths, IEND with no trailing bytes and a 16384px dimension cap. Checker self-tests reject truncated, corrupt-signature, bad-CRC, bogus-IHDR-length, missing-IEND, trailing-byte, zero-size and over-cap fixtures, accept valid and 16384px boundary PNGs, verify resized raw HTML (`190x107`) passes while non-aspect resized and resized lazy images fail, confirm wrong-but-positive lazy dimensions on a marketing page fail, check marketing query/hash and nested docs asset paths resolve, allow external lazy images to skip local lookup and reject missing local assets, and ensure duplicate canonical example screenshots fail validation
- all 10 library groups and 48 modules in the catalog, editorial module entries and Libraries page; all 5 verified code samples across marketing pages
- catalog filter data: every generated module-card `data-search` blob contains only the authored catalog fields (lowercased, whitespace-normalized name, raw group, description and dependency names), with no `using`/`requires` boilerplate or trailing empty fields; `check.py` parses all 48 cards, rejects empty, unnormalized or per-card legacy `using <name>; requires` boilerplate suffix blobs in standalone runs, compares every card's group and `data-search` with its exact authored-field blob when the Nife source is present, and self-tests prove authored `using`/`requires` words pass while old legacy boilerplate, appended legacy suffix and missing-dependency blobs fail
- search index JSON shape, fragments, page coverage, script wiring and retry contract (non-ok/JSON failure resets the single-flight request, loading/unavailable status is textContent-only, failed loads clear stale results and `aria-expanded`, typing/Enter/reopen retry for the current query, `file:` guidance names `python3 -m http.server -d site 8000`, HTTP guidance never tells users to serve over HTTP, with mutation self-tests against cached rejections and misleading copy)
- no external scripts/styles/images/CDNs, no inline scripts, no remote CSS URLs/imports, local WOFF2 font bundle and OFL licenses present, logo/favicon PNG signatures checked; canonical/OG/Twitter metadata links are allowed while external loaded resources are still rejected
- deterministic rebuild: builds to a temporary `--output` directory, compares file hashes against committed `site/` (including `sitemap.xml` and `robots.txt`), and never mutates the committed site

Options:

```sh
python3 check.py --nife-dir /path/to/nife   # explicit Nife source
python3 check.py --site /tmp/nife-site      # validate a different generated output
python3 check.py --no-rebuild               # skip deterministic rebuild
python3 check.py --require-source           # fail instead of skipping when ../nife is absent
python3 check.py --online                   # validate GitHub release + download assets
```

Without a sibling Nife checkout, the structural/link/search/landing checks still run and the source-coverage and rebuild checks are skipped with a note.

`--online` uses the GitHub API (`GITHUB_TOKEN`/`GH_TOKEN` honored when set) to verify that the landing version is a published, non-draft, non-prerelease GitHub release, that all seven expected download assets exist with matching URLs and respond to `HEAD` (the release also carries a portable ZIP SHA-256 sidecar), and that `releases/latest` redirects to that exact tag. Missing or unreleased tags fail with a clear error. The committed site is built from the published `0.9.0` release; the Pages workflow builds stable Nife `main` and runs `--online` before deploying.

## Architecture

```text
build.py                  stdlib-only static site generator
check.py                  validation and deterministic rebuild check
templates/site_shell.html shared marketing head with canonical/OG/Twitter metadata, real-logo capsule header, footer and Nife wordmark
templates/landing.html    home body: hero, brief, Installation Manager promo, explore directory
templates/pages/          split marketing bodies: language, libraries, performance, examples, download
templates/docs_page.html  fixed Cobalt Night docs shell with canonical/OG/Twitter metadata: ink capsule header, logo, sidebar rail, TOC, search dialog, pagination
templates/icons.html      inline SVG icon sprite (real logo is served as PNG, no fabricated mark)
static/css/base.css       local Cobalt Night tokens, shared docs buttons/code blocks/copy states/focus/live-region utilities
static/css/landing.css    shared marketing rooms, cobalt language contrast, hero specimens, copy states, responsive layout and motion
static/css/pages.css      real-logo sizing, page heads, brief/explore, platform panel, manager promo, landing token colors with AA comment tokens
static/css/docs.css       fixed Cobalt Night ink reading room: ink header/rail, bone prose, paper code sheets, copy states, editorial docs-home/catalog/fact-list, viewport-fit search dialog with vh/dvh fallbacks, AA search and catalog placeholder/mark/selected contrast states, natural-height sparse rows, short-height/mobile chrome and synchronous reduced-motion drawer visibility
static/fonts/             self-hosted Familjen Grotesk and IBM Plex Mono WOFF2 + OFL licenses
static/img/               cropped official Nife logo PNGs (dark/light) derived from repository lockups
static/js/syntax.js       shared Nife/other syntax tokenizer and highlighter for marketing + docs
static/js/landing.js      marketing nav, accessible copy buttons, target switch, pointer parallax, platform detection
static/js/site.js         docs mobile nav focus/inert/Escape handling with generation-guarded initial-focus retry/fallback and accessible copy buttons
static/js/docs.js         docs search with untransformed offset-metric result-only scroll reveal, scroll reset on replacement, anchor-aware scrollspy with bottom fallback, font-settled initial hash re-land under hash/scroll-input/visibility guards, active-link reveal inside the sticky TOC on active and reflow changes, active docs sidebar page-link reveal on init/fonts/drawer-open/resize/ResizeObserver reflow with sticky mobile head inset, 8px margin and manual-scroll persistence, measured TOC footer clearance, catalog filter with hidden jump/TOC controls and inert hidden-group inline links (syntax moved to syntax.js)
static/favicon.png        favicon cropped from the real blue Nife mark
site/                     committed deployable output, including sitemap.xml and robots.txt
.github/workflows/pages.yml  GitHub Pages build + deploy workflow
plans/website.md          implementation plan and evidence
```

### Generator

- **Markdown converter**: headings with clean unique IDs and permalinks, fenced code blocks with copy buttons, inline code, inline/reference links/images, bold/italic/strikethrough, nested ordered/unordered lists (including code spans wrapped across lines), blockquotes, tables with alignment and safe code-span pipe handling, horizontal rules and allow-listed HTML passthrough. Markdown images and allow-listed HTML `<img>` tags read the referenced local PNG's IHDR from the Nife source (source-relative or root-relative paths) and emit intrinsic `width`/`height`; explicit HTML dimensions are preserved and a missing side is derived from the PNG aspect ratio, while Markdown images keep `loading="lazy"` and `decoding="async"`. Reference definitions such as `[Unreleased]: https://…` are parsed, resolved for `[text][label]` links and never rendered as visible text.
- **Link rewriting**: repo-relative links and images resolve to docs pages or copied assets; anchors route to the page that owns the section; unmapped repo files link to GitHub on the `development` branch; unsafe URL schemes are dropped. Unknown anchors are dropped with a build warning rather than emitting broken internal links.
- **Docs split**: `lib/README.md` is preserved in full across four pages: Built-ins, Language Rules, Libraries & API and Shared Libraries/ABI/Output. Every language rule bullet becomes an anchored section. The full README is also rendered unmodified (minus the README's HTML logo/badge/screenshot header).
- **Reference and catalog**: `lib/catalog.json` drives a filterable library catalog with group anchors, editorial `.module-entry` rows, plain mono dependency/source metadata and `using` directives, plus the 10 editorial library rows on the Libraries page. The docs home emits `.docs-home` lead/facts, `.doc-index` rows and `.source-list`; the performance page emits `.fact-list` rows.
- **Marketing pages and platform-aware downloads**: `site_shell.html` plus five focused body templates render six top-level pages from one shared shell. `build.py` marks the matching primary header navigation link with `aria-current="page"` (both Download controls on `download.html`, none on home), and `landing.css` styles the active ink-header links, Download CTA and bone-drawer rows. `landing.js` detects Windows/Linux/other from the browser, exposes hidden platform panels and manual selector buttons, and keeps all seven download assets on `download.html`. The Installation Manager is promoted on the home hero, home promo band, download hero, all platform panels and the install section.
- **Search index**: each docs page is split at `h2`/`h3`/`h4` boundaries into `site/assets/search-index.json` entries with page, section, title, headings, URL and full text.
- **Discovery and sharing metadata**: every marketing and docs head gets canonical, Open Graph and Twitter Card tags from `build.py` using absolute `https://dauphindm.github.io/nife-website/` URLs, escaped titles/descriptions, `og:type` of `website` or `article`, and the self-contained `assets/img/screenshots/landscape.png` share image. `sitemap.xml` lists all 29 public pages in sorted order (`index.html` as the site root URL) and `robots.txt` allows crawling and references the sitemap, with no timestamps or random values.
- **Atomic output**: generation and asset copying happen in a staging directory beside the target; the target is replaced only after the complete build succeeds, and `--output` supports temp-directory verification. `sitemap.xml` and `robots.txt` are written in the same staging pass.
- **Verified code**: landing Nife snippets are extracted from the README and `lib/README.md` at build time rather than typed by hand.

### Content sources

| Docs page(s) | Source |
| --- | --- |
| Home, Language, Libraries, Performance, Examples, Download pages | `VERSION`, `README.md`, `lib/README.md`, `lib/catalog.json`, `assets/` |
| Getting Started, Language Guide, Full README, CLI, Performance, Limits | `README.md` |
| Built-ins, Language Rules, Libraries & API, Shared Libraries & ABI, Limits (compiler/license parts) | `lib/README.md` |
| Standard Library Catalog | `lib/catalog.json` |
| Examples | `examples/README.md` + screenshots |
| Engine & plugin ABI | `engine/README.md` |
| Packaging, Linux Packaging, Windows Packaging, Release Guide | `packaging/README.md`, `packaging/linux/README.md`, `packaging/windows/README.md`, `RELEASE_GUIDE.md` |
| Compiler Source | `src/README.md` |
| Testing & test harnesses | `tests/README.md` |
| Changelog | `CHANGELOG.md` |
| Neat UI, Shaders | `tools/neat/README.md`, `shaders/README.md` |
| Limits & Status | `README.md`, `src/README.md`, `engine/README.md`, `packaging/README.md` |

### Docs UX

- Sticky desktop sidebar with grouped navigation; responsive off-canvas drawer with backdrop, inert background, focus move to close/first link, Tab/Shift+Tab trap, Escape close and focus restoration below 1040px. Under `prefers-reduced-motion: reduce`, the docs sidebar and all of its descendants drop transitions with `!important`, so closed/open `visibility` flips synchronously instead of inheriting the universal `0.01ms` transition. Initial docs focus retries on animation frames/timeouts with an open-state generation token until the visible close button or first drawer link exists, then focuses that element and stops retrying; after the retry budget it makes a rendered, visible, non-inert drawer container focusable as a last resort, or focuses a non-inert toggle, only while the drawer is still open. This keeps focus on the close button under reduced motion and prevents stale focus after rapid open/close, delayed visibility or resize to the desktop breakpoint. The active docs sidebar page link is revealed inside the scrollable `.docs-sidebar` on init, `document.fonts.ready`, drawer open and resize/ResizeObserver reflow by adjusting only `.docs-sidebar.scrollTop` with an 8px margin, clamped bounds and the sticky mobile `.sidebar-head` bottom inset; hidden or unlaid-out sidebars are skipped, manual sidebar scroll input (wheel, touch, scroll keys, pointer or an unsolicited sidebar scroll) is preserved across page window scroll and same-mode resize, opening the mobile drawer recomputes the mobile reveal before/through the open animation without changing window scroll, focus or the focused close button, and the reveal never calls `scrollIntoView`. The landing drawer is handled separately by `landing.js`: it keeps its own first-link focus, Tab/Shift+Tab trap, Escape close and focus restoration below its 980px breakpoint, without the docs retry helper.
- Sticky desktop in-page TOC: the outline column stretches to the article height, `.toc-sticky` pins 22px below the header while `docs.js` measures the real `.docs-footer` band into `--toc-footer-clearance` for a viewport-capped max-height with internal scrolling, so it stays at that offset through page end with wrapped footers, classic scrollbars and larger root fonts. When the active link changes, `docs.js` adjusts only `.toc-sticky.scrollTop` with an 8px margin, nearest-edge movement and end clamping so the active link stays visible inside the overflow viewport without changing `window.scrollY`; hidden mobile TOC links and filtered hidden catalog targets are skipped, and filtered-out group jump/TOC controls are hidden and restored when the filter clears. Resize, measured footer-clearance and root-font reflows also queue a post-layout reveal of the current desktop active link, while ordinary window scrolling leaves manual TOC scrolling alone when the active id is unchanged. Below 1180px wide or 520px tall the desktop outline is hidden and the mobile `<details>` TOC is used.
- Breadcrumbs, page header, in-page TOC with scrollspy (collapsible `<details>` TOC on narrower screens), previous/next links; no back-to-top control. One global `scroll-padding-top` keeps headings, catalog group anchors, permalinks and deep links clear below the fixed header at mobile and desktop widths. Scrollspy uses that computed landing offset, skips hidden catalog group targets when filtering, ignores modified or non-primary TOC clicks, requires target layout before TOC click or hash activation, keeps a sole `.is-active`/`aria-current="location"` link in the visible TOC, handles initial deep links and resize (the initial hash target lands instantly and, after `document.fonts.ready`, is re-landed instantly only when the hash still matches, the target is visible, the page is scrollable, no wheel/touch/scroll-key/scrollbar-edge (including overlay scrollbar) pointer input has occurred and the scroll position is still near the landed or expected position; hash changes, hidden targets, user scrolling and `pageshow` skip the re-land, and the instant landing helper restores `scrollBehavior` in `finally`), refreshes and re-reveals the current desktop active link after measured footer-clearance, resize or font-reflow updates, and activates the final visible TOC item at true maximum scroll without firing on non-scrollable pages.
- Header search button plus `/` and `Ctrl/Cmd+K` shortcuts; search dialog uses a valid combobox/listbox pattern (`aria-expanded`, `aria-activedescendant`, `aria-selected` options), full keyboard selection (`↑`/`↓`, starting from the last result on `↑`, `Enter`), clickable options and highlighted snippets. A failed index load resets the single-flight request so typing, submitting/Enter, or closing and reopening retries with a fresh request; loading and unavailable statuses are announced, failures clear stale results and collapse `aria-expanded`, and retry success renders results/status for the current query. Opened from `file:`, failure guidance gives the `python3 -m http.server -d site 8000` preview command; HTTP failures keep neutral retry guidance instead of telling users to serve over HTTP. The dialog fits inside mobile and short viewports, keeps its header, input, status and footer visible, packs sparse results at natural height, resets result scrolling on new queries, and scrolls only its result list during keyboard navigation including rapid selection during the opening animation. Placeholder, normal/hover mark text and selected result title/section/snippet/mark all meet 4.5:1 against their composited bone/tint/blue backgrounds (placeholder uses `--muted-light`, marks use scoped dark cobalt `#1e37e6`, selected snippet uses 94% bone) while keeping normal, hover and selected states distinct.
- Mobile prose lists use a `minmax(0, 1fr)` grid column and long inline content/URLs wrap, so code blocks and tables scroll internally without page-level horizontal overflow at 390px.
- Shared `syntax.js` tokenizer for Nife (plus shell/Batch, C/C#/GLSL, JS, JSON, Python and PowerShell) runs on every marketing page and docs page; copy buttons remain on every code block. Docs code blocks are bone-light paper sheets with ink text, a bone-deep header bar and light-sheet token colors. Marketing comment tokens use 56% bone on dark code sheets (5.79:1 on ink, 5.55:1 on ink-soft) and 62% ink on bone-light source sheets (5.32:1), below full code/operator tokens and the keyword/number contrasts on both sheets.
- The marketing site is split across six Cobalt Night pages with a shared floating capsule header, real logo and giant footer wordmark; the Download page auto-detects the platform and always lists Linux, Windows, source and Installation Manager options. Docs are a fixed Cobalt Night ink night reading room with dot-grid/aurora backdrop, giant regular Familjen titles, lime active navigation, light-cobalt underlined links, tangerine editorial notes/quotes, paper code sheets and a bone search dialog over a blurred ink backdrop. The docs light/dark toggle and `static/js/theme.js` are removed; `meta name="theme-color"` is fixed to `#0e0e11`.
- Catalog filter across module names, groups, descriptions and dependencies using authored catalog fields only in each card's `data-search` (lowercased, whitespace-normalized name, raw group, description and dependency names; no generated `using`/`requires` boilerplate, so queries for those words match nothing); filtered group jump/TOC links are hidden, non-focusable and restored when cleared while `#catalog-source` stays reachable, and inline module-card dependency/group links to hidden groups stay readable but muted (`rgba(244, 240, 230, 0.52)`, 5.13:1 on ink and 4.97:1 on ink-soft), `aria-disabled`, non-tabbable and inert until restored; catalog inline link and TOC/jump `click`/`auxclick` guards prevent hidden-target hash changes and middle-click new tabs; search dialog closes on Escape and restores focus.

## GitHub Pages

The workflow in `.github/workflows/pages.yml` runs on pushes to `main` and on `workflow_dispatch`.

1. Push this repository to GitHub (for example `DauphinDM/nife-website`).
2. In the repository, open **Settings -> Pages** and set **Source** to **GitHub Actions**.
3. Push to `main` or run the workflow manually. The **build** job checks out stable `DauphinDM/nife` (`ref: main`) into `nife-src`, runs `python3 build.py --nife-dir "$GITHUB_WORKSPACE/nife-src"`, runs `python3 check.py --nife-dir "$GITHUB_WORKSPACE/nife-src" --online` (with `GITHUB_TOKEN` for API rate limits), and uploads `site/` with `actions/upload-pages-artifact`. The **deploy** job publishes it with `actions/deploy-pages`.

Permissions are `contents: read`, `pages: write` and `id-token: write`, with a `pages` concurrency group. Because the workflow regenerates from stable Nife `main` and validates the release online, it never advertises an unreleased version from `development`; merged stable Nife docs/catalog changes are picked up on the next website build. The committed `site/` directory remains a deployable fallback if the workflow is changed to upload it directly.

## Updating the docs

1. Update Markdown, `lib/catalog.json`, assets or templates in the Nife repository.
2. Run `python3 build.py --nife-dir /path/to/nife` here (use a stable `main` checkout for deployment candidates).
3. Run `python3 check.py --nife-dir /path/to/nife --online` once the release is published.
4. Review and commit the template changes and regenerated `site/` output.
