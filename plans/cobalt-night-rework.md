# Cobalt Night rework for the Nife website

## Goal

Replace the current landing page and documentation visual layer with a Nife-specific adaptation of Cobalt Night, without changing what the site generates or promises. The landing becomes an editorial technical composition built around Nife's compiler flow. The docs become a readable ink-and-bone technical manual with the same 23 pages, source coverage, search, navigation and release guarantees. The site stays fully self-contained, deterministic and deployable through the existing GitHub Pages workflow.

## Current findings and evidence

- Repository is `/home/snobbledev/src/nife-website`, branch `feat/cobalt-rework` at `857775f`. At planning time the only working-tree change is untracked `static/fonts/`: Familjen Grotesk variable (`font.css`, `latin.woff2`, `OFL.txt`) and IBM Plex Mono 400/500 (`font.css`, `plex-mono-400.woff2`, `plex-mono-500.woff2`, `OFL.txt`). The files are valid WOFF2 and the licenses are SIL OFL 1.1. Adopt and validate them in WP0; do not discard them. `site/` does not contain them yet.
- `build.py` (2149 lines) is a stdlib-only generator. `build_curated_pages()` (line 1423) defines 23 pages, each currently carrying an `eyebrow`; `render_docs_pages()` (line 1804) fills `templates/docs_page.html`; `build_docs_home_html()` (line 1350) and `build_catalog_html()` (line 1292) emit the docs home and filterable 48-module catalog; `build_landing_html()` (line 1948) fills `templates/landing.html`; `copy_assets()` (line 2010) already copies all of `static/` recursively in sorted order and then copies lockups and four screenshots from Nife. The font files will land at `site/assets/fonts/...` automatically once validated.
- `templates/landing.html` (738 lines) uses the old identity: announcement bar, gradient logo/lockup hero, gradient heading span, pulsing/badge dots, hero chips, proof strip, nine identical docs cards, download/install card grids, eyebrow labels, badges everywhere, back-to-back stat/parity cards, and em dashes in copy/title. `templates/docs_page.html` uses eyebrow labels, version/group/source badges, a theme toggle and both a TOC back-to-top link and a fixed back-to-top button. `static/css/base.css` still carries the old blue `#061...` token set, old header/footer chrome and `.eyebrow`/`.badge`/`.pill-dot` utilities. `static/js/theme.js` restores a dark/light preference. `static/js/site.js` handles theme, drawer focus trap/inert, and copy buttons. `static/js/docs.js` handles syntax highlighting, TOC scrollspy, catalog filtering, search and back-to-top.
- References inspected: `vdb-designs/cobalt-night/design-system.md` and `cobalt-night/site/{index.html,styles.css,script.js}`, plus `vdb-stack-latest/skills/vdb-design/SKILL.md`. The Cobalt Night palette and type scale should be used directly, but the VOID content and patterns that violate `vdb-design` (proof stats, back-to-top, decorative dots, quote carousel, etc.) must not be copied.
- Network and font sources are reachable. IBM Plex Mono official source: `https://raw.githubusercontent.com/IBM/plex/master/packages/plex-mono/fonts/complete/woff2/IBMPlexMono-Regular.woff2` and `.../IBMPlexMono-Medium.woff2`, license `https://raw.githubusercontent.com/IBM/plex/master/LICENSE.txt` (SIL OFL 1.1, stored locally as `OFL.txt`). Familjen source: `/home/snobbledev/src/vdb-stack-latest/skills/vdb-design/assets/fonts/familjen-grotesk/`.
- Baseline `python3 check.py --online` currently reports 45 failures: 44 source-coverage failures and one rebuild drift. The cause is environmental, not the design: `../nife` is checked out at `beb9113` on `feat/mutable-pattern-bindings`, while `site/` was generated from stable 0.9.0 (`main`). The active Nife branch adds mutable-binding docs/code and the fresh rebuild also picks up the untracked fonts. Online v0.9.0 tag/asset checks did not fail. Do not merge mutable-binding content into `site/`; use a clean archive of Nife `main` (VERSION `0.9.0`) for WP3 and final verification.
- Browser tooling: Node v26 and `npx` are installed; Chromium and Python Playwright are not currently installed. Visual/interaction checks are best-effort in an isolated headless browser; static, HTTP, source-coverage, online and deterministic checks are mandatory.

## Scope

In scope:

- New Cobalt Night landing and docs shells, page styles, copy, logo mark/favicon, local fonts and shared design tokens.
- Removal of the old global dark/light theme toggle, `theme.js`, eyebrow labels, decorative badges/pills/dots, old hero stats/proof strip, card-grid docs discovery, back-to-top controls and other prohibited decorations.
- Targeted changes to generated docs home, catalog, performance facts and curated page metadata, plus the landing library index/code placeholders.
- `check.py` updates and regeneration of committed `site/`, README update.
- One integrated verification and review pass.

Out of scope:

- Changing Nife source content, generated Markdown conversion rules, source coverage semantics, search index schema, catalog data, release asset list, Pages workflow, deployment commands or release publishing.
- Adding a build system, package dependencies, external fonts/CDNs, analytics, stock photography or new client-side frameworks.
- Touching the unrelated `feat/mutable-pattern-bindings` work in `../nife`.
- Reintroducing any NifeInstaller link. The site keeps the portable Windows ZIP plus Nife Installation Manager; the exact seven download assets remain enforced, and the release-side ZIP SHA-256 sidecar stays described in README without becoming a site download.

## Design direction and invariants

### Global identity

- Tokens (defined once in `static/css/base.css`): `--ink: #0e0e11`, `--ink-soft: #1a1b22`, `--bone: #f4f0e6`, `--bone-light: #fbf8ef`, `--bone-deep: #e7e0d2`, `--blue: #2845ff`, `--blue-hover: #3e58ff`, `--tangerine: #ff6335`, `--lime: #dfff57`; muted/line values from the Cobalt Night design system; `--content-max: 1280px`, `--section-space: clamp(84px, 10vw, 144px)`; radii and shadows from the design system.
- Type: `--font-display` and `--font-text` are local `"Familjen Grotesk"` (variable 400-700), `--font-mono` is local `"IBM Plex Mono"` (400/500). Display weight is 400 with `-0.02em` tracking; body weight 400; button/label/card-title weight 500; weight 600 is reserved for the giant footer `NIFE` wordmark. No fake bold or italic. Mono is for code, counts, filenames, functional labels and colophon notes, never paragraphs.
- Fonts are linked explicitly in each page head (`assets/fonts/familjen-grotesk/font.css` and `assets/fonts/ibm-plex-mono/font.css`) before `base.css`. Do not use `@import`; `check_no_external_assets` rejects it. Every bundled font folder keeps `OFL.txt`.
- Colour rooms are fixed on the page, not theme-switched. Remove `data-theme`, the header theme button, theme state in `site.js`, and `static/js/theme.js`. Use static `meta name="theme-color" content="#0e0e11"`, `color-scheme: light` and explicit room colours. Focus rings: 2px blue on bone, 2px lime on ink/blue, 2px ink on tangerine/lime. Selection is blue with bone text.
- Mark: 22-24px blue circle with an offset lime dot and a subtle bone ring, reused as inline SVG `#i-logo` and `static/favicon.svg` (no gradient, no text in the favicon). Header word is lowercase `nife`; landing footer wordmark is giant uppercase `NIFE` (weight 600, bone on ink, `aria-hidden="true"`).
- Voice: candid, compact, second person; accurate Nife facts; no exclamation marks and no em dash (U+2014) in hand-authored copy, titles, docs descriptions or UI chrome. Generated Nife Markdown prose is source content and stays verbatim, even if upstream text contains an em dash.
- Heading rule: all landing headings and curated docs H1s are plain text in one family, weight and colour, sentence case, no nested `<span>`, `<em>`, `<strong>` or `<code>`. No eyebrows, no decorative uppercase section labels, no decorative pills/badges/tags, no pulsing dots or fake live status, no hero stats strip, no decorative section numbering, no coloured accent lines on cards, no back-to-top anywhere. Pills are only actionable controls (header, buttons, search, form controls). Functional metadata (version, counts, filenames, dependencies, table headers) is allowed in mono when it carries real information.
- Motion: pointer parallax and gentle bob on the hero specimen cards only, using transforms; CSS bob loops 6.5-8s with desynchronised negative delays; JS writes pointer offsets to CSS custom properties; no layout shift. Disable bob/parallax/reveal animation under `prefers-reduced-motion: reduce` and skip pointer work on coarse pointers or when reduced motion is requested. All content must remain readable with JS disabled.
- Screenshots and lockups: reuse the four real Nife screenshots and existing lockup PNGs from the Nife checkout. Landing uses screenshots in an editorial examples composition; docs keep them where generated content references them. Keep lockup copying and `ASSET_MAP` so existing source links remain valid, even though the landing no longer displays the lockup. No stock or external imagery.

### Landing blueprint (`templates/landing.html`)

Room order and section responsibilities:

