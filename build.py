#!/usr/bin/env python3
"""Build the Nife landing page and documentation site from the Nife repository."""

from __future__ import annotations

import argparse
import html
import json
import os
import posixpath
import re
import shutil
import struct
import sys
import tempfile
import zlib
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.sax.saxutils import escape as xml_escape

ROOT = Path(__file__).resolve().parent
DEFAULT_NIFE_DIR = ROOT.parent / "nife"
OUT_DIR = ROOT / "site"
TEMPLATES_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
SITE_NAME = "Nife"
SITE_BASE_URL = "https://dauphindm.github.io/nife-website/"
SITE_SITEMAP_URL = SITE_BASE_URL + "sitemap.xml"
SOCIAL_IMAGE_URL = SITE_BASE_URL + "assets/img/screenshots/landscape.png"
GITHUB = "https://github.com/DauphinDM/nife"
BRANCH = "development"
INSTALL_MANAGER = "https://github.com/DauphinDM/nife-installation-manager"
PACKAGES = "https://dauphindm.github.io/nife-packages/"
ARC_NIFE = "https://github.com/DauphinDM/arc-nife"
HOMEBREW = "https://github.com/DauphinDM/homebrew-nife"
SCOOP = "https://github.com/DauphinDM/scoop-nife"

NIFE_DIR: Path = DEFAULT_NIFE_DIR
VERSION = "0.0.0"
CATALOG: list[dict] = []
ANCHOR_OWNERS: dict[tuple[str, str], tuple[str, str | None]] = {}
ANCHOR_ALIASES: dict[tuple[str, str], tuple[str, str | None]] = {}
PAGE_ANCHORS: dict[str, set[str]] = {}
SOURCE_PAGE_MAP: dict[str, str] = {}
ASSET_MAP: dict[str, str] = {}
WARNINGS: list[str] = []
PAGES: list[dict] = []
PAGE_BY_ID: dict[str, dict] = {}
PAGE_ORDER: list[str] = []

NAV_GROUPS = [
    ("Start here", ["home", "getting-started"]),
    ("Language", ["language", "built-ins", "rules"]),
    ("Reference", ["libraries", "catalog", "abi", "readme", "limits"]),
    ("Guides", ["examples", "engine", "cli", "packaging", "packaging-linux", "packaging-windows", "release-guide", "performance"]),
    ("Internals", ["compiler", "testing", "changelog", "neat", "shaders"]),
]

GROUP_ORDER = ["core", "Math", "Geometry", "Text & paths", "Binary", "Collections", "containers", "Data formats", "Media", "Graphics"]
GROUP_DISPLAY = {"core": "Core", "containers": "Containers"}
GROUP_DESCRIPTIONS = {
    "core": "Opt-in Option and Result enums with presence checks, fallbacks and prefix try propagation.",
    "Math": "Scalar math, deterministic random numbers, statistics, seeded noise, easing curves and interpolation.",
    "Geometry": "Vectors, column-major 4x4 matrices, quaternions, planar geometry and collision predicates.",
    "Text & paths": "ASCII and UTF-8 helpers, buffer text operations, integer formatting, paths and glob matching.",
    "Binary": "Byte-buffer operations, endian reads and writes, hex, Base64, checksums and bit sets.",
    "Collections": "Packed integer lists, maps, queues, heaps, sorting and a checkpoint arena.",
    "containers": "Generic growable owned storage for Copy values.",
    "Data formats": "JSON validation and lookup, CSV, INI, URL codecs, Gregorian dates and LEB128 varints.",
    "Media": "RGB color helpers, canvas image transforms, binary PPM, PCM audio and mono WAV files.",
    "Graphics": "Software canvas, SDL2 windows, OpenGL, Vulkan, WebFrame WebView apps and native Neat UI.",
}

ALLOWED_INLINE_TAGS = {"kbd", "br", "wbr", "sub", "sup", "abbr", "mark", "small", "span", "strong", "em", "b", "i", "code", "s", "u", "del"}
BLOCK_HTML_TAGS = {"p", "div", "details", "summary", "table", "picture", "figure", "figcaption", "aside", "section", "hr", "br", "ul", "ol", "li", "blockquote", "pre", "h1", "h2", "h3", "h4", "h5", "h6", "dl", "dt", "dd"}
PUNCT_ESCAPES = set("\\`*_{}[]()#+-.!|~>")
REFERENCE_DEF_RE = re.compile(
    r"""^ {0,3}\[([^\]\n]+)\]:[ \t]*(?:<([^>\n]+)>|(\S+))(?:[ \t]+(?:"([^"\n]*)"|'([^'\n]*)'|\(([^)\n]*)\)))?[ \t]*$"""
)


def normalize_reference_label(label: str) -> str:
    return " ".join(label.split()).lower()


def parse_reference_definition(line: str) -> tuple[str, str, str] | None:
    match = REFERENCE_DEF_RE.match(line)
    if not match:
        return None
    destination = match.group(2) if match.group(2) is not None else match.group(3)
    title = next((group for group in match.group(4, 5, 6) if group is not None), "")
    return normalize_reference_label(match.group(1)), destination, title


class BuildError(Exception):
    pass


def esc(text: str) -> str:
    return html.escape(str(text), quote=False)


def esc_attr(text: str) -> str:
    return html.escape(str(text), quote=True)


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def read_nife(rel_path: str) -> str:
    path = NIFE_DIR / rel_path
    if not path.is_file():
        raise BuildError(f"missing Nife source file: {path}")
    return read_text(path)


def slugify(text: str) -> str:
    value = plain_text(text).lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or "section"


def plain_text(text: str) -> str:
    value = re.sub(r"`+([^`]*)`+", r"\1", text)
    value = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", value)
    value = re.sub(r"<[^>]+>", "", value)
    value = value.replace("**", "").replace("__", "")
    value = value.replace("*", "").replace("`", "")
    value = html.unescape(value)
    return re.sub(r"\s+", " ", value).strip()


def unique_id(base: str, used: set[str]) -> str:
    candidate = base or "section"
    if candidate not in used:
        used.add(candidate)
        return candidate
    index = 2
    while f"{candidate}-{index}" in used:
        index += 1
    result = f"{candidate}-{index}"
    used.add(result)
    return result


def extract_explicit_ids(fragment: str) -> list[str]:
    return re.findall(r'\bid="([^"]+)"', fragment)


def github_blob(path: str, fragment: str = "") -> str:
    url = f"{GITHUB}/blob/{BRANCH}/{path}"
    return f"{url}#{fragment}" if fragment else url


