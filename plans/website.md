# Nife website (standalone repository)

## Goal

Deliver the Nife landing page and full documentation website as a standalone repository at `/home/snobbledev/src/nife-website` on `main`, with no dependence on git worktrees or files inside the Nife repository.

The repository commits the complete deployable output in `site/`. Regeneration reads a Nife checkout via `--nife-dir` (default `../nife`); the site remains servable and deployable while `../nife` is absent.

## Repository layout

- `build.py`: stdlib-only static site generator.
- `check.py`: standalone/source-aware validator plus deterministic rebuild check.
- `templates/`: landing page, docs shell and inline SVG icons.
- `static/`: CSS (dark/light tokens, landing, docs), JS (theme, site chrome, docs tooling), favicon.
- `site/`: committed deployable output (landing, 23 docs pages, assets, search index).
- `.github/workflows/pages.yml`: GitHub Pages workflow; checks out `DauphinDM/nife` (`development`) into `nife-src`, regenerates, validates, uploads `site/`, deploys.
- `README.md`: preview, rebuild, validation, architecture, content sources and Pages setup.

## Findings

- Nife's sibling checkout at `../nife` was prepared as `0.8.4` during implementation. The build derives version, release asset names and links from `VERSION`/`README.md`, so the committed site targets `0.8.4`. No version strings are hard-coded in landing HTML templates except via build placeholders.
- Repository sources used: `VERSION`, `README.md`, `lib/README.md`, `lib/catalog.json`, `examples/README.md`, `engine/README.md`, `packaging/README.md`, `packaging/linux/README.md`, `packaging/windows/README.md`, `tests/README.md`, `src/README.md`, `CHANGELOG.md`, `RELEASE_GUIDE.md`, `tools/neat/README.md`, `shaders/README.md`, lockup PNGs and four screenshots.
- `lib/README.md` mixes built-ins, long implementation-level rules, module API sections and ABI/output references. It is split across four docs pages with every section preserved; language-rule bullets become anchored `h3` sections.
- Nife README begins with raw HTML logo/badges/screenshot table; those are replaced by the site's header and screenshot gallery so generated docs contain no remote badge images.

## Work packages (single cohesive owner)

One implementer owns the coupled generator/templates/styles/validation package. Independent read-only verification is performed by the generator's checks, Playwright browser checks and HTTP smoke checks.

## Implementation notes

- **Markdown converter**: headings with unique IDs and permalinks, fenced code blocks with copy buttons, inline code, links/images, emphasis/strikethrough, nested lists, blockquotes, tables with alignment and safe code-span pipe handling, horizontal rules, sanitized allow-list HTML passthrough.
- **Link resolution**: repo-relative doc links and assets rewrite to site paths; split lib anchors resolve to owner pages; unmapped repo files point at GitHub `development`; missing anchors drop safely; all links/fragments validated.
- **Landing page**: dark default + persistent light theme; hero using the real Nife lockup; verified snippets extracted from README/lib README at build time; docs discovery section with 9 cards near top; Download section with version-derived Linux/Windows/source links, Installation Manager, nife-packages, Homebrew/Scoop/Nix, caveats; Why Nife pipeline; language slices; 10 library groups; screenshot gallery; exact performance + Pass 73 Rust parity numbers; engine/examples; ecosystem footer.
- **Docs UX**: sticky grouped sidebar with mobile drawer; breadcrumbs; page header/source badges; collapsible mobile TOC and desktop sticky TOC with scrollspy; prev/next; back-to-top; dark/light toggle; copy buttons; local syntax tokenizer for Nife plus common languages; client-side full-text search over local JSON with `/` and `Ctrl/Cmd+K`; filterable catalog; no CDN/fonts/external runtime dependencies.
- **Validation**: landing/download/docs/catalog checks, full source unit coverage, all 10 groups/48 modules, internal href/src/fragment and unique-ID checks, search index/ARIA shape, no external assets/inline scripts, temporary-output deterministic rebuild digest.
- **CI**: Pages workflow checks out stable Nife `main` into `nife-src`, runs `python3 build.py --nife-dir ...`, runs `python3 check.py --nife-dir ... --online`, configures/uploads `site/`, and deploys. Permissions and `pages` concurrency group included.