1. Header + hero, ink room. Fixed floating capsule (`~62px`, radius 999, ink 86% with backdrop blur, cream hairline, soft shadow): mark + `nife`, links Docs, Language, Libraries, Download, GitHub, lime CTA "Read the docs", mobile Menu toggle. No announcement bar, no theme toggle. Hero is not a generic left-copy/right-window split: oversized regular Familjen headline on the left/top with a short lede and CTAs, and an asymmetrical cluster of three slightly rotated bone specimen cards layered over the lower-right area: source (`match.nife`, verified `{{HERO_CODE}}`), typed AST summary, and output artifact (ELF64/PE32+). Add a real accessible compile-target switch (`role="tablist"`, two `role="tab"` buttons Linux x64 / Windows x64 controlling two `role="tabpanel"` panels via `data-target-tab` / `data-target-panel`; Linux visible by default, Windows `hidden`; arrow-key and click switching in `site.js`). Each panel shows the matching real `nifec --target ...` command and artifact facts, with a visible note that this is an illustrative specimen. Do not imply a live compiler run. Background: masked dot grid, one cobalt radial aurora rising from below, subtle grain; cards bob and react to pointer depth. No hero stats, chips, dots or proof strip.
2. `#why` daylight bone room. Editorial compare table ("Typical toolchain" vs "Nife") and open two-column prose covering direct x86-64 emission, no LLVM, no external linker, no runtime bootstrap, explicit ownership without GC, small type system, 48 libraries in Nife and plainly stated limits. No icon cards.
3. `#documentation` same daylight rhythm, separated by rule/tonal band. Headline, short intro, docs search-hint link to `docs/index.html` (no dead `/` shortcut claim), and a two-column editorial index. Primary rows are the nine `LANDING_DOC_LINKS` targets; secondary rows are catalog, built-ins, rules, ABI, limits and full README. Rows are title + one-line description + arrow on hover, not `.docs-card` boxes.
4. `#language` full cobalt room. Bone text on blue, cream dot grid at 10%, large regular headline, three staggered bone code sheets using the verified memory/ownership, generics/const-generics and operators/conversions placeholders with short factual notes; foot text links to built-ins, rules and ABI. No "01/02/03" decorative numbering and no badge labels.
5. `#libraries` bone room. Asymmetric copy + verified `{{LIB_SAMPLE_CODE}}` + ten-row editorial library index generated in `{{LIB_GROUPS}}` (no card grid). Keep `data-library-group`, ten group names, module counts, module names, and catalog anchor links.
6. `#screenshots` bone room. Four real screenshots in a deliberately staggered editorial layout (not equal cards), with real alt text, project links to `docs/examples.html#...`, filename/resolution/description lines in mono/familjen; title has no em dash.
7. `#limits` tangerine interruption. Full-bleed tangerine, ink text, one large regular statement and a plain editorial list of real limits: no optimizing IR/general register allocator, no classes/GC, fixed arrays not growable, native Windows execution unverified, Windows binaries not code-signed, no `LICENSE` file and `LicenseRef-Nife` is metadata. Link to `docs/reference/limits.html`. No lime in the same component.
8. `#performance` ink room. Headline, baseline-to-current benchmark table (six rows, all existing values), Pass 73 Rust parity as editorial rows/definition list rather than stat cards, with `data-parity="7-4-4"` on the parity record and visible Nife/Rust/tie labels, four geometric-mean figures, caveat that numbers are development x86-64 Linux Release medians, and the two reproduce commands. Keep every `PERF_TOKENS` value, `Pass 73`, both commands, and the no-LLVM/no-external-linker/48-libraries phrases visible.
9. `#examples` ink room, separated by hairline. Engine plugin feature (C# .NET 10 host, eight exports, 12 entities, 960x600 SDL2 + OpenGL, headless verify command) plus the eleven-example list as two-column editorial links. No chip row of export names; put exports in a plain mono list/line.
10. `#download` bone-light room. Download ledger with three platform rows/sections: Linux x64 (tarball primary, AppImage, deb, rpm, Arch), Windows x64 (portable ZIP; Windows unsigned/Wine caveat), Source (source tarball, release page, build-from-source link, SDL2/OpenGL/Vulkan/.NET 10 caveat). Show all exact filenames and all seven `{{DL_*}}` links. Separate install options as editorial rows: Nife Installation Manager (`{{INSTALL_MANAGER}}`), signed repositories (`{{PACKAGES}}` + fingerprint), and Homebrew/Scoop/Nix commands with copy buttons (keep `.mini-command-row`). Keep latest/tag/all-releases links and the download footer note.
11. `#start` lime closing doorway band. Ink text on lime, large regular closing headline, one short Nife-voice sentence, ink CTA "Start with the docs", secondary ink-outline/text links to download and GitHub. No form, since Nife has no signup.
12. Ink footer. Giant bone `NIFE` wordmark, real navigation columns (Product, Ecosystem, Resources) with all current links (GitHub, Arc Nife, Installation Manager, nife-packages, Homebrew, Scoop), bottom colophon with version, README source, Windows/Wine caveat and license note. No back-to-top, no badges, no decorative pills.

Required landing IDs: `hero-title`, `documentation`, `download`, `why`, `language`, `libraries`, `screenshots`, `limits`, `performance`, `examples`, `start`. Keep `data-page="landing"`, `data-nav-breakpoint="981"`, `data-label-close="Close navigation"`, `data-nav-inert` on skip link, brand, non-toggle header links, main and footer (six or more markers), and `id="main-content"`. Remove unused `templates/landing.html` pieces rather than hiding them.

Fixed landing placeholders (WP1 uses only these; WP3 fills them): `ICONS`, `VERSION`, `GITHUB`, `RELEASE_PAGE`, `RELEASE_LATEST`, `INSTALL_MANAGER`, `PACKAGES`, `ARC_NIFE`, `HOMEBREW`, `SCOOP`, `HERO_CODE`, `SLICE_MEMORY_CODE`, `SLICE_GENERICS_CODE`, `SLICE_OPERATORS_CODE`, `LIB_SAMPLE_CODE`, `LIB_GROUPS`, and `DL_LINUX_TARBALL`, `DL_LINUX_APPIMAGE`, `DL_LINUX_DEB`, `DL_LINUX_RPM`, `DL_LINUX_ARCH`, `DL_WINDOWS_ZIP`, `DL_SOURCE`. Keep the five verified code samples so existing source-coverage assertions remain valid.

`{{LIB_GROUPS}}` markup contract (WP3 emits, WP1 styles): each group is `<a class="library-row" data-library-group="{name}" href="docs/reference/catalog.html#group-{slug}">` containing `.library-row-name`, `.library-row-count` ("N modules"), `.library-row-modules` (comma-separated module names) and an arrow icon. WP1 wraps it in `.library-index`.

Hero/switch/parallax hooks (WP1 owns all three files): `[data-target-tab]`, `[data-target-panel]`, `[data-target-tab]` ids + `aria-controls`, `aria-selected`, roving `tabindex`; `[data-parallax-root]` containing `[data-parallax-depth]` cards. `site.js` keeps the existing `[data-nav-toggle]` / `[data-nav-close]` / `.nav-backdrop` / `[data-nav-inert]` drawer behaviour and the copy scopes `.code-block`, `.mini-command-row`, `.module-using` (plus `.specimen-card` if needed). Strip all theme code. Keep `docs.js` loaded on landing for `language-*` syntax highlighting; it no-ops when TOC/search/catalog elements are absent.

### Docs blueprint (`templates/docs_page.html`)

- Docs is a fixed Cobalt Night reading room: floating ink capsule header, ink sidebar rail, bone/bone-light reading surface, ink code blocks, blue links/focus, lime only for active dark-surface accents and selection highlights. No theme toggle, no eyebrow, no badge metadata, no back-to-top link/button, no `toc-top`, no source badges.
- Header: mobile docs menu toggle (`[data-nav-toggle]`, `aria-controls="docs-sidebar"`, existing labels), mark + `nife`, `Docs` title link, top links Home / Download / Libraries / GitHub, capsule search trigger `[data-search-open]` with icon + "Search docs" + `/` kbd. No version pill. Keep `data-nav-inert` on skip link, brand, docs title, top nav, search trigger and `.docs-main` (at least six markers). Keep `data-nav-breakpoint="1041"`, body id `top`, `data-page="docs"`, `data-root`, `data-page-id`.
- Sidebar: ink panel, sticky on desktop, `id="docs-sidebar"`, `.sidebar-head` with "Documentation", plain mono version, mobile close button `[data-nav-close]`; grouped links from `{{SIDEBAR}}` keeping `.sidebar-group`, `.sidebar-label`, `.nav-count`, `.is-active` + `aria-current="page"`; `.sidebar-foot` with GitHub repository and Download v{{VERSION}}. Below 1041px it becomes an off-canvas drawer with `visibility: hidden` while closed (so hidden links cannot receive focus), visible under `body.nav-open`, backdrop blur, scroll lock, and the existing focus/inert/Escape handler in `site.js`. Mobile nav toggle labels must remain "Open documentation navigation" / "Close documentation navigation".
- Main: breadcrumbs, plain `<h1>{{TITLE}}</h1>`, lede, optional quiet `{{SOURCE_LINKS}}` line (complete `<p class="page-sources">` markup or empty), mobile `<details class="toc-mobile">`, `<article class="prose">`, pagination. Desktop TOC stays in `.docs-toc`/`.toc-sticky` with `.toc-link` links and active state from `docs.js`; remove `.toc-top`. Previous/next keeps `.page-nav`, `.page-nav-link`, `rel="prev"`/`rel="next"` and spacer. Docs footer stays a quiet colophon line with README source, issues and all-sources links.
- Prose: Familjen body around 17-18px with generous line height and measure near 70ch; regular-weight Familjen headings with clear scale; blue underlined links; ink code blocks with existing `.code-block`/`.code-head`/`copy-btn`/`.tok-*` classes and horizontal scroll; inline code readable on bone; tables wrapped in `.table-wrap` with horizontal scroll, functional mono table headers, hairline rules and row hover; responsive images with radius; blockquotes and `.callout`/`.callout-warn` restyled without coloured left bars; `.fact-list` definition-list styling; `.doc-index` editorial link rows; `.source-list` columns. Keep the exact docs.css guards `grid-template-columns: minmax(0, 1fr)` and `overflow-wrap: anywhere` that `check.py` asserts. `min-width: 0` on grid children and no horizontal overflow at 320px+.
- Generated-markup contracts (WP3 emits, WP2 styles):
  - Docs home: remove `.doc-stats`, `.doc-card-grid`, `.doc-card` and badges. Emit a one-line `.docs-home-meta` fact line (version, module/group counts, examples, targets), then `<h2 id="start-here">Start here</h2>` with `<ol class="doc-index">`, `<h2 id="go-deeper">Go deeper</h2>` with `<ol class="doc-index doc-index--split">`, each item `<li><a href="..."><span class="doc-index-title">...</span><span class="doc-index-desc">...</span><svg class="icon"...></svg></a></li>`. Keep all current docs links and copy intent. `<h2 id="sources">Content sources</h2>` and `.source-list` remain; `id="sources"` is still the landing `SOURCES_ANCHOR`.
  - Catalog: keep toolbar/search input/status/empty/group sections, `data-module-card`, `data-catalog-group`, `data-group`, `data-search`, group anchors `id="group-..."`, `using Name;`, descriptions, source link, copy buttons and JS hooks `[data-catalog-search]`, `[data-catalog-status]`, `[data-catalog-empty]`, `.is-hidden`, `.is-visible`. Replace chips with `<nav class="catalog-jump">` links `.catalog-jump-link` (group name + count). Replace card grid with `.module-list` of `.module-entry` articles: heading, description, plain `.module-meta` dependency/source text links (no `.badge`), `.module-using` code + copy button. No group badge inside each entry.
  - Shared docs facts: replace `.doc-stats`/`.doc-stat` (docs home and performance page) with `<dl class="fact-list">` (`dt`/`dd` rows). Curated pages keep `.callout` blocks where useful; remove `eyebrow` from all 23 specs and remove `SOURCE_BADGES`.
  - JS-generated search result markup in `docs.js` keeps `.search-result`, `.search-result-top`, `.search-result-title`, `.search-result-section`, `.search-result-snippet`, `mark` and `[aria-selected="true"]`; docs.css styles all of them.
- Search dialog: keep `#search-dialog`, native `<dialog>`, `[data-search-input]`, `[data-search-form]`, `[data-search-results]`, `[data-search-empty]`, `[data-search-status]`, `[data-search-close]`, combobox/listbox ARIA attributes and keyboard logic. Style as a bone panel (24px radius, deep shadow) over an ink blurred backdrop, large ink search field, blue focus/selection, lime mark highlight, mono key hints, 44px close button. No art pane is required.
- `docs.js`: remove only the back-to-top selector, visibility toggle, click handler and unused scroll-to-top logic. Keep syntax highlighting, TOC scrollspy (adjust offset for the new header), catalog filter and full search implementation. Preserve the literals asserted by `check_search_index`: `search-index.json`, `fetch(`, `tokenizeNife`, `tok-kw`, `setAttribute("role", "option")`, `setAttribute("aria-selected"`, `aria-activedescendant`, `setAttribute("aria-expanded"`, `moveSelection`, `selectedIndex === -1`, `resultEntries.length - 1`, and no `link.setAttribute("aria-selected"`.

Fixed docs placeholders (WP2 uses only these; WP3 fills them): `ICONS`, `VERSION`, `GITHUB`, `ROOT`, `PAGE_ID`, `TITLE`, `DESCRIPTION`, `SOURCE_LINKS`, `BREADCRUMB_CURRENT_ATTR`, `BREADCRUMB_GROUP`, `MOBILE_TOC`, `BODY`, `TOC`, `PREV_NEXT`, `SIDEBAR`, `SOURCES_ANCHOR`. Remove `EYEBROW`, `GROUP_LABEL` (from template; keep the spec field for search/breadcrumbs), `SOURCE_BADGES` and unused `DOC_TITLE`.

### Shared base contract (WP0)

`base.css` owns: Cobalt Night tokens, reset, `body` typography, `.container`/`.container-wide`, `.sr-only`, `.skip-link`, focus/selection, `.icon-sprite`/`.icon`, button system (`.btn`, `.btn-lime`, `.btn-ink`, `.btn-bone`, `.btn-sm`, `.btn-lg`, `.icon-btn`), `.text-link`, code block shell/copy button/syntax token colours, and the minimal shared helpers WP1/WP2 call. It must not define the old `.eyebrow`, `.badge`, `.pill-dot`, `.announce`, `.site-header`, `.site-footer`, `.docs-*` or landing-specific classes. Landing header/footer/room styles live in `landing.css`; docs header/sidebar/prose/dialog styles live in `docs.css`. This keeps WP1 and WP2 disjoint after WP0. Default `--focus-ring` is blue; room/page scopes override to lime or ink.

`templates/icons.html` keeps the inline SVG sprite monochrome (`fill: none; stroke: currentColor`), with `#i-logo` as a special blue-circle/lime-dot symbol without gradients. Keep every icon still used by WP1/WP2 (arrow-right, download, book, code, terminal, layers, cpu, gauge, flask, history, package, shield, grid, search, menu, close, copy, check, external, github, chevron-right, chevron-down, file, list, monitor, cube). Remove sun/moon, arrow-up, bolt, globe if unused after both templates land. WP0 should retain icons needed by the contracts above so WP1/WP2 do not need to edit the sprite.

## Work packages and ownership

| Package | Specialist role | Owned files (exclusive write) | Depends on |
| --- | --- | --- | --- |
| WP0 - Design foundation | Foundation implementer (one `orchestra-implementer`) | `static/fonts/familjen-grotesk/**`, `static/fonts/ibm-plex-mono/**`, `static/css/base.css`, `templates/icons.html`, `static/favicon.svg`, delete `static/js/theme.js` | None |
| WP1 - Landing rework | Landing implementer (one `orchestra-implementer`) | `templates/landing.html`, `static/css/landing.css`, `static/js/site.js` | WP0 |
| WP2 - Docs rework | Docs implementer (one `orchestra-implementer`) | `templates/docs_page.html`, `static/css/docs.css`, `static/js/docs.js` | WP0 |
| WP3 - Generator, validator and rebuild | Integration implementer (one `orchestra-implementer`) | `build.py`, `check.py`, `README.md`, `site/**` (generated) | WP0, WP1, WP2 |
| WP4 - Verification and review | Read-only `orchestra-verifier` then `orchestra-reviewer` | None | WP3 |

No two packages write the same file. WP1 and WP2 run in parallel only after WP0 is accepted. WP3 runs after both visual packages so it can fill the exact template contract from the finished files, regenerate `site/`, and update checks in one place. The conductor owns cross-package decisions and any final small fix; larger fixes return to the owning package.

### WP0 tasks

1. Adopt and validate the existing untracked font files; verify WOFF2 headers, family/style metadata, license text, and relative `font.css` URLs. Only download replacements from the official IBM/Familjen sources if validation fails. Keep `font-display: swap`.
2. Rewrite `static/css/base.css` with the Cobalt tokens, base typography, reset, buttons, focus/selection, code blocks/syntax colours and shared helpers. Set default page background/foreground to bone/ink; remove old dark/light variables.
3. Replace `static/favicon.svg` and the `#i-logo` symbol with the blue-circle/lime-dot mark; prune or retain icons per the contract above.
4. Delete `static/js/theme.js`. Do not touch `site.js` or `docs.js`; WP1/WP2 handle their removals.
5. Report the token/class contract actually landed and font checksums/sizes.

### WP1 tasks

1. Rewrite `templates/landing.html` to the room sequence and fixed placeholder set. Link local font CSS explicitly; remove theme.js, announcement, badges, eyebrows, proof strip, icons cards, stat cards and em dashes. Keep all required links/facts/caveats and the five verified code placeholders.
2. Rewrite `static/css/landing.css` for Cobalt Night landing rooms, capsule header, hero specimen composition, dot grid/aurora/grain, code sheets, compare table, docs/library indexes, staggered screenshots, tangerine limits, ink performance/examples, bone download ledger, lime doorway, giant footer wordmark, responsive layouts at 981px nav breakpoint, 768/640/390/320 widths and reduced motion. Use focus ring overrides per room. Ensure the footer wordmark scales without causing horizontal overflow.
3. Update `static/js/site.js`: remove theme functions/state; keep and regression-check drawer focus/inert/Escape/breakpoint and copy-button behaviour; add compile-target tab switching (click + ArrowLeft/Right/Home/End, roving tabindex, hidden panels) and pointer parallax (rAF-throttled CSS custom properties, skipped under reduced motion/coarse pointers, reset on pointer leave). Keep syntax-free behaviour safe when elements are absent.
4. Self-check landing copy for em dash absence, plain headings, accurate facts and no legacy classes; run a syntax check (`node --check static/js/site.js`).

### WP2 tasks

1. Rewrite `templates/docs_page.html` as the Cobalt Night docs shell with the fixed placeholder set. Remove theme.js, theme toggle, eyebrow, badges, source badges, back-to-top link/button and `toc-top`. Keep all JS/check-required IDs, data attributes, ARIA, search dialog structure and drawer markers.
2. Rewrite `static/css/docs.css` for the ink capsule header, ink sticky sidebar and mobile drawer, bone reading room, typography, tables, code blocks, callouts, fact lists, docs index rows, catalog entries, prev/next, docs footer, search dialog and responsive breakpoints (max-width 1040px drawer). Preserve the exact strings `grid-template-columns: minmax(0, 1fr)` and `overflow-wrap: anywhere`. Ensure off-canvas sidebar is not focusable when closed (`visibility: hidden`) and focus rings are correct per surface. Add `prefers-reduced-motion` handling.
3. Edit `static/js/docs.js` surgically to remove back-to-top only; keep highlighter, scrollspy (update offset), catalog filter and search untouched otherwise. Run `node --check static/js/docs.js`.
4. Self-check docs template for em dash absence, plain H1, no `.eyebrow`/`.badge`/back-to-top/theme markers and all search/catalog hooks retained.

### WP3 tasks

1. Update `build.py`:
   - Remove `eyebrow` from all curated page specs, remove `EYEBROW`, `SOURCE_BADGES` and `DOC_TITLE` values; add `SOURCE_LINKS` emitting either empty string or complete `<p class="page-sources">Source: ...</p>` markup with plain links. Keep `GROUP_LABEL` in page data for breadcrumbs/search.
   - Update `build_docs_home_html()` to the `.docs-home-meta`, `.doc-index` and `.source-list` contract; remove `.doc-stats`, `.doc-card*` and badges.
   - Update `build_catalog_html()` to the `.catalog-jump` / `.module-list` / `.module-entry` contract; remove `.catalog-chip` and `.badge`; preserve `data-module-card`, `data-catalog-group`, `data-search`, group anchors, `using`, descriptions, source links and copy buttons.
   - Replace performance `doc-stats` with `.fact-list`; keep all metric text.
   - Update `build_landing_html()` if template placeholders changed from the agreed set; emit `LIB_GROUPS` as `.library-row` markup and keep all five verified snippet extractions, version/release/download URLs, ecosystem constants and `copy_assets()` unchanged (lockups + screenshots + sorted static fonts).
   - Remove leftover placeholder/eyebrow references and ensure deterministic output.
2. Update `check.py` using the exact map below. Do not weaken content coverage, exact release URL checks, external-asset checks, search/ARIA checks, workflow checks or deterministic rebuild.
3. Prepare a clean Nife 0.9.0 source archive from `main` in `/tmp/opencode` without changing `../nife`; run `python3 build.py --nife-dir <stable>` to regenerate `site/`; update `README.md` for Cobalt Night, local fonts, removed theme toggle/back-to-top, template/generator/checker changes; keep all README tokens asserted by `check_workflow_and_repo`.
4. Run `python3 check.py --nife-dir <stable> --online` and report exact output. Stage/leave changes only in WP3-owned files.

#### `check.py` change map

Unchanged or only trivially extended:

- `PageScanner`, `scan_pages`, `check_links` (444-478): keep.
- `check_no_external_assets` (414-443): keep existing rules; extend CSS URL validation to `site/assets/fonts/**/*.css`, require the two font CSS files and all five font binaries/licences to exist, verify `wOF2` magic and license text, and reject remote `url()`/`@import`. Add font stylesheet/font CSS link checks on landing and docs pages.
- `check_search_index` (619-665): keep all existing assertions; they must still pass against the updated `docs.js`.
- `check_source_sections` (666-838): keep all 23-page source coverage, catalog checks (`data-module-card` count 48, anchors, descriptions, `using`), rules h3 and README headings. Keep landing release-filename checks (all seven filenames must remain visible) and the five snippet checks (822-837) because WP1 retains all five placeholders. No change to perf/source coverage.
- `check_deterministic_rebuild` (871-892), `http_request`, `check_release_online` (893-973), `main` flow (974-1036): keep. Expected release assets stay exactly seven plus latest redirect; ZIP SHA sidecar remains release-side.
- `check_workflow_and_repo` (839-853): keep workflow/README assertions; update required repo files to add the seven font files and remove `static/js/theme.js`; add template hygiene checks (no em dash in `templates/landing.html`/`templates/docs_page.html`, no `class="eyebrow"`, `class="badge"`, `data-back-to-top`, `data-theme-toggle`, and landing template has no mixed heading child tags).

Must change:

- `check_landing` (479-567):
  - Replace default `data-theme="dark"` assertion (485) with `lang="en"` plus version attributes; remove theme-toggle (495), theme.js (497), lockup checks (505), release-banner regex/equality (507-515) and old docs-card regex (499-502).
  - Section IDs (492): require `documentation`, `download`, `why`, `language`, `libraries`, `screenshots`, `limits`, `performance`, `examples`, `start`.
  - Docs links: assert all nine `LANDING_DOC_LINKS` hrefs exist (class-independent); keep catalog link; require docs search hint href to `docs/index.html` and no `<kbd>/</kbd>` on landing.
  - Keep local JS check as `site.js` + `docs.js`; require local CSS `base.css` + `landing.css` and both font CSS links.
  - Add: no legacy selectors/classes (`eyebrow`, `badge`, `pill-dot`, `hero-chip`, `proof-strip`, `data-back-to-top`, `data-theme-toggle`, `docs-card`); no em dash in landing visible prose/title (strip `<pre>`/`<code>` content before checking, and allow no em dash in title); no child tags inside landing `h1`-`h6`; compile-target switch markup (`>=2` tabs/panels, `role=tablist`, `role=tab`, `role=tabpanel`, `aria-controls`, default `hidden` panel, Linux and Windows commands); `data-parallax-root` and `prefers-reduced-motion` guard present; Cobalt tokens in `base.css`; no external font URLs.
  - Keep all version/download/tag/latest/ecosystem/fingerprint/command/caveat/library-group/code-sample/perf-token/bench-command/technical-phrase/placeholder checks. Replace parity `aria-label` assertion (563) with `data-parity="7-4-4"` plus visible Nife/Rust/tie labels.
- `check_docs_ux` (568-618):
  - Keep CSS guards, 23-page loop, data attrs, nav breakpoint, inert count, main/sidebar/breadcrumbs/page-head/prose/search ARIA/empty state/nav toggle labels, TOC >=2, page-nav rel checks, active sidebar, H1, article length, Markdown-consumption checks and sources anchor.
  - Remove theme toggle (595), back-to-top (597) and theme.js (598); require `site.js` + `docs.js`, `base.css` + `docs.css`, both font CSS links.
  - Add absence checks for `class="eyebrow"`, `class="badge`, `data-back-to-top`, `data-theme-toggle`, `toc-top`; keep H1 plain (existing regex, extend to reject child tags); optionally check docs chrome (outside `.prose`) has no em dash, while generated `.prose` source text is exempt.
- `check_workflow_and_repo` (839-853): as above.
- Do not remove coverage for the old required pages; `REQUIRED_DOCS_PAGES` stays 23. Do not change `expected_release_assets` or online behavior.

## Dependency waves

1. Wave 0: WP0 (foundation). Conductor reviews tokens/base contract and font verification.
2. Wave 1: WP1 and WP2 in parallel. They share only the read-only WP0 contract and fixed placeholder/class contracts above. Runtime/UI checks are serialized by the conductor after both finish.
3. Wave 2: WP3 (builder, checker, README, regenerate `site/` from clean Nife 0.9.0 archive).
4. Wave 3: WP4 verifier runs the full command list; `orchestra-reviewer` reviews the integrated diff once. Material findings return to the owning package or are fixed by the conductor with an explicit note; affected checks rerun.

## Verification plan and acceptance criteria

Prepare a clean stable Nife source without touching the active checkout:

```sh
NIFE_STABLE="$(mktemp -d /tmp/opencode/nife-0.9.0.XXXXXX)"
git -C /home/snobbledev/src/nife archive main | tar -x -C "$NIFE_STABLE"
cat "$NIFE_STABLE/VERSION"   # must be 0.9.0
```

Mandatory commands:

```sh
node --check static/js/site.js
node --check static/js/docs.js
python3 build.py --nife-dir "$NIFE_STABLE"
python3 check.py --nife-dir "$NIFE_STABLE" --online
python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild   # standalone structural checks still pass
```

Inspect the generated output and serve it:

```sh
ls -l site/assets/fonts/familjen-grotesk site/assets/fonts/ibm-plex-mono
rg -n 'https?://|@import' static/css static/fonts || true   # only external link hrefs in HTML are allowed; CSS/fonts must have no remote loads
rg -n 'class="eyebrow|class="badge|data-back-to-top|data-theme-toggle|pill-dot|hero-chip|proof-strip|docs-card' site/index.html site/docs || true
rg -n '—' templates/landing.html templates/docs_page.html || true
python3 -m http.server -d site 8765   # separate terminal
curl -fsSI http://127.0.0.1:8765/index.html
curl -fsSI http://127.0.0.1:8765/docs/getting-started.html
curl -fsSI http://127.0.0.1:8765/assets/fonts/ibm-plex-mono/plex-mono-400.woff2
curl -fsS http://127.0.0.1:8765/assets/search-index.json | python3 -c 'import json,sys; d=json.load(sys.stdin); print(len(d), "entries")'
```

`check.py` already covers duplicate IDs, all internal links/fragments, no external assets/inline scripts, 23 docs pages, search index pages/fragments/ARIA, source coverage, exact seven release downloads and deterministic rebuild. Confirm its summary names `Nife 0.9.0 source coverage`, `deterministic rebuild` and `GitHub release v0.9.0 assets verified online`.

Static/design acceptance:

- Every doc page and landing uses local Familjen Grotesk + IBM Plex Mono only; no external CSS/font/script/image request. Font files and OFL licences are committed under `site/assets/fonts/...`.
- Landing has the required Cobalt Night rooms (ink hero, bone sections, one full cobalt language room, one tangerine limits interruption, lime `#start` doorway, ink giant-wordmark footer), capsule header, mark, lime actions, layered hero specimens, target switch, parallax/bob guarded by reduced motion, editorial tables/lists instead of card grids, no hero stats, no eyebrows/badges/dots, no back-to-top, no em dash in hand-authored copy/title, and plain-text headings.
- Docs has the ink capsule header/sidebar, bone reading room, local type, readable prose/tables/code, catalog rows, accessible search dialog, active sidebar, TOC, prev/next, sources anchor, mobile drawer and focus/inert behaviour. No eyebrow, badges, theme toggle or back-to-top remains.
- 23 docs pages, 48 modules/10 groups, 11 examples, five verified Nife snippets, search index coverage, source coverage, exact 0.9.0 download links/tag/latest, ecosystem links, package commands, caveats and performance values remain intact. No NifeInstaller link appears.
- `site/` is byte-identical to a fresh rebuild from the clean 0.9.0 archive; the rebuild check leaves committed `site/` unchanged and creates no stray temp directories.
- No horizontal overflow at 320/390/768/981/1041/1440px; heading hierarchy is plain; keyboard focus is visible in every room; reduced-motion disables bob/parallax and smooth scrolling; target tabs, copy buttons, catalog filter, search combobox/listbox (ArrowDown/ArrowUp/Enter/Escape, focus return), mobile drawer trap/inert and focus restoration work.
- Optional headless browser pass (if Chromium/Playwright can be run in isolation without touching the repo): screenshots at 1440/1280, 768 and 390 for landing, docs home, getting-started, catalog and performance; zero console/page errors; check no horizontal overflow and font loading via `document.fonts.check`. Current environment has no browser installed, so if it remains unavailable, report visual/browser checks as unverified rather than claiming a pass.

## Assumptions

- The untracked `static/fonts/` files are the intended local font bundle; WP0 validates and adopts them instead of re-downloading, with official downloads as fallback.
- Global theme persistence is intentionally removed. Cobalt Night's fixed ink/bone/cobalt/tangerine/lime rooms provide both dark and light surfaces on every page and remove a second palette to maintain. This is reversible if a theme selector is later wanted, but it is not part of this rework.
- Docs use a fixed bone reading room with ink header/sidebar; landing carries the giant `NIFE` wordmark. The docs footer stays restrained so the landing keeps the signature closing gesture.
- The active `../nife` checkout stays on `feat/mutable-pattern-bindings`; WP3 and verification build from `git archive main` (0.9.0). Unrelated mutable-binding docs/code remain out of `site/` and out of this plan.
- All hand-authored copy and headings are plain text; upstream Nife Markdown prose is exempt from the em dash check so source coverage remains lossless.
- Release validation remains the existing seven-asset + latest-redirect check; the ZIP SHA-256 sidecar stays a GitHub release artifact described in README, not an eighth download link.

## Follow-up: marketing current-page navigation

- `templates/site_shell.html` and `build.py` render `aria-current="page"` on the matching primary header link for Language, Libraries, Performance and Examples, and on both header Download links on `download.html`; `index.html` carries no `aria-current`.
- `static/css/landing.css` styles active desktop nav links, the active Download CTA on the ink header over its hover state, and active rows in the bone mobile drawer with Cobalt Night lime/blue contrast, focus-ring placement and the existing reduced-motion guard.
- `check.py` asserts the exact `aria-current="page"` count, target hrefs and absence on inactive header links per marketing page. Docs output and the 29-URL sitemap stay byte-identical to the prior committed `site/`.

## Risks and mitigations

- Contract drift between WP1/WP2 templates and WP3-generated markup. Mitigation: fixed placeholder/class lists above, WP3 runs after WP1/WP2, leftover-placeholder failures in `build.py`, and check assertions for key hooks.
- Building from the active Nife feature branch imports unrelated content and fails coverage/rebuild, as the baseline demonstrated. Mitigation: always use the clean `main` archive for regeneration and final checks; never switch or modify `../nife`.
- Font provenance or CSS loading errors. Mitigation: WOFF2 header/family checks, OFL presence, explicit local `<link>` tags, no `@import`, extended CSS/font URL checks in `check_no_external_assets`.
- Drawer/accessibility regressions from off-canvas restyling. Mitigation: preserve `site.js` selectors, `visibility: hidden` when closed, inert markers, focus trap, labels and breakpoint values; verify with keyboard and, if available, headless tests.
- Search/catalog regressions after template changes. Mitigation: preserve all `docs.js`-generated class names and ARIA markers; keep `check_search_index` and catalog filter checks intact.
- Overwriting generated content or losing source coverage while changing curated HTML. Mitigation: keep `parts` Markdown sources and `verify_markdown_coverage`; change only supplementary HTML and metadata in WP3.
- Em dash check false failures from upstream prose. Mitigation: check landing authored copy and docs chrome only; leave generated `.prose` source text verbatim.
- Visual verification unavailable locally. Mitigation: mandatory static/HTTP/source/deterministic/online checks; attempt an isolated headless browser without repo changes; explicitly record any unverified visual states.

## Unresolved blockers

None at planning time. The baseline 45 check failures are explained by the active Nife feature checkout plus uncommitted fonts and are resolved by the clean-archive workflow in WP3. Headless visual verification depends on browser availability, which is currently absent; it is a best-effort check, not a blocker for the structural and release validation gates.

## Implementation outcome (actual)

- **Landing** (`3ec2197`): `templates/landing.html`, `static/css/landing.css`, and new `static/js/landing.js` form a self-contained Cobalt Night landing page (no `base.css`, `site.js`, `theme.js` or `docs.js` dependency; inline SVG sprite). Rooms are ink hero with compile specimens and Linux/Windows `aria-pressed` target switch, bone Why Nife comparison table, cobalt Language code sheets, tangerine interruption, bone Libraries directory, ink editorial Documentation rows, bone-light screenshots, ink Performance table, bone Examples/engine, lime Download band, and ink footer with giant `NIFE` wordmark. Copy has no em dashes; headings are plain text. Interactive specimen cards (source code/copy and artifact target switch) stay still; the AST card and command chip retain the gentle bob. Pointer parallax and bob are disabled for coarse pointers and `prefers-reduced-motion: reduce`.
- **Docs**: `templates/docs_page.html`, `templates/icons.html`, `static/favicon.svg`, `static/css/base.css`, `static/css/docs.css`, and `static/js/{theme,site,docs}.js` implement the ink capsule header/sidebar and bone reading room with local fonts, a docs-only light/dark toggle (light default, persisted `nife-theme`), and the Cobalt search dialog and catalog styling. The docs template omits the old eyebrow, source badges, back-to-top button/link and `toc-top`; the existing `build.py` generated docs-home and catalog class contracts remain unchanged and are styled as editorial rows/plain metadata. Search explicitly closes on Escape and restores focus. (Superseded by the fixed Cobalt Night docs rework below: the theme toggle and `theme.js` are removed.)
- **Integration**: local Familjen Grotesk/IBM Plex Mono WOFF2 files and OFL licenses are copied from `static/fonts/` into `site/assets/fonts/`. `check.py` validates the new landing structure, local fonts/WOFF2/OFL files, docs light default and no-back-to-top chrome, template hygiene, remote asset/em dash rules, and keeps all source coverage, search, release/download and deterministic rebuild checks. `build.py` only replaces an authored em dash in the docs-home callout. `site/` is regenerated from a clean archive of stable Nife `main` (`0.9.0`).

### Verification results

- `python3 build.py --nife-dir /tmp/opencode/nife-0.9.0` regenerated `site/` from a clean archive of stable Nife `main` (`0.9.0`): 1 landing page, 23 docs pages, 237 search entries.
- `python3 check.py --nife-dir /tmp/opencode/nife-0.9.0 --online` passed 9533 checks: `Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
- `python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild` passed 7798 standalone structural checks.
- `node --check` passed for `static/js/{landing,docs,site,theme}.js`.
- Headless Chromium (Playwright, isolated `http://127.0.0.1:8768`) verified landing at 320/390/768/981/1041/1440 widths and docs at 320/390/1440 widths with zero horizontal overflow, loaded local fonts, no console errors and zero external requests. Target switch updates ELF64/PE32+ command and `aria-pressed`; reduced motion disables bob; mobile landing nav and docs drawer open/close with inert/backdrop/focus restoration; docs light/dark toggle persists; search `/` open, Arrow selection, Enter navigation, Escape close and focus restore work; catalog filter and code copy pass.
- Font bundle validation: all five WOFF2 files have `wOF2` magic and both OFL texts contain SIL Open Font License 1.1.

## Follow-up: split pages, real logo, shared syntax, platform downloads and manager promotion

- **Real logo assets**: `static/img/nife-logo-dark.png` and `static/img/nife-logo-light.png` are cropped from the official `../nife/assets/nife-lockup-{dark,light}.png` alpha bounds (dark logo used on the ink header/footer; light available for bone surfaces); `static/favicon.png` is cropped from the real blue n glyph. Synthetic CSS/SVG logo marks were removed from the marketing shell and docs header; docs links now point to the PNG favicon.
- **Shared Nife syntax recognition**: `static/js/syntax.js` now owns the Nife/other tokenizer and highlights every `pre code[class*="language-"]` on all six marketing pages and all docs pages. `static/js/docs.js` keeps search/scrollspy/catalog only. `static/css/pages.css` adds explicit light-sheet (`source-code`) and dark-sheet/ink token palettes, so landing snippets show keyword/type/string/number/comment/operator colors alongside docs.
- **Split marketing pages**: `templates/site_shell.html` provides the shared head, real-logo capsule header, footer and inline icon sprite. Home (`templates/landing.html`) is now short: hero + three-point brief + Installation Manager promo + six-row Explore directory + tangerine CTA. Focused pages: `language.html` (comparison + cobalt code slices), `libraries.html` (directory + sample), `performance.html` (benchmarks/parity/commands), `examples.html` (screenshots + examples/engine), `download.html` (platform panel + all downloads + install options). `build.py` renders all six through one shared shell and writes them at the site root.
- **Platform-aware downloads**: `download.html` includes hidden Linux x64, Windows x64 and Other/macOS panels with an accessible platform selector. `landing.js` detects the browser platform (UA first, platform fallback), selects the matching panel and status text, and lets visitors switch manually. Every Linux package (tarball, AppImage, deb, rpm, Arch), Windows portable ZIP, source tarball and release links live on this page; home has no download URLs.
- **Installation Manager promotion**: promoted in the home hero, a dedicated home manager band (native Linux/Windows app, live releases/component picker, SHA-256 verification, install/update/repair/remove, no bundled builds), both download platform panels, the download install feature panel, the docs header/sidebar and footer links.
- **Checks**: `check.py` validates all six marketing pages, real logo/favicon PNGs in marketing and docs, shared syntax assets/colors, short home separation (sections moved off home, no download URLs on home), download platform markup/JS/manual selector, manager promotion/link counts, all seven exact download links, docs links to split pages, source coverage, deterministic rebuild and online release assets. Temp rebuild passed 10182 checks.

## Follow-up: discovery and sharing metadata

- `build.py` now writes deterministic `site/sitemap.xml` (29 sorted absolute page URLs, with `index.html` canonicalized to `https://dauphindm.github.io/nife-website/`) and `site/robots.txt` (`User-agent: *`, `Allow: /`, absolute `Sitemap:` URL) inside the atomic staging build.
- `templates/site_shell.html` and `templates/docs_page.html` emit canonical, Open Graph and Twitter Card tags from `build.py` metadata values (`CANONICAL_URL`, `OG_*`, `TWITTER_*`), with HTML-attribute-escaped titles/descriptions, `og:type` of `website` for marketing and `article` for docs, and `https://dauphindm.github.io/nife-website/assets/img/screenshots/landscape.png` as the self-contained 800-wide share image.
- `check.py` parses `sitemap.xml` with `xml.etree` and validates exact sorted 29-page coverage, `robots.txt` crawl/sitemap rules, and canonical/OG/Twitter metadata on every marketing and docs page. `<link rel="canonical">` is kept separate from loaded asset links so `check_no_external_assets` still rejects external styles/scripts/fonts/images; deterministic rebuild hashing covers `sitemap.xml` and `robots.txt`.
- README validation, architecture and generator sections updated. Committed `site/` rebuilt from a fresh clean `git archive main` Nife `0.9.0` checkout (`/tmp/opencode/site-nife-0.9.0-kvYAiq`). Verification: `python3 check.py --nife-dir ... --online` passed 10669 checks (source coverage, deterministic rebuild, online release assets); standalone `python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild` passed 8934 checks; `node --check` passed for all five JS files; XML/metadata spot check found 29 unique sorted sitemap URLs and canonical tags on all 29 pages.


## Follow-up: fixed Cobalt Night ink night docs rework

- **Fixed dark shell**: `templates/docs_page.html` no longer sets `data-theme`, loads `theme.js` or renders the sun/moon theme toggle; `static/js/theme.js` is deleted and `site.js` theme state is removed. `meta name="theme-color"` is fixed to `#0e0e11`. `templates/icons.html` drops the unused `i-sun`/`i-moon` symbols. `base.css` drops dead theme palette/icon blocks.
- **Cobalt Night reading room (`static/css/docs.css`)**: fixed ink `#0e0e11` body with subtle cobalt aurora and dot grid, ink-soft sticky sidebar rail with lime active text/background and mono counts, giant regular Familjen page titles (`clamp(2.8rem, 6vw, 5rem)`), bone prose at 17.5px/1.65, light-cobalt underlined links, lime focus/active accents, tangerine editorial markers/quotes, hairline dark tables, quiet hairline `.callout`/`.doc-note` notes with no boxes or left bars, and dark ink mobile drawer. Code blocks are bone-light paper sheets with bone-deep header bars, ink text, readable copy buttons and light-sheet `.tok-*` colors. Search remains a bone paper dialog (24px radius, 44px controls) over a blurred ink backdrop with blue selection and lime highlights.
- **Generated markup (`build.py`)**: docs home now emits `.docs-home` lead, inline `.docs-home-meta` fact line, 17 `.doc-index` rows across `#start-here`/`#go-deeper`, and `.source-list` under `#sources`; the catalog emits `.catalog-intro`, `.catalog-jump` links, `.module-list` of `.module-entry` rows with plain mono dependency/source metadata and `.module-using` copy lines (keeping all `data-*`, group anchors, `using Name;`, descriptions, source links and filter hooks); the performance page emits `.fact-list` rows with every benchmark number; authored callout boxes in page specs become editorial `.doc-note` asides.
- **Checks and docs**: `check.py` asserts fixed dark docs (no `data-theme`, theme toggle or `theme.js`), no legacy badge/chip/card/stat/callout markup, new docs-home/catalog/fact-list markup and paper code token CSS, removes `theme.js` from required repo files, and keeps source coverage, search index, metadata, links, external-asset and deterministic rebuild checks. README updated.
- **Verification**: clean stable Nife `main` archive extracted to `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`).
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 10927 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild` -> `PASS: 9192 checks passed — standalone site checks.`
  - `node --check` passed for `static/js/{docs,landing,site,syntax}.js`.
  - Headless Chromium (Playwright, `http://127.0.0.1:8791`) at 1440/390/320 for docs home, getting-started, catalog and performance: zero horizontal overflow, fixed `#0e0e11` ink body, loaded logo, Familjen 400 giant titles (80px at 1440, 44.8px at 320), 22-26 syntax tokens with paper-sheet token colors, paper code blocks (`rgb(251, 248, 239)` with ink text), lime active sidebar, no console errors or failed requests, no theme toggle/data-theme. All 23 docs pages also checked at 320/390/1440 with zero overflow or errors.
  - Interactions verified: search opens focused, filters (`12 of 41 results for "ownership"`), Arrow selection with `aria-activedescendant`, blue/lime selection, Escape closes and restores trigger focus, 44px controls/24px dialog radius; catalog filter (`1 of 48` for `json`, `0 of 48` + visible empty state for nonsense); code and module-using copy buttons flip to Copied; mobile drawer opens as dark ink sheet with backdrop, inert background, focus on close, Tab trap, Escape close and focus restoration.
  - Screenshots: `/tmp/opencode/docs-rework-{docs-index,docs-getting-started,docs-reference-catalog,docs-performance}-{1440,390,320}.png`, `/tmp/opencode/docs-rework-{code-paper-1440,code-paper-320,getting-started-code-1440,search-dialog-1440,search-dialog-320,mobile-drawer-390}.png`.