def extract_fenced_blocks(markdown: str) -> list[dict]:
    lines = markdown.splitlines()
    blocks: list[dict] = []
    i = 0
    while i < len(lines):
        match = re.match(r"^(`{3,}|~{3,})(.*)$", lines[i])
        if not match:
            i += 1
            continue
        fence = match.group(1)
        info = match.group(2).strip()
        lang = info.split()[0] if info else ""
        i += 1
        buffer: list[str] = []
        while i < len(lines):
            if re.match(r"^" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$", lines[i]):
                i += 1
                break
            buffer.append(lines[i])
            i += 1
        blocks.append({"lang": lang, "info": info, "code": "\n".join(buffer)})
    return blocks


def find_code_block(markdown: str, lang: str, needle: str | None = None, occurrence: int = 0) -> str:
    matches = []
    for block in extract_fenced_blocks(markdown):
        if block["lang"] != lang:
            continue
        if needle is not None and needle not in block["code"]:
            continue
        matches.append(block["code"])
    if len(matches) <= occurrence:
        raise BuildError(f"code block not found: lang={lang!r} needle={needle!r}")
    return matches[occurrence]


def find_block_in_section(markdown: str, section_title: str, lang: str, needle: str | None = None, occurrence: int = 0) -> str:
    chunk = extract_section(markdown, section_title)
    return find_code_block(chunk, lang, needle, occurrence)


def extract_section(markdown: str, heading: str, level: int | None = None) -> str:
    lines = markdown.splitlines()
    in_fence = False
    start = None
    found_level = level
    for i, line in enumerate(lines):
        if re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if not match:
            continue
        if start is None:
            if plain_text(match.group(2)) == heading and (level is None or len(match.group(1)) == level):
                start = i
                found_level = len(match.group(1))
        elif len(match.group(1)) <= found_level:
            return "\n".join(lines[start:i]).strip("\n")
    if start is None:
        raise BuildError(f"section not found: {heading!r}")
    return "\n".join(lines[start:]).strip("\n")


def extract_between(markdown: str, start_heading: str, end_heading: str, level: int = 2) -> str:
    lines = markdown.splitlines()
    in_fence = False
    start = None
    found_level = level
    for i, line in enumerate(lines):
        if re.match(r"^ {0,3}(`{3,}|~{3,})", line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        match = re.match(r"^(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if not match:
            continue
        if start is None:
            if plain_text(match.group(2)) == start_heading and len(match.group(1)) <= level:
                start = i
                found_level = len(match.group(1))
        elif len(match.group(1)) <= found_level and plain_text(match.group(2)) == end_heading:
            return "\n".join(lines[start:i]).strip("\n")
    raise BuildError(f"end heading not found after {start_heading!r}: {end_heading!r}")


def strip_h1(markdown: str) -> str:
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r"^#[ \t]+", line):
            return "\n".join(lines[i + 1:]).lstrip("\n")
        break
    return markdown


def strip_leading_heading(markdown: str) -> str:
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        if not line.strip():
            continue
        if re.match(r"^#{1,6}[ \t]+", line):
            return "\n".join(lines[i + 1:]).lstrip("\n")
        break
    return markdown


def shift_headings(markdown: str, from_level: int, to_level: int) -> str:
    lines = markdown.splitlines()
    output: list[str] = []
    in_fence = False
    fence_char = ""
    for line in lines:
        fence_match = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if fence_match:
            marker = fence_match.group(1)
            if not in_fence:
                in_fence = True
                fence_char = marker[0]
            elif marker[0] == fence_char:
                in_fence = False
            output.append(line)
            continue
        if not in_fence:
            heading_match = re.match(r"^(#{1,6})([ \t]+.*)$", line)
            if heading_match and len(heading_match.group(1)) == from_level:
                line = "#" * to_level + heading_match.group(2)
        output.append(line)
    return "\n".join(output)


def strip_readme_hero(markdown: str) -> str:
    lines = markdown.splitlines()
    for i, line in enumerate(lines):
        if line.startswith("I built Nife as a small systems language"):
            return "\n".join(lines[i:]).lstrip("\n")
    raise BuildError("README intro paragraph not found")


def render_code_block(code: str, lang: str = "", label: str | None = None) -> str:
    language = (lang or "text").strip().split()[0].lower()
    safe_lang = re.sub(r"[^a-z0-9_+#-]", "", language) or "text"
    shown = label if label is not None else (lang or "text")
    return (
        '<div class="code-block">\n'
        '  <div class="code-head">'
        f'<span class="code-lang">{esc(shown)}</span>'
        '<button class="copy-btn" type="button" data-copy aria-label="Copy code">'
        '<svg class="icon icon-copy" aria-hidden="true"><use href="#i-copy"/></svg>'
        '<svg class="icon icon-check" aria-hidden="true"><use href="#i-check"/></svg>'
        '<svg class="icon icon-error" aria-hidden="true"><use href="#i-alert"/></svg>'
        '<span class="copy-label">Copy</span></button></div>\n'
        f'  <pre tabindex="0"><code class="language-{esc_attr(safe_lang)}">{esc(code)}</code></pre>\n'
        "</div>"
    )


PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
PNG_MAX_DIMENSION = 16384


def png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < len(PNG_SIGNATURE) + 25 or not data.startswith(PNG_SIGNATURE):
        return None
    offset = len(PNG_SIGNATURE)
    first_chunk = True
    width = 0
    height = 0
    saw_iend = False
    while offset + 12 <= len(data):
        length = struct.unpack(">I", data[offset:offset + 4])[0]
        chunk_type = data[offset + 4:offset + 8]
        if length > len(data) - offset - 12:
            return None
        data_end = offset + 8 + length
        chunk_data = data[offset + 8:data_end]
        stored_crc = struct.unpack(">I", data[data_end:data_end + 4])[0]
        if (zlib.crc32(chunk_type + chunk_data) & 0xFFFFFFFF) != stored_crc:
            return None
        if first_chunk:
            if chunk_type != b"IHDR" or length != 13:
                return None
            width, height = struct.unpack(">II", chunk_data[:8])
            if width < 1 or height < 1 or width > PNG_MAX_DIMENSION or height > PNG_MAX_DIMENSION:
                return None
            first_chunk = False
        elif chunk_type == b"IHDR":
            return None
        elif chunk_type == b"IEND":
            if length != 0:
                return None
            saw_iend = True
            offset = data_end + 4
            break
        offset = data_end + 4
    if first_chunk or not saw_iend or offset != len(data):
        return None
    return width, height


def local_image_dimensions(raw: str, ctx: "LinkContext") -> tuple[int, int] | None:
    value = (raw or "").strip()
    if not value or value.startswith("//"):
        return None
    if re.match(r"^[A-Za-z][A-Za-z0-9+.-]*:", value):
        return None
    path_part = value.split("#", 1)[0].split("?", 1)[0]
    if not path_part:
        return None
    decoded = unquote(path_part)
    if decoded.startswith("/"):
        normalized = posixpath.normpath(decoded.lstrip("/"))
    else:
        normalized = posixpath.normpath(posixpath.join(posixpath.dirname(ctx.source_path), decoded))
    if normalized in (".", "") or normalized.startswith("../"):
        return None
    candidates = [NIFE_DIR / normalized]
    for source_path, site_path in ASSET_MAP.items():
        if site_path == normalized:
            candidates.append(NIFE_DIR / source_path)
            break
    if normalized.startswith("assets/"):
        candidates.append(STATIC_DIR / normalized[len("assets/"):])
    for candidate in candidates:
        if not candidate.is_file():
            continue
        dimensions = png_dimensions(candidate)
        if dimensions:
            return dimensions
    return None


def image_size_attributes(raw: str, ctx: "LinkContext") -> str:
    dimensions = local_image_dimensions(raw, ctx)
    if not dimensions:
        return ""
    return f' width="{dimensions[0]}" height="{dimensions[1]}"'


def rewrite_url(raw: str, ctx: "LinkContext") -> str | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    if raw.startswith("//"):
        return raw
    scheme_match = re.match(r"^([A-Za-z][A-Za-z0-9+.-]*):", raw)
    if scheme_match:
        scheme = scheme_match.group(1).lower()
        if scheme in ("http", "https", "mailto", "tel"):
            return raw
        return None
    if raw.startswith("#"):
        anchor = unquote(raw[1:])
        return resolve_anchor(ctx.source_path, anchor, ctx)
    if "#" in raw:
        path_part, fragment = raw.split("#", 1)
        fragment = unquote(fragment)
    else:
        path_part, fragment = raw, ""
    path_part = path_part.split("?", 1)[0]
    if not path_part:
        return resolve_anchor(ctx.source_path, fragment, ctx) if fragment else None
    decoded = unquote(path_part)
    if decoded.startswith("/"):
        normalized = posixpath.normpath(decoded.lstrip("/"))
    else:
        normalized = posixpath.normpath(posixpath.join(posixpath.dirname(ctx.source_path), decoded))
    if normalized in (".", "") or normalized.startswith("../"):
        return github_blob(decoded.lstrip("/"), fragment)
    if fragment:
        key = (normalized, fragment)
        if key in ANCHOR_ALIASES:
            target_page, target_anchor = ANCHOR_ALIASES[key]
            return make_page_url(ctx, target_page, target_anchor)
        if key in ANCHOR_OWNERS:
            target_page, target_anchor = ANCHOR_OWNERS[key]
            return make_page_url(ctx, target_page, target_anchor)
        if normalized in SOURCE_PAGE_MAP:
            target_page = SOURCE_PAGE_MAP[normalized]
            if fragment in PAGE_ANCHORS.get(target_page, set()):
                return make_page_url(ctx, target_page, fragment)
            WARNINGS.append(f"{ctx.page_url}: missing anchor #{fragment} on {normalized}, linking to page")
            return make_page_url(ctx, target_page, None)
        return github_blob(normalized, fragment)
    if normalized in SOURCE_PAGE_MAP:
        return make_page_url(ctx, SOURCE_PAGE_MAP[normalized], None)
    if normalized in ASSET_MAP:
        return ctx.root + ASSET_MAP[normalized]
    return github_blob(normalized)


def make_page_url(ctx: "LinkContext", target_page: str, anchor: str | None) -> str:
    if target_page == ctx.page_url:
        return f"#{anchor}" if anchor else ctx.root + target_page
    suffix = f"#{anchor}" if anchor else ""
    return ctx.root + target_page + suffix


def resolve_anchor(source: str, anchor: str, ctx: "LinkContext") -> str:
    if not anchor:
        return ctx.root + ctx.page_url
    key = (source, anchor)
    if key in ANCHOR_ALIASES:
        target_page, target_anchor = ANCHOR_ALIASES[key]
        return make_page_url(ctx, target_page, target_anchor)
    if key in ANCHOR_OWNERS:
        target_page, target_anchor = ANCHOR_OWNERS[key]
        return make_page_url(ctx, target_page, target_anchor)
    if anchor in PAGE_ANCHORS.get(ctx.page_url, set()):
        return "#" + anchor
    WARNINGS.append(f"{ctx.page_url} ({source}): missing local anchor #{anchor}, linking to page top")
    return ctx.root + ctx.page_url


class LinkContext:
    def __init__(self, page_url: str, root: str, source_path: str):
        self.page_url = page_url
        self.root = root
        self.source_path = source_path

    def rewrite(self, raw: str) -> str | None:
        return rewrite_url(raw, self)


class SafeHTMLSanitizer(HTMLParser):
    ALLOWED = {
        "p", "br", "details", "summary", "div", "span", "kbd", "sub", "sup", "abbr",
        "strong", "em", "b", "i", "mark", "small", "code", "pre", "ul", "ol", "li",
        "table", "thead", "tbody", "tr", "th", "td", "blockquote", "hr", "a", "img",
        "picture", "source", "figure", "figcaption", "h2", "h3", "h4", "h5", "h6",
        "dl", "dt", "dd",
    }
    SKIP_CONTENT = {"script", "style", "iframe", "object", "embed", "form", "svg"}
    VOID = {"br", "hr", "img", "source", "wbr"}
    GLOBAL_ATTRS = {"class", "title", "aria-label"}
    TAG_ATTRS = {
        "a": {"href"},
        "img": {"src", "alt", "width", "height"},
        "source": {"media"},
        "th": {"colspan", "rowspan", "align"},
        "td": {"colspan", "rowspan", "align"},
    }

    def __init__(self, ctx: LinkContext):
        super().__init__(convert_charrefs=True)
        self.ctx = ctx
        self.parts: list[str] = []
        self.skip_depth = 0

    def clean_attr(self, tag: str, name: str, value: str) -> str | None:
        name = name.lower()
        if name.startswith("on") or not isinstance(value, str):
            return None
        allowed = self.GLOBAL_ATTRS | self.TAG_ATTRS.get(tag, set())
        if name not in allowed:
            return None
        if name == "class":
            return value if re.fullmatch(r"[A-Za-z0-9 _-]+", value) else None
        if name == "align":
            return value.lower() if value.lower() in ("left", "center", "right") else None
        if name in ("href", "src"):
            lower = value.strip().lower()
            if not lower or lower.startswith(("javascript:", "data:", "vbscript:")):
                return None
            if lower.startswith(("http://", "https://", "//")):
                if name == "src":
                    return None
                return value
            rewritten = self.ctx.rewrite(value)
            return rewritten
        return value

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self.SKIP_CONTENT:
            self.skip_depth += 1
            return
        if self.skip_depth or tag not in self.ALLOWED:
            return
        cleaned: list[str] = []
        kept: set[str] = set()
        raw_attrs: dict[str, str] = {}
        for name, value in attrs:
            if value is None:
                continue
            lowered = name.lower()
            raw_attrs[lowered] = value
            clean_value = self.clean_attr(tag, name, value)
            if clean_value is not None:
                cleaned.append(f' {lowered}="{esc_attr(clean_value)}"')
                kept.add(lowered)
        if tag == "img":
            dimensions = local_image_dimensions(raw_attrs.get("src", ""), self.ctx)
            if dimensions:
                width, height = dimensions
                has_width = "width" in kept
                has_height = "height" in kept
                if has_width and not has_height:
                    try:
                        explicit_width = int(raw_attrs.get("width", "").strip())
                    except ValueError:
                        explicit_width = 0
                    if explicit_width > 0:
                        height = max(1, round(explicit_width * height / width))
                    cleaned.append(f' height="{height}"')
                elif has_height and not has_width:
                    try:
                        explicit_height = int(raw_attrs.get("height", "").strip())
                    except ValueError:
                        explicit_height = 0
                    if explicit_height > 0:
                        width = max(1, round(explicit_height * width / height))
                    cleaned.append(f' width="{width}"')
                elif not has_width and not has_height:
                    cleaned.append(f' width="{width}" height="{height}"')
        self.parts.append(f"<{tag}{''.join(cleaned)}>")

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag.lower() not in self.VOID and tag.lower() in self.ALLOWED and not self.skip_depth:
            self.parts.append(f"</{tag.lower()}>")

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self.SKIP_CONTENT:
            self.skip_depth = max(0, self.skip_depth - 1)
            return
        if self.skip_depth or tag not in self.ALLOWED or tag in self.VOID:
            return
        self.parts.append(f"</{tag}>")

    def handle_data(self, data: str) -> None:
        if not self.skip_depth:
            self.parts.append(esc(data))

    def handle_comment(self, data: str) -> None:
        return

    def handle_decl(self, decl: str) -> None:
        return

    def handle_pi(self, data: str) -> None:
        return


def sanitize_html(fragment: str, ctx: LinkContext) -> str:
    parser = SafeHTMLSanitizer(ctx)
    parser.feed(fragment)
    parser.close()
    return "".join(parser.parts).strip()


class MarkdownRenderer:
    def __init__(self, ctx: LinkContext, used_ids: set[str] | None = None):
        self.ctx = ctx
        self.used_ids = set(used_ids or set())
        self.reference_definitions: dict[str, tuple[str, str]] = {}

    def render(self, markdown: str) -> str:
        lines = markdown.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        lines = self.collect_reference_definitions(lines)
        return self.render_blocks(lines)

    def collect_reference_definitions(self, lines: list[str]) -> list[str]:
        output: list[str] = []
        in_fence = False
        fence_char = ""
        for line in lines:
            fence = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
            if fence:
                marker = fence.group(1)
                if not in_fence:
                    in_fence = True
                    fence_char = marker[0]
                elif marker[0] == fence_char:
                    in_fence = False
                output.append(line)
                continue
            if not in_fence:
                definition = parse_reference_definition(line)
                if definition:
                    label, destination, title = definition
                    self.reference_definitions.setdefault(label, (destination, title))
                    continue
            output.append(line)
        return output

    def render_blocks(self, lines: list[str]) -> str:
        output: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            definition = parse_reference_definition(line)
            if definition:
                label, destination, title = definition
                self.reference_definitions.setdefault(label, (destination, title))
                i += 1
                continue
            fence = re.match(r"^ {0,3}(`{3,}|~{3,})(.*)$", line)
            if fence:
                fence_text = fence.group(1)
                info = fence.group(2).strip()
                lang = info.split()[0] if info else ""
                i += 1
                buffer: list[str] = []
                while i < n:
                    if re.match(r"^ {0,3}" + re.escape(fence_text[0]) + "{" + str(len(fence_text)) + r",}\s*$", lines[i]):
                        i += 1
                        break
                    buffer.append(lines[i])
                    i += 1
                output.append(render_code_block("\n".join(buffer), lang))
                continue
            heading = self.match_heading(line)
            if heading:
                level, raw_text = heading
                level = max(2, level)
                heading_id = unique_id(slugify(raw_text), self.used_ids)
                body = self.render_inline(raw_text)
                plain = plain_text(raw_text)
                output.append(
                    f'<h{level} id="{esc_attr(heading_id)}">{body}'
                    f'<a class="heading-anchor" href="#{esc_attr(heading_id)}" aria-label="Permalink to {esc_attr(plain)}">#</a>'
                    f"</h{level}>"
                )
                i += 1
                continue
            if re.match(r"^ {0,3}((\*[ \t]*){3,}|(-[ \t]*){3,}|(_[ \t]*){3,})$", line):
                output.append("<hr>")
                i += 1
                continue
            if re.match(r"^ {0,3}>", line):
                quoted: list[str] = []
                while i < n and re.match(r"^ {0,3}>", lines[i]):
                    quoted.append(re.sub(r"^ {0,3}> ?", "", lines[i]))
                    i += 1
                output.append("<blockquote>\n" + self.render_blocks(quoted) + "\n</blockquote>")
                continue
            if self.is_html_block_start(line):
                raw_lines = [line]
                i += 1
                while i < n and lines[i].strip():
                    raw_lines.append(lines[i])
                    i += 1
                cleaned = sanitize_html("\n".join(raw_lines), self.ctx)
                if cleaned:
                    output.append(cleaned)
                continue
            if i + 1 < n and "|" in line and self.is_table_separator(lines[i + 1]):
                table_html, i = self.parse_table(lines, i)
                output.append(table_html)
                continue
            if self.list_marker(line):
                list_html, i = self.parse_list(lines, i)
                output.append(list_html)
                continue
            if line.startswith("    ") or line.startswith("\t"):
                code_lines: list[str] = []
                while i < n and (lines[i].startswith("    ") or lines[i].startswith("\t") or not lines[i].strip()):
                    if not lines[i].strip():
                        if i + 1 < n and (lines[i + 1].startswith("    ") or lines[i + 1].startswith("\t")):
                            code_lines.append("")
                            i += 1
                            continue
                        break
                    code_lines.append(lines[i][4:] if lines[i].startswith("    ") else lines[i][1:])
                    i += 1
                output.append(render_code_block("\n".join(code_lines), "text"))
                continue
            paragraph: list[str] = []
            while i < n:
                current = lines[i]
                if not current.strip():
                    break
                if paragraph:
                    if self.has_unclosed_code_span("\n".join(paragraph)):
                        paragraph.append(current)
                        i += 1
                        continue
                    if self.match_heading(current) or re.match(r"^ {0,3}(`{3,}|~{3,})", current):
                        break
                    if re.match(r"^ {0,3}((\*[ \t]*){3,}|(-[ \t]*){3,}|(_[ \t]*){3,})$", current):
                        break
                    if re.match(r"^ {0,3}>", current) or self.is_html_block_start(current) or self.list_marker(current):
                        break
                    if i + 1 < n and "|" in current and self.is_table_separator(lines[i + 1]):
                        break
                paragraph.append(current)
                i += 1
            text = "\n".join(paragraph)
            if text.endswith("  "):
                text = text.rstrip() + "<br>"
            output.append("<p>" + self.render_inline(text) + "</p>")
        return "\n".join(part for part in output if part)

    @staticmethod
    def has_unclosed_code_span(text: str) -> bool:
        opening = 0
        i = 0
        while i < len(text):
            if text[i] == "`":
                run = 1
                while i + run < len(text) and text[i + run] == "`":
                    run += 1
                if opening == 0:
                    opening = run
                elif run == opening:
                    opening = 0
                i += run
                continue
            i += 1
        return opening != 0

    @staticmethod
    def match_heading(line: str) -> tuple[int, str] | None:
        match = re.match(r"^ {0,3}(#{1,6})[ \t]+(.+?)[ \t]*#*[ \t]*$", line)
        if not match:
            return None
        return len(match.group(1)), match.group(2).strip()

    @staticmethod
    def is_html_block_start(line: str) -> bool:
        match = re.match(r"^ {0,3}<([A-Za-z][A-Za-z0-9-]*)(?:\s|>|/)", line)
        return bool(match) and match.group(1).lower() in BLOCK_HTML_TAGS

    @staticmethod
    def split_table_row(line: str) -> list[str]:
        text = line.strip()
        if text.startswith("|"):
            text = text[1:]
        if text.endswith("|") and not text.endswith("\\|"):
            text = text[:-1]
        cells: list[str] = []
        buffer: list[str] = []
        in_code = False
        i = 0
        while i < len(text):
            char = text[i]
            if char == "\\" and i + 1 < len(text) and text[i + 1] == "|":
                buffer.append("|")
                i += 2
                continue
            if char == "`":
                in_code = not in_code
                buffer.append(char)
                i += 1
                continue
            if char == "|" and not in_code:
                cells.append("".join(buffer).strip())
                buffer = []
                i += 1
                continue
            buffer.append(char)
            i += 1
        cells.append("".join(buffer).strip())
        return cells

    @classmethod
    def is_table_separator(cls, line: str) -> bool:
        if "-" not in line:
            return False
        if "|" not in line and not line.strip().startswith(":"):
            return False
        cells = cls.split_table_row(line)
        if not cells:
            return False
        return all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)

    def parse_table(self, lines: list[str], i: int) -> tuple[str, int]:
        header = self.split_table_row(lines[i])
        separators = self.split_table_row(lines[i + 1])
        aligns: list[str] = []
        for index in range(len(header)):
            sep = separators[index].strip() if index < len(separators) else "---"
            if sep.startswith(":") and sep.endswith(":"):
                aligns.append("center")
            elif sep.endswith(":"):
                aligns.append("right")
            else:
                aligns.append("left")
        i += 2
        rows: list[list[str]] = []
        while i < len(lines):
            line = lines[i]
            if not line.strip() or "|" not in line:
                break
            if self.match_heading(line) or re.match(r"^ {0,3}(`{3,}|~{3,})", line):
                break
            if not line.lstrip().startswith("|") and self.list_marker(line) is not None:
                break
            cells = self.split_table_row(line)
            cells = (cells + [""] * len(header))[:len(header)]
            rows.append(cells)
            i += 1
        column_classes = ["", "align-center", "align-right"]
        head_cells = []
        for index, cell in enumerate(header):
            cls = column_classes[{"left": 0, "center": 1, "right": 2}[aligns[index]]]
            class_attr = f' class="{cls}"' if cls else ""
            head_cells.append(f'<th scope="col"{class_attr}>{self.render_inline(cell)}</th>')
        body_rows = []
        for row in rows:
            row_cells = []
            for index, cell in enumerate(row):
                cls = column_classes[{"left": 0, "center": 1, "right": 2}[aligns[index]]]
                class_attr = f' class="{cls}"' if cls else ""
                row_cells.append(f'<td{class_attr}>{self.render_inline(cell)}</td>')
            body_rows.append("<tr>" + "".join(row_cells) + "</tr>")
        table_html = (
            '<div class="table-wrap" role="region" aria-label="Scrollable table" tabindex="0">\n'
            "<table>\n<thead>\n<tr>" + "".join(head_cells) + "</tr>\n</thead>\n"
            + ("<tbody>\n" + "\n".join(body_rows) + "\n</tbody>\n" if body_rows else "")
            + "</table>\n</div>"
        )
        return table_html, i

    @staticmethod
    def list_marker(line: str) -> tuple[int, str, bool, int, int, str] | None:
        match = re.match(r"^([ \t]*)([-*+]|(\d+)[.)])([ \t]+)(.*)$", line)
        if not match:
            return None
        indent = len(match.group(1).expandtabs(4))
        marker = match.group(2)
        ordered = match.group(3) is not None
        number = int(match.group(3)) if ordered else 0
        gap = max(1, len(match.group(4).expandtabs(4)))
        return indent, marker, ordered, number, gap, match.group(5)

    @staticmethod
    def strip_indent(line: str, amount: int) -> str:
        removed = 0
        i = 0
        while i < len(line) and removed < amount and line[i] in " \t":
            if line[i] == "\t":
                step = 4 - (removed % 4)
                if removed + step > amount:
                    step = amount - removed
                removed += step
            else:
                removed += 1
            i += 1
        return line[i:]

    def parse_list(self, lines: list[str], i: int) -> tuple[str, int]:
        first = self.list_marker(lines[i])
        assert first is not None
        base_indent, _, ordered, start_number, _, _ = first
        items_html: list[str] = []
        n = len(lines)
        while i < n:
            marker = self.list_marker(lines[i])
            if not marker or marker[0] != base_indent or marker[2] != ordered:
                break
            indent, marker_text, is_ordered, number, gap, content = marker
            content_indent = indent + len(marker_text) + gap
            item_lines = [content]
            i += 1
            while i < n:
                current = lines[i]
                if not current.strip():
                    j = i + 1
                    while j < n and not lines[j].strip():
                        j += 1
                    if j >= n:
                        i = j
                        break
                    next_marker = self.list_marker(lines[j])
                    next_indent = len(lines[j][:len(lines[j]) - len(lines[j].lstrip(" \t"))].expandtabs(4))
                    if next_marker and next_marker[0] <= base_indent:
                        i = j
                        break
                    if next_indent <= base_indent:
                        i = j
                        break
                    item_lines.append("")
                    i += 1
                    continue
                next_marker = self.list_marker(current)
                if next_marker and next_marker[0] <= base_indent:
                    break
                leading = current[:len(current) - len(current.lstrip(" \t"))]
                current_indent = len(leading.expandtabs(4))
                if current_indent > base_indent:
                    item_lines.append(self.strip_indent(current, min(content_indent, current_indent)))
                    i += 1
                    continue
                break
            while item_lines and not item_lines[-1].strip():
                item_lines.pop()
            if item_lines:
                items_html.append("<li>" + self.render_list_item(item_lines) + "</li>")
            if i >= n:
                break
            next_item = self.list_marker(lines[i])
            if not next_item or next_item[0] != base_indent or next_item[2] != ordered:
                break
        tag = "ol" if ordered else "ul"
        start_attr = f' start="{start_number}"' if ordered and start_number != 1 else ""
        return f"<{tag}{start_attr}>\n" + "\n".join(items_html) + f"\n</{tag}>", i

    def render_list_item(self, item_lines: list[str]) -> str:
        simple = True
        for line in item_lines:
            if not line.strip():
                simple = False
                break
            if self.match_heading(line) or self.list_marker(line) or re.match(r"^ {0,3}(`{3,}|~{3,}|>)", line):
                simple = False
                break
            if re.match(r"^ {0,3}((\*[ \t]*){3,}|(-[ \t]*){3,}|(_[ \t]*){3,})$", line):
                simple = False
                break
        if simple:
            return self.render_inline("\n".join(item_lines))
        return "\n" + self.render_blocks(item_lines) + "\n"

    def render_inline(self, text: str, in_link: bool = False) -> str:
        output: list[str] = []
        i = 0
        n = len(text)
        while i < n:
            char = text[i]
            if char == "\\" and i + 1 < n and text[i + 1] in PUNCT_ESCAPES:
                output.append(esc(text[i + 1]))
                i += 2
                continue
            if char == "`":
                run = 1
                while i + run < n and text[i + run] == "`":
                    run += 1
                end = text.find("`" * run, i + run)
                if end != -1:
                    code = text[i + run:end]
                    if len(code) > 2 and code.startswith(" ") and code.endswith(" ") and code.strip():
                        code = code[1:-1]
                    output.append("<code>" + esc(code) + "</code>")
                    i = end + run
                    continue
                output.append("`" * run)
                i += run
                continue
            if char == "!" and i + 1 < n and text[i + 1] == "[" and not in_link:
                parsed = self.parse_link(text, i + 1) or self.parse_reference_link(text, i + 1)
                if parsed:
                    label, dest, title, end = parsed
                    url = self.ctx.rewrite(dest)
                    if url:
                        alt = plain_text(label)
                        title_attr = f' title="{esc_attr(title)}"' if title else ""
                        size_attr = image_size_attributes(dest, self.ctx)
                        output.append(f'<img src="{esc_attr(url)}" alt="{esc_attr(alt)}"{title_attr}{size_attr} loading="lazy" decoding="async">')
                        i = end
                        continue
            if char == "[" and not in_link:
                parsed = self.parse_link(text, i) or self.parse_reference_link(text, i)
                if parsed:
                    label, dest, title, end = parsed
                    url = self.ctx.rewrite(dest)
                    if url:
                        title_attr = f' title="{esc_attr(title)}"' if title else ""
                        external = bool(re.match(r"^https?://", url))
                        target_attr = ' target="_blank" rel="noopener noreferrer"' if external else ""
                        output.append(f'<a href="{esc_attr(url)}"{title_attr}{target_attr}>{self.render_inline(label, in_link=True)}</a>')
                    else:
                        output.append(self.render_inline(label, in_link=True))
                    i = end
                    continue
            if char == "<":
                auto = re.match(r"^<(https?://[^>\s]+)>", text[i:])
                if auto:
                    url = auto.group(1)
                    output.append(f'<a href="{esc_attr(url)}" target="_blank" rel="noopener noreferrer">{esc(url)}</a>')
                    i += len(auto.group(0))
                    continue
                tag_match = re.match(r"^</?([A-Za-z][A-Za-z0-9]*)(?:\s[^<>]*?)?/?>", text[i:])
                if tag_match and tag_match.group(1).lower() in ALLOWED_INLINE_TAGS:
                    tag = tag_match.group(1).lower()
                    raw_tag = tag_match.group(0)
                    if raw_tag.startswith("</"):
                        if tag != "br":
                            output.append(f"</{tag}>")
                    elif tag == "br":
                        output.append("<br>")
                    else:
                        output.append(f"<{tag}>")
                    i += len(raw_tag)
                    continue
                output.append("&lt;")
                i += 1
                continue
            if char == "&":
                output.append("&amp;")
                i += 1
                continue
            if char == ">" :
                output.append("&gt;")
                i += 1
                continue
            if text.startswith("**", i) or text.startswith("__", i):
                delimiter = text[i:i + 2]
                end = text.find(delimiter, i + 2)
                if end > i + 2:
                    inner = self.render_inline(text[i + 2:end], in_link=in_link)
                    output.append(f"<strong>{inner}</strong>")
                    i = end + 2
                    continue
            if text.startswith("~~", i):
                end = text.find("~~", i + 2)
                if end > i + 2:
                    output.append("<del>" + self.render_inline(text[i + 2:end], in_link=in_link) + "</del>")
                    i = end + 2
                    continue
            if char == "*" and i + 1 < n and not text[i + 1].isspace() and not text.startswith("**", i):
                end = i + 1
                while True:
                    end = text.find("*", end)
                    if end == -1:
                        break
                    if end > i + 1 and not text[end - 1].isspace() and not text.startswith("**", end):
                        break
                    end += 1
                if end != -1 and end > i + 1:
                    output.append("<em>" + self.render_inline(text[i + 1:end], in_link=in_link) + "</em>")
                    i = end + 1
                    continue
            if char == "_" and i + 1 < n and not text[i + 1].isspace() and (i == 0 or not text[i - 1].isalnum()):
                end = i + 1
                while True:
                    end = text.find("_", end)
                    if end == -1:
                        break
                    following_ok = end + 1 >= n or not text[end + 1].isalnum()
                    if end > i + 1 and not text[end - 1].isspace() and following_ok:
                        break
                    end += 1
                if end != -1 and end > i + 1:
                    output.append("<em>" + self.render_inline(text[i + 1:end], in_link=in_link) + "</em>")
                    i = end + 1
                    continue
            output.append(esc(char))
            i += 1
        return "".join(output)

    def parse_reference_link(self, text: str, start: int) -> tuple[str, str, str, int] | None:
        if start >= len(text) or text[start] != "[":
            return None
        depth = 0
        i = start
        while i < len(text):
            char = text[i]
            if char == "\\":
                i += 2
                continue
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if i >= len(text) or depth != 0:
            return None
        label = text[start + 1:i]
        if i + 1 >= len(text) or text[i + 1] != "[":
            return None
        close = text.find("]", i + 2)
        if close == -1:
            return None
        reference = text[i + 2:close].strip() or label
        key = normalize_reference_label(reference)
        if key not in self.reference_definitions:
            return None
        destination, title = self.reference_definitions[key]
        return label, destination, title, close + 1

    @staticmethod
    def parse_link(text: str, start: int) -> tuple[str, str, str, int] | None:
        if start >= len(text) or text[start] != "[":
            return None
        depth = 0
        i = start
        while i < len(text):
            char = text[i]
            if char == "\\":
                i += 2
                continue
            if char == "[":
                depth += 1
            elif char == "]":
                depth -= 1
                if depth == 0:
                    break
            i += 1
        if i >= len(text) or depth != 0:
            return None
        label = text[start + 1:i]
        j = i + 1
        if j >= len(text) or text[j] != "(":
            return None
        j += 1
        while j < len(text) and text[j] in " \t":
            j += 1
        if j < len(text) and text[j] == "<":
            end_dest = text.find(">", j + 1)
            if end_dest == -1:
                return None
            dest = text[j + 1:end_dest]
            j = end_dest + 1
        else:
            dest_chars: list[str] = []
            paren_depth = 0
            while j < len(text):
                char = text[j]
                if char == "\\" and j + 1 < len(text):
                    dest_chars.append(text[j + 1])
                    j += 2
                    continue
                if char == "(":
                    paren_depth += 1
                elif char == ")":
                    if paren_depth == 0:
                        break
                    paren_depth -= 1
                elif char in " \t\n" and paren_depth == 0:
                    break
                dest_chars.append(char)
                j += 1
            dest = "".join(dest_chars)
        while j < len(text) and text[j] in " \t":
            j += 1
        title = ""
        if j < len(text) and text[j] in "\"'":
            quote = text[j]
            end_title = text.find(quote, j + 1)
            if end_title == -1:
                return None
            title = text[j + 1:end_title]
            j = end_title + 1
            while j < len(text) and text[j] in " \t":
                j += 1
        if j >= len(text) or text[j] != ")":
            return None
        return label, dest, title, j + 1


class ProseHeadingParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.headings: list[dict] = []
        self._heading: dict | None = None
        self._anchor_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: value or "" for name, value in attrs}
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._heading = {"level": int(tag[1]), "id": attributes.get("id", ""), "parts": [], "anchor": 0}
            self._anchor_depth = 0
        elif tag == "a" and self._heading is not None:
            classes = attributes.get("class", "").split()
            if "heading-anchor" in classes:
                self._anchor_depth += 1

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: value or "" for name, value in attrs}
        if "id" in attributes:
            self.ids.append(attributes["id"])

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._heading is not None and self._anchor_depth > 0:
            self._anchor_depth -= 1
        if tag in ("h1", "h2", "h3", "h4", "h5", "h6") and self._heading is not None:
            text = re.sub(r"\s+", " ", "".join(self._heading["parts"])).strip()
            if self._heading["id"] and text:
                self.headings.append({"level": self._heading["level"], "id": self._heading["id"], "text": text})
            self._heading = None

    def handle_data(self, data: str) -> None:
        if self._heading is not None and self._anchor_depth == 0:
            self._heading["parts"].append(data)


