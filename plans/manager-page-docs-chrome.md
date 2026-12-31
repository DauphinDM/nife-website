# Website: Installation Manager page, direct downloads, docs header refresh

## Goal

Give the Nife Installation Manager its own marketing page, make every release-file download start directly from the page the visitor is on, and refresh the docs menu bar: no version number in the menu, no full logo on mobile, a Nife-icon sidebar button labelled Docs, and a polished drawer opening animation.

## Current findings

- Website has 6 marketing pages and 16 docs pages (22 public URLs). There is no `manager.html`; every Installation Manager CTA points at `github.com/DauphinDM/nife-installation-manager/releases/latest` (a release page, not a direct file download).
- Existing Nife asset URLs on `download.html` are direct `/releases/download/v0.9.0/...` links with no `target="_blank"`, but docs Markdown renders external links with `target="_blank"` even for release asset URLs. Manager links open a GitHub release page instead of downloading.
- Manager 0.2.0 release assets are `Nife-Installation-Manager-0.2.0-x86_64.AppImage`, `nife-installation-manager-0.2.0-linux-x64.tar.gz`, `Nife-Installation-Manager-Setup-0.2.0.exe`, `Nife-Installation-Manager-0.2.0-windows-x64.zip`, and `SHA256SUMS`. Manager screenshots are 1200x780.
- Docs mobile header currently shows a circular hamburger, full Nife logo lockup, `Docs v0.9.0`, and search; the drawer header also shows `v0.9.0`. Drawer opens with a plain 0.28s slide and no cascade animation.

## Scope

- Add `manager.html` with its own nav/footer entry and direct Linux/Windows download links, checksums, screenshots, features and requirements.
- Pin the manager version/asset URLs in `build.py`; verify manager release/assets online alongside Nife.
- Remove Installation Manager links to `/releases/latest` from marketing/docs chrome; direct file downloads use `/releases/download/...` with `download` and no `target="_blank"`. Docs Markdown asset links stay same-page too.
- Docs template/CSS: header says `Docs` without a version; mobile hides the full logo and shows a pill toggle with the Nife favicon and `Docs`; drawer head drops the version; add a smoother drawer slide, backdrop fade and staggered sidebar item entrance, with reduced-motion overrides.
- Update `check.py`, `check.py --online`, README, plans and regenerate `site/`.
- Non-goals: no Nife or Manager app code changes; no unrelated docs content rewrite; no external fonts/scripts.

## Work packages

1. **Manager page and direct downloads** (implementer): `templates/pages/manager.html` (new), `templates/pages/download.html`, `templates/landing.html`, `templates/site_shell.html`, `build.py` (manager constants/assets, marketing page registry, nav current id, markdown download link handling, manager content links), `static/css/pages.css`, `content/README.md`, `content/packaging/README.md`.
2. **Docs header and drawer motion** (implementer, parallel): `templates/docs_page.html`, `static/css/docs.css`. Nife icon in sidebar toggle + `Docs` word, no version in header/drawer, hide brand on mobile, polished opening animation, preserve reduced-motion/no-layout focus behavior.
3. **Integration, checks and docs** (conductor): `check.py` contracts/self-tests/online manager verification, README, plan, rebuild `site/`, Playwright browser checks at desktop/mobile/reduced-motion, commit/push/deploy, live verification.

## Acceptance checks

- `python3 build.py --nife-dir /tmp/opencode/nife-stable` -> 7 marketing pages, 16 docs pages, 23 public pages/sitemap URLs.
- `python3 check.py --nife-dir /tmp/opencode/nife-stable --online` passes; manager release `v0.2.0` assets and Nife `v0.9.0` assets verified.
- Standalone `python3 check.py --no-rebuild --nife-dir /tmp/opencode/no-such-nife` passes.
- Playwright: manager page direct links (`download` attribute, no `_blank`), all direct release links across site no `_blank`, docs mobile header has Nife icon + Docs and no full logo/version, drawer opens/closes with no console errors and no horizontal overflow at 1440x900 and 390x844, reduced-motion still focuses close button synchronously.
- Pages workflow succeeds for new SHA and live URLs/assets/404s verified.

## Assumptions

- Manager release version is pinned to `0.2.0` (the current latest) because build.py has no manager checkout; `--online` validates the tag/assets. Manager static screenshots are copied into `static/img/manager/`.
- `/releases/latest` may remain only as a human-readable release-page link where not labelled as a file download; manager download buttons always point at direct asset URLs.
- Mobile header cutoff remains 760px; drawer-mode toggle appears at 1040px. At 761-1040px the full logo may remain and the header title is hidden so only the toggle carries `Docs`.
- At desktop (>1040px) the full logo and `Docs` title remain, with no version number.