## Follow-up: docs review fixes

- Fixed `build_catalog_html` closing `</aside>` → `</div>` for `.catalog-group-head`, so `.module-list` is outside the flex group header and module entries span the full content column.
- Added HTML tag-balance validation to `check.py` (`PageScanner` stack + `check_html_balance`) for every generated page; mismatched, stray or unclosed tags fail.
- Restored per-source GitHub blob links in the docs-home `.source-list` (14 `.source-repo` links alongside the rendered-page links) and asserted the full 14-link repository source set plus the complete 17-row `doc-index` href set in `check.py`, including `docs/packaging.html`, `docs/testing.html`, `docs/neat.html` and `docs/shaders.html`.
- Scoped `.prose .module-entry > p:not(.module-meta)` so module metadata uses `0.69rem/1.55` mono with `2px` top margin; fixed `.tok-com` to `rgba(14, 14, 17, 0.68)` (6.58:1 on `#fbf8ef`) and `.sidebar-label` to `--doc-muted` (7.57:1 on `#1a1b22`).
- Removed dead `data-theme="dark"` from `templates/site_shell.html`; `check.py` now asserts `lang="en"` + version on marketing pages and rejects `data-theme=` in marketing output and templates.
- Verification: `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries. `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 11014 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.` Standalone `python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild` -> `PASS: 9279 checks passed — standalone site checks.` `node --check` passed for all four JS files. Headless Chromium at 1440 verified catalog module list outside header, entry width `690.58px`, meta `11.04px/17.11px` with `2px` margin-top, zero overflow, and all 23 docs pages at 320/390/1440 with zero overflow/errors; composited contrasts `tok-com` 6.58:1 and `.sidebar-label` 7.57:1. Updated screenshots: `/tmp/opencode/docs-rework-catalog-fixed-1440.png`, `/tmp/opencode/docs-rework-catalog-modules-fixed-1440.png`, `/tmp/opencode/docs-rework-home-fixed-1440.png`, `/tmp/opencode/docs-rework-home-sources-fixed-1440.png`.

## Follow-up: accessible copy-action feedback

Goal: every marketing and docs copy action reports success or failure visibly and to assistive technology, restores focus/selection after fallback copying, and handles rapid clicks without stale timers or announcements.

- Templates: add a persistent `role="status" aria-live="polite"` `.copy-status` live region to `templates/site_shell.html` and `templates/docs_page.html`; add an alert icon symbol and error icon to all marketing copy buttons and generated docs copy buttons (code blocks and catalog `using` rows).
- Scripts: `landing.js` and `site.js` share the same state behaviour: mutually exclusive `is-copied`/`is-copy-error` classes, visible `Copied`/`Failed` labels for text buttons, matching `aria-label` updates, status-region announcements, per-button timer cleanup, stale-result guards, and fallback `execCommand("copy")` that focuses and restores the trigger plus text selection.
- CSS: `.copy-status` visually hidden utility in `base.css`, `landing.css` and `docs.css`; success/error states with AA contrast (lime on ink, blue on paper, tangerine error on ink, dark red `#a3260a` error on paper/bone/lime), error icon instead of success check, icon-only catalog buttons keep fixed 30px geometry and show an error icon/colour.
- Checks: static assertions for status-region hooks on marketing + docs templates/pages, error icon and `copy-label` markup, catalog button accessible labels, success/error CSS coverage, JS error-state/status/fallback hooks, and absence of direct `is-copied` class adds.
- Verification: rebuild `site/` from `/tmp/opencode/nife-stable` (VERSION `0.9.0`), run `python3 check.py --nife-dir /tmp/opencode/nife-stable --online`, standalone `--no-rebuild`, `node --check` on all site JS, and a headless Chromium/Playwright copy matrix on `index.html`, `download.html`, `docs/getting-started.html` and `docs/reference/catalog.html`, saving screenshots/report under `/tmp/opencode/copy-feedback-*`.