## Review fixes

1. **Stable release provenance**: Pages workflow pinned to Nife `main`; pages carry `data-nife-version` + `<meta name="nife-version">`; build log prints the exact `VERSION` path; `check.py --online` validates published tag, draft/prerelease flags, expected asset URLs/`HEAD` responses and `releases/latest` redirect. Landing release download/tag sets are checked for exact version consistency offline.
2. **Atomic output**: `build.py` renders/copies into a temp staging directory beside the target and swaps only after success; failure preserves existing `site/`; `--output` added for temp/test builds.
3. **Reference definitions**: Markdown reference definitions are parsed into a definition map, resolved for `[text][label]`/`[label][]` links, and stripped from visible output; long links wrap. Fixed list-item continuation handling for code spans wrapped across lines (Nife `Base * 2 + 1` bullet).
4. **Mobile list overflow**: Prose lists use `grid-template-columns: minmax(0, 1fr)`, list items/code/table wrappers are constrained, and inline content/URLs wrap. Verified no horizontal overflow at 390px across landing + all 23 docs pages.
5. **Drawer breakpoint alignment**: Templates declare `data-nav-breakpoint` (`981` landing, `1041` docs); `site.js` reads it for desktop media query auto-close.
6. **Drawer focus/inert**: Mobile nav stores trigger, marks `[data-nav-inert]` background (and docs toggle) inert, moves focus to drawer close/first link, traps Tab/Shift+Tab, closes on Escape/backdrop and restores focus. Verified with Playwright on landing and docs.
7. **Search ARIA**: Search input is `role=combobox` with `aria-expanded`/`aria-activedescendant`; results list is `role=listbox` with `li role=option` + `aria-selected`; options contain no nested links; empty state is outside the listbox.
8. **ArrowUp selection**: `moveSelection` selects last result on first ArrowUp, wraps at both ends, updates `aria-activedescendant`/`aria-selected`; Enter/click navigate and close the dialog.
9. **Landing search hint**: Removed dead `/` shortcut claim on landing; hint now links to docs home where search lives.
10. **Non-mutating rebuild check**: `check.py` builds into a temp `--output` directory, compares manifests/digests to committed `site/`, asserts committed site unchanged and reports drifted files.
11. **External release validation**: `--online` uses GitHub API + asset `HEAD` checks + latest redirect; `--site` allows validating alternate output. Missing/unreleased tags fail clearly (current `0.8.4` pending release fails as expected; published `v0.8.3` passed 40 online checks).
12. **Stronger content coverage**: independent unit extractor checks every paragraph/list block, table cell, fenced code block and image alt text against rendered article text; heading + full rule body coverage; visible reference definitions and unconsumed Markdown link syntax rejected.

## Acceptance checks

- `python3 build.py` succeeds against `../nife`; atomic staging leaves no temp directories.
- `python3 check.py` passes (full coverage, links, search/ARIA, temp-output deterministic rebuild).
- `python3 check.py --nife-dir <missing>` passes standalone structural checks with source checks skipped.
- `python3 build.py --nife-dir <broken>` fails cleanly without modifying `site/` (tested with missing screenshots).
- Local HTTP server returns 200 for landing, docs pages, CSS, JS, search index, screenshots and lockups.
- Headless Playwright checks: zero console/page errors, theme persistence, search combobox/listbox ARIA + ArrowUp-last + Enter/click navigation, catalog filtering, landing/docs focus trap/inert/focus restore, 1000px landing breakpoint auto-close, 390px overflow sweep across 24 pages, syntax highlighting.

## Assumptions and notes

- Committed output follows the current sibling `../nife` source (`0.8.4` at build time; release pending). Nife `main` also moved to `0.8.4` during this work before the release was published. The workflow builds stable `main` and requires the release to be published (`--online`) before deploying; conductor rebuilds after `0.8.4` is released.
- Arc Nife URL is `https://github.com/DauphinDM/arc-nife` (verified live).
- Full reference pages intentionally overlap with curated guides; every repository Markdown listed above is represented.
- No push or PR is performed.