class SearchSectionParser(HTMLParser):
    def __init__(self, page_title: str, page_path: str, section_label: str):
        super().__init__(convert_charrefs=True)
        self.page_title = page_title
        self.page_path = page_path
        self.section_label = section_label
        self.entries: list[dict] = []
        self._current: dict | None = None
        self._buffer: list[str] = []
        self._heading: dict | None = None
        self._anchor_depth = 0
        self._skip_depth = 0
        self._active_h2 = ""
        self._active_h3 = ""
        self._flush_untitled()

    def _flush_untitled(self) -> None:
        self._current = {"title": self.page_title, "anchor": None, "headings": self.page_title, "parts": []}

    def _finish_current(self) -> None:
        if not self._current:
            return
        text = re.sub(r"\s+", " ", " ".join(self._current["parts"])).strip()
        if text:
            anchor = self._current["anchor"]
            url = self.page_path + (f"#{anchor}" if anchor else "")
            self.entries.append({
                "title": self._current["title"],
                "page": self.page_title,
                "section": self.section_label,
                "url": url,
                "headings": self._current["headings"],
                "text": text,
            })

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name: value or "" for name, value in attrs}
        if tag in ("script", "style", "button", "svg"):
            self._skip_depth += 1
            return
        if tag in ("h2", "h3", "h4") and not self._skip_depth and attributes.get("id"):
            self._finish_current()
            self._heading = {"level": int(tag[1]), "id": attributes.get("id", ""), "parts": []}
            self._anchor_depth = 0
        elif tag == "a" and self._heading is not None:
            classes = attributes.get("class", "").split()
            if "heading-anchor" in classes:
                self._anchor_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "button", "svg"):
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if tag == "a" and self._heading is not None and self._anchor_depth > 0:
            self._anchor_depth -= 1
        if tag in ("h2", "h3", "h4") and self._heading is not None and not self._skip_depth:
            title = re.sub(r"\s+", " ", "".join(self._heading["parts"])).strip()
            anchor = self._heading["id"]
            if tag == "h2":
                self._active_h2 = title
                self._active_h3 = ""
                headings = title
            elif tag == "h3":
                self._active_h3 = title
                headings = (self._active_h2 + " " + title).strip()
            else:
                headings = " ".join(part for part in (self._active_h2, self._active_h3, title) if part)
            self._current = {"title": title or self.page_title, "anchor": anchor or None, "headings": headings, "parts": [title]}
            self._heading = None

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._heading is not None:
            if self._anchor_depth == 0:
                self._heading["parts"].append(data)
            return
        if self._current is not None:
            self._current["parts"].append(data)

    def close(self) -> None:
        super().close()
        self._finish_current()