### Implementation outcome

- Marketing (`templates/site_shell.html`, `templates/landing.html`, `templates/pages/*.html`, `static/js/landing.js`, `static/css/landing.css`) and docs (`templates/docs_page.html`, `templates/icons.html`, `build.py`, `static/js/site.js`, `static/css/{base,docs}.css`) now share the same copy feedback contract: persistent `.copy-status` `role="status" aria-live="polite" aria-atomic="true"` region, `copy-label`/`aria-label`/`data-copy-state` updates, mutually exclusive `.is-copied`/`.is-copy-error` classes, new alert icon, per-button timer and click-id guards, status-region timer cleanup, and fallback `execCommand("copy")` with trigger focus and text selection restoration.
- Existing contrast gaps fixed while validating states: download install command buttons on the bone-light room were light-on-light (now ink/blue/dark-red), and docs paper code-button hover background was overriding state colors (state rules now reset background to transparent). All tested copy states meet 4.5:1 computed contrast.
- `check.py` adds `check_copy_feedback`: status-region hooks on both templates and every generated page, `copy-label`/icon/error markup on every copy button, all 48 catalog `Copy using ... directive` labels, CSS success/error/live-region/reduced-motion hooks, JS status/error/label/fallback hooks, and rejection of direct `is-copied` class adds outside the state mapping.
- `site/` regenerated from the clean `/tmp/opencode/nife-stable` Nife `0.9.0` archive; `sitemap.xml`, `robots.txt` and `assets/search-index.json` are unchanged, and docs prose content is unchanged apart from copy-button markup, sprite symbol, live region and JS/CSS assets.

