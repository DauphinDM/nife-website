#!/usr/bin/env python3
"""Validate the generated Nife website, links, content coverage and deterministic rebuild."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import re
import subprocess
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urlsplit

import build as site_build

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
DEFAULT_NIFE_DIR = ROOT.parent / "nife"

REQUIRED_DOCS_PAGES = [
    "docs/index.html",
    "docs/getting-started.html",
    "docs/language/index.html",
    "docs/language/built-ins.html",
    "docs/language/rules.html",
    "docs/reference/libraries.html",
    "docs/reference/catalog.html",
    "docs/reference/abi.html",
    "docs/reference/readme.html",
    "docs/reference/limits.html",
    "docs/examples.html",
    "docs/engine.html",
    "docs/cli.html",
    "docs/packaging.html",
    "docs/packaging-linux.html",
    "docs/packaging-windows.html",
    "docs/release-guide.html",
    "docs/performance.html",
    "docs/compiler.html",
    "docs/testing.html",
    "docs/changelog.html",
    "docs/neat.html",
    "docs/shaders.html",
]

LANDING_DOC_LINKS = [
    "docs/getting-started.html",
    "docs/language/index.html",
    "docs/reference/libraries.html",
    "docs/examples.html",
    "docs/engine.html",
    "docs/cli.html",
    "docs/performance.html",
    "docs/compiler.html",
    "docs/changelog.html",
]

EXPECTED_GROUPS = ["Core", "Math", "Geometry", "Text & paths", "Binary", "Collections", "Containers", "Data formats", "Media", "Graphics"]

SINGLE_SOURCE_PAGES = [
    ("docs/examples.html", "examples/README.md"),
    ("docs/engine.html", "engine/README.md"),
    ("docs/packaging.html", "packaging/README.md"),
    ("docs/packaging-linux.html", "packaging/linux/README.md"),
    ("docs/packaging-windows.html", "packaging/windows/README.md"),
    ("docs/release-guide.html", "RELEASE_GUIDE.md"),
    ("docs/compiler.html", "src/README.md"),
    ("docs/testing.html", "tests/README.md"),
    ("docs/changelog.html", "CHANGELOG.md"),
    ("docs/neat.html", "tools/neat/README.md"),
    ("docs/shaders.html", "shaders/README.md"),
]

PERF_TOKENS = [
    "39.16 ms", "15.16 ms", "-61%", "19.57 ms", "10.27 ms", "-48%",
    "199.57 ms", "11.87 ms", "-94.1%", "359.59 ms", "14.04 ms", "-96.1%",
    "1364.44 ms", "3.87 ms", "-99.7%", "29.75 ms", "6.87 ms", "-77%",
    "Pass 73", "71.38x", "1.05x", "203.81x", "154.85x",
]

errors: list[str] = []
passed = 0


def expect(condition: bool, message: str) -> bool:
    global passed
    if condition:
        passed += 1
    else:
        errors.append(message)
    return bool(condition)


def normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def strip_html_text(fragment: str) -> str:
    value = re.sub(r"<(script|style|svg)\b[^>]*>.*?</\1>", " ", fragment, flags=re.S | re.I)
    value = re.sub(r'<a class="heading-anchor"[^>]*>.*?</a>', "", value, flags=re.S)
    value = re.sub(
        r"</?(?:p|div|section|article|main|aside|header|footer|nav|h[1-6]|ul|ol|li|dl|dt|dd|blockquote|pre|table|thead|tbody|tr|th|td|figure|figcaption|details|summary|br|hr)\b[^>]*>",
        " ",
        value,
        flags=re.I,
    )
    value = re.sub(r"<[^>]+>", "", value)
    return normalize(html.unescape(value))


def article_text(raw_html: str) -> str:
    match = re.search(r'<article class="prose">(.*?)</article>\s*(?=<nav class="page-nav"|</main>)', raw_html, re.S)
    return strip_html_text(match.group(1)) if match else ""


def plain_markdown(markdown: str) -> str:
    chunks: list[str] = []

    def stash(value: str) -> str:
        chunks.append(value)
        return f"\x00{len(chunks) - 1}\x00"

    text = re.sub(r"```[^\n]*\n(.*?)```", lambda match: stash(match.group(1)), markdown, flags=re.S)
    text = re.sub(r"`+([^`]*)`+", lambda match: stash(match.group(1)), text)
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<[^>]+>", " ", text)
    text = text.replace("**", "").replace("__", "").replace("~~", "")
    text = re.sub(r"^[ \t]{0,3}#{1,6}[ \t]+", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*(?:[-*+]|\d+[.)])[ \t]+", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*>[ \t]?", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*\|?[ \t]*:?-{3,}:?[ \t]*(\|[ \t]*:?-{3,}:?[ \t]*)*\|?[ \t]*$", " ", text, flags=re.M)
    text = re.sub(r"^[ \t]*\|.*$", lambda match: match.group(0).replace("|", " "), text, flags=re.M)
    text = text.replace("*", "")
    text = re.sub(r"\x00(\d+)\x00", lambda match: chunks[int(match.group(1))], text)
    return normalize(text)


def markdown_headings(markdown: str) -> list[tuple[int, str]]:
    lines = markdown.splitlines()
    in_fence = False
    fence_char = ""
    result: list[tuple[int, str]] = []
    for line in lines:
        fence = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence:
            marker = fence.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
            elif marker[0] == fence_char:
                in_fence = False
            continue
        if in_fence:
            continue
        match = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if match:
            result.append((len(match.group(1)), site_build.plain_text(match.group(2))))
    return result


class PageScanner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[tuple[str, str, str]] = []
        self.scripts: list[tuple[str | None, bool]] = []
        self.stylesheets: list[str] = []
        self.script_depth = 0
        self.inline_script = False
        self._current_script_src: str | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value or "" for name, value in attrs}
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if "href" in attributes:
            self.links.append((tag, "href", attributes["href"]))
        if "src" in attributes:
            self.links.append((tag, "src", attributes["src"]))
        if "srcset" in attributes:
            for candidate in attributes["srcset"].split(","):
                candidate = candidate.strip().split(" ")[0]
                if candidate:
                    self.links.append((tag, "srcset", candidate))
        if tag == "script":
            self.script_depth += 1
            self._current_script_src = attributes.get("src") or None
            self.scripts.append((self._current_script_src, False))
            if not self._current_script_src:
                self.inline_script = True
        if tag == "link" and "stylesheet" in attributes.get("rel", "").split():
            self.stylesheets.append(attributes.get("href", ""))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag == "script":
            self.script_depth = max(0, self.script_depth - 1)

    def handle_endtag(self, tag: str) -> None:
        if tag == "script":
            self.script_depth = max(0, self.script_depth - 1)

    def handle_data(self, data: str) -> None:
        if self.script_depth and not self._current_script_src and data.strip():
            self.inline_script = True


def scan_pages() -> dict[str, dict]:
    scanned: dict[str, dict] = {}
    for path in sorted(SITE.rglob("*.html")):
        raw = path.read_text(encoding="utf-8")
        scanner = PageScanner()
        scanner.feed(raw)
        scanner.close()
        rel = path.relative_to(SITE).as_posix()
        scanned[rel] = {
            "raw": raw,
            "ids": scanner.ids,
            "links": scanner.links,
            "scripts": scanner.scripts,
            "stylesheets": scanner.stylesheets,
            "inline_script": scanner.inline_script,
        }
    return scanned


def check_no_external_assets(scanned: dict[str, dict]) -> None:
    for rel, page in scanned.items():
        for tag, attr, value in page["links"]:
            external = value.startswith(("http://", "https://", "//"))
            if not external:
                continue
            if tag == "a" and attr == "href":
                continue
            expect(False, f"{rel}: external asset dependency <{tag} {attr}=\"{value}\">")
        expect(not page["inline_script"], f"{rel}: contains inline script content")
        for script_src, _ in page["scripts"]:
            expect(bool(script_src), f"{rel}: script tag without local src")
            if script_src:
                expect(not script_src.startswith(("http://", "https://", "//")), f"{rel}: external script {script_src}")
    for css_path in sorted((SITE / "assets" / "css").glob("*.css")):
        css = css_path.read_text(encoding="utf-8")
        expect("@import" not in css, f"{css_path.name}: @import found")
        expect(not re.search(r"url\(\s*['\"]?(?:https?:)?//", css), f"{css_path.name}: remote CSS url() found")
        for url_match in re.finditer(r"url\(\s*['\"]?([^'\")]+)['\"]?\s*\)", css):
            value = url_match.group(1).strip()
            if value.startswith("data:"):
                continue
            target = (css_path.parent / value).resolve()
            expect(target.exists() and str(target).startswith(str(SITE.resolve())), f"{css_path.name}: missing CSS url({value})")
    for js_path in sorted((SITE / "assets" / "js").glob("*.js")):
        js = js_path.read_text(encoding="utf-8")
        expect(not re.search(r"fetch\(\s*['\"]https?://", js), f"{js_path.name}: remote fetch found")
        expect(not re.search(r"['\"]https?://", js), f"{js_path.name}: hardcoded external URL found")


def check_links(scanned: dict[str, dict]) -> None:
    all_ids = {rel: set(page["ids"]) for rel, page in scanned.items()}
    for rel, page in scanned.items():
        duplicates = sorted(name for name, count in Counter(page["ids"]).items() if count > 1)
        expect(not duplicates, f"{rel}: duplicate ids {duplicates[:8]}")
    for rel, page in scanned.items():
        base = (SITE / rel).parent
        for tag, attr, value in page["links"]:
            value = value.strip()
            if not value:
                expect(False, f"{rel}: empty {tag}[{attr}]")
                continue
            if value.startswith(("http://", "https://", "mailto:", "tel:", "data:")):
                continue
            if value.startswith("//"):
                expect(False, f"{rel}: protocol-relative URL {value}")
                continue
            parts = urlsplit(value)
            if parts.path.startswith("/"):
                expect(False, f"{rel}: root-absolute URL {value} is not Pages-subpath safe")
                continue
            target = (base / unquote(parts.path)).resolve() if parts.path else (SITE / rel).resolve()
            if not str(target).startswith(str(SITE.resolve())):
                expect(False, f"{rel}: link escapes site: {value}")
                continue
            if not target.is_file():
                expect(False, f"{rel}: broken {tag}[{attr}]={value}")
                continue
            expect(True, f"{rel}: {value}")
            fragment = unquote(parts.fragment)
            if fragment and target.suffix == ".html":
                target_rel = target.relative_to(SITE.resolve()).as_posix()
                expect(fragment in all_ids.get(target_rel, set()), f"{rel}: missing fragment #{fragment} in {target_rel} ({value})")


def check_landing(scanned: dict[str, dict]) -> str:
    raw = scanned["index.html"]["raw"]
    page = scanned["index.html"]
    visible = strip_html_text(raw)
    hrefs = {value for tag, attr, value in page["links"] if tag == "a" and attr == "href"}
    expect('data-page="landing"' in raw, "landing: missing data-page=landing")
    expect('<html lang="en" data-theme="dark">' in raw, "landing: default dark theme not set")
    expect("<title>" in raw and "Nife" in raw.split("<title>", 1)[1].split("</title>", 1)[0], "landing: title missing Nife")
    expect('name="description"' in raw, "landing: meta description missing")
    for section_id in ("documentation", "download", "why", "language", "libraries", "screenshots", "performance", "examples"):
        expect(f'id="{section_id}"' in raw, f"landing: missing section #{section_id}")
    expect("data-theme-toggle" in raw, "landing: missing theme toggle")
    expect("data-nav-toggle" in raw, "landing: missing mobile nav toggle")
    expect("assets/js/theme.js" in raw and "assets/js/site.js" in raw and "assets/js/docs.js" in raw, "landing: missing local JS")
    expect("assets/css/base.css" in raw and "assets/css/landing.css" in raw, "landing: missing local CSS")
    docs_cards = re.findall(r'<a class="docs-card[^"]*" href="([^"]+)"', raw)
    expect(len(docs_cards) == 9, f"landing: expected 9 docs cards, found {len(docs_cards)}")
    for target in LANDING_DOC_LINKS:
        expect(target in docs_cards, f"landing: docs card missing {target}")
    expect(any(href.startswith("docs/reference/catalog.html") for href in hrefs), "landing: library catalog link missing")
    expect("<h1" in raw and "hero-title" in raw, "landing: hero h1 missing")
    expect("nife-lockup-dark.png" in raw and "nife-lockup-light.png" in raw, "landing: brand lockups missing")
    for name in ("landscape.png", "orbit.png", "prism.png", "vulkan.png"):
        expect(f"assets/img/screenshots/{name}" in raw, f"landing: screenshot {name} not referenced")
    versions = re.findall(r"Nife\s*<strong>([^<]+)</strong>\s*is out", raw)
    expect(len(versions) == 1, "landing: release version banner not found once")
    version = versions[0] if versions else ""

    base = f"https://github.com/DauphinDM/nife/releases/download/v{version}/"
    expected_assets = [
        f"nife-{version}-linux-x64.tar.gz",
        f"Nife-{version}-x86_64.AppImage",
        f"nife_{version}-1_amd64.deb",
        f"nife-{version}-1.x86_64.rpm",
        f"nife-{version}-1-x86_64.pkg.tar.zst",
        f"nife-{version}-windows-x64.zip",
        "NifeInstaller.exe",
        f"nife-{version}.tar.gz",
    ]
    for filename in expected_assets:
        expect(base + filename in hrefs, f"landing: missing exact download link {base + filename}")
    expect(f"https://github.com/DauphinDM/nife/releases/tag/v{version}" in hrefs, "landing: release tag link missing")
    expect("https://github.com/DauphinDM/nife/releases/latest" in hrefs, "landing: latest release link missing")
    for link in (
        "https://github.com/DauphinDM/nife-installation-manager",
        "https://dauphindm.github.io/nife-packages/",
        "https://github.com/DauphinDM/arc-nife",
        "https://github.com/DauphinDM/homebrew-nife",
        "https://github.com/DauphinDM/scoop-nife",
        "https://github.com/DauphinDM/nife",
    ):
        expect(link in hrefs, f"landing: ecosystem link missing {link}")
    expect("6956B753A5C1751DA32C42AB6CB270459AF64E01" in visible, "landing: package signing fingerprint missing")
    for command in (
        "brew tap DauphinDM/nife && brew trust --formula dauphindm/nife/nife && brew install nife",
        "scoop bucket add nife https://github.com/DauphinDM/scoop-nife && scoop install nife",
        "nix build github:DauphinDM/nife#nife",
    ):
        expect(command in visible, f"landing: package-manager command missing: {command}")
    expect("not code-signed" in visible.lower(), "landing: Windows code-signing caveat missing")
    expect("wine" in visible.lower(), "landing: Wine verification caveat missing")
    expect("native Windows execution is unverified" in visible.lower() or "native windows execution remains unverified" in visible.lower(), "landing: native Windows caveat missing")
    group_names = [html.unescape(name) for name in re.findall(r'data-library-group="([^"]+)"', raw)]
    expect(len(group_names) == 10, f"landing: expected 10 library groups, found {len(group_names)}")
    expect(sorted(group_names) == sorted(EXPECTED_GROUPS), f"landing: library groups mismatch {group_names}")
    for group in group_names:
        anchor = "docs/reference/catalog.html#group-" + site_build.slugify(group)
        expect(anchor in hrefs, f"landing: group card link missing {anchor}")
    expect(raw.count("language-nife") >= 5, "landing: expected at least 5 Nife code samples")
    for token in PERF_TOKENS:
        expect(token in visible, f"landing: performance value missing: {token}")
    expect('aria-label="Nife wins 7, Rust wins 4, ties 4"' in raw, "landing: Rust parity tally missing")
    expect("python3 tests/bench.py --nifec build/nifec --runs 5" in visible, "landing: bench.py command missing")
    expect("python3 tests/rust_parity.py --nifec build/nifec --runs 11" in visible, "landing: rust_parity.py command missing")
    for phrase in ("no LLVM", "no external linker"):
        expect(phrase in visible, f"landing: technical phrase missing: {phrase}")
    expect("48 libraries" in visible, "landing: 48 libraries claim missing")
    expect(len(re.findall(r"@@PLACEHOLDER@@|\{\{[A-Z0-9_]+\}\}", raw)) == 0, "landing: unresolved template placeholder")
    return version


def check_docs_ux(scanned: dict[str, dict]) -> None:
    for rel in REQUIRED_DOCS_PAGES:
        if not expect(rel in scanned, f"docs: missing page {rel}"):
            continue
        page = scanned[rel]
        raw = page["raw"]
        depth_prefix = "../" * (len(rel.split("/")) - 1)
        expect('data-page="docs"' in raw, f"{rel}: missing data-page=docs")
        expect(f'data-root="{depth_prefix}"' in raw, f"{rel}: data-root should be {depth_prefix!r}")
        expect("<main id=\"main-content\"" in raw, f"{rel}: main landmark missing")
        expect('class="docs-sidebar"' in raw, f"{rel}: docs sidebar missing")
        expect('class="breadcrumbs"' in raw, f"{rel}: breadcrumbs missing")
        expect('class="page-head"' in raw, f"{rel}: page head missing")
        expect('class="prose"' in raw, f"{rel}: prose article missing")
        expect('id="search-dialog"' in raw, f"{rel}: search dialog missing")
        expect('data-search-open' in raw, f"{rel}: search trigger missing")
        expect("data-theme-toggle" in raw, f"{rel}: theme toggle missing")
        expect("data-nav-toggle" in raw, f"{rel}: mobile nav toggle missing")
        expect("data-back-to-top" in raw, f"{rel}: back-to-top button missing")
        expect("assets/js/theme.js" in raw and "assets/js/site.js" in raw and "assets/js/docs.js" in raw, f"{rel}: missing local JS")
        expect("assets/css/base.css" in raw and "assets/css/docs.css" in raw, f"{rel}: missing local CSS")
        expect("{}" not in raw and "{{" not in raw, f"{rel}: unresolved template placeholder")
        expect(not re.search(r"\bTODO\b|\bTBD\b|Lorem ipsum", raw), f"{rel}: placeholder marker found")
        expect(len(re.findall(r'class="toc-link ', raw)) >= 2, f"{rel}: in-page TOC missing or empty")
        expect('class="page-nav"' in raw, f"{rel}: previous/next navigation missing")
        expect('aria-current="page"' in raw and 'class="is-active" aria-current="page"' in raw, f"{rel}: active sidebar state missing")
        expect(re.search(r"<h1>[^<].*?</h1>", raw) is not None, f"{rel}: page h1 missing")
        body = article_text(raw)
        expect(len(body) >= 300, f"{rel}: article content too short ({len(body)} chars)")
        if rel == "docs/index.html":
            expect('rel="next"' in raw and 'rel="prev"' not in raw, f"{rel}: home prev/next links wrong")
        elif rel == "docs/shaders.html":
            expect('rel="prev"' in raw and 'rel="next"' not in raw, f"{rel}: last page prev/next links wrong")
        else:
            expect('rel="prev"' in raw and 'rel="next"' in raw, f"{rel}: prev/next links missing")
        expect('id="sources"' in raw if rel == "docs/index.html" else True, f"{rel}: sources anchor missing on docs home")


def check_search_index(scanned: dict[str, dict]) -> None:
    index_path = SITE / "assets" / "search-index.json"
    expect(index_path.is_file(), "search: assets/search-index.json missing")
    if not index_path.is_file():
        return
    try:
        entries = json.loads(index_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as error:
        expect(False, f"search: invalid JSON: {error}")
        return
    expect(isinstance(entries, list) and len(entries) >= 100, f"search: expected >=100 entries, found {len(entries) if isinstance(entries, list) else 'n/a'}")
    if not isinstance(entries, list):
        return
    urls: list[str] = []
    page_paths = set()
    for index, entry in enumerate(entries):
        expect(isinstance(entry, dict), f"search entry {index} is not an object")
        if not isinstance(entry, dict):
            continue
        for key in ("title", "page", "section", "url", "headings", "text"):
            expect(isinstance(entry.get(key), str) and bool(entry.get(key)), f"search entry {index}: missing/empty {key}")
        url = entry.get("url", "")
        expect(url.startswith("docs/") and not url.startswith("/"), f"search entry {index}: bad url {url!r}")
        urls.append(url)
        path_part, _, fragment = url.partition("#")
        page_paths.add(path_part)
        target = SITE / path_part
        expect(target.is_file(), f"search entry {index}: missing page {path_part}")
        if target.is_file() and fragment:
            target_rel = target.relative_to(SITE).as_posix()
            if target_rel in scanned:
                expect(fragment in set(scanned[target_rel]["ids"]), f"search entry {index}: missing fragment {url}")
    expect(len(urls) == len(set(urls)), "search: duplicate result URLs in index")
    for rel in REQUIRED_DOCS_PAGES:
        expect(rel in page_paths, f"search: docs page not indexed: {rel}")
    js = (SITE / "assets" / "js" / "docs.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "docs.js").is_file() else ""
    expect("search-index.json" in js and "fetch(" in js, "search: docs.js does not fetch local search index")
    expect("tokenizeNife" in js and "tok-kw" in js, "highlight: Nife tokenizer missing from docs.js")


def check_source_sections(nife_dir: Path, landing_version: str) -> None:
    try:
        readme = (nife_dir / "README.md").read_text(encoding="utf-8")
        lib_readme = (nife_dir / "lib" / "README.md").read_text(encoding="utf-8")
        catalog = json.loads((nife_dir / "lib" / "catalog.json").read_text(encoding="utf-8"))
    except OSError as error:
        expect(False, f"source: cannot read Nife sources: {error}")
        return
    source_version = (nife_dir / "VERSION").read_text(encoding="utf-8").strip()
    expect(source_version == landing_version, f"version: landing has {landing_version}, Nife VERSION is {source_version}")

    landing_raw = (SITE / "index.html").read_text(encoding="utf-8")
    for target, source in SINGLE_SOURCE_PAGES:
        source_text = (nife_dir / source).read_text(encoding="utf-8")
        if source_text.lstrip().startswith("# "):
            source_text = site_build.strip_h1(source_text)
        page_text = article_text((SITE / target).read_text(encoding="utf-8"))
        headings = [(level, text) for level, text in markdown_headings(source_text) if level >= 2]
        expect(len(headings) >= (0 if source == "shaders/README.md" else 2), f"source: expected headings in {source}")
        for level, heading in headings:
            expect(heading in page_text, f"source: heading from {source} missing on {target}: {heading!r}")
        plain = plain_markdown(source_text)
        if len(plain) > 1200:
            expect(len(page_text) >= int(len(plain) * 0.55), f"source: {target} looks truncated ({len(page_text)} vs ~{len(plain)} chars)")

    readme_text = article_text((SITE / "docs/reference/readme.html").read_text(encoding="utf-8"))
    for heading in ("Why Nife?", "Install", "Quick start", "Language", "Memory and ownership", "Control flow and matching", "Values, structs, and aggregates", "Generics, constants, and interfaces", "Operators and conversions", "Importing modules, delegates, closures, and C interop", "Libraries", "Examples", "Engine plugin", "Performance", "Command line", "Development and tests", "Limits", "Documentation"):
        expect(heading in readme_text, f"README heading missing from full README page: {heading!r}")
    getting_started = article_text((SITE / "docs/getting-started.html").read_text(encoding="utf-8"))
    getting_started_raw = (SITE / "docs/getting-started.html").read_text(encoding="utf-8")
    for heading in ("Why Nife?", "Install", "Quick start"):
        expect(heading in getting_started, f"getting-started: missing {heading!r}")
    expect(f"releases/download/v{source_version}/nife-{source_version}-linux-x64.tar.gz" in getting_started_raw, "getting-started: Linux tarball download link missing")

    language_guide = article_text((SITE / "docs/language/index.html").read_text(encoding="utf-8"))
    language_chunk = site_build.extract_section(readme, "Language")
    for level, heading in markdown_headings(language_chunk):
        if level == 3:
            expect(heading in language_guide, f"language guide: missing subsection {heading!r}")

    builtins_text = article_text((SITE / "docs/language/built-ins.html").read_text(encoding="utf-8"))
    builtins_chunk = site_build.extract_section(lib_readme, "Built-ins")
    for level, heading in markdown_headings(builtins_chunk):
        if level == 3:
            expect(heading in builtins_text, f"built-ins: missing subsection {heading!r}")
    for marker in ("Args.Count()", "Str.Length(s)", "Buffer.New(size)", "F32.Bits(value)", "Console.WriteLine(value)", "File.Read(path, ref b)"):
        expect(marker in builtins_text, f"built-ins: content marker missing {marker}")

    rules_text = article_text((SITE / "docs/language/rules.html").read_text(encoding="utf-8"))
    rules_chunk = site_build.extract_section(lib_readme, "Language rules worth knowing")
    rule_titles: list[str] = []
    for line in rules_chunk.splitlines():
        match = re.match(r"^- \*\*(.+?)\.\*\*\s*(.*)$", line)
        if not match:
            continue
        raw_title, raw_body = match.group(1).strip(), match.group(2).strip()
        title = site_build.plain_text(raw_title)
        rule_titles.append(title)
        expect(title in rules_text, f"rules: rule title missing: {title!r}")
        body_plain = plain_markdown(raw_body)
        snippet = body_plain[:64].strip()
        if len(snippet) >= 24:
            expect(snippet in rules_text, f"rules: body text missing for {title!r}: {snippet!r}")
    expect(len(rule_titles) >= 30, f"rules: expected >=30 rules, found {len(rule_titles)}")
    rules_page = (SITE / "docs/language/rules.html").read_text(encoding="utf-8")
    expect(len(re.findall(r'<h3 id="[^"]+">', rules_page)) >= len(rule_titles), "rules: not all rules rendered as h3 sections")

    libraries_text = article_text((SITE / "docs/reference/libraries.html").read_text(encoding="utf-8"))
    libraries_chunk = site_build.extract_between(lib_readme, "Reusable libraries", "Shared libraries and exports")
    for level, heading in markdown_headings(libraries_chunk):
        if level >= 2:
            expect(heading in libraries_text, f"libraries: missing heading {heading!r}")
    for marker in ("Stack.WithCapacity::<T>(n)", "Option<i32>", "try left", "WebFrame window controls", "Vulkan.CreateWindow", "Neat.Run"):
        expect(marker in libraries_text, f"libraries: content marker missing {marker}")
    for item in catalog:
        expect(item["name"] in libraries_text or item["name"] in article_text((SITE / "docs/reference/catalog.html").read_text(encoding="utf-8")), f"catalog module missing from docs: {item['name']}")

    abi_text = article_text((SITE / "docs/reference/abi.html").read_text(encoding="utf-8"))
    for section in ("Shared libraries and exports", "Native calls", "Output formats"):
        expect(section in abi_text, f"abi: missing section {section!r}")
    for marker in ("--shared", "extern(", "ET_DYN", "PE32+", "System V AMD64"):
        expect(marker in abi_text, f"abi: content marker missing {marker}")

    limits_text = article_text((SITE / "docs/reference/limits.html").read_text(encoding="utf-8"))
    for heading in ("Limits", "Known limits", "Limitations", "License and signing"):
        expect(heading in limits_text, f"limits: missing section {heading!r}")
    for marker in ("No optimizing IR", "No LICENSE", "not code-signed", "C ABI", "dynamic trait objects"):
        expect(marker.lower() in limits_text.lower(), f"limits: marker missing {marker!r}")

    cli_text = article_text((SITE / "docs/cli.html").read_text(encoding="utf-8"))
    for marker in ("--target", "--shared", "--lib-dir", "--list-libs", "Exit codes", "diagnostics"):
        expect(marker.lower() in cli_text.lower(), f"cli: marker missing {marker!r}")

    perf_text = article_text((SITE / "docs/performance.html").read_text(encoding="utf-8"))
    for token in PERF_TOKENS:
        expect(token in perf_text, f"performance page: missing {token}")
    expect("tests/bench.py" in perf_text, "performance page: bench.py reference missing")

    catalog_raw = (SITE / "docs/reference/catalog.html").read_text(encoding="utf-8")
    catalog_text = article_text(catalog_raw)
    expect(len(catalog) == 48, f"catalog: expected 48 modules, found {len(catalog)}")
    groups = []
    for item in catalog:
        if item["group"] not in groups:
            groups.append(item["group"])
        expect(f'data-module-card' in catalog_raw, "catalog: module cards missing")
        expect(f"using {item['name']};" in catalog_text, f"catalog: using directive missing for {item['name']}")
        expect(item["description"] in catalog_text, f"catalog: description missing for {item['name']}")
    expect(len(groups) == 10, f"catalog: expected 10 groups, found {len(groups)}")
    display_groups = [site_build.GROUP_DISPLAY.get(group, group) for group in groups]
    expect(sorted(display_groups) == sorted(EXPECTED_GROUPS), f"catalog: group names mismatch {display_groups}")
    for group in groups:
        name = site_build.GROUP_DISPLAY.get(group, group)
        anchor = "group-" + site_build.slugify(name)
        expect(f'id="{anchor}"' in catalog_raw, f"catalog: missing group anchor #{anchor}")
    expect(catalog_raw.count("data-module-card") == 48, f"catalog: expected 48 module cards, found {catalog_raw.count('data-module-card')}")

    for section_heading, page in (("Built-ins", "docs/language/built-ins.html"), ("Reusable libraries", "docs/reference/libraries.html"), ("Shared libraries and exports", "docs/reference/abi.html")):
        expect(site_build.extract_section(lib_readme, section_heading) is not None, f"source: cannot read lib section {section_heading}")

    release_filename_checks = [
        f"nife-{source_version}-linux-x64.tar.gz",
        f"Nife-{source_version}-x86_64.AppImage",
        f"nife_{source_version}-1_amd64.deb",
        f"nife-{source_version}-1.x86_64.rpm",
        f"nife-{source_version}-1-x86_64.pkg.tar.zst",
        f"nife-{source_version}-windows-x64.zip",
        "NifeInstaller.exe",
        f"nife-{source_version}.tar.gz",
    ]
    for filename in release_filename_checks:
        expect(f"releases/download/v{source_version}/{filename}" in readme, f"source: README release pattern missing {filename}")
        expect(filename in landing_raw, f"landing: release filename text missing {filename}")

    snippet_checks = [
        ("Control flow and matching", "nife", None, readme),
        ("Memory and ownership", "nife", None, readme),
        ("Generics, constants, and interfaces", "nife", None, readme),
        ("Operators and conversions", "nife", None, readme),
    ]
    for section, language, needle, source_md in snippet_checks:
        code = site_build.find_block_in_section(source_md, section, language, needle=needle)
        expect(html.escape(code, quote=False) in landing_raw, f"landing: snippet from README section {section!r} does not match source")

    stack_blocks = [block for block in site_build.extract_fenced_blocks(site_build.extract_section(lib_readme, "Stack")) if block["lang"] == "nife" and "Json.IsValidBytes" in block["code"]]
    expect(bool(stack_blocks), "source: library inspect example not found")
    if stack_blocks:
        expect(html.escape(stack_blocks[0]["code"], quote=False) in landing_raw, "landing: library sample snippet does not match lib/README.md")


def check_workflow_and_repo() -> None:
    for rel in ("build.py", "check.py", "README.md", "templates/landing.html", "templates/docs_page.html", "templates/icons.html", "static/css/base.css", "static/css/landing.css", "static/css/docs.css", "static/js/theme.js", "static/js/site.js", "static/js/docs.js", "static/favicon.svg"):
        expect((ROOT / rel).is_file(), f"repo: missing {rel}")
    workflow_path = ROOT / ".github" / "workflows" / "pages.yml"
    if expect(workflow_path.is_file(), "workflow: .github/workflows/pages.yml missing"):
        workflow = workflow_path.read_text(encoding="utf-8")
        for token in ("configure-pages", "upload-pages-artifact", "deploy-pages", "pages: write", "id-token: write", "contents: read", "workflow_dispatch", "main", "concurrency", "path: site", "DauphinDM/nife", "--nife-dir"):
            expect(token in workflow, f"workflow: expected token missing: {token}")
    readme_path = ROOT / "README.md"
    if expect(readme_path.is_file(), "repo: README.md missing"):
        text = readme_path.read_text(encoding="utf-8")
        for token in ("python3 build.py", "python3 check.py", "python3 -m http.server -d site 8000", "--nife-dir", "Settings", "GitHub Actions", "site/"):
            expect(token in text, f"README: expected guidance missing: {token}")


def site_digest(site: Path) -> tuple[str, dict[str, str]]:
    manifest: dict[str, str] = {}
    digest = hashlib.sha256()
    for path in sorted(site.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(site).as_posix()
        file_hash = hashlib.sha256(path.read_bytes()).hexdigest()
        manifest[rel] = file_hash
        digest.update(rel.encode("utf-8"))
        digest.update(b"\0")
        digest.update(file_hash.encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest(), manifest


def check_deterministic_rebuild(nife_dir: Path) -> None:
    before_hash, before_manifest = site_digest(SITE)
    result = subprocess.run(
        [sys.executable, str(ROOT / "build.py"), "--nife-dir", str(nife_dir)],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
    )
    if not expect(result.returncode == 0, f"rebuild: build.py failed ({result.returncode}): {result.stderr.strip()}"):
        return
    after_hash, after_manifest = site_digest(SITE)
    expect(after_hash == before_hash, f"rebuild: output is not byte-deterministic (before {before_hash[:12]}, after {after_hash[:12]})")
    if before_manifest != after_manifest:
        changed = sorted(set(before_manifest) ^ set(after_manifest))
        changed += sorted(key for key in set(before_manifest) & set(after_manifest) if before_manifest[key] != after_manifest[key])
        expect(False, f"rebuild: changed files after rebuild: {changed[:12]}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the generated Nife website.")
    parser.add_argument("--nife-dir", default=str(DEFAULT_NIFE_DIR), help="Path to a Nife source checkout (default: ../nife).")
    parser.add_argument("--no-rebuild", action="store_true", help="Skip the deterministic rebuild check.")
    parser.add_argument("--require-source", action="store_true", help="Fail if the Nife source checkout is missing.")
    args = parser.parse_args(argv)
    nife_dir = Path(args.nife_dir).expanduser().resolve()
    has_source = (nife_dir / "VERSION").is_file() and (nife_dir / "README.md").is_file() and (nife_dir / "lib" / "catalog.json").is_file()

    if not expect(SITE.is_dir(), f"output directory missing: {SITE}"):
        print_failures()
        return 1
    if args.require_source and not has_source:
        expect(False, f"Nife source checkout required but missing at {nife_dir}")

    scanned = scan_pages()
    expect("index.html" in scanned, "landing: site/index.html missing")
    version = ""
    if "index.html" in scanned:
        version = check_landing(scanned)
    check_docs_ux(scanned)
    check_links(scanned)
    check_no_external_assets(scanned)
    check_search_index(scanned)
    check_workflow_and_repo()

    if has_source:
        check_source_sections(nife_dir, version)
        if not args.no_rebuild:
            check_deterministic_rebuild(nife_dir)
        else:
            print("note: deterministic rebuild skipped (--no-rebuild)")
    else:
        print(f"note: Nife source checkout not found at {nife_dir}; skipped source-coverage and deterministic-rebuild checks.")
        print("      Pass --nife-dir /path/to/nife to run the full regeneration checks.")

    if errors:
        print(f"FAIL: {len(errors)} failure(s), {passed} checks passed (version {version or 'unknown'})")
        for message in errors[:80]:
            print(f"  - {message}")
        if len(errors) > 80:
            print(f"  ... and {len(errors) - 80} more")
        return 1
    source_note = f"Nife {version} source coverage + deterministic rebuild" if has_source else "standalone site checks"
    print(f"PASS: {passed} checks passed — {source_note}.")
    return 0


def print_failures() -> None:
    for message in errors[:80]:
        print(f"  - {message}")


if __name__ == "__main__":
    sys.exit(main())