def toc_entries_from_html(body_html: str) -> list[dict]:
    parser = ProseHeadingParser()
    parser.feed(body_html)
    parser.close()
    return parser.headings


def scan_markdown_headings(markdown: str, used_ids: set[str]) -> list[dict]:
    lines = markdown.replace("\r\n", "\n").split("\n")
    in_fence = False
    fence_char = ""
    headings: list[dict] = []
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
        if not match:
            continue
        level = max(2, len(match.group(1)))
        heading_id = unique_id(slugify(match.group(2)), used_ids)
        headings.append({"level": level, "id": heading_id, "text": plain_text(match.group(2))})
    return headings


def page_root(path: str) -> str:
    return "../" * (len(path.split("/")) - 1)


def page_url(root: str, site_path: str, anchor: str | None = None) -> str:
    return root + site_path + (f"#{anchor}" if anchor else "")


def catalog_groups() -> list[dict]:
    groups: dict[str, list[dict]] = {}
    for item in CATALOG:
        groups.setdefault(item["group"], []).append(item)
    result = []
    for group in GROUP_ORDER:
        result.append({"raw": group, "name": GROUP_DISPLAY.get(group, group), "modules": groups.get(group, [])})
    for group, modules in groups.items():
        if group not in GROUP_ORDER:
            result.append({"raw": group, "name": GROUP_DISPLAY.get(group, group), "modules": modules})
    return result


def group_anchor(group: dict) -> str:
    return "group-" + slugify(group["name"])


def group_anchor_by_raw(raw_group: str) -> str:
    return "group-" + slugify(GROUP_DISPLAY.get(raw_group, raw_group))


def icon(name: str, cls: str = "icon") -> str:
    return f'<svg class="{cls}" aria-hidden="true"><use href="#i-{name}"/></svg>'


def copy_button(label: str = "Copy") -> str:
    return (
        f'<button class="copy-btn" type="button" data-copy aria-label="{esc_attr(label)}">'
        '<svg class="icon icon-copy" aria-hidden="true"><use href="#i-copy"/></svg>'
        '<svg class="icon icon-check" aria-hidden="true"><use href="#i-check"/></svg>'
        '<svg class="icon icon-error" aria-hidden="true"><use href="#i-alert"/></svg>'
        '<span class="copy-label">Copy</span></button>'
    )


def catalog_search_blob(module: dict, group_raw: str) -> str:
    raw = " ".join([module["name"], group_raw, module["description"], *module.get("requires", [])]).lower()
    return " ".join(raw.split())