### Verification results

- `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
- `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12122 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
- `python3 check.py --nife-dir /tmp/opencode/no-such-nife --no-rebuild` -> `PASS: 10387 checks passed — standalone site checks.`
- `node --check` passed for `static/js/{docs,landing,site,syntax}.js` and `site/assets/js/{docs,landing,site,syntax}.js`.
- Headless Chromium/Playwright (stubbed Clipboard API and `document.execCommand`, local ephemeral HTTP server, stopped after run) passed 417 assertions across 18 page sessions on `index.html`, `download.html`, `docs/getting-started.html` and `docs/reference/catalog.html`: clipboard text, success/failure status text and AX exposure (status role, polite live, atomic), failure never applying `.is-copied` or showing the check icon, visible alert icon and 30x30 geometry on icon-only catalog buttons, label/aria/state reset after timeout, stale promise and stale timer rapid-click cases, fallback focus and selection restoration, reduced-motion copy transition disabled, zero console/page errors, zero external or failed requests. Contrasts: marketing index 4.72 success / 5.63 error, download 5.84 / 6.97, docs getting-started 4.72 / 5.63, catalog 15.99 / 6.10.
- Report: `/tmp/opencode/copy-feedback-report.json`; screenshots: `/tmp/opencode/copy-feedback-{marketing-index,marketing-download,docs-getting-started,docs-catalog}-{success,error,fallback}.png` plus `/tmp/opencode/copy-feedback-docs-catalog-no-clipboard.png`; log `/tmp/opencode/copy-feedback-playwright.log`.

