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
- **Validation**: landing/download/docs/catalog checks, source heading + content coverage, all 10 groups/48 modules, internal href/src/fragment and unique-ID checks, search index shape/coverage, no external assets/inline scripts, deterministic rebuild digest.
- **CI**: Pages workflow checks out website repo and Nife `development` into `nife-src`, runs `python3 build.py --nife-dir ...`, `python3 check.py --nife-dir ...`, configures/uploads `site/`, and deploys. Permissions and `pages` concurrency group included.

## Acceptance checks

- `python3 build.py` succeeds against `../nife`; deterministic rebuild digest matches.
- `python3 check.py` passes (source coverage + links + search + landing + rebuild).
- `python3 check.py --nife-dir <missing>` passes standalone structural checks with source checks skipped.
- `python3 build.py --nife-dir <missing>` fails cleanly without modifying `site/`.
- Local HTTP server returns 200 for landing, docs pages, CSS, JS, search index, screenshots and lockups.
- Headless Playwright smoke checks: zero console/page errors, theme persistence, search navigation, catalog filtering, mobile drawer/overflow, syntax highlighting.

## Assumptions and notes

- Committed output follows current Nife `development` source (`0.8.4` at build time); rerun build + check when Nife docs change.
- Arc Nife URL is `https://github.com/DauphinDM/arc-nife` (verified live).
- Full reference pages intentionally overlap with curated guides; every repository Markdown listed above is represented.
- No push or PR is performed.