def build_catalog_html(root: str) -> str:
    groups = catalog_groups()
    total = sum(len(group["modules"]) for group in groups)
    jump_links = "".join(
        f'<a class="catalog-jump-link" href="#{group_anchor(group)}">{esc(group["name"])} <span>{len(group["modules"])}</span></a>'
        for group in groups
    )
    sections: list[str] = []
    for group in groups:
        entries: list[str] = []
        heading_id = group_anchor(group)
        for module in group["modules"]:
            name = module["name"]
            requires = module.get("requires", [])
            if requires:
                dep_links = ", ".join(
                    f'<a href="#{group_anchor_by_raw(next((item["group"] for item in CATALOG if item["name"] == dep), group["raw"]))}">{esc(dep)}</a>'
                    for dep in requires
                )
                requires_html = f'<span>requires {dep_links}</span>'
            else:
                requires_html = '<span>no Nife deps</span>'
            source = github_blob(f"lib/{name}.nife")
            search_blob = catalog_search_blob(module, group["raw"])
            entries.append(
                f'<article class="module-entry" data-module-card data-group="{esc_attr(group["raw"])}" data-search="{esc_attr(search_blob)}">\n'
                f'  <div class="module-entry-head"><h3>{esc(name)}</h3></div>\n'
                f'  <p>{esc(module["description"])}</p>\n'
                f'  <p class="module-meta">{requires_html}'
                f'<span>group <a href="#{heading_id}">{esc(group["name"])}</a></span>'
                f'<a class="module-source" href="{esc_attr(source)}" target="_blank" rel="noopener noreferrer">lib/{esc(name)}.nife {icon("external")}</a></p>\n'
                f'  <div class="module-using"><code>using {esc(name)};</code>{copy_button(f"Copy using {name} directive")}</div>\n'
                "</article>"
            )
        sections.append(
            f'<section class="catalog-group" data-catalog-group data-group="{esc_attr(group["raw"])}">\n'
            f'  <div class="catalog-group-head"><h2 id="{heading_id}">{esc(group["name"])}</h2>'
            f'<span class="catalog-group-count">{len(group["modules"])} {"module" if len(group["modules"]) == 1 else "modules"}</span>'
            f'<p>{esc(GROUP_DESCRIPTIONS.get(group["raw"], ""))}</p></div>\n'
            f'  <div class="module-list">\n' + "\n".join(entries) + "\n  </div>\n"
            "</section>"
        )
    return (
        f'<p class="catalog-intro"><strong>{total} modules in {len(groups)} groups.</strong> Every module is plain Nife source under <code>lib/</code> and installs with the compiler. Add <code>using Name;</code> to load a module and its dependencies automatically, or use selective and alias imports.</p>\n'
        '<div class="catalog-toolbar">\n'
        '  <label class="sr-only" for="catalog-search">Filter library modules</label>\n'
        '  <div class="catalog-search-wrap">' + icon("search") +
        '<input class="catalog-search-input" id="catalog-search" type="search" placeholder="Filter modules by name, group or description…" autocomplete="off" data-catalog-search></div>\n'
        f'  <nav class="catalog-jump" aria-label="Jump to library group">{jump_links}</nav>\n'
        "</div>\n"
        f'<p class="catalog-status" data-catalog-status aria-live="polite">Showing {total} of {total} modules in {len(groups)} groups.</p>\n'
        + "\n".join(sections) +
        '\n<div class="catalog-empty" data-catalog-empty>No modules match that filter. Try a module name, group, or a word from its description.</div>\n'
        '<div class="catalog-sources">'
        '<h2 id="catalog-source">Source and layout</h2>'
        '<p>The catalog is generated from <code>lib/catalog.json</code>. Each entry links to its <code>lib/&lt;Name&gt;.nife</code> source in the Nife repository. Packaging uses the same catalog to build <code>lib-&lt;lowercase-name&gt;</code> components and include module dependencies.</p>'
        "</div>"
    )


def build_docs_home_html(root: str, total_modules: int, total_groups: int) -> str:
    def row(title: str, desc: str, href: str, more: str) -> str:
        return (
            f'<a class="doc-index-row" href="{esc_attr(href)}">'
            f'<span class="doc-index-title">{esc(title)}</span>'
            f'<span class="doc-index-desc">{esc(desc)}</span>'
            f'<span class="doc-index-more">{esc(more)} {icon("arrow-right")}</span>'
            "</a>"
        )

    start_rows = "\n".join([
        row("Getting Started", "Install Nife from a release or build it from source, then compile your first program for Linux or Windows.", page_url(root, "docs/getting-started.html"), "Install & quick start"),
        row("Language Guide", "Ownership, matching, values and aggregates, generics and constants, operators, imports, delegates, closures and C interop.", page_url(root, "docs/language/index.html"), "Read the guide"),
        row("Built-ins & Standard Library", "Compiler built-ins and the complete library API: Stack, Option/Result, text, math, geometry, data formats, media, graphics, WebFrame, Neat, OpenGL and Vulkan.", page_url(root, "docs/reference/libraries.html"), "Library reference"),
        row("Standard Library Catalog", f"Browse all {total_modules} modules in {total_groups} groups with descriptions, dependencies and using directives.", page_url(root, "docs/reference/catalog.html"), "Open catalog browser"),
    ])
    deeper_rows = "\n".join([
        row("Language Rules & Edge Cases", "The implementation-level rules for bindings, loops, constants, operators, closures, ownership, views, structs, enums, generics, interfaces and FFI.", page_url(root, "docs/language/rules.html"), "Read every rule"),
        row("Compiler Built-ins", "Args, Str, Buffer, bit reinterpretation, Console and File calls with bounds, failure and exit-code semantics.", page_url(root, "docs/language/built-ins.html"), "Built-in reference"),
        row("Examples", "Landscape rasterizer, SDL2 preview, OpenGL crystal, Vulkan scene, BMP utility, wc, codec, stats, terrain, tone and generics.", page_url(root, "docs/examples.html"), "Build the examples"),
        row("Engine & Plugin ABI", "The .NET 10 C# host, its eight C-ABI gameplay exports, headless verification, controls and Unity P/Invoke integration.", page_url(root, "docs/engine.html"), "Engine guide"),
        row("CLI", "nifec flags, target selection, shared libraries, library discovery, exit codes and diagnostics.", page_url(root, "docs/cli.html"), "Command line"),
        row("Packaging & Release Guide", "Local builds, library components, signed package repositories, installers, release channels and signing caveats.", page_url(root, "docs/packaging.html"), "Packaging guide"),
        row("Performance & Benchmarks", "Baseline-to-current medians, the deterministic bench harness and the Pass 73 head-to-head numbers against Rust.", page_url(root, "docs/performance.html"), "Performance notes"),
        row("Compiler Source", "Source map, compilation pipeline, runtime routines, ELF64/PE32+ emitters and compiler limits.", page_url(root, "docs/compiler.html"), "Compiler internals"),
        row("Testing", "CTest targets, integration fixtures, Linux/Windows/Wine checks, installer tests, WebFrame/Neat checks and Vulkan/OpenGL tests.", page_url(root, "docs/testing.html"), "Test reference"),
        row("Changelog", "Unreleased work and every release through v" + VERSION + ", including added features, fixes, performance and tests.", page_url(root, "docs/changelog.html"), "Release history"),
        row("Limits & Status", "Documented language, compiler and ABI limits, engine demo limitations, native Windows verification status and license/signing notes.", page_url(root, "docs/reference/limits.html"), "Read the limits"),
        row("Neat UI", "XML/CSS markup, native GTK 3/Win32 helper, runtime bridge and tooling notes.", page_url(root, "docs/neat.html"), "Neat reference"),
        row("Vulkan Shaders", "GLSL 450 shader pair, push-constant layout and SPIR-V regeneration commands.", page_url(root, "docs/shaders.html"), "Shader notes"),
    ])
    source_links = [
        ("README.md", "docs/reference/readme.html"),
        ("lib/README.md", "docs/reference/libraries.html"),
        ("lib/catalog.json", "docs/reference/catalog.html"),
        ("examples/README.md", "docs/examples.html"),
        ("engine/README.md", "docs/engine.html"),
        ("packaging/README.md", "docs/packaging.html"),
        ("packaging/linux/README.md", "docs/packaging-linux.html"),
        ("packaging/windows/README.md", "docs/packaging-windows.html"),
        ("RELEASE_GUIDE.md", "docs/release-guide.html"),
        ("tests/README.md", "docs/testing.html"),
        ("src/README.md", "docs/compiler.html"),
        ("CHANGELOG.md", "docs/changelog.html"),
        ("tools/neat/README.md", "docs/neat.html"),
        ("shaders/README.md", "docs/shaders.html"),
    ]
    sources_list = "".join(
        f'<li><a href="{page_url(root, target)}">{esc(source)}</a>'
        f'<a class="source-repo" href="{github_blob(source)}" target="_blank" rel="noopener noreferrer" '
        f'aria-label="Open {esc_attr(source)} in the Nife repository">GitHub source {icon("external")}</a></li>'
        for source, target in source_links
    )
    return (
        '<div class="docs-home">\n'
        '  <p class="docs-home-lead"><strong>Everything about Nife, in one place.</strong> Start with Getting Started, go deep in the language and library references, then use the search button in the header, or press <kbd>/</kbd> on any docs page, to search titles, headings and full text across all pages.</p>\n'
        '  <p class="docs-home-meta">'
        f'<span><strong>v{esc(VERSION)}</strong> stable release</span>'
        f'<span><strong>{total_modules}</strong> modules in {total_groups} groups</span>'
        '<span><strong>11</strong> runnable examples</span>'
        '<span><strong>2</strong> targets: Linux ELF64, Windows PE32+</span>'
        '</p>\n'
        '</div>\n'
        '<h2 id="start-here">Start here</h2>\n'
        f'<div class="doc-index">\n{start_rows}\n</div>\n'
        '<h2 id="go-deeper">Go deeper</h2>\n'
        f'<div class="doc-index">\n{deeper_rows}\n</div>\n'
        '<h2 id="sources">Content sources</h2>\n'
        '<p>Every page on this docs site is generated from checked-in Nife repository content: Markdown guides, the library catalog, and verified snippets from the README. The links below show where each major page comes from.</p>\n'
        '<ul class="source-list">\n' + sources_list + "\n</ul>"
    )