### Cross-button copy race fix

- `landing.js` and `site.js` now advance a page-wide `copyOperation` token on every copy click. Superseded operations check it before fallback copying, focus/selection restoration, state/label changes, and status announcements, so a delayed rejection from button A after button B succeeds cannot overwrite B's clipboard text, steal focus back to A, mark A, or announce A last. Per-button `stateId` guards timeout cleanup so an old reset timer cannot clobber newer state; cross-button timers still reset only their own button.
- `check.py` asserts the page-wide operation token increment and stale-operation guards in both scripts.
- Playwright adds two-button race coverage for marketing (`download.html` Homebrew/Scoop) and docs (`docs/reference/catalog.html` first two catalog buttons): delayed rejection A + B success, asserting clipboard remains B, focus stays B, A stays neutral, only B is announced, no fallback textarea remains, and A's timeout cleanup does not clobber B. Full run: 579 checks passed, 20 page sessions, report/log/screenshots refreshed.
- Verification: rebuild from `/tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries; `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12126 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`; standalone `--no-rebuild` -> `PASS: 10391 checks passed — standalone site checks.`; `node --check` passed for all static and site JS.

## Follow-up: docs anchor landing offset and TOC scrollspy

- **Single anchor landing offset**: removed the duplicate `scroll-margin-top` on `.prose h2` through `.prose h6` and `.prose .catalog-group` in `static/css/docs.css`. Docs headings, catalog group anchors, heading permalinks and deep links now use only the global `html { scroll-padding-top: calc(var(--header-space) + 26px) }` in `static/css/base.css` (104px desktop/768px+, 96px at 760px and below; 26px clear below the 78px/70px fixed header bottom). No docs `scroll-margin-top` remains.
- **Scrollspy (`static/js/docs.js`)**: threshold now uses the computed `scrollPaddingTop`; active state is applied only inside the visible desktop or mobile TOC (one `.is-active` plus `aria-current="location"` document-wide, including the mobile TOC when its `<details>` is closed), with click/hash/load/pageshow/hashchange handling, resize container switching, and a true-maximum bottom fallback guarded by `scrollHeight - innerHeight > 1` and `scrollY >= maxScroll - 1`. Initial hash targets land instantly before smooth scrolling can be disrupted by lazy images. Search, catalog filter, copy and drawer code are untouched.
- **Checks**: `check_docs_ux` asserts the global `scroll-padding-top`, no docs `scroll-margin-top`, and scrollspy tokens (`scrollPaddingTop`, `scrollHeight`, `atScrollEnd`, `aria-current`, `"location"`) in the generated docs JS. `site/` was rebuilt from `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`); only `site/assets/css/docs.css` and `site/assets/js/docs.js` changed, leaving docs HTML, `sitemap.xml`, `robots.txt` and `assets/search-index.json` byte-identical.
- **Verification**:
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12134 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` -> `PASS: 10399 checks passed — standalone site checks.`
  - `node --check static/js/{docs,site,landing,syntax}.js` and `node --check site/assets/js/docs.js` passed.
  - `node /tmp/opencode/toc-test.cjs` over local HTTP `127.0.0.1:8793` -> `PASS: 3987 checks passed`: clicked every TOC link on getting-started, catalog, examples, testing, language/rules and packaging at 1440x900 and 390x844 (target clearance below header, clicked link sole active + `aria-current="location"`, previous loses both); verified deep links `catalog.html#catalog-source`, `examples.html#building-one-directly`, `testing.html#vulkan-check`; scrolled all 23 docs pages to true max at both viewports (final TOC item active, sole `aria-current="location"`); verified no bottom fallback before true max, on non-scrollable tall viewports (1440x8000 and 390x12000) or at top; checked heading permalinks and all 10 catalog jump links at 320/390/768/1280; exercised smooth scrolling, smooth deep links and resize across the 1180px TOC breakpoint; zero console errors or horizontal overflow. Report at `/tmp/opencode/toc-report.json`; screenshots `/tmp/opencode/toc-{1440-catalog,390-getting-started,catalog-deeplink,390-catalog-bottom,320-permalink,768-permalink}.png`; local server stopped.

