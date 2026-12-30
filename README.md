# Nife Website

Standalone static website for Nife: a marketing landing page and a full documentation site generated from the Nife repository's real Markdown, library catalog and screenshots.

This repository is self-contained. The complete deployable output is committed under `site/`, so it can be served or deployed without a Nife checkout. Regenerating docs is optional and reads Nife sources from `--nife-dir` (default `../nife`).

## Preview

Serve the committed output with any static file server:

```sh
python3 -m http.server -d site 8000
```

Open `http://localhost:8000/` for the landing page and `http://localhost:8000/docs/` for the docs home.

No external CDN, fonts, scripts or services are used. Search runs client-side against `site/assets/search-index.json`.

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

The generated site targets the version read from `<nife-dir>/VERSION`; release links and download filenames follow that value, and every generated page records it in `data-nife-version` and `<meta name="nife-version">` (the build log prints the exact `VERSION` path). The committed `site/` currently reflects the sibling `../nife` checkout (`0.8.4`, release pending). The GitHub Pages workflow checks out stable Nife `main`, so it only deploys a published stable release; after Nife publishes a release, update `main` and rebuild from that stable checkout.

## Validate

```sh
python3 check.py
```

`check.py` validates the committed `site/` and, when a Nife source checkout is available, checks source coverage and a byte-identical rebuild:

- landing structure, docs discovery card targets, version provenance (`data-nife-version`/meta/banner), exact download links derived from `VERSION` (and no stray release tag/download URLs for another version), search-hint and navigation accessibility markers, ecosystem/package-manager links, verified Nife snippets, screenshots, library groups and performance/parity numbers
- all 23 docs pages, required UX elements, breadcrumb/sidebar/TOC/prev-next state, theme and mobile controls, search combobox/listbox ARIA attributes and drawer inert/focus markers
- every internal `href`/`src` and fragment, unique IDs, no root-absolute URLs
- full source coverage: every heading, paragraph/list block, table cell, fenced code block and image alt text from the README files, `lib/README.md`, examples, engine, packaging, tests, compiler, changelog, Neat and shader docs must appear in the rendered page text; visible unconsumed Markdown reference definitions/link syntax are rejected
- all 10 library groups and 48 modules in the catalog, catalog cards and landing page
- search index JSON shape, fragments, page coverage and script wiring
- no external scripts/styles/images/CDNs, no inline scripts, no remote CSS URLs/imports
- deterministic rebuild: builds to a temporary `--output` directory, compares file hashes against committed `site/`, and never mutates the committed site

Options:

```sh
python3 check.py --nife-dir /path/to/nife   # explicit Nife source
python3 check.py --site /tmp/nife-site      # validate a different generated output
python3 check.py --no-rebuild               # skip deterministic rebuild
python3 check.py --require-source           # fail instead of skipping when ../nife is absent
python3 check.py --online                   # validate GitHub release + download assets
```

Without a sibling Nife checkout, the structural/link/search/landing checks still run and the source-coverage and rebuild checks are skipped with a note.

`--online` uses the GitHub API (`GITHUB_TOKEN`/`GH_TOKEN` honored when set) to verify that the landing version is a published, non-draft, non-prerelease GitHub release, that all eight expected download assets exist with matching URLs and respond to `HEAD`, and that `releases/latest` redirects to that exact tag. Missing or unreleased tags fail with a clear error. The committed site is currently built from the pending `0.8.4` checkout, so local `--online` will fail until `v0.8.4` is published and Nife `main` is updated; the Pages workflow builds stable Nife `main` and runs `--online` before deploying.

## Architecture

```text
build.py                  stdlib-only static site generator
check.py                  validation and deterministic rebuild check
templates/landing.html    landing page template with {{PLACEHOLDERS}}
templates/docs_page.html  docs page shell: header, sidebar, TOC, search, pagination
templates/icons.html      inline SVG icon sprite and Nife mark
static/css/base.css       design tokens, dark/light themes, shared chrome, code blocks
static/css/landing.css    landing sections and responsive layout
static/css/docs.css       docs reader layout, catalog, search dialog, mobile sidebar
static/js/theme.js        early theme restore before first paint (dark default)
static/js/site.js         theme toggle, mobile nav, copy-code buttons
static/js/docs.js         Nife/other syntax highlighting, search, scrollspy, catalog filter
static/favicon.svg        Nife mark favicon
site/                     committed deployable output
.github/workflows/pages.yml  GitHub Pages build + deploy workflow
plans/website.md          implementation plan and evidence
```

### Generator

- **Markdown converter**: headings with clean unique IDs and permalinks, fenced code blocks with copy buttons, inline code, inline/reference links/images, bold/italic/strikethrough, nested ordered/unordered lists (including code spans wrapped across lines), blockquotes, tables with alignment and safe code-span pipe handling, horizontal rules and allow-listed HTML passthrough. Reference definitions such as `[Unreleased]: https://…` are parsed, resolved for `[text][label]` links and never rendered as visible text.
- **Link rewriting**: repo-relative links and images resolve to docs pages or copied assets; anchors route to the page that owns the section; unmapped repo files link to GitHub on the `development` branch; unsafe URL schemes are dropped. Unknown anchors are dropped with a build warning rather than emitting broken internal links.
- **Docs split**: `lib/README.md` is preserved in full across four pages: Built-ins, Language Rules, Libraries & API and Shared Libraries/ABI/Output. Every language rule bullet becomes an anchored section. The full README is also rendered unmodified (minus the README's HTML logo/badge/screenshot header).
- **Reference and catalog**: `lib/catalog.json` drives a filterable library catalog with group anchors and `using` directives, plus the 10 group cards on the landing page.
- **Search index**: each docs page is split at `h2`/`h3`/`h4` boundaries into `site/assets/search-index.json` entries with page, section, title, headings, URL and full text.
- **Atomic output**: generation and asset copying happen in a staging directory beside the target; the target is replaced only after the complete build succeeds, and `--output` supports temp-directory verification.
- **Verified code**: landing Nife snippets are extracted from the README and `lib/README.md` at build time rather than typed by hand.

### Content sources

| Docs page(s) | Source |
| --- | --- |
| Landing page | `VERSION`, `README.md`, `lib/catalog.json`, `assets/` |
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

- Sticky desktop sidebar with grouped navigation; responsive off-canvas drawer with backdrop, inert background, focus move to close/first link, Tab/Shift+Tab trap, Escape close and focus restoration below 1040px. The landing drawer uses the same behavior at its 980px breakpoint.
- Breadcrumbs, page header, in-page TOC with scrollspy (collapsible `<details>` TOC on narrower screens), previous/next links, back-to-top.
- Header search button plus `/` and `Ctrl/Cmd+K` shortcuts; search dialog uses a valid combobox/listbox pattern (`aria-expanded`, `aria-activedescendant`, `aria-selected` options), full keyboard selection (`↑`/`↓`, starting from the last result on `↑`, `Enter`), clickable options, highlighted snippets and graceful failure when opened without HTTP.
- Mobile prose lists use a `minmax(0, 1fr)` grid column and long inline content/URLs wrap, so code blocks and tables scroll internally without page-level horizontal overflow at 390px.
- Lightweight local syntax tokenizer for Nife (plus shell/Batch, C/C#/GLSL, JS, JSON, Python and PowerShell); copy buttons on every code block.
- Dark theme by default; light theme toggle persisted in `localStorage` via `theme.js` before stylesheet paint.
- Catalog filter across module names, groups, descriptions and dependencies.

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