def build_curated_pages() -> None:
    readme = read_nife("README.md")
    lib_readme = read_nife("lib/README.md")
    tests_readme = read_nife("tests/README.md")
    total_modules = len(CATALOG)
    total_groups = len(catalog_groups())

    def pre_for(root: str, body: str) -> str:
        return body.replace("{root}", root)

    specs: list[dict] = []

    specs.append({
        "id": "home", "path": "docs/index.html", "nav": "Docs Home",
        "title": "Nife documentation",
        "description": "Everything about Nife: getting started, the language, built-ins, all 48 libraries, examples, engine, CLI, packaging, performance, compiler internals and changelog.",
        "eyebrow": "Documentation", "group_label": "Start here", "sources": [], "html": build_docs_home_html,
        "toc_levels": (2,),
    })

    specs.append({
        "id": "getting-started", "path": "docs/getting-started.html", "nav": "Getting Started",
        "title": "Getting started with Nife",
        "description": f"Install Nife {VERSION} from a release or build it from source, then compile and run your first program for Linux x64 or Windows x64.",
        "eyebrow": "Start here", "group_label": "Start here", "sources": ["README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note">' + icon("download") +
            f'<p><strong>In a hurry?</strong> Grab Nife {esc(VERSION)} from the <a href="{root}download.html">download page</a>, then follow the quick start below. Source builds need CMake 3.20+ and a C++20 compiler.</p></aside>'
        ),
        "parts": [{"source": "README.md", "markdown": extract_between(readme, "Why Nife?", "Language")}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "language", "path": "docs/language/index.html", "nav": "Language Guide",
        "title": "Language guide",
        "description": "Nife's language guide: memory and ownership, control flow and matching, values and aggregates, generics and constants, operators, imports, delegates, closures and C interop.",
        "eyebrow": "Language", "group_label": "Language", "sources": ["README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note">' + icon("book") +
            f'<p><strong>How to read this guide.</strong> These sections cover the language surface with compiling examples. For compiler built-ins see <a href="{root}docs/language/built-ins.html">Built-ins</a>; for the implementation-level rules and edge cases see <a href="{root}docs/language/rules.html">Language Rules</a>; for every library API see the <a href="{root}docs/reference/libraries.html">Libraries &amp; API reference</a>.</p></aside>'
        ),
        "parts": [{"source": "README.md", "markdown": shift_headings(strip_leading_heading(extract_section(readme, "Language")), 3, 2)}],
        "toc_levels": (2, 3),
    })

    specs.append({
        "id": "built-ins", "path": "docs/language/built-ins.html", "nav": "Built-ins",
        "title": "Built-ins",
        "description": "Compiler built-in calls available through using std: Args, Str, Buffer, bit reinterpretation, Console and File operations, with exact bounds, failure and exit-code rules.",
        "eyebrow": "Language · Built-ins", "group_label": "Language", "sources": ["lib/README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note" id="built-ins">' + icon("code") +
            '<p><strong><code>std</code> is built in.</strong> Add <code>using std;</code> to a file to call the built-ins by name, or write <code>std.Console.WriteLine(...)</code> without a using directive.</p></aside>'
        ),
        "parts": [{"source": "lib/README.md", "markdown": shift_headings(strip_leading_heading(extract_section(lib_readme, "Built-ins")), 3, 2)}],
        "toc_levels": (2,),
    })

    rules_raw = extract_section(lib_readme, "Language rules worth knowing")
    rules_body = strip_leading_heading(rules_raw)
    rules_lines: list[str] = []
    for line in rules_body.splitlines():
        match = re.match(r"^- \*\*(.+?)\.\*\*\s*(.*)$", line)
        if match:
            rules_lines.append(f"### {match.group(1).strip()}")
            rules_lines.append("")
            rules_lines.append(match.group(2).strip())
            rules_lines.append("")
        else:
            rules_lines.append(line)
    rules_markdown = "\n".join(rules_lines).strip() + "\n"

    specs.append({
        "id": "rules", "path": "docs/language/rules.html", "nav": "Language Rules",
        "title": "Language rules & edge cases",
        "description": "The detailed rules behind Nife's semantics: bindings, loops, imports, constants, operators, closures, ownership, views, structs, enums, generics, interfaces and FFI.",
        "eyebrow": "Language · Rules reference", "group_label": "Language", "sources": ["lib/README.md"],
        "pre_html": lambda root: pre_for(root,
            '<h2 id="language-rules-worth-knowing">Language rules worth knowing</h2>'
            '<p>These are the implementation-level rules, diagnostics and edge cases for Nife ' + esc(VERSION) + '. Every rule links directly; use the page outline or full-text search to jump to a topic.</p>'
        ),
        "parts": [{"source": "lib/README.md", "markdown": rules_markdown}],
        "toc_levels": (2, 3),
    })

    specs.append({
        "id": "libraries", "path": "docs/reference/libraries.html", "nav": "Libraries & API",
        "title": "Libraries & API",
        "description": "The complete reusable library reference: Stack, Option/Result and try, text, math, geometry, binary data, collections, data formats, media, Graphics, Window, WebFrame, Neat, OpenGL and Vulkan.",
        "eyebrow": "Reference · Standard library", "group_label": "Reference", "sources": ["lib/README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note">' + icon("layers") +
            f'<p><strong>Looking for a specific module?</strong> The <a href="{root}docs/reference/catalog.html">Standard Library Catalog</a> lists all {total_modules} modules in {total_groups} groups with dependencies and <code>using</code> directives. Compiler built-ins live in <a href="{root}docs/language/built-ins.html">Built-ins</a>.</p></aside>'
        ),
        "parts": [{"source": "lib/README.md", "markdown": extract_section(lib_readme, "Reusable libraries")}],
        "toc_levels": (2, 3, 4),
    })

    specs.append({
        "id": "catalog", "path": "docs/reference/catalog.html", "nav": "Library Catalog",
        "title": "Standard library catalog",
        "description": f"Browse all {total_modules} Nife library modules across {total_groups} groups. See each module's purpose, dependencies and using directive; filter by name, group or description.",
        "eyebrow": "Reference · Catalog", "group_label": "Reference", "sources": ["lib/catalog.json"],
        "html": lambda root: build_catalog_html(root), "toc_levels": (2,),
    })

    abi_markdown = "\n\n".join([
        extract_section(lib_readme, "Shared libraries and exports"),
        extract_section(lib_readme, "Native calls"),
        extract_section(lib_readme, "Output formats"),
    ])
    specs.append({
        "id": "abi", "path": "docs/reference/abi.html", "nav": "Shared Libraries & ABI",
        "title": "Shared libraries, native calls & output formats",
        "description": "Nife's C-ABI exports, shared library layout, native extern calls, numeric-only struct rules and exact ELF64 / PE32+ output formats.",
        "eyebrow": "Reference · C ABI & output", "group_label": "Reference", "sources": ["lib/README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note">' + icon("cube") +
            f'<p><strong>Crossing the C boundary.</strong> Shared libraries use the platform C ABI with scalar and numeric-only struct signatures. See the <a href="{root}docs/engine.html">Engine &amp; plugin ABI</a> guide for a complete C# host and the <a href="{root}docs/reference/limits.html">Limits &amp; Status</a> page for unsupported ABI cases.</p></aside>'
        ),
        "parts": [{"source": "lib/README.md", "markdown": abi_markdown}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "readme", "path": "docs/reference/readme.html", "nav": "Full README",
        "title": "Full README",
        "description": "The complete Nife README: overview, install, quick start, language summary, libraries, examples, engine plugin, performance, command line, tests, limits and documentation index.",
        "eyebrow": "Reference · Repository overview", "group_label": "Reference", "sources": ["README.md"],
        "parts": [{"source": "README.md", "markdown": strip_readme_hero(readme)}],
        "toc_levels": (2, 3),
    })

    limits_markdown_parts = [
        {"source": "README.md", "markdown": extract_section(readme, "Limits")},
        {"source": "src/README.md", "markdown": extract_section(read_nife("src/README.md"), "Known limits")},
        {"source": "engine/README.md", "markdown": extract_section(read_nife("engine/README.md"), "Limitations")},
        {"source": "packaging/README.md", "markdown": extract_section(read_nife("packaging/README.md"), "License and signing")},
    ]
    specs.append({
        "id": "limits", "path": "docs/reference/limits.html", "nav": "Limits & Status",
        "title": "Limits & status",
        "description": f"The documented limits of Nife {VERSION}: unsupported language and compiler features, ABI boundaries, unverified native Windows execution, engine demo limits and missing license file.",
        "eyebrow": "Reference · Honest caveats", "group_label": "Reference",
        "sources": ["README.md", "src/README.md", "engine/README.md", "packaging/README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note doc-note-warn">' + icon("shield") +
            f'<p><strong>Read before adopting.</strong> Nife documents its limits beside its features. These sections are reproduced directly from the repository README files: language and ABI limits, compiler implementation limits, engine demo limitations, and licensing/signing notes.</p></aside>'
        ),
        "parts": limits_markdown_parts, "toc_levels": (2,),
    })

    specs.append({
        "id": "examples", "path": "docs/examples.html", "nav": "Examples",
        "title": "Examples",
        "description": "Build and run all eleven Nife examples: software rasterizer, SDL2 window, OpenGL, Vulkan, BMP utility, wc, codec, stats, terrain, tone and generics.",
        "eyebrow": "Guides · Examples", "group_label": "Guides", "sources": ["examples/README.md"],
        "parts": [{"source": "examples/README.md", "markdown": strip_h1(read_nife("examples/README.md"))}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "engine", "path": "docs/engine.html", "nav": "Engine Plugin",
        "title": "Engine & plugin ABI",
        "description": "The .NET 10 C# host that loads a Nife gameplay shared library, validates its eight C-ABI exports, renders 12 entities and documents Unity P/Invoke integration.",
        "eyebrow": "Guides · Interop", "group_label": "Guides", "sources": ["engine/README.md"],
        "parts": [{"source": "engine/README.md", "markdown": strip_h1(read_nife("engine/README.md"))}],
        "toc_levels": (2, 3),
    })

    cli_commands = "\n".join([
        "./build/nifec --target linux-x64 -o hello hello.nife",
        "./build/nifec --target windows-x64 -o hello.exe hello.nife",
        "./build/nifec --shared --target linux-x64 -o libgameplay.so engine/gameplay.nife",
        "./build/nifec --lib-dir lib --target windows-x64 -o inspect.exe inspect.nife",
        "./build/nifec --list-libs",
    ])
    specs.append({
        "id": "cli", "path": "docs/cli.html", "nav": "CLI",
        "title": "Command line",
        "description": "nifec usage, required flags, library discovery, shared output mode, exit codes and diagnostics.",
        "eyebrow": "Guides · Toolchain", "group_label": "Guides", "sources": ["README.md"],
        "pre_html": lambda root: pre_for(root,
            '<aside class="doc-note">' + icon("terminal") +
            f'<p><strong>One driver, two targets.</strong> <code>--target</code> and <code>-o</code> are required. Libraries auto-load from <code>using</code> directives; see <a href="{root}docs/packaging.html">Packaging</a> for installing selected parts and <a href="{root}docs/getting-started.html#quick-start">Quick start</a> for a first build.</p></aside>\n'
            + render_code_block(cli_commands, "sh", "sh · common nifec invocations")
        ),
        "parts": [{"source": "README.md", "markdown": extract_section(readme, "Command line")}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "packaging", "path": "docs/packaging.html", "nav": "Packaging",
        "title": "Packaging & installation",
        "description": "Release channels, local build commands, library selection, signed package repositories, Homebrew/Scoop/Nix pointers, installer details and license/signing caveats.",
        "eyebrow": "Guides · Distribution", "group_label": "Guides", "sources": ["packaging/README.md"],
        "parts": [{"source": "packaging/README.md", "markdown": strip_h1(read_nife("packaging/README.md"))}],
        "toc_levels": (2, 3),
    })

    specs.append({
        "id": "packaging-linux", "path": "docs/packaging-linux.html", "nav": "Linux Packaging",
        "title": "Linux packaging",
        "description": "Linux packaging details: Installation Manager notes, installing selected libraries from source, building tarball/deb/rpm/Arch/AppImage artifacts and verifying packages.",
        "eyebrow": "Guides · Linux packages", "group_label": "Guides", "sources": ["packaging/linux/README.md"],
        "parts": [{"source": "packaging/linux/README.md", "markdown": strip_h1(read_nife("packaging/linux/README.md"))}],
        "toc_levels": (2, 3),
    })

    specs.append({
        "id": "packaging-windows", "path": "docs/packaging-windows.html", "nav": "Windows Packaging",
        "title": "Windows packaging",
        "description": "Windows packaging details: legacy offline installer, choosing libraries, command-line installation, default files and building/testing from Linux with MinGW and Wine.",
        "eyebrow": "Guides · Windows packages", "group_label": "Guides", "sources": ["packaging/windows/README.md"],
        "parts": [{"source": "packaging/windows/README.md", "markdown": strip_h1(read_nife("packaging/windows/README.md"))}],
        "toc_levels": (2, 3),
    })

    specs.append({
        "id": "release-guide", "path": "docs/release-guide.html", "nav": "Release Guide",
        "title": "Release guide",
        "description": "How Nife versions, tags, stable releases, nightly builds, artifacts and package publications are produced and verified.",
        "eyebrow": "Guides · Release process", "group_label": "Guides", "sources": ["RELEASE_GUIDE.md"],
        "parts": [{"source": "RELEASE_GUIDE.md", "markdown": strip_h1(read_nife("RELEASE_GUIDE.md"))}],
        "toc_levels": (2, 3),
    })

    performance_stats = (
        '<div class="fact-list">'
        '<div class="fact-row"><strong>7 / 4 / 4</strong><span>Nife wins / Rust wins / ties across 15 Rust equivalents (Pass 73)</span></div>'
        '<div class="fact-row"><strong>1.05x</strong><span>Runtime geometric mean in Nife\'s favor (Rust/Nife)</span></div>'
        '<div class="fact-row"><strong>71.38x</strong><span>Compile-time geometric mean (Rust/Nife)</span></div>'
        '<div class="fact-row"><strong>203.81x</strong><span>Binary size geometric mean (Rust/Nife), 154.85x stripped</span></div>'
        "</div>"
    )
    specs.append({
        "id": "performance", "path": "docs/performance.html", "nav": "Performance",
        "title": "Performance & benchmarks",
        "description": "Development benchmark medians, the tests/bench.py harness, deterministic fixtures and the Pass 73 head-to-head comparison with Rust.",
        "eyebrow": "Guides · Benchmarks", "group_label": "Guides", "sources": ["README.md", "tests/README.md"],
        "pre_html": lambda root: performance_stats,
        "parts": [
            {"source": "README.md", "markdown": extract_section(readme, "Performance")},
            {"source": "tests/README.md", "markdown": extract_section(tests_readme, "Benchmarks")},
        ],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "compiler", "path": "docs/compiler.html", "nav": "Compiler Source",
        "title": "Compiler source & internals",
        "description": "How nifec is organized and what happens to a program: driver, frontend analysis, x86-64 codegen, ELF64/PE32+ emitters, runtime routines and known compiler limits.",
        "eyebrow": "Internals · Compiler", "group_label": "Internals", "sources": ["src/README.md"],
        "parts": [{"source": "src/README.md", "markdown": strip_h1(read_nife("src/README.md"))}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "testing", "path": "docs/testing.html", "nav": "Testing",
        "title": "Testing & test harnesses",
        "description": "CTest targets, Python integration suites, Linux/Windows/Wine coverage, engine and WebFrame checks, installer checks, SDL2/OpenGL/Vulkan tests and benchmark harnesses.",
        "eyebrow": "Internals · Verification", "group_label": "Internals", "sources": ["tests/README.md"],
        "parts": [{"source": "tests/README.md", "markdown": strip_h1(tests_readme)}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "changelog", "path": "docs/changelog.html", "nav": "Changelog",
        "title": "Changelog",
        "description": f"Complete Nife release history: Unreleased changes and every tagged release through v{VERSION}, including features, fixes, performance work and tests.",
        "eyebrow": "Internals · Release history", "group_label": "Internals", "sources": ["CHANGELOG.md"],
        "parts": [{"source": "CHANGELOG.md", "markdown": strip_h1(read_nife("CHANGELOG.md"))}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "neat", "path": "docs/neat.html", "nav": "Neat UI",
        "title": "Neat UI markup & runtime",
        "description": "Neat's XML markup, native CSS subset, runtime bridge and GTK 3 / Win32 helper, plus validation and browser-preview tooling.",
        "eyebrow": "Internals · Native UI", "group_label": "Internals", "sources": ["tools/neat/README.md"],
        "parts": [{"source": "tools/neat/README.md", "markdown": strip_h1(read_nife("tools/neat/README.md"))}],
        "toc_levels": (2,),
    })

    specs.append({
        "id": "shaders", "path": "docs/shaders.html", "nav": "Shaders",
        "title": "Vulkan shaders",
        "description": "The GLSL 450 vertex and fragment shaders for the Vulkan example, their 128-byte push-constant block and SPIR-V regeneration commands.",
        "eyebrow": "Internals · Shaders", "group_label": "Internals", "sources": ["shaders/README.md"],
        "parts": [{"source": "shaders/README.md", "markdown": strip_h1(read_nife("shaders/README.md"))}],
        "toc_levels": (2,),
    })

    specs_by_id = {spec["id"]: spec for spec in specs}
    global PAGES, PAGE_BY_ID, PAGE_ORDER
    PAGES = []
    PAGE_ORDER = []
    for _, ids in NAV_GROUPS:
        for page_id in ids:
            if page_id not in specs_by_id:
                raise BuildError(f"nav references unknown page: {page_id}")
            PAGES.append(specs_by_id[page_id])
            PAGE_ORDER.append(page_id)
    if len(PAGES) != len(specs):
        extra = sorted(set(specs_by_id) - set(PAGE_ORDER))
        raise BuildError(f"pages missing from nav: {extra}")
    PAGE_BY_ID = specs_by_id


def setup_link_tables() -> None:
    global SOURCE_PAGE_MAP, ASSET_MAP
    SOURCE_PAGE_MAP = {
        "README.md": "docs/reference/readme.html",
        "lib/README.md": "docs/reference/libraries.html",
        "lib/catalog.json": "docs/reference/catalog.html",
        "examples/README.md": "docs/examples.html",
        "engine/README.md": "docs/engine.html",
        "packaging/README.md": "docs/packaging.html",
        "packaging/linux/README.md": "docs/packaging-linux.html",
        "packaging/windows/README.md": "docs/packaging-windows.html",
        "RELEASE_GUIDE.md": "docs/release-guide.html",
        "tests/README.md": "docs/testing.html",
        "src/README.md": "docs/compiler.html",
        "CHANGELOG.md": "docs/changelog.html",
        "tools/neat/README.md": "docs/neat.html",
        "shaders/README.md": "docs/shaders.html",
    }
    ASSET_MAP = {
        "assets/nife-lockup-dark.png": "assets/img/nife-lockup-dark.png",
        "assets/nife-lockup-light.png": "assets/img/nife-lockup-light.png",
    }
    for screenshot in sorted((NIFE_DIR / "assets" / "screenshots").glob("*.png")):
        ASSET_MAP[f"assets/screenshots/{screenshot.name}"] = f"assets/img/screenshots/{screenshot.name}"
    ANCHOR_ALIASES.update({
        ("README.md", "why-nife"): ("docs/getting-started.html", "why-nife"),
        ("README.md", "install"): ("docs/getting-started.html", "install"),
        ("README.md", "quick-start"): ("docs/getting-started.html", "quick-start"),
        ("README.md", "language"): ("docs/language/index.html", None),
        ("README.md", "libraries"): ("docs/reference/libraries.html", None),
        ("README.md", "examples"): ("docs/examples.html", None),
        ("README.md", "engine-plugin"): ("docs/engine.html", None),
        ("README.md", "performance"): ("docs/performance.html", None),
        ("README.md", "command-line"): ("docs/cli.html", None),
        ("README.md", "development-and-tests"): ("docs/testing.html", None),
        ("README.md", "limits"): ("docs/reference/limits.html", "limits"),
        ("README.md", "selecting-libraries"): ("docs/getting-started.html", "install"),
        ("lib/README.md", "built-ins"): ("docs/language/built-ins.html", "built-ins"),
        ("lib/README.md", "language-rules-worth-knowing"): ("docs/language/rules.html", "language-rules-worth-knowing"),
    })


def prepare_anchors() -> None:
    PAGE_ANCHORS.clear()
    ANCHOR_OWNERS.clear()
    for page in PAGES:
        page_path = page["path"]
        used: set[str] = set()
        pre_html = ""
        if page.get("pre_html"):
            pre_html = page["pre_html"](page_root(page_path))
            for existing in extract_explicit_ids(pre_html):
                used.add(existing)
        if page.get("html"):
            body = page["html"](page_root(page_path), len(CATALOG), len(catalog_groups())) if page["id"] == "home" else page["html"](page_root(page_path))
            for existing in extract_explicit_ids(body):
                used.add(existing)
        for part in page.get("parts", []):
            headings = scan_markdown_headings(part["markdown"], used)
            for heading in headings:
                ANCHOR_OWNERS[(part["source"], heading["id"])] = (page_path, heading["id"])
        PAGE_ANCHORS[page_path] = set(used)


def normalized_group_anchor_for_module(module_name: str) -> str:
    for item in CATALOG:
        if item["name"] == module_name:
            return group_anchor_by_raw(item["group"])
    return ""


def render_docs_pages() -> list[tuple[dict, str, str]]:
    icons = read_text(TEMPLATES_DIR / "icons.html")
    template = read_text(TEMPLATES_DIR / "docs_page.html")
    sidebar_counts = {"catalog": str(len(CATALOG)), "examples": "11"}
    rendered: list[tuple[dict, str, str]] = []
    for page in PAGES:
        root = page_root(page["path"])
        used: set[str] = set()
        pre_html = ""
        if page.get("pre_html"):
            pre_html = page["pre_html"](root)
            for existing in extract_explicit_ids(pre_html):
                used.add(existing)
        body_parts: list[str] = []
        if pre_html:
            body_parts.append(pre_html)
        if page.get("html"):
            if page["id"] == "home":
                body_parts.append(page["html"](root, len(CATALOG), len(catalog_groups())))
            else:
                body_parts.append(page["html"](root))
        for part in page.get("parts", []):
            ctx = LinkContext(page["path"], root, part["source"])
            renderer = MarkdownRenderer(ctx, used)
            html_part = renderer.render(part["markdown"])
            used = renderer.used_ids
            body_parts.append(html_part)
        body_html = "\n".join(part for part in body_parts if part).strip()
        parser = ProseHeadingParser()
        parser.feed(body_html)
        parser.close()
        PAGE_ANCHORS[page["path"]] = set(parser.ids)
        headings = parser.headings

        allowed_levels = set(page.get("toc_levels", (2, 3)))
        toc_links = "\n".join(
            f'<a class="toc-link toc-l{heading["level"]}" href="#{esc_attr(heading["id"])}">{esc(heading["text"])}</a>'
            for heading in headings if heading["level"] in allowed_levels
        )
        if not toc_links:
            toc_links = '<a class="toc-link toc-l2" href="#top">Overview</a>'
        toc_aside = f'<nav class="toc-list" aria-label="On this page">\n{toc_links}\n</nav>'
        mobile_toc = (
            '<details class="toc-mobile">'
            '<summary>' + icon("list") + ' On this page ' + icon("chevron-down", "icon toc-chevron") + "</summary>"
            f'<nav aria-label="On this page">\n{toc_links}\n</nav>'
            "</details>"
        )

        sidebar_parts: list[str] = []
        for group_label, ids in NAV_GROUPS:
            items: list[str] = []
            for page_id in ids:
                nav_page = PAGE_BY_ID[page_id]
                active = page_id == page["id"]
                count = sidebar_counts.get(page_id)
                count_html = f'<span class="nav-count">{count}</span>' if count else ""
                attrs = ' class="is-active" aria-current="page"' if active else ""
                items.append(
                    f'<li><a href="{esc_attr(root + nav_page["path"])}"{attrs}>{esc(nav_page["nav"])}{count_html}</a></li>'
                )
            sidebar_parts.append(
                f'<div class="sidebar-group"><span class="sidebar-label">{esc(group_label)}</span><ul>\n'
                + "\n".join(items) + "\n</ul></div>"
            )
        sidebar_html = "\n".join(sidebar_parts)

        index = PAGE_ORDER.index(page["id"])
        prev_page = PAGE_BY_ID[PAGE_ORDER[index - 1]] if index > 0 else None
        next_page = PAGE_BY_ID[PAGE_ORDER[index + 1]] if index + 1 < len(PAGE_ORDER) else None
        nav_links: list[str] = []
        if prev_page is None:
            nav_links.append('<span class="page-nav-spacer" aria-hidden="true"></span>')
        else:
            nav_links.append(
                f'<a class="page-nav-link page-nav-prev" href="{esc_attr(root + prev_page["path"])}" rel="prev">'
                f'<span>{icon("arrow-right")} Previous</span><strong>{esc(prev_page["nav"])}</strong></a>'
            )
        if next_page is not None:
            nav_links.append(
                f'<a class="page-nav-link page-nav-next" href="{esc_attr(root + next_page["path"])}" rel="next">'
                f'<span>Next {icon("arrow-right")}</span><strong>{esc(next_page["nav"])}</strong></a>'
            )
        prev_next_html = '<nav class="page-nav" aria-label="Documentation pagination">\n' + "\n".join(nav_links) + "\n</nav>"

        is_home = page["id"] == "home"
        breadcrumb_current_attr = ' aria-current="page"' if is_home else ""
        breadcrumb_group = "" if is_home else (
            f'<li><span>{esc(page["group_label"])}</span></li>'
            f'<li aria-current="page">{esc(page["title"])}</li>'
        )
        title_suffix = "Nife Docs" if is_home else page["title"]
        document_title = f"{title_suffix} · Nife Docs" if not is_home else "Nife documentation · Nife Docs"
        values = {
            "ICONS": icons,
            "VERSION": VERSION,
            "GITHUB": GITHUB,
            "INSTALL_MANAGER": INSTALL_MANAGER,
            "ROOT": root,
            "PAGE_ID": page["id"],
            "TITLE": esc(page["title"]),
            "DOC_TITLE": esc(document_title),
            "DESCRIPTION": esc_attr(page["description"]),
            "BREADCRUMB_CURRENT_ATTR": breadcrumb_current_attr,
            "BREADCRUMB_GROUP": breadcrumb_group,
            "MOBILE_TOC": mobile_toc,
            "BODY": body_html,
            "TOC": toc_aside,
            "PREV_NEXT": prev_next_html,
            "SIDEBAR": sidebar_html,
            "SOURCES_ANCHOR": esc_attr(root + "docs/index.html#sources"),
        }
        values.update(metadata_values(page["path"], f"{page['title']} | Nife Docs", page["description"], "article"))
        html_text = fill_template(template, values)
        leftovers = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", html_text)))
        if leftovers:
            raise BuildError(f"unreplaced placeholders in {page['path']}: {leftovers}")
        rendered.append((page, html_text, body_html))
    return rendered


def fill_template(template: str, values: dict[str, str]) -> str:
    result = template
    for key, value in values.items():
        result = result.replace("{{" + key + "}}", str(value))
    return result


def site_page_url(site_path: str) -> str:
    if site_path == "index.html":
        return SITE_BASE_URL
    return SITE_BASE_URL + site_path.lstrip("/")


def metadata_values(site_path: str, title: str, description: str, og_type: str) -> dict[str, str]:
    canonical = site_page_url(site_path)
    return {
        "CANONICAL_URL": esc_attr(canonical),
        "OG_TITLE": esc_attr(title),
        "OG_DESCRIPTION": esc_attr(description),
        "OG_TYPE": esc_attr(og_type),
        "OG_SITE_NAME": esc_attr(SITE_NAME),
        "OG_URL": esc_attr(canonical),
        "OG_IMAGE": esc_attr(SOCIAL_IMAGE_URL),
        "TWITTER_CARD": "summary_large_image",
        "TWITTER_TITLE": esc_attr(title),
        "TWITTER_DESCRIPTION": esc_attr(description),
        "TWITTER_IMAGE": esc_attr(SOCIAL_IMAGE_URL),
    }


def build_sitemap_xml(site_paths: list[str]) -> str:
    lines = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">',
    ]
    for url in sorted(site_page_url(path) for path in site_paths):
        lines.extend(("  <url>", f"    <loc>{xml_escape(url)}</loc>", "  </url>"))
    lines.append("</urlset>")
    return "\n".join(lines) + "\n"


def build_robots_txt() -> str:
    return f"User-agent: *\nAllow: /\n\nSitemap: {SITE_SITEMAP_URL}\n"


def build_search_index(rendered_pages: list[tuple[dict, str, str]]) -> list[dict]:
    entries: list[dict] = []
    for page, _, body_html in rendered_pages:
        parser = SearchSectionParser(page["title"], page["path"], page["group_label"])
        parser.feed(body_html)
        parser.close()
        entries.extend(parser.entries)
    return entries


def build_marketing_pages_html(nife_dir: Path) -> dict[str, str]:
    readme = read_nife("README.md")
    lib_readme = read_nife("lib/README.md")
    hero_code = find_block_in_section(readme, "Control flow and matching", "nife")
    memory_code = find_block_in_section(readme, "Memory and ownership", "nife")
    generics_code = find_block_in_section(readme, "Generics, constants, and interfaces", "nife")
    operators_code = find_block_in_section(readme, "Operators and conversions", "nife")
    lib_sample = find_block_in_section(lib_readme, "Stack", "nife", needle="Json.IsValidBytes", occurrence=0)
    tag = f"v{VERSION}"
    release_page = f"{GITHUB}/releases/tag/{tag}"
    release_latest = f"{GITHUB}/releases/latest"
    download_base = f"{GITHUB}/releases/download/{tag}/"
    downloads = {
        "LINUX_TARBALL": download_base + f"nife-{VERSION}-linux-x64.tar.gz",
        "LINUX_APPIMAGE": download_base + f"Nife-{VERSION}-x86_64.AppImage",
        "LINUX_DEB": download_base + f"nife_{VERSION}-1_amd64.deb",
        "LINUX_RPM": download_base + f"nife-{VERSION}-1.x86_64.rpm",
        "LINUX_ARCH": download_base + f"nife-{VERSION}-1-x86_64.pkg.tar.zst",
        "WINDOWS_ZIP": download_base + f"nife-{VERSION}-windows-x64.zip",
        "SOURCE": download_base + f"nife-{VERSION}.tar.gz",
    }
    group_cards: list[str] = []
    for group in catalog_groups():
        names = ", ".join(module["name"] for module in group["modules"])
        anchor = group_anchor(group)
        group_cards.append(
            f'<a class="group-card" data-library-group="{esc_attr(group["name"])}" href="docs/reference/catalog.html#{anchor}">\n'
            f'  <div class="group-card-top"><span class="group-name">{esc(group["name"])}</span>'
            f'<span class="group-count">{len(group["modules"])} {"module" if len(group["modules"]) == 1 else "modules"}</span></div>\n'
            f'  <span class="group-modules">{esc(names)}</span>\n'
            f'  {icon("arrow-right", "icon group-arrow")}\n'
            "</a>"
        )
    icons = read_text(TEMPLATES_DIR / "icons.html")
    values = {
        "ICONS": icons,
        "VERSION": VERSION,
        "GITHUB": GITHUB,
        "RELEASE_PAGE": release_page,
        "RELEASE_LATEST": release_latest,
        "INSTALL_MANAGER": INSTALL_MANAGER,
        "PACKAGES": PACKAGES,
        "ARC_NIFE": ARC_NIFE,
        "HOMEBREW": HOMEBREW,
        "SCOOP": SCOOP,
        "HERO_CODE": esc(hero_code),
        "SLICE_MEMORY_CODE": esc(memory_code),
        "SLICE_GENERICS_CODE": esc(generics_code),
        "SLICE_OPERATORS_CODE": esc(operators_code),
        "LIB_SAMPLE_CODE": esc(lib_sample),
        "LIB_GROUPS": "\n".join(group_cards),
    }
    for key, url in downloads.items():
        values["DL_" + key] = url
    shell = read_text(TEMPLATES_DIR / "site_shell.html")
    pages = [
        ("index.html", "landing.html", "home", "Nife | Systems programming, straight to the metal",
         "Nife is a compact systems programming language and native x86-64 compiler for Linux ELF64 and Windows PE32+, with explicit ownership, no GC, a desktop Installation Manager and 48 bundled libraries."),
        ("language.html", "pages/language.html", "language", "Language | Nife",
         "The Nife language overview: direct x86-64 compilation, explicit ownership and views, value structs, payload enums, matching, generics, interfaces, operators, closures and documented limits."),
        ("libraries.html", "pages/libraries.html", "libraries", "Libraries | Nife",
         "Nife libraries: 48 reusable modules in 10 groups, including collections, text, math, JSON, media, graphics, WebFrame, Neat, OpenGL and Vulkan."),
        ("performance.html", "pages/performance.html", "performance", "Performance | Nife",
         "Nife benchmark results on x86-64 Linux Release builds: baseline-to-current medians, the Pass 73 comparison with Rust, commands to reproduce and engineering caveats."),
        ("examples.html", "pages/examples.html", "examples", "Examples | Nife",
         "Nife examples: a software rasterizer, SDL2 window, OpenGL crystal, Vulkan scene, BMP tools, WAV synth, plus the .NET 10 engine plugin host and screenshots."),
        ("download.html", "pages/download.html", "download", "Download | Nife",
         "Download Nife for Linux x64 or Windows x64. Platform detection recommends the right build, with every Linux package, portable Windows ZIP, source archive and the Nife Installation Manager."),
    ]
    nav_current_ids = {
        "language": "LANGUAGE",
        "libraries": "LIBRARIES",
        "performance": "PERFORMANCE",
        "examples": "EXAMPLES",
        "download": "DOWNLOAD",
    }
    rendered_pages: dict[str, str] = {}
    for filename, template_rel, page_id, title, description in pages:
        body_template = read_text(TEMPLATES_DIR / template_rel)
        page_values = dict(values)
        page_values["PAGE_ID"] = page_id
        active_nav = nav_current_ids.get(page_id)
        for nav_id in nav_current_ids.values():
            page_values["NAV_CURRENT_" + nav_id] = ' aria-current="page"' if nav_id == active_nav else ""
        page_values["PAGE_TITLE"] = esc(title)
        page_values["PAGE_DESCRIPTION"] = esc_attr(description)
        page_values.update(metadata_values(filename, title, description, "website"))
        body_html = fill_template(body_template, page_values)
        leftovers = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", body_html)))
        if leftovers:
            raise BuildError(f"unreplaced body placeholders in {filename}: {leftovers}")
        shell_values = dict(page_values)
        shell_values["PAGE_BODY"] = body_html
        html_text = fill_template(shell, shell_values)
        leftovers = sorted(set(re.findall(r"\{\{[A-Z0-9_]+\}\}", html_text)))
        if leftovers:
            raise BuildError(f"unreplaced placeholders in {filename}: {leftovers}")
        rendered_pages[filename] = html_text
    return rendered_pages

def copy_assets(nife_dir: Path, out_dir: Path) -> None:
    assets_out = out_dir / "assets"
    assets_out.mkdir(parents=True, exist_ok=True)
    for path in sorted(STATIC_DIR.rglob("*")):
        if path.is_file():
            target = assets_out / path.relative_to(STATIC_DIR)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, target)
    img_dir = assets_out / "img"
    img_dir.mkdir(parents=True, exist_ok=True)
    for name in ("nife-lockup-dark.png", "nife-lockup-light.png"):
        source = nife_dir / "assets" / name
        if not source.is_file():
            raise BuildError(f"missing asset: {source}")
        shutil.copyfile(source, img_dir / name)
    screens_out = img_dir / "screenshots"
    screens_out.mkdir(parents=True, exist_ok=True)
    screenshots = sorted((nife_dir / "assets" / "screenshots").glob("*.png"))
    if not screenshots:
        raise BuildError(f"missing screenshot assets under {nife_dir / 'assets' / 'screenshots'}")
    for source in screenshots:
        shutil.copyfile(source, screens_out / source.name)


def write_site_file(out_dir: Path, relative_path: str, content: str) -> None:
    target = out_dir / relative_path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8", newline="\n")


def replace_directory(staging: Path, target: Path) -> None:
    backup: Path | None = None
    if target.exists() or target.is_symlink():
        backup = target.parent / f".{target.name}.previous-{os.getpid()}"
        if backup.exists() or backup.is_symlink():
            if backup.is_dir() and not backup.is_symlink():
                shutil.rmtree(backup)
            else:
                backup.unlink()
        target.rename(backup)
    try:
        staging.rename(target)
    except BaseException:
        if backup is not None and (backup.exists() or backup.is_symlink()) and not target.exists():
            backup.rename(target)
        raise
    if backup is not None and (backup.exists() or backup.is_symlink()):
        if backup.is_dir() and not backup.is_symlink():
            shutil.rmtree(backup)
        else:
            backup.unlink()


def load_catalog() -> list[dict]:
    data = json.loads(read_nife("lib/catalog.json"))
    if not isinstance(data, list) or not data:
        raise BuildError("lib/catalog.json is empty or malformed")
    for item in data:
        for key in ("name", "group", "description"):
            if key not in item:
                raise BuildError(f"catalog entry missing {key}: {item}")
    return data


def build(nife_dir: Path, output_dir: Path | None = None) -> int:
    global NIFE_DIR, VERSION, CATALOG, WARNINGS
    if not nife_dir.is_dir():
        raise BuildError(
            f"Nife source checkout not found at {nife_dir}.\n"
            "The committed site/ directory works without rebuilding. To regenerate docs, pass --nife-dir /path/to/nife."
        )
    NIFE_DIR = nife_dir.resolve()
    out_dir = (output_dir if output_dir is not None else OUT_DIR).expanduser().resolve()
    if out_dir == ROOT or out_dir in ROOT.parents or out_dir == out_dir.parent:
        raise BuildError(f"refusing to replace unsafe output directory: {out_dir}")
    if out_dir == NIFE_DIR or NIFE_DIR in out_dir.parents:
        raise BuildError(f"refusing to write output inside the Nife source tree: {out_dir}")
    required = ["VERSION", "README.md", "lib/README.md", "lib/catalog.json", "examples/README.md", "engine/README.md", "packaging/README.md", "tests/README.md", "src/README.md", "CHANGELOG.md"]
    for rel in required:
        if not (NIFE_DIR / rel).is_file():
            raise BuildError(f"Nife checkout at {NIFE_DIR} is missing {rel}")
    version_file = NIFE_DIR / "VERSION"
    VERSION = read_nife("VERSION").strip()
    if not re.fullmatch(r"[0-9A-Za-z.+-]+", VERSION):
        raise BuildError(f"unexpected VERSION value: {VERSION!r}")
    CATALOG = load_catalog()
    WARNINGS = []
    ANCHOR_OWNERS.clear()
    ANCHOR_ALIASES.clear()
    PAGE_ANCHORS.clear()
    setup_link_tables()
    build_curated_pages()
    prepare_anchors()
    rendered = render_docs_pages()
    search_index = build_search_index(rendered)
    marketing_pages = build_marketing_pages_html(NIFE_DIR)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    staging = Path(tempfile.mkdtemp(prefix=".site-build-", dir=str(out_dir.parent)))
    try:
        copy_assets(NIFE_DIR, staging)
        for filename, html_text in marketing_pages.items():
            write_site_file(staging, filename, html_text)
        for page, html_text, _ in rendered:
            write_site_file(staging, page["path"], html_text)
        write_site_file(staging, "assets/search-index.json", json.dumps(search_index, ensure_ascii=False, separators=(",", ":")) + "\n")
        public_paths = list(marketing_pages) + [page["path"] for page, _, _ in rendered]
        write_site_file(staging, "sitemap.xml", build_sitemap_xml(public_paths))
        write_site_file(staging, "robots.txt", build_robots_txt())
        replace_directory(staging, out_dir)
    except BaseException:
        if staging.exists():
            shutil.rmtree(staging, ignore_errors=True)
        raise
    print(f"Built {SITE_NAME} {VERSION} site: {len(marketing_pages)} marketing pages, {len(rendered)} docs pages, {len(search_index)} search entries.")
    print(f"Version: {VERSION} (from {version_file})")
    print(f"Source: {NIFE_DIR}")
    print(f"Output: {out_dir}")
    for warning in WARNINGS:
        print(f"warning: {warning}", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the Nife landing and documentation site.")
    parser.add_argument(
        "--nife-dir",
        default=str(DEFAULT_NIFE_DIR),
        help="Path to a Nife source checkout (default: ../nife relative to this repo).",
    )
    parser.add_argument(
        "--output",
        default=str(OUT_DIR),
        help="Output directory to replace atomically (default: site/).",
    )
    args = parser.parse_args(argv)
    try:
        return build(Path(args.nife_dir).expanduser(), Path(args.output).expanduser())
    except BuildError as error:
        print(f"error: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