### Follow-up: catalog-filter scrollspy and modified-click guards

- `static/js/docs.js` now skips scrollspy targets with no layout box (`getClientRects().length === 0`), so groups hidden by the catalog filter never become active; `filterCatalog` requests a scrollspy refresh after toggling groups, and the true-max bottom fallback scans backward for the last visible target. Modified clicks (`metaKey`, `ctrlKey`, `shiftKey`, `altKey`), non-primary buttons and `defaultPrevented` clicks return before `applyActive`, while normal primary clicks still update immediately.
- `check.py` adds static token checks for layout-box filtering and click guards, plus a regex assertion that `filterCatalog` refreshes the scrollspy. `site/assets/js/docs.js` was regenerated from `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`); no other output changed.
- Verification:
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12142 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` -> `PASS: 10407 checks passed — standalone site checks.`
  - `node --check static/js/docs.js`, `node --check site/assets/js/docs.js` and the other site JS checks passed.
  - `node /tmp/opencode/toc-test.cjs` -> `PASS: 4085 checks passed`, adding catalog filtering cases at 1440x900 and 390x844 (filtered query highlights the visible group, hidden group links remain in DOM but never active/aria-current, unmatched filter highlights visible `#catalog-source`, filtered scrollable page bottom fallback highlights last visible target, synthetic hidden last target falls back to previous visible group) and modified-click cases (Ctrl/Meta/Shift/Alt/non-primary/defaultPrevented leave active link, aria-current, hash and scroll unchanged; subsequent normal click still activates target). Screenshots added `/tmp/opencode/toc-catalog-filtered.png`; existing report `/tmp/opencode/toc-report.json` updated; local server stopped.

## Follow-up: sticky desktop docs TOC

- **Root cause**: `.docs-layout` uses `align-items: start`, so the `.docs-toc` grid item was only as tall as its own outline (112px on getting-started, zero sticky travel for `.toc-sticky`). The outline scrolled away immediately; a tall outline on `docs/language/rules.html` was also pushed above its top offset at page end by the `.docs-layout` bottom constraint.
- **Measured clearance (`static/css/docs.css`, `static/js/docs.js`)**: `.docs-toc { align-self: stretch; }` stretches the outline column to the article height. `.toc-sticky` pins at `calc(var(--header-space) + 22px)` with `max-height: calc(100vh - var(--header-space) - 22px - var(--toc-footer-clearance, 164px))` and `overflow-y: auto`. `docs.js` measures the actual footer band (`footerRect.height` + footer gap + `.docs-main`/`.docs-shell` bottom padding) into `--toc-footer-clearance` on load, resize, pageshow, `ResizeObserver` on `.docs-footer`, and `document.fonts.ready`, so wrapped footers (including 15px classic scrollbars at 1217-1231px viewport widths) and larger root fonts stay pinned at 100px through page end without hardcoded width/font reserves.
- **Short heights**: `@media (max-width: 1180px), (max-height: 520px)` hides `.docs-toc`, collapses `.docs-layout` to `minmax(0, 1fr)` and shows `.toc-mobile`; `docs.js` already picks the mobile TOC from computed display, so scrollspy switches with it. No desktop outline can clamp to an unusable height.
- **Checks (`check.py`)**: `check_docs_ux` strips CSS comments and anchors the declarations: `.docs-toc` `align-self: stretch`; `.toc-sticky` `position: sticky`, `top: calc(var(--header-space) + 22px)`, `max-height` using `100vh`/`--header-space`/`var(--toc-footer-clearance, <fallback>)`, `overflow-y: auto`; the narrow/short media query must exist with a threshold >=300px and collapse the grid/hide desktop/show mobile TOC; `docs.js` must measure `.docs-footer.getBoundingClientRect()` into `--toc-footer-clearance` with `ResizeObserver`/font refresh. README updated.
- **Output**: `site/` rebuilt from `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`); only `site/assets/css/docs.css` and `site/assets/js/docs.js` changed. HTML, `sitemap.xml`, `robots.txt` and `assets/search-index.json` are byte-identical.
- **Verification**:
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12156 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` -> `PASS: 10421 checks passed — standalone site checks.`
  - `node --check` passed for `static/js/{docs,site,landing,syntax}.js` and `site/assets/js/{docs,site,landing,syntax}.js`.
  - `node /tmp/opencode/toc-sticky-playwright.cjs` -> `PASS: 3565 checks passed`:
    - All 23 docs pages at 1440x900 and 1280x800, scroll to 25/50/75/100%: `.toc-sticky` top 99.5-100px, inside viewport below header, no overlap with `main.docs-content`/`.docs-footer`, footer clearance matches measured band, no horizontal overflow, zero console errors, scrollspy matches expected heading and updates top-to-end, TOC clicks land below header at 104px (bottom-clamped links stay below header).
    - Root font scaling 20/24/32px at 1440x900: all 23 pages at page end and rules at 25/50/75/100% keep top 99.5-99.9px with measured clearances 196.91/205.09/254.20px, no overlap/overflow/errors.
    - Classic scrollbars (`ignoreDefaultArgs: ['--hide-scrollbars']`, 15px): all 23 pages at 1225x900 (footer wraps 88.72px) and boundary widths 1217/1231/1232; top 99.5-100px, clearance matches footer; 1217-1231 wrap and 1232 single-line.
    - Short heights: 1440x600 and 1440x521 keep sticky TOC (max-height 336.64/257.64px, top 99.8px at end); 1440/1280x520/300/263 hide `.docs-toc`, use one column and mobile TOC, activate mobile scrollspy and land clicked mobile links below header. Changing the clearance variable leaves document/footer/main geometry unchanged and only resizes the sticky TOC; resize restores measured clearance.
    - Existing breakpoint/mobile checks still pass: 1180x900 and 1040x800 hide `.docs-toc`, mobile details TOC opens, 1040 drawer open/Escape close, 1180 desktop sidebar; 390x844 mobile details, anchor at 96px, drawer unchanged; rules internal scroll (1504px content) and lower links click; zero console errors throughout.
  - Report `/tmp/opencode/toc-sticky-report.json`; log `/tmp/opencode/toc-sticky-playwright.log`; screenshots `/tmp/opencode/toc-sticky-{1440,1280}-{getting-started,rules,rules-bottom}.png`, `/tmp/opencode/toc-sticky-{1180,1040}-getting-started.png`, `/tmp/opencode/toc-sticky-390-getting-started-{details,drawer}.png`, `/tmp/opencode/toc-sticky-font32-rules.png`, `/tmp/opencode/toc-sticky-classic-1225-rules-bottom.png`, `/tmp/opencode/toc-sticky-short-300-rules-details.png`; local server stopped.

## Follow-up: active TOC link reveal inside sticky outline

- **Behavior (`static/js/docs.js`)**: `applyActive()` now tracks the active link for the newly applied id/root and calls `revealTocLink()` for the displayed desktop `.toc-sticky`. It measures the active link against the sticky viewport, moves in the nearest direction, keeps an 8px top/bottom margin, clamps `scrollTop` to `[0, scrollHeight - clientHeight]`, and writes only `.toc-sticky.scrollTop`; it never uses `scrollIntoView` or window scrolling for the reveal. Non-overflowing outlines, links/targets without layout boxes (hidden mobile TOC, filtered hidden catalog groups) and unchanged active id/root (early return) are skipped, so manual TOC scrolling is not fought.
- **Layout refresh**: `updateTocClearance()` requests a scrollspy refresh after writing `--toc-footer-clearance`, so resize reflow and footer measurements re-evaluate the active id and trigger reveal when they settle.
- **Checks (`check.py`)**: `check_docs_ux` asserts `.toc-sticky` reveal logic that assigns `.scrollTop`.
- **Docs**: README updated with the internal reveal behavior and scrollspy refresh.
- **Output**: `site/` rebuilt from `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`); only `site/assets/js/docs.js` changed. HTML, `sitemap.xml`, `robots.txt` and `assets/search-index.json` are byte-identical to `e960207`.
- **Verification**:
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12157 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` -> `PASS: 10422 checks passed — standalone site checks.`
  - `node --check` passed for `static/js/{docs,site,landing,syntax}.js` and `site/assets/js/{docs,site,landing,syntax}.js`.
  - `node /tmp/opencode/toc-reveal-playwright.cjs` -> `PASS: 2025 checks passed`:
    - Rules at 1440x900, 1280x800 and 1440x600, scroll 0/25/50/75/100%: active link rect inside `.toc-sticky`, sole `aria-current="location"`, `scrollTop` rises with scroll, bottom clamps to `maxTocScroll`, upper jump uses nearest 8px top reveal, target `window.scrollY` unchanged by reveal; 100%->50% jump and manual TOC scroll with unchanged active id verified.
    - All 23 docs pages at true max at 1440x900 and 1280x800: final active link visible inside the sticky TOC with sole `aria-current="location"`; overflowing TOCs clamp to max scroll (1 page at 1440x900, 3 pages at 1280x800) and non-overflowing TOCs keep `scrollTop` 0 (22 and 20 pages).
    - Rules root font sizes 20/24/32px at 1440x900: active link stays visible through all scroll fractions with 8px padding when non-clamped; 32px page also verified after deep-link/hashchange.
    - Deep links and hashchange at 1440x900, 1280x800, 1440x600 and root font 32px, plus DOM and real TOC clicks on lower links: #unsafe-code and #borrows-and-pending-arguments activate, land at header offset or bottom clamp, and reveal the link inside the TOC; smooth-scroll (`prefers-reduced-motion: no-preference`) click also reveals.
    - Catalog at 1440x900 (non-overflowing): initial, `vulkan`, `json`, unmatched, `image`, bottom fallback to `#catalog-source` and hidden-last-target fallback to `#group-media` keep hidden links inactive and `scrollTop` 0. Catalog at 1440x600/font32px (overflowing): filter reveal moves `scrollTop` to the visible group, hashchange to filtered hidden `#group-core` does not reveal the hidden target (snapshot active, unchanged `scrollTop`), scrollspy restores visible `#group-graphics`, and bottom fallback moves to `#catalog-source` at max TOC scroll.
    - Resize 390x844 -> 1440x900 at 75% scroll: mobile outline keeps `scrollTop` 0 and nav scroll untouched; desktop outline shows, active matches scrollspy, and overflowing TOC reveals it (scrollTop 843/867); resize back restores sole mobile active and nav scroll 0.
    - Mobile 390x844 rules and getting-started at bottom: desktop outline hidden, mobile TOC sole active, mobile nav `scrollTop` 0, details open/click works, no overflow; zero console/page/request errors throughout.
  - Report `/tmp/opencode/toc-reveal-report.json`; log `/tmp/opencode/toc-reveal-playwright.log`; screenshots `/tmp/opencode/toc-reveal-rules-1440x900-{top,50,bottom}.png`, `/tmp/opencode/toc-reveal-rules-1280x800-bottom.png`, `/tmp/opencode/toc-reveal-rules-1440x600-bottom.png`, `/tmp/opencode/toc-reveal-rules-font32-bottom.png`, `/tmp/opencode/toc-reveal-deeplink-rules-1440x900.png`, `/tmp/opencode/toc-reveal-catalog-filtered-1440x900.png`, `/tmp/opencode/toc-reveal-catalog-overflow-bottom-1440x600.png`, `/tmp/opencode/toc-reveal-resize-{390,1440}-rules.png`, `/tmp/opencode/toc-reveal-mobile-390x844-rules-bottom.png`; local server stopped.

### Follow-up: re-reveal on shrink-only, footer-clearance and font reflow

- **Bug**: `updateTocClearance()` only requested a scrollspy refresh; `applyActive()` early-returns when the active id/root is unchanged, so shrink-only resize, footer-wrap clearance growth and runtime root-font reflow could leave the active desktop link clipped outside `.toc-sticky` even though the active id was current.
- **Fix (`static/js/docs.js`)**: added `revealActiveTocLink()`, scoped to `activeRoot === docsToc`, which finds the current active link in `.toc-sticky` and calls `revealTocLink()`. `updateTocClearance()` sets `tocRevealPending = true` after writing `--toc-footer-clearance`; `updateScrollState()` runs on the next animation frame after layout, then re-reveals the current desktop active link when pending. Ordinary window scrolling leaves `tocRevealPending` false and still hits the `applyActive()` early return, so manual TOC scroll is not snapped back while active id/root is unchanged; mobile roots never trigger desktop reveal.
- **Checks (`check.py`)**: added `js_function_body()` and anchored assertions: `revealTocLink` body must assign `tocSticky.scrollTop` (`=(?!=)`), `applyActive` must invoke `revealTocLink`, `revealActiveTocLink` must scope to `docsToc` and invoke `revealTocLink`, `updateTocClearance` must set `tocRevealPending` after measuring clearance, `updateScrollState` must invoke `revealActiveTocLink` when pending, and the resize handler must call `requestTocClearanceUpdate()`.
- **Output**: site rebuilt from `/tmp/opencode/nife-stable` (`VERSION` `0.9.0`); only `site/assets/js/docs.js` changed; HTML, `sitemap.xml`, `robots.txt` and `assets/search-index.json` remain byte-identical to `e960207`.
- **Verification**:
  - `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 6 marketing pages, 23 docs pages, 237 search entries.
  - `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` -> `PASS: 12162 checks passed — Nife 0.9.0 source coverage; deterministic rebuild; GitHub release v0.9.0 assets verified online.`
  - `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` -> `PASS: 10427 checks passed — standalone site checks.`
  - `node --check` passed for `static/js/{docs,site,landing,syntax}.js` and `site/assets/js/{docs,site,landing,syntax}.js`.
  - `node /tmp/opencode/toc-reveal-playwright.cjs` -> `PASS: 2305 checks passed` including new reflow regression:
    - Shrink/grow 1440x900 <-> 1440x820 at 50% and 75%: active id unchanged, `scrollTop` 195->275 and 591->671 on shrink, active inside with 7.72/8.22px bottom padding, `window.scrollY` unchanged, grow stays visible.
    - Classic-scrollbar width wrap 1260x900 -> 1231x900 at 50%: footer height 63.36->88.72, clearance 162.36->186.27, TOC scrollTop 194->220, active link visible with 9.81px bottom padding; growing back keeps active visible.
    - Runtime root font 16px->20px at 50%/75%: active id unchanged, clearance 163.36->196.91, footer 63.36->96.91, TOC scrollTop 195->501 / 591->1058, active inside with 7.52/7.95px bottom padding, `window.scrollY` unchanged.
    - Footer ResizeObserver clearance change (`min-height: 200px`): clearance 163.36->300, sticky height 636.63->500, TOC scrollTop 195->332, active without id change visible with 8.09px padding; restore returns geometry and keeps active visible.
    - Manual TOC scroll set to 0 at 50% persists after a 5px ordinary window scroll with unchanged active id; scrolling to 75% changes active id and reveals it (scrollTop 591).
    - Mobile 390x844 -> 390x760 and 20px root font: mobile active stays sole, mobile nav scrollTop 0, hidden desktop `.toc-sticky` scrollTop 0, no horizontal overflow or console/page/request errors.
  - Report `/tmp/opencode/toc-reveal-report.json` updated with `reflow` section; log `/tmp/opencode/toc-reveal-playwright.log` updated; local server stopped.
