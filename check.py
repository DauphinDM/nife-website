#!/usr/bin/env python3
"""Validate the generated Nife website, links, content coverage and deterministic rebuild."""

from __future__ import annotations

import argparse
import hashlib
import html
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import zlib
from collections import Counter
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urlsplit
from urllib.request import Request, urlopen

import build as site_build

ROOT = Path(__file__).resolve().parent
SITE = ROOT / "site"
DEFAULT_NIFE_DIR = ROOT.parent / "nife"
GITHUB_REPO = "DauphinDM/nife"
RELEASE_API = f"https://api.github.com/repos/{GITHUB_REPO}/releases"
RELEASE_TAG_BASE = f"https://github.com/{GITHUB_REPO}/releases/tag"
RELEASE_DOWNLOAD_BASE = f"https://github.com/{GITHUB_REPO}/releases/download"
MANAGER_VERSION = "0.2.0"
MANAGER_REPO = "DauphinDM/nife-installation-manager"
MANAGER_RELEASE_API = f"https://api.github.com/repos/{MANAGER_REPO}/releases"
MANAGER_RELEASE_TAG_BASE = f"https://github.com/{MANAGER_REPO}/releases/tag"
MANAGER_RELEASE_DOWNLOAD_BASE = f"https://github.com/{MANAGER_REPO}/releases/download"
SITE_BASE_URL = "https://dauphindm.github.io/nife-website/"
SITEMAP_URL = SITE_BASE_URL + "sitemap.xml"
SOCIAL_IMAGE_URL = SITE_BASE_URL + "assets/img/screenshots/landscape.png"
SITEMAP_NAMESPACE = "http://www.sitemaps.org/schemas/sitemap/0.9"

REQUIRED_DOCS_PAGES = [
    "docs/index.html",
    "docs/getting-started.html",
    "docs/cli.html",
    "docs/language/index.html",
    "docs/language/built-ins.html",
    "docs/language/rules.html",
    "docs/reference/libraries.html",
    "docs/reference/catalog.html",
    "docs/reference/abi.html",
    "docs/examples.html",
    "docs/neat.html",
    "docs/engine.html",
    "docs/packaging.html",
    "docs/performance.html",
    "docs/reference/limits.html",
    "docs/changelog.html",
]

LANDING_DOC_LINKS = [
    "docs/getting-started.html",
    "docs/language/index.html",
    "docs/reference/libraries.html",
    "docs/examples.html",
    "docs/engine.html",
    "docs/cli.html",
    "docs/performance.html",
    "docs/changelog.html",
]

HOME_DOC_INDEX_HREFS = [
    "docs/getting-started.html",
    "docs/cli.html",
    "docs/language/index.html",
    "docs/language/built-ins.html",
    "docs/language/rules.html",
    "docs/reference/libraries.html",
    "docs/reference/catalog.html",
    "docs/reference/abi.html",
    "docs/examples.html",
    "docs/neat.html",
    "docs/engine.html",
    "docs/packaging.html",
    "docs/performance.html",
    "docs/reference/limits.html",
    "docs/changelog.html",
]

HOME_SOURCE_FILES: list[str] = []

EXPECTED_GROUPS = ["Core", "Math", "Geometry", "Text & paths", "Binary", "Collections", "Containers", "Data formats", "Media", "Graphics"]

SINGLE_SOURCE_PAGES = [
    ("docs/examples.html", "examples/README.md"),
    ("docs/engine.html", "engine/README.md"),
    ("docs/packaging.html", "packaging/README.md"),
    ("docs/changelog.html", "CHANGELOG.md"),
    ("docs/neat.html", "tools/neat/README.md"),
]
HTML_VOID_TAGS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "param", "source", "track", "wbr"}

PERF_TOKENS = [
    "39.16 ms", "15.16 ms", "-61%", "19.57 ms", "10.27 ms", "-48%",
    "199.57 ms", "11.87 ms", "-94.1%", "359.59 ms", "14.04 ms", "-96.1%",
    "1364.44 ms", "3.87 ms", "-99.7%", "29.75 ms", "6.87 ms", "-77%",
    "Pass 73", "71.38x", "1.05x", "203.81x", "154.85x",
]


def expected_release_assets(version: str) -> list[str]:
    return [
        f"nife-{version}-linux-x64.tar.gz",
        f"Nife-{version}-x86_64.AppImage",
        f"nife_{version}-1_amd64.deb",
        f"nife-{version}-1.x86_64.rpm",
        f"nife-{version}-1-x86_64.pkg.tar.zst",
        f"nife-{version}-windows-x64.zip",
        f"nife-{version}.tar.gz",
    ]


def expected_manager_assets(version: str) -> list[str]:
    return [
        f"nife-installation-manager-{version}-linux-x64.tar.gz",
        f"Nife-Installation-Manager-{version}-windows-x64.zip",
        f"Nife-Installation-Manager-{version}-x86_64.AppImage",
        f"Nife-Installation-Manager-Setup-{version}.exe",
        "SHA256SUMS",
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


def vh_fallbacks_before_dvh(css: str) -> bool:
    ready = {}
    found = False
    for line in css.splitlines():
        match = re.match(r"^[ \t]*(height|max-height)\s*:\s*([^;]+);", line)
        if not match:
            continue
        prop, value = match.group(1), match.group(2)
        if "100dvh" in value:
            found = True
            if not ready.get(prop):
                return False
        ready[prop] = "100vh" in value
    return found


def _split_css_selectors(selector_list: str) -> list[str]:
    parts: list[str] = []
    depth = 0
    quote = ""
    start = 0
    for index, char in enumerate(selector_list):
        if quote:
            if char == quote and (index == 0 or selector_list[index - 1] != "\\"):
                quote = ""
            continue
        if char in "\"'":
            quote = char
        elif char in "([":
            depth += 1
        elif char in ")]":
            depth = max(0, depth - 1)
        elif char == "," and depth == 0:
            parts.append(selector_list[start:index])
            start = index + 1
    parts.append(selector_list[start:])
    return [re.sub(r"\s+", " ", part).strip() for part in parts if part.strip()]


def _parse_css_block(text: str, context: tuple[str, ...] = ()) -> list[tuple[str, str, tuple[str, ...]]]:
    rules: list[tuple[str, str, tuple[str, ...]]] = []
    index = 0
    length = len(text)
    while index < length:
        while index < length and text[index] in " \t\r\n;":
            index += 1
        if index >= length:
            break
        start = index
        while index < length and text[index] not in "{};":
            index += 1
        if index >= length:
            break
        if text[index] == ";":
            index += 1
            continue
        if text[index] == "}":
            index += 1
            continue
        prelude = text[start:index].strip()
        depth = 1
        end = index + 1
        while end < length and depth:
            if text[end] == "{":
                depth += 1
            elif text[end] == "}":
                depth -= 1
            end += 1
        body = text[index + 1:end - 1] if depth == 0 else text[index + 1:length]
        index = end
        if prelude.startswith("@"):
            if prelude.lower().startswith(("@media", "@supports", "@layer", "@container", "@document")):
                rules.extend(_parse_css_block(body, context + (normalize(prelude),)))
            continue
        for selector in _split_css_selectors(prelude):
            rules.append((selector, body, context))
    return rules


def _css_declarations(body: str) -> dict[str, tuple[str, bool]]:
    declarations: dict[str, tuple[str, bool]] = {}
    for item in body.split(";"):
        if ":" not in item:
            continue
        name, value = item.split(":", 1)
        name = name.strip().lower()
        value = value.strip()
        important = bool(re.search(r"!\s*important\s*$", value, flags=re.I))
        value = re.sub(r"\s*!\s*important\s*$", "", value, flags=re.I).strip()
        if name and value:
            declarations[name] = (value, important)
    return declarations


def _read_css_ident(text: str, index: int) -> tuple[str, int]:
    start = index
    while index < len(text) and (text[index].isalnum() or text[index] in "_-"):
        index += 1
    return text[start:index], index


def _parse_css_compound(token: str) -> dict[str, object] | None:
    if not token:
        return None
    tag: str | None = None
    classes: set[str] = set()
    ids: set[str] = set()
    states: set[str] = set()
    attributes: set[tuple[str, str | None]] = set()
    pseudo_element = ""
    index = 0
    while index < len(token):
        char = token[index]
        if char == "*":
            index += 1
        elif char in ".#":
            name, end = _read_css_ident(token, index + 1)
            if not name:
                return None
            if char == ".":
                classes.add(name)
            else:
                ids.add(name)
            index = end
        elif char == "[":
            end = token.find("]", index + 1)
            if end == -1:
                return None
            content = token[index + 1:end].strip()
            match = re.fullmatch(r"([A-Za-z_][A-Za-z0-9_-]*)(?:\s*=\s*(?:\"([^\"]*)\"|'([^']*)'))?", content)
            if match is None:
                return None
            expected = match.group(2) if match.group(2) is not None else match.group(3)
            attributes.add((match.group(1).lower(), expected))
            index = end + 1
        elif char == ":":
            if token.startswith("::", index):
                name, end = _read_css_ident(token, index + 2)
                pseudo_element = {
                    "selection": "selection",
                    "-moz-selection": "selection",
                    "placeholder": "placeholder",
                }.get(name.lower(), "")
                if not pseudo_element or end != len(token):
                    return None
                index = end
            else:
                name, end = _read_css_ident(token, index + 1)
                if not name:
                    return None
                if end < len(token) and token[end] == "(":
                    depth = 1
                    end += 1
                    while end < len(token) and depth:
                        if token[end] == "(":
                            depth += 1
                        elif token[end] == ")":
                            depth -= 1
                        end += 1
                    if depth != 0:
                        return None
                lowered = name.lower()
                if lowered in ("hover", "focus", "focus-visible", "active", "root"):
                    states.add(lowered)
                else:
                    return None
                index = end
        else:
            name, end = _read_css_ident(token, index)
            if not name or tag is not None:
                return None
            tag = name.lower()
            index = end
    return {
        "tag": tag,
        "classes": frozenset(classes),
        "ids": frozenset(ids),
        "states": frozenset(states),
        "attributes": frozenset(attributes),
        "pseudo_element": pseudo_element,
    }


def _tokenize_css_selector(selector: str) -> list[str] | None:
    tokens: list[str] = []
    current: list[str] = []
    depth = 0
    bracket = 0
    quote = ""
    index = 0
    while index < len(selector):
        char = selector[index]
        if quote:
            current.append(char)
            if char == quote and (index == 0 or selector[index - 1] != "\\"):
                quote = ""
            index += 1
            continue
        if char in "\"'":
            quote = char
            current.append(char)
            index += 1
            continue
        if char == "(":
            depth += 1
            current.append(char)
            index += 1
            continue
        if char == ")":
            depth = max(0, depth - 1)
            current.append(char)
            index += 1
            continue
        if char == "[":
            bracket += 1
            current.append(char)
            index += 1
            continue
        if char == "]":
            bracket = max(0, bracket - 1)
            current.append(char)
            index += 1
            continue
        if depth == 0 and bracket == 0:
            if char in " \t\r\n":
                if current:
                    tokens.append("".join(current))
                    current = []
                index += 1
                continue
            if char == ">":
                if current:
                    tokens.append("".join(current))
                    current = []
                tokens.append(">")
                index += 1
                continue
            if char in "+~|":
                return None
        current.append(char)
        index += 1
    if quote or depth != 0 or bracket != 0:
        return None
    if current:
        tokens.append("".join(current))
    return tokens


def _parse_css_selector(selector: str) -> tuple[list[dict[str, object]], list[str]] | None:
    tokens = _tokenize_css_selector(selector.strip())
    if not tokens:
        return None
    compounds: list[dict[str, object]] = []
    combinators: list[str] = []
    pending_combinator: str | None = None
    for token in tokens:
        if token == ">":
            if not compounds or pending_combinator == ">":
                return None
            pending_combinator = ">"
            continue
        compound = _parse_css_compound(token)
        if compound is None:
            return None
        if compounds:
            combinators.append(pending_combinator or " ")
        elif pending_combinator is not None:
            return None
        compounds.append(compound)
        pending_combinator = None
    if pending_combinator is not None or len(compounds) != len(combinators) + 1:
        return None
    return compounds, combinators


@dataclass(frozen=True)
class _CssRule:
    selector: str
    declarations: dict[str, tuple[str, bool]]
    context: tuple[str, ...]
    sheet: int
    order: int
    parsed: tuple[list[dict[str, object]], list[str]] | None


@dataclass
class _CssElement:
    tag: str
    classes: frozenset[str]
    element_id: str
    states: frozenset[str]
    pseudo_element: str
    parent: "_CssElement | None"
    attributes: frozenset[tuple[str, str | None]] = frozenset()


def _css_element(
    tag: str,
    classes: tuple[str, ...] | set[str] | frozenset[str] = (),
    element_id: str = "",
    parent: "_CssElement | None" = None,
    states: tuple[str, ...] | set[str] | frozenset[str] = (),
    pseudo_element: str = "",
    attributes: tuple[tuple[str, str | None], ...] | frozenset[tuple[str, str | None]] = (),
) -> _CssElement:
    return _CssElement(
        tag.lower(),
        frozenset(classes),
        element_id,
        frozenset(states),
        pseudo_element,
        parent,
        frozenset(attributes),
    )


def _variant_css_element(
    element: _CssElement,
    states: tuple[str, ...] | set[str] | frozenset[str] = (),
    extra_classes: tuple[str, ...] | set[str] | frozenset[str] = (),
) -> _CssElement:
    return _CssElement(
        element.tag,
        element.classes | frozenset(extra_classes),
        element.element_id,
        frozenset(states),
        element.pseudo_element,
        element.parent,
        element.attributes,
    )


def _parse_css_stylesheets(stylesheets: list[str]) -> list[_CssRule]:
    rules: list[_CssRule] = []
    for sheet_index, css in enumerate(stylesheets):
        order = 0
        for selector, body, context in _parse_css_block(re.sub(r"/\*.*?\*/", "", css, flags=re.S)):
            rules.append(
                _CssRule(
                    selector,
                    _css_declarations(body),
                    context,
                    sheet_index,
                    order,
                    _parse_css_selector(selector),
                )
            )
            order += 1
    return rules


def _resolve_css_value(value: str, variables: dict[str, str]) -> str:
    resolved = value.strip()
    for _ in range(32):
        match = re.search(r"var\(\s*(--[A-Za-z0-9_-]+)\s*(?:,\s*([^)]*))?\)", resolved)
        if not match:
            return resolved
        name = match.group(1)
        if name in variables:
            replacement = variables[name]
        elif match.group(2) is not None:
            replacement = match.group(2)
        else:
            raise ValueError(f"undefined CSS variable {name}")
        resolved = resolved[:match.start()] + replacement + resolved[match.end():]
    raise ValueError(f"CSS variable expansion did not settle for {value!r}")


def _parse_css_color(value: str, variables: dict[str, str]) -> tuple[float, float, float, float]:
    resolved = _resolve_css_value(value, variables).lower()
    if resolved == "transparent":
        return (0.0, 0.0, 0.0, 0.0)
    if resolved.startswith("#"):
        digits = resolved[1:]
        if len(digits) in (3, 4):
            digits = "".join(char * 2 for char in digits)
        if len(digits) == 6:
            digits += "ff"
        if len(digits) == 8:
            return (
                float(int(digits[0:2], 16)),
                float(int(digits[2:4], 16)),
                float(int(digits[4:6], 16)),
                int(digits[6:8], 16) / 255.0,
            )
        raise ValueError(f"unsupported hex color {value!r}")
    match = re.fullmatch(r"rgba?\(([^)]+)\)", resolved)
    if not match:
        raise ValueError(f"unsupported CSS color {value!r}")
    tokens = match.group(1).replace("/", " ").replace(",", " ").split()
    if len(tokens) not in (3, 4):
        raise ValueError(f"unsupported CSS color {value!r}")
    channels = [float(token[:-1]) * 2.55 if token.endswith("%") else float(token) for token in tokens[:3]]
    alpha = 1.0
    if len(tokens) == 4:
        alpha = float(tokens[3][:-1]) / 100.0 if tokens[3].endswith("%") else float(tokens[3])
    return (channels[0], channels[1], channels[2], max(0.0, min(1.0, alpha)))


def _composite_css_color(top: tuple[float, float, float, float], bottom: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    top_alpha = top[3]
    bottom_alpha = bottom[3]
    out_alpha = top_alpha + bottom_alpha * (1.0 - top_alpha)
    if out_alpha <= 0.0:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        (top[0] * top_alpha + bottom[0] * bottom_alpha * (1.0 - top_alpha)) / out_alpha,
        (top[1] * top_alpha + bottom[1] * bottom_alpha * (1.0 - top_alpha)) / out_alpha,
        (top[2] * top_alpha + bottom[2] * bottom_alpha * (1.0 - top_alpha)) / out_alpha,
        out_alpha,
    )


def _contrast_ratio(foreground: tuple[float, float, float, float], background: tuple[float, float, float, float]) -> float:
    opaque_background = _composite_css_color(background, (255.0, 255.0, 255.0, 1.0))
    effective_foreground = _composite_css_color(foreground, opaque_background)

    def luminance(color: tuple[float, float, float, float]) -> float:
        channels = []
        for channel in color[:3]:
            value = channel / 255.0
            channels.append(value / 12.92 if value <= 0.03928 else ((value + 0.055) / 1.055) ** 2.4)
        return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

    lighter = max(luminance(effective_foreground), luminance(opaque_background))
    darker = min(luminance(effective_foreground), luminance(opaque_background))
    return (lighter + 0.05) / (darker + 0.05)


def _context_applies(rule_context: tuple[str, ...], evaluation_context: tuple[str, ...]) -> bool:
    return len(rule_context) <= len(evaluation_context) and evaluation_context[:len(rule_context)] == rule_context


def _context_label(context: tuple[str, ...]) -> str:
    return "base" if not context else " > ".join(context)


def _selector_specificity(compounds: list[dict[str, object]]) -> tuple[int, int, int]:
    ids = sum(len(compound["ids"]) for compound in compounds)
    classes = sum(
        len(compound["classes"]) + len(compound["states"]) + len(compound["attributes"])
        for compound in compounds
    )
    tags = sum((1 if compound["tag"] else 0) + (1 if compound["pseudo_element"] else 0) for compound in compounds)
    return (ids, classes, tags)


def _compound_matches(compound: dict[str, object], element: _CssElement) -> bool:
    if compound["pseudo_element"] != element.pseudo_element:
        return False
    if compound["tag"] and compound["tag"] != element.tag:
        return False
    if not compound["classes"] <= element.classes:
        return False
    if compound["ids"] and not compound["ids"] <= frozenset({element.element_id}):
        return False
    if compound["states"] and not compound["states"] <= element.states:
        return False
    for name, expected in compound["attributes"]:
        values = {value for attribute_name, value in element.attributes if attribute_name == name}
        if expected is None:
            if not values:
                return False
        elif expected not in values:
            return False
    return True


def _selector_matches(parsed: tuple[list[dict[str, object]], list[str]], element: _CssElement) -> bool:
    compounds, combinators = parsed

    def match_from(index: int, current: _CssElement | None) -> bool:
        if current is None or not _compound_matches(compounds[index], current):
            return False
        if index == 0:
            return True
        if combinators[index - 1] == ">":
            return match_from(index - 1, current.parent)
        ancestor = current.parent
        while ancestor is not None:
            if match_from(index - 1, ancestor):
                return True
            ancestor = ancestor.parent
        return False

    return match_from(len(compounds) - 1, element)


def _winning_declarations(rules: list[_CssRule], context: tuple[str, ...], element: _CssElement) -> dict[str, tuple[str, tuple[int, ...]]]:
    winners: dict[str, tuple[str, tuple[int, ...]]] = {}
    for rule in rules:
        if rule.parsed is None or not _context_applies(rule.context, context):
            continue
        if not _selector_matches(rule.parsed, element):
            continue
        specificity = _selector_specificity(rule.parsed[0])
        for prop, (value, important) in rule.declarations.items():
            rank = (1 if important else 0, specificity[0], specificity[1], specificity[2], rule.sheet, rule.order)
            if prop not in winners or rank >= winners[prop][1]:
                winners[prop] = (value, rank)
    return winners


def _winning_property(winners: dict[str, tuple[str, tuple[int, ...]]], properties: tuple[str, ...]) -> tuple[str, str] | None:
    candidates = [(winners[prop][1], prop, winners[prop][0]) for prop in properties if prop in winners]
    if not candidates:
        return None
    _rank, prop, value = max(candidates, key=lambda item: item[0])
    return prop, value


def _parse_background_color(value: str, variables: dict[str, str]) -> tuple[float, float, float, float]:
    resolved = _resolve_css_value(value, variables).strip().lower()
    if resolved in ("none", "initial", "unset"):
        return (0.0, 0.0, 0.0, 0.0)
    try:
        return _parse_css_color(resolved, variables)
    except ValueError:
        for match in re.finditer(r"rgba?\([^)]*\)|#[0-9a-fA-F]{3,8}|\btransparent\b", resolved, flags=re.I):
            try:
                return _parse_css_color(match.group(0), variables)
            except ValueError:
                continue
        raise ValueError(f"unsupported CSS background color {value!r}")


def _parse_outline_color(winners: dict[str, tuple[str, tuple[int, ...]]], variables: dict[str, str]) -> tuple[float, float, float, float] | None:
    outline = _winning_property(winners, ("outline", "outline-color"))
    if outline is None:
        return None
    prop, value = outline
    resolved = _resolve_css_value(value, variables).strip().lower()
    style = _winning_property(winners, ("outline-style",))
    if prop == "outline-color":
        if style is not None and style[1].strip().lower() == "none":
            return None
        return _parse_css_color(resolved, variables)
    if resolved == "none" or " none " in f" {resolved} " or style is not None and style[1].strip().lower() == "none":
        return None
    for match in re.finditer(r"rgba?\([^)]*\)|#[0-9a-fA-F]{3,8}|\btransparent\b", resolved, flags=re.I):
        try:
            return _parse_css_color(match.group(0), variables)
        except ValueError:
            continue
    return None


def _parse_css_opacity(value: str, variables: dict[str, str]) -> float:
    resolved = _resolve_css_value(value, variables).strip().lower()
    if resolved.endswith("%"):
        opacity = float(resolved[:-1]) / 100.0
    else:
        opacity = float(resolved)
    return max(0.0, min(1.0, opacity))


def _resolve_element_chain(
    rules: list[_CssRule],
    context: tuple[str, ...],
    element: _CssElement,
) -> list[dict[str, object]]:
    chain: list[_CssElement] = []
    current: _CssElement | None = element
    while current is not None:
        chain.append(current)
        current = current.parent
    chain.reverse()
    entries: list[dict[str, object]] = []
    parent_background: tuple[float, float, float, float] = (255.0, 255.0, 255.0, 1.0)
    parent_color: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 1.0)
    parent_variables: dict[str, str] = {}
    for node in chain:
        winners = _winning_declarations(rules, context, node)
        node_variables = dict(parent_variables)
        for prop, (value, _rank) in winners.items():
            if prop.startswith("--"):
                node_variables[prop] = value
        resolved_variables: dict[str, str] = {}
        for name, raw_value in node_variables.items():
            try:
                resolved_variables[name] = _resolve_css_value(raw_value, node_variables)
            except ValueError:
                resolved_variables[name] = raw_value
        node_variables = resolved_variables
        if "color" in winners:
            color = _parse_css_color(winners["color"][0], node_variables)
        else:
            color = parent_color
        background_value = _winning_property(winners, ("background", "background-color"))
        if background_value is not None:
            background = _composite_css_color(_parse_background_color(background_value[1], node_variables), parent_background)
        else:
            background = parent_background
        opacity = _parse_css_opacity(winners["opacity"][0], node_variables) if "opacity" in winners else 1.0
        entries.append(
            {
                "element": node,
                "winners": winners,
                "variables": node_variables,
                "color": color,
                "background": background,
                "opacity": opacity,
            }
        )
        parent_color = color
        parent_background = background
        parent_variables = node_variables
    return entries


def _build_cobalt_targets() -> dict[str, _CssElement]:
    html = _css_element("html", states=("root",))
    body = _css_element("body", ("landing",), parent=html)
    main = _css_element("main", element_id="main-content", parent=body)
    section = _css_element("section", ("language", "section-cobalt"), "language", parent=main)
    container = _css_element("div", ("container",), parent=section)
    lang_head = _css_element("div", ("lang-head",), parent=container)
    lang_head_side = _css_element("div", ("lang-head-side",), parent=lang_head)
    lead_p = _css_element("p", parent=lang_head_side)
    button = _css_element("a", ("btn", "btn-bone"), parent=lang_head_side)
    lang_links = _css_element("div", ("lang-links",), parent=container)
    link = _css_element("a", parent=lang_links)
    lang_rows = _css_element("div", ("lang-rows",), parent=container)
    row1 = _css_element("article", ("lang-row", "lang-row-1"), parent=lang_rows)
    lang_copy = _css_element("div", ("lang-copy",), parent=row1)
    h3 = _css_element("h3", parent=lang_copy)
    body_p = _css_element("p", parent=lang_copy)
    inline_code = _css_element("code", parent=body_p)
    li = _css_element("li", parent=lang_copy)
    li_code = _css_element("code", parent=li)
    fact_p = _css_element("p", ("lang-fact",), parent=lang_copy)
    row2 = _css_element("article", ("lang-row", "lang-row-2"), parent=lang_rows)
    code_sheet = _css_element("div", ("code-sheet", "lang-code"), parent=row2)
    code_head = _css_element("div", ("code-head",), parent=code_sheet)
    code_lang = _css_element("span", ("code-lang",), parent=code_head)
    copy_button = _css_element("button", ("copy-btn",), parent=code_head)
    pre = _css_element("pre", parent=code_sheet)
    pre_code = _css_element("code", ("language-nife",), parent=pre)
    return {
        "html": html,
        "body": body,
        "section": section,
        "h2": _css_element("h2", element_id="language-title", parent=lang_head),
        "h3": h3,
        "lead_p": lead_p,
        "body_p": body_p,
        "fact_p": fact_p,
        "inline_code": inline_code,
        "li_code": li_code,
        "pre_code": pre_code,
        "code_lang": code_lang,
        "link": link,
        "button": button,
        "copy_button": copy_button,
        "copy_label": _css_element("span", ("copy-label",), parent=copy_button),
    }


def _selection_target(origin: _CssElement) -> _CssElement:
    return _CssElement(origin.tag, origin.classes, origin.element_id, origin.states, "selection", origin.parent, origin.attributes)


def _evaluate_cobalt_contrast(landing_css: str, pages_css: str) -> dict[str, object]:
    rules = _parse_css_stylesheets([landing_css, pages_css])
    evaluation: dict[str, object] = {
        "errors": [],
        "blue": None,
        "bone": None,
        "section_background": None,
        "results": [],
    }
    errors: list[str] = evaluation["errors"]
    targets = _build_cobalt_targets()
    try:
        html_entries = _resolve_element_chain(rules, (), targets["html"])
        root_variables = html_entries[-1]["variables"]
        evaluation["blue"] = _parse_css_color("var(--blue)", root_variables)
        evaluation["bone"] = _parse_css_color("var(--bone)", root_variables)
    except ValueError as error:
        errors.append(f"Cobalt Night tokens are unreadable: {error}")

    context_set: set[tuple[str, ...]] = {()}
    for rule in rules:
        for length in range(1, len(rule.context) + 1):
            context_set.add(rule.context[:length])
    contexts = sorted(context_set, key=lambda item: (len(item), item))

    try:
        base_entries = _resolve_element_chain(rules, (), targets["section"])
        evaluation["section_background"] = base_entries[-1]["background"]
    except ValueError as error:
        errors.append(f"base .section-cobalt cascade could not be resolved: {error}")

    results: list[dict[str, object]] = evaluation["results"]

    def add_result(label: str, threshold: float, values: list[tuple[tuple[str, ...], float]]) -> None:
        failures = []
        ratios = []
        for context, ratio in values:
            ratios.append(ratio)
            if ratio < threshold - 1e-9:
                failures.append({"context": _context_label(context), "ratio": round(ratio, 3)})
        minimum = min(ratios) if ratios else None
        results.append(
            {
                "label": label,
                "threshold": threshold,
                "minimum": minimum,
                "failures": failures,
                "errors": [],
            }
        )

    def add_text_check(label: str, target: _CssElement, threshold: float = 4.5) -> None:
        values: list[tuple[tuple[str, ...], float]] = []
        result_errors: list[str] = []
        for context in contexts:
            try:
                entries = _resolve_element_chain(rules, context, target)
                ratio = _contrast_ratio(entries[-1]["color"], entries[-1]["background"])
            except ValueError as error:
                result_errors.append(f"{_context_label(context)}: {error}")
                continue
            values.append((context, ratio))
        add_result(label, threshold, values)
        results[-1]["errors"] = result_errors

    def add_focus_ring_check(label: str, target: _CssElement, threshold: float = 3.0) -> None:
        values: list[tuple[tuple[str, ...], float]] = []
        result_errors: list[str] = []
        for context in contexts:
            try:
                entries = _resolve_element_chain(rules, context, target)
                outline_color = _parse_outline_color(entries[-1]["winners"], entries[-1]["variables"])
                if outline_color is None:
                    result_errors.append(f"{_context_label(context)}: focus outline missing")
                    continue
                backdrop = entries[-2]["background"] if len(entries) > 1 else (255.0, 255.0, 255.0, 1.0)
                ratio = _contrast_ratio(outline_color, backdrop)
            except ValueError as error:
                result_errors.append(f"{_context_label(context)}: {error}")
                continue
            values.append((context, ratio))
        add_result(label, threshold, values)
        results[-1]["errors"] = result_errors

    def add_selection_checks(origin_label: str, origin: _CssElement) -> None:
        text_values: list[tuple[tuple[str, ...], float]] = []
        highlight_values: list[tuple[tuple[str, ...], float]] = []
        text_errors: list[str] = []
        highlight_errors: list[str] = []
        for context in contexts:
            try:
                origin_entries = _resolve_element_chain(rules, context, origin)
                surface = origin_entries[-1]["background"]
                origin_variables = origin_entries[-1]["variables"]
                selection_target = _selection_target(origin)
                winners = _winning_declarations(rules, context, selection_target)
                background = _winning_property(winners, ("background", "background-color"))
                if background is not None:
                    selection_background = _composite_css_color(
                        _parse_background_color(background[1], origin_variables),
                        surface,
                    )
                else:
                    selection_background = surface
                if "color" in winners:
                    selection_color = _parse_css_color(winners["color"][0], origin_variables)
                else:
                    selection_color = origin_entries[-1]["color"]
                text_values.append((context, _contrast_ratio(selection_color, selection_background)))
                highlight_values.append((context, _contrast_ratio(selection_background, surface)))
            except ValueError as error:
                text_errors.append(f"{_context_label(context)}: {error}")
                highlight_errors.append(f"{_context_label(context)}: {error}")
        add_result(f"{origin_label} selection text", 4.5, text_values)
        results[-1]["errors"] = text_errors
        add_result(f"{origin_label} selection highlight", 3.0, highlight_values)
        results[-1]["errors"] = highlight_errors

    add_text_check("cobalt section text", targets["section"])
    add_text_check("language heading", targets["h2"])
    add_text_check("language subheading", targets["h3"])
    add_text_check("language lead copy", targets["lead_p"])
    add_text_check("language body copy", targets["body_p"])
    add_text_check("language facts", targets["fact_p"])
    add_text_check("inline code in language paragraphs", targets["inline_code"])
    add_text_check("inline code in language list items", targets["li_code"])
    add_text_check("code sample text", targets["pre_code"])
    add_text_check("code language label", targets["code_lang"])
    add_text_check("language footer links", targets["link"])
    add_text_check("language footer link hover", _variant_css_element(targets["link"], {"hover"}))
    add_text_check("language footer link focus", _variant_css_element(targets["link"], {"focus", "focus-visible"}))
    add_text_check("language footer link active", _variant_css_element(targets["link"], {"active"}))
    add_text_check("language body button", targets["button"])
    add_text_check("language body button hover", _variant_css_element(targets["button"], {"hover"}))
    add_text_check("language body button focus", _variant_css_element(targets["button"], {"focus", "focus-visible"}))
    add_text_check("language body button active", _variant_css_element(targets["button"], {"active"}))
    add_text_check("copy control label", targets["copy_button"])
    add_text_check("copy control hover", _variant_css_element(targets["copy_button"], {"hover"}))
    add_text_check("copy control focus", _variant_css_element(targets["copy_button"], {"focus", "focus-visible"}))
    add_text_check("copy control active", _variant_css_element(targets["copy_button"], {"active"}))
    add_text_check("copy control copied state", _variant_css_element(targets["copy_button"], extra_classes={"is-copied"}))
    add_text_check("copy control error state", _variant_css_element(targets["copy_button"], extra_classes={"is-copy-error"}))
    add_focus_ring_check("language footer link focus ring", _variant_css_element(targets["link"], {"focus", "focus-visible"}))
    add_focus_ring_check("language body button focus ring", _variant_css_element(targets["button"], {"focus", "focus-visible"}))
    add_focus_ring_check("copy control focus ring", _variant_css_element(targets["copy_button"], {"focus", "focus-visible"}))
    add_selection_checks("cobalt section", targets["section"])
    add_selection_checks("cobalt copy", targets["body_p"])
    add_selection_checks("cobalt code", targets["pre_code"])
    add_selection_checks("cobalt button", targets["button"])
    add_selection_checks("cobalt button hover", _variant_css_element(targets["button"], {"hover"}))
    add_selection_checks("cobalt button focus", _variant_css_element(targets["button"], {"focus", "focus-visible"}))
    add_selection_checks("cobalt button active", _variant_css_element(targets["button"], {"active"}))
    return evaluation


def _cobalt_evaluation_passes(evaluation: dict[str, object]) -> bool:
    if evaluation["errors"]:
        return False
    if evaluation["blue"] != (40.0, 69.0, 255.0, 1.0) or evaluation["bone"] != (244.0, 240.0, 230.0, 1.0):
        return False
    section_background = evaluation["section_background"]
    if not isinstance(section_background, tuple) or section_background[:3] != (40.0, 69.0, 255.0):
        return False
    for result in evaluation["results"]:
        if result["errors"] or result["minimum"] is None or result["minimum"] < result["threshold"] - 1e-9:
            return False
    return True


def _cobalt_result_minimum(evaluation: dict[str, object], label: str) -> float | None:
    for result in evaluation["results"]:
        if result["label"] == label:
            return result["minimum"]
    return None


_COBALT_CONTRAST_SELF_TEST_CSS = """
:root {
  --ink: #0e0e11;
  --bone: #f4f0e6;
  --blue: #2845ff;
  --lime: #dfff57;
  --ink-soft: #1a1b22;
  --tangerine: #ff6335;
  --focus-ring: var(--lime);
}
body { background: var(--ink); color: var(--bone); }
.section-cobalt { background: var(--blue); color: var(--bone); --focus-ring: var(--lime); }
.lang-head-side p { color: rgba(244, 240, 230, 0.94); }
.lang-copy p { color: rgba(244, 240, 230, 0.94); }
.lang-copy .lang-fact { color: rgba(244, 240, 230, 0.92); }
.section-cobalt p code, .section-cobalt li code { background: rgba(14, 14, 17, 0.2); color: var(--bone); }
.lang-links a { color: var(--bone); }
.lang-links a:hover { color: var(--lime); }
.btn-bone { background: var(--bone); color: var(--ink); }
.btn-bone:hover { background: var(--lime); color: var(--ink); }
.code-sheet { background: var(--ink); color: var(--bone); }
.code-head { background: var(--ink-soft); }
.code-lang { color: rgba(244, 240, 230, 0.58); }
.copy-btn { background: transparent; color: rgba(244, 240, 230, 0.75); }
.copy-btn:hover { color: var(--bone); }
.copy-btn.is-copied { color: var(--lime); }
.copy-btn.is-copy-error { color: var(--tangerine); }
:focus-visible { outline: 2px solid var(--focus-ring); outline-offset: 3px; }
::selection { background: var(--blue); color: var(--bone); }
.section-cobalt::selection, .section-cobalt ::selection { background: var(--lime); color: var(--ink); }
.section-cobalt .btn-bone::selection { background: var(--blue); color: var(--bone); }
"""


def _check_language_cobalt_contrast_self_tests() -> None:
    base = _COBALT_CONTRAST_SELF_TEST_CSS
    base_eval = _evaluate_cobalt_contrast(base, "")
    expect(_cobalt_evaluation_passes(base_eval), "contrast self-test: baseline fixture must pass")

    masked_base = base.replace(
        ".lang-copy p { color: rgba(244, 240, 230, 0.94); }",
        ".lang-copy p { color: rgba(244, 240, 230, 0.82); }",
    )
    masked_base += "\n@media (min-width: 1000px) { .lang-copy p { color: rgba(244, 240, 230, 0.94); } }\n"
    masked_eval = _evaluate_cobalt_contrast(masked_base, "")
    expect(
        (_cobalt_result_minimum(masked_eval, "language body copy") or 99.0) < 4.5,
        "contrast self-test: conditional override must not mask failing base ratio",
    )

    failing_condition = base + "\n@media (max-width: 500px) { .lang-copy p { color: rgba(244, 240, 230, 0.82); } }\n"
    failing_condition_eval = _evaluate_cobalt_contrast(failing_condition, "")
    expect(
        (_cobalt_result_minimum(failing_condition_eval, "language body copy") or 99.0) < 4.5,
        "contrast self-test: failing conditional override must fail the check",
    )

    specificity = base + "\n.language .lang-copy p.lang-fact { color: rgba(244, 240, 230, 0.7); }\n"
    specificity_eval = _evaluate_cobalt_contrast(specificity, "")
    expect(
        (_cobalt_result_minimum(specificity_eval, "language facts") or 99.0) < 4.5,
        "contrast self-test: higher-specificity override must fail the check",
    )

    pages_eval = _evaluate_cobalt_contrast(base, ".lang-copy p { color: rgba(244, 240, 230, 0.82); }\n")
    expect(
        (_cobalt_result_minimum(pages_eval, "language body copy") or 99.0) < 4.5,
        "contrast self-test: later pages.css override must fail the check",
    )

    scoped_selection = ".section-cobalt::selection, .section-cobalt ::selection { background: var(--lime); color: var(--ink); }"
    global_only = base.replace(scoped_selection, "")
    expect(global_only != base, "contrast self-test: scoped selection fixture rule must be removable")
    global_eval = _evaluate_cobalt_contrast(global_only, "")
    expect(
        (_cobalt_result_minimum(global_eval, "cobalt copy selection highlight") or 99.0) < 3.0,
        "contrast self-test: blue selection on cobalt background must fail",
    )
    expect(
        _cobalt_result_minimum(base_eval, "cobalt copy selection highlight") >= 3.0,
        "contrast self-test: scoped selection highlight must pass",
    )

    button_selection = ".section-cobalt .btn-bone::selection { background: var(--blue); color: var(--bone); }"
    without_button_selection = base.replace(button_selection, "")
    expect(
        without_button_selection != base,
        "contrast self-test: button selection fixture rule must be removable",
    )
    without_button_eval = _evaluate_cobalt_contrast(without_button_selection, "")
    for button_state in ("cobalt button", "cobalt button hover", "cobalt button focus", "cobalt button active"):
        expect(
            (_cobalt_result_minimum(without_button_eval, f"{button_state} selection highlight") or 99.0) < 3.0,
            f"contrast self-test: {button_state} selection must contrast with the button surface",
        )
    expect(
        (_cobalt_result_minimum(base_eval, "cobalt button selection highlight") or 0.0) >= 3.0
        and (_cobalt_result_minimum(base_eval, "cobalt button hover selection highlight") or 0.0) >= 3.0,
        "contrast self-test: button selection override must pass normal and hover surfaces",
    )

    focus_override = base + "\n.section-cobalt { --focus-ring: var(--blue); }\n"
    focus_override_eval = _evaluate_cobalt_contrast(focus_override, "")
    expect(
        (_cobalt_result_minimum(focus_override_eval, "language footer link focus ring") or 99.0) < 3.0
        and (_cobalt_result_minimum(focus_override_eval, "language body button focus ring") or 99.0) < 3.0,
        "contrast self-test: scoped --focus-ring override must fail focus ring contrast",
    )

    lime_override = base + "\n.section-cobalt { --lime: var(--blue); }\n"
    lime_override_eval = _evaluate_cobalt_contrast(lime_override, "")
    expect(
        (_cobalt_result_minimum(lime_override_eval, "cobalt copy selection highlight") or 99.0) < 3.0
        and (_cobalt_result_minimum(lime_override_eval, "language footer link hover") or 99.0) < 4.5,
        "contrast self-test: scoped --lime override must fail selection and hover contrast",
    )

    for name, mutated in (
        (
            "named background color",
            base.replace(
                ".section-cobalt { background: var(--blue);",
                ".section-cobalt { background: white;",
            ),
        ),
        (
            "currentColor",
            base.replace(
                ".section-cobalt { background: var(--blue); color: var(--bone);",
                ".section-cobalt { background: var(--blue); color: currentColor;",
            ),
        ),
        (
            "oklch color",
            base.replace(
                ".section-cobalt { background: var(--blue);",
                ".section-cobalt { background: oklch(0.5 0.2 250);",
            ),
        ),
    ):
        expect(mutated != base, f"contrast self-test: {name} mutation must apply")
        try:
            mutated_eval = _evaluate_cobalt_contrast(mutated, "")
        except ValueError as error:
            expect(False, f"contrast self-test: unsupported {name} crashed evaluation: {error}")
        else:
            expect(
                not _cobalt_evaluation_passes(mutated_eval) and bool(mutated_eval["errors"]),
                f"contrast self-test: unsupported {name} must fail gracefully with a recorded error",
            )


def check_language_cobalt_contrast(landing_css: str, pages_css: str) -> None:
    evaluation = _evaluate_cobalt_contrast(landing_css, pages_css)
    for message in evaluation["errors"]:
        expect(False, f"contrast: {message}")
    blue = evaluation["blue"]
    bone = evaluation["bone"]
    if blue is not None:
        expect(blue[:3] == (40.0, 69.0, 255.0) and blue[3] == 1.0, "contrast: global --blue token must remain #2845ff")
    if bone is not None:
        expect(bone[:3] == (244.0, 240.0, 230.0) and bone[3] == 1.0, "contrast: global --bone token must remain #f4f0e6")
    section_background = evaluation["section_background"]
    if section_background is not None:
        expect(
            section_background[:3] == (40.0, 69.0, 255.0),
            "contrast: .section-cobalt background must composite to #2845ff",
        )
    for result in evaluation["results"]:
        label = result["label"]
        threshold = result["threshold"]
        if result["errors"]:
            expect(False, f"contrast: {label} could not be evaluated: {'; '.join(result['errors'][:2])}")
            continue
        minimum = result["minimum"]
        if minimum is None:
            expect(False, f"contrast: {label} had no evaluation contexts")
            continue
        failures = result["failures"]
        worst_context = ""
        if failures:
            worst = min(failures, key=lambda item: item["ratio"])
            worst_context = f" in {worst['context']}"
        expect(
            minimum >= threshold - 1e-9,
            f"contrast: {label} is {minimum:.2f}:1{worst_context} (minimum across contexts); expected at least {threshold:g}:1",
        )
    _check_language_cobalt_contrast_self_tests()


_MARKETING_COMMENT_MAX_TOKEN_RATIO = 0.85


def _chain_color_with_opacity(entries: list[dict[str, object]]) -> tuple[float, float, float, float]:
    color = entries[-1]["color"]
    opacity = 1.0
    for entry in entries:
        opacity *= entry.get("opacity", 1.0)
    return (color[0], color[1], color[2], color[3] * opacity)


def _build_marketing_token_targets() -> list[tuple[str, _CssElement, _CssElement, _CssElement]]:
    html = _css_element("html", states=("root",))
    body = _css_element("body", ("landing",), parent=html)
    main = _css_element("main", element_id="main-content", parent=body)

    def code_tokens(parent: _CssElement, language: str) -> tuple[_CssElement, _CssElement, _CssElement]:
        code = _css_element("code", (f"language-{language}",), parent=parent)
        comment = _css_element("span", ("tok-com",), parent=code)
        operator = _css_element("span", ("tok-op",), parent=code)
        return code, comment, operator

    targets: list[tuple[str, _CssElement, _CssElement, _CssElement]] = []

    examples = _css_element("section", ("examples", "section-bone"), "examples", parent=main)
    examples_container = _css_element("div", ("container",), parent=examples)
    examples_layout = _css_element("div", ("examples-layout",), parent=examples_container)
    examples_engine = _css_element("div", ("engine",), parent=examples_layout)
    examples_sheet = _css_element("div", ("code-sheet",), parent=examples_engine)
    examples_pre = _css_element("pre", parent=examples_sheet)
    examples_code, examples_comment, examples_operator = code_tokens(examples_pre, "sh")
    targets.append(("examples code-sheet comment", examples_comment, examples_operator, examples_code))

    language = _css_element("section", ("language", "section-cobalt"), "language", parent=main)
    language_container = _css_element("div", ("container",), parent=language)
    language_rows = _css_element("div", ("lang-rows",), parent=language_container)
    language_row = _css_element("article", ("lang-row", "lang-row-1"), parent=language_rows)
    language_sheet = _css_element("div", ("code-sheet", "lang-code"), parent=language_row)
    language_pre = _css_element("pre", parent=language_sheet)
    language_code, language_comment, language_operator = code_tokens(language_pre, "nife")
    targets.append(("language code-sheet comment", language_comment, language_operator, language_code))

    libraries = _css_element("section", ("libraries", "section-bone"), "libraries", parent=main)
    libraries_container = _css_element("div", ("container",), parent=libraries)
    libraries_layout = _css_element("div", ("lib-layout",), parent=libraries_container)
    libraries_aside = _css_element("aside", ("lib-aside",), parent=libraries_layout)
    libraries_sheet = _css_element("div", ("code-sheet",), parent=libraries_aside)
    libraries_pre = _css_element("pre", parent=libraries_sheet)
    libraries_code, libraries_comment, libraries_operator = code_tokens(libraries_pre, "nife")
    targets.append(("libraries code-sheet comment", libraries_comment, libraries_operator, libraries_code))

    performance = _css_element("section", ("performance", "section-ink"), "performance", parent=main)
    performance_container = _css_element("div", ("container",), parent=performance)
    performance_sheet = _css_element("div", ("code-sheet", "perf-command"), parent=performance_container)
    performance_pre = _css_element("pre", parent=performance_sheet)
    performance_code, performance_comment, performance_operator = code_tokens(performance_pre, "sh")
    targets.append(("performance code-sheet comment", performance_comment, performance_operator, performance_code))

    direct_pre = _css_element("pre", parent=performance_container)
    direct_code, direct_comment, direct_operator = code_tokens(direct_pre, "sh")
    targets.append(("section-ink comment", direct_comment, direct_operator, direct_code))

    head_sheet = _css_element("div", ("code-sheet",), parent=performance_container)
    head = _css_element("div", ("code-head",), parent=head_sheet)
    head_main = _css_element("span", ("tok-plain",), parent=head)
    head_comment = _css_element("span", ("tok-com",), parent=head)
    head_operator = _css_element("span", ("tok-op",), parent=head)
    targets.append(("section-ink ink-soft comment", head_comment, head_operator, head_main))

    hero = _css_element("section", ("hero",), parent=main)
    hero_container = _css_element("div", ("container", "hero-inner"), parent=hero)
    hero_body = _css_element("div", ("hero-body",), parent=hero_container)
    hero_stage = _css_element("div", ("hero-stage",), parent=hero_body)
    hero_specimen = _css_element("article", ("specimen", "specimen-source"), parent=hero_stage)
    hero_inner = _css_element("div", ("specimen-inner",), parent=hero_specimen)
    hero_card = _css_element("div", ("specimen-card", "source-card"), parent=hero_inner)
    hero_pre = _css_element("pre", ("source-code",), parent=hero_card)
    hero_code, hero_comment, hero_operator = code_tokens(hero_pre, "nife")
    targets.append(("hero source-code comment", hero_comment, hero_operator, hero_code))

    return targets


def _evaluate_marketing_token_contrast(landing_css: str, pages_css: str) -> dict[str, object]:
    rules = _parse_css_stylesheets([landing_css, pages_css])
    evaluation: dict[str, object] = {"errors": [], "results": []}
    results: list[dict[str, object]] = evaluation["results"]

    context_set: set[tuple[str, ...]] = {()}
    for rule in rules:
        for length in range(1, len(rule.context) + 1):
            context_set.add(rule.context[:length])
    contexts = sorted(context_set, key=lambda item: (len(item), item))

    for label, comment, operator, main_text in _build_marketing_token_targets():
        values: list[tuple[tuple[str, ...], float]] = []
        hierarchy_failures: list[dict[str, object]] = []
        result_errors: list[str] = []
        for context in contexts:
            try:
                comment_entries = _resolve_element_chain(rules, context, comment)
                operator_entries = _resolve_element_chain(rules, context, operator)
                main_entries = _resolve_element_chain(rules, context, main_text)
                comment_ratio = _contrast_ratio(
                    _chain_color_with_opacity(comment_entries),
                    comment_entries[-1]["background"],
                )
                operator_ratio = _contrast_ratio(
                    _chain_color_with_opacity(operator_entries),
                    operator_entries[-1]["background"],
                )
                main_ratio = _contrast_ratio(
                    _chain_color_with_opacity(main_entries),
                    main_entries[-1]["background"],
                )
            except ValueError as error:
                result_errors.append(f"{_context_label(context)}: {error}")
                continue
            values.append((context, comment_ratio))
            operator_limit = operator_ratio * _MARKETING_COMMENT_MAX_TOKEN_RATIO
            main_limit = main_ratio * _MARKETING_COMMENT_MAX_TOKEN_RATIO
            if comment_ratio > operator_limit + 1e-9 or comment_ratio > main_limit + 1e-9:
                hierarchy_failures.append(
                    {
                        "context": _context_label(context),
                        "comment": round(comment_ratio, 3),
                        "operator": round(operator_ratio, 3),
                        "main_text": round(main_ratio, 3),
                        "limit": round(min(operator_limit, main_limit), 3),
                    }
                )
        failures = [
            {"context": _context_label(context), "ratio": round(ratio, 3)}
            for context, ratio in values
            if ratio < 4.5 - 1e-9
        ]
        results.append(
            {
                "label": label,
                "threshold": 4.5,
                "minimum": min((ratio for _context, ratio in values), default=None),
                "failures": failures,
                "errors": result_errors,
                "hierarchy_failures": hierarchy_failures,
            }
        )
    return evaluation


def _marketing_token_evaluation_passes(evaluation: dict[str, object]) -> bool:
    if evaluation["errors"]:
        return False
    if not evaluation["results"]:
        return False
    for result in evaluation["results"]:
        if (
            result["errors"]
            or result["minimum"] is None
            or result["minimum"] < result["threshold"] - 1e-9
            or result.get("hierarchy_failures")
        ):
            return False
    return True


def _marketing_token_result(evaluation: dict[str, object], label: str) -> dict[str, object] | None:
    for result in evaluation["results"]:
        if result["label"] == label:
            return result
    return None


def _marketing_token_result_minimum(evaluation: dict[str, object], label: str) -> float | None:
    result = _marketing_token_result(evaluation, label)
    return result["minimum"] if result is not None else None


_MARKETING_TOKEN_CONTRAST_SELF_TEST_CSS = """
:root {
  --ink: #0e0e11;
  --ink-soft: #1a1b22;
  --bone: #f4f0e6;
  --bone-light: #fbf8ef;
  --blue: #2845ff;
}
body { background: var(--ink); color: var(--bone); }
.section-bone { background: var(--bone); color: var(--ink); }
.section-cobalt { background: var(--blue); color: var(--bone); }
.section-ink { background: var(--ink); color: var(--bone); }
.hero { background: var(--ink); color: var(--bone); }
.specimen-card { background: var(--bone); color: var(--ink); }
.code-sheet { background: var(--ink); color: var(--bone); }
.code-head { background: var(--ink-soft); }
.source-code { background: var(--bone-light); color: var(--ink); }
.source-code .tok-op { color: rgba(14, 14, 17, 0.82); }
.source-code .tok-com { color: rgba(14, 14, 17, 0.62); }
.code-sheet .tok-op { color: rgba(244, 240, 230, 0.74); }
.code-sheet .tok-com { color: rgba(244, 240, 230, 0.56); }
.section-ink .tok-op { color: rgba(244, 240, 230, 0.74); }
.section-ink .tok-com { color: rgba(244, 240, 230, 0.56); }
"""


def _check_marketing_token_contrast_self_tests() -> None:
    base = _MARKETING_TOKEN_CONTRAST_SELF_TEST_CSS
    base_eval = _evaluate_marketing_token_contrast(base, "")
    expect(
        _marketing_token_evaluation_passes(base_eval),
        "marketing token contrast self-test: baseline fixture must pass",
    )

    dark_old = base.replace("rgba(244, 240, 230, 0.56)", "rgba(244, 240, 230, 0.46)")
    expect(dark_old != base, "marketing token contrast self-test: old dark comment mutation must apply")
    dark_old_eval = _evaluate_marketing_token_contrast(dark_old, "")
    dark_old_ratio = _marketing_token_result_minimum(dark_old_eval, "examples code-sheet comment") or 99.0
    expect(
        not _marketing_token_evaluation_passes(dark_old_eval) and abs(dark_old_ratio - 4.252) < 0.01,
        "marketing token contrast self-test: old 0.46 dark comment must fail near 4.25:1",
    )
    ink_soft_ratio = _marketing_token_result_minimum(dark_old_eval, "section-ink ink-soft comment") or 99.0
    expect(
        abs(ink_soft_ratio - 4.18) < 0.01,
        "marketing token contrast self-test: old dark comment on ink-soft must evaluate near 4.18:1",
    )

    light_old = base.replace("rgba(14, 14, 17, 0.62)", "rgba(14, 14, 17, 0.52)")
    expect(light_old != base, "marketing token contrast self-test: old light comment mutation must apply")
    light_old_eval = _evaluate_marketing_token_contrast(light_old, "")
    light_old_ratio = _marketing_token_result_minimum(light_old_eval, "hero source-code comment") or 99.0
    expect(
        not _marketing_token_evaluation_passes(light_old_eval) and abs(light_old_ratio - 3.8) < 0.01,
        "marketing token contrast self-test: old 0.52 light comment must fail near 3.80:1",
    )

    full_dark = base.replace("rgba(244, 240, 230, 0.56)", "var(--bone)")
    expect(full_dark != base, "marketing token contrast self-test: full-brightness dark comment mutation must apply")
    full_dark_eval = _evaluate_marketing_token_contrast(full_dark, "")
    full_dark_result = _marketing_token_result(full_dark_eval, "examples code-sheet comment") or {}
    expect(
        not _marketing_token_evaluation_passes(full_dark_eval)
        and (full_dark_result.get("minimum") or 0.0) >= 4.5
        and bool(full_dark_result.get("hierarchy_failures")),
        "marketing token contrast self-test: full-brightness dark comments must fail hierarchy despite high contrast",
    )

    full_light = base.replace("rgba(14, 14, 17, 0.62)", "var(--ink)")
    expect(full_light != base, "marketing token contrast self-test: full-brightness light comment mutation must apply")
    full_light_eval = _evaluate_marketing_token_contrast(full_light, "")
    full_light_result = _marketing_token_result(full_light_eval, "hero source-code comment") or {}
    expect(
        not _marketing_token_evaluation_passes(full_light_eval)
        and (full_light_result.get("minimum") or 0.0) >= 4.5
        and bool(full_light_result.get("hierarchy_failures")),
        "marketing token contrast self-test: full-brightness light comments must fail hierarchy despite high contrast",
    )

    token_opacity_eval = _evaluate_marketing_token_contrast(base, ".tok-com { opacity: 0.5; }\n")
    expect(
        not _marketing_token_evaluation_passes(token_opacity_eval)
        and (_marketing_token_result_minimum(token_opacity_eval, "examples code-sheet comment") or 99.0) < 4.5,
        "marketing token contrast self-test: .tok-com opacity 0.5 must fail",
    )

    sheet_opacity = base.replace(
        ".code-sheet { background: var(--ink); color: var(--bone); }",
        ".code-sheet { background: var(--ink); color: var(--bone); opacity: 0.5; }",
    )
    expect(sheet_opacity != base, "marketing token contrast self-test: .code-sheet opacity mutation must apply")
    sheet_opacity_eval = _evaluate_marketing_token_contrast(sheet_opacity, "")
    expect(
        not _marketing_token_evaluation_passes(sheet_opacity_eval)
        and (_marketing_token_result_minimum(sheet_opacity_eval, "examples code-sheet comment") or 99.0) < 4.5,
        "marketing token contrast self-test: .code-sheet opacity 0.5 must fail",
    )

    specimen_opacity = base.replace(
        ".specimen-card { background: var(--bone); color: var(--ink); }",
        ".specimen-card { background: var(--bone); color: var(--ink); opacity: 0.5; }",
    )
    expect(specimen_opacity != base, "marketing token contrast self-test: .specimen-card opacity mutation must apply")
    specimen_opacity_eval = _evaluate_marketing_token_contrast(specimen_opacity, "")
    expect(
        not _marketing_token_evaluation_passes(specimen_opacity_eval)
        and (_marketing_token_result_minimum(specimen_opacity_eval, "hero source-code comment") or 99.0) < 4.5,
        "marketing token contrast self-test: .specimen-card opacity 0.5 must fail",
    )

    source_opacity = base.replace(
        ".source-code { background: var(--bone-light); color: var(--ink); }",
        ".source-code { background: var(--bone-light); color: var(--ink); opacity: 0.5; }",
    )
    expect(source_opacity != base, "marketing token contrast self-test: .source-code opacity mutation must apply")
    source_opacity_eval = _evaluate_marketing_token_contrast(source_opacity, "")
    expect(
        not _marketing_token_evaluation_passes(source_opacity_eval)
        and (_marketing_token_result_minimum(source_opacity_eval, "hero source-code comment") or 99.0) < 4.5,
        "marketing token contrast self-test: .source-code opacity 0.5 must fail",
    )

    wrong_sheet_bg = base.replace(
        ".code-sheet { background: var(--ink); color: var(--bone); }",
        ".code-sheet { background: var(--bone-light); color: var(--ink); }",
    )
    expect(wrong_sheet_bg != base, "marketing token contrast self-test: wrong code-sheet background mutation must apply")
    expect(
        not _marketing_token_evaluation_passes(_evaluate_marketing_token_contrast(wrong_sheet_bg, "")),
        "marketing token contrast self-test: wrong code-sheet ancestor background must fail",
    )

    wrong_ink_bg = base.replace(
        ".section-ink { background: var(--ink); color: var(--bone); }",
        ".section-ink { background: var(--bone-light); color: var(--ink); }",
    )
    expect(wrong_ink_bg != base, "marketing token contrast self-test: wrong section-ink background mutation must apply")
    expect(
        not _marketing_token_evaluation_passes(_evaluate_marketing_token_contrast(wrong_ink_bg, "")),
        "marketing token contrast self-test: wrong section-ink ancestor background must fail",
    )

    wrong_source_bg = base.replace(
        ".source-code { background: var(--bone-light); color: var(--ink); }",
        ".source-code { background: var(--ink); color: var(--bone); }",
    )
    expect(wrong_source_bg != base, "marketing token contrast self-test: wrong source-code background mutation must apply")
    expect(
        not _marketing_token_evaluation_passes(_evaluate_marketing_token_contrast(wrong_source_bg, "")),
        "marketing token contrast self-test: wrong source-code background must fail",
    )

    sheet_override_eval = _evaluate_marketing_token_contrast(
        base,
        ".code-sheet .tok-com { color: rgba(244, 240, 230, 0.46); }\n",
    )
    sheet_override_ratio = _marketing_token_result_minimum(sheet_override_eval, "examples code-sheet comment") or 99.0
    expect(
        not _marketing_token_evaluation_passes(sheet_override_eval) and abs(sheet_override_ratio - 4.252) < 0.01,
        "marketing token contrast self-test: later .code-sheet override must fail its affected target",
    )
    expect(
        (_marketing_token_result_minimum(sheet_override_eval, "hero source-code comment") or 0.0) >= 4.5,
        "marketing token contrast self-test: later .code-sheet override must not fail the unrelated source-code target",
    )

    ink_override_eval = _evaluate_marketing_token_contrast(
        base,
        ".section-ink .tok-com { color: rgba(244, 240, 230, 0.46); }\n",
    )
    ink_override_ratio = _marketing_token_result_minimum(ink_override_eval, "section-ink comment") or 99.0
    ink_soft_override_ratio = _marketing_token_result_minimum(ink_override_eval, "section-ink ink-soft comment") or 99.0
    expect(
        not _marketing_token_evaluation_passes(ink_override_eval)
        and abs(ink_override_ratio - 4.252) < 0.01
        and abs(ink_soft_override_ratio - 4.18) < 0.01,
        "marketing token contrast self-test: later .section-ink override must fail its affected targets",
    )
    expect(
        (_marketing_token_result_minimum(ink_override_eval, "hero source-code comment") or 0.0) >= 4.5,
        "marketing token contrast self-test: later .section-ink override must not fail the unrelated source-code target",
    )

    source_override_eval = _evaluate_marketing_token_contrast(
        base,
        ".source-code .tok-com { color: rgba(14, 14, 17, 0.52); }\n",
    )
    source_override_ratio = _marketing_token_result_minimum(source_override_eval, "hero source-code comment") or 99.0
    expect(
        not _marketing_token_evaluation_passes(source_override_eval) and abs(source_override_ratio - 3.8) < 0.01,
        "marketing token contrast self-test: later .source-code override must fail its affected target",
    )
    expect(
        (_marketing_token_result_minimum(source_override_eval, "examples code-sheet comment") or 0.0) >= 4.5,
        "marketing token contrast self-test: later .source-code override must not fail the unrelated code-sheet target",
    )


def check_marketing_token_contrast(landing_css: str, pages_css: str) -> None:
    evaluation = _evaluate_marketing_token_contrast(landing_css, pages_css)
    for message in evaluation["errors"]:
        expect(False, f"marketing token contrast: {message}")
    for result in evaluation["results"]:
        label = result["label"]
        threshold = result["threshold"]
        if result["errors"]:
            expect(False, f"marketing token contrast: {label} could not be evaluated: {'; '.join(result['errors'][:2])}")
            continue
        minimum = result["minimum"]
        if minimum is None:
            expect(False, f"marketing token contrast: {label} had no evaluation contexts")
            continue
        failures = result["failures"]
        worst_context = ""
        if failures:
            worst = min(failures, key=lambda item: item["ratio"])
            worst_context = f" in {worst['context']}"
        expect(
            minimum >= threshold - 1e-9,
            f"marketing token contrast: {label} is {minimum:.2f}:1{worst_context} (minimum across contexts); expected at least {threshold:g}:1",
        )
        hierarchy_failures = result.get("hierarchy_failures", [])
        hierarchy_message = ""
        if hierarchy_failures:
            worst_hierarchy = max(hierarchy_failures, key=lambda item: item["comment"] - item["limit"])
            hierarchy_message = (
                f" in {worst_hierarchy['context']}: comment {worst_hierarchy['comment']:.2f}:1, "
                f"operator {worst_hierarchy['operator']:.2f}:1, main text {worst_hierarchy['main_text']:.2f}:1"
            )
        expect(
            not hierarchy_failures,
            f"marketing token contrast: {label} is not dimmer than code/operator tokens"
            f" (comment must be <= {_MARKETING_COMMENT_MAX_TOKEN_RATIO:g}x comparator){hierarchy_message}",
        )
    _check_marketing_token_contrast_self_tests()


def js_function_body(source: str, name: str) -> str:
    match = re.search(rf"function\s+{re.escape(name)}\s*\([^)]*\)\s*\{{", source)
    if not match:
        return ""
    depth = 1
    index = match.end()
    while index < len(source):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[match.end():index]
        index += 1
    return ""


def _js_brace_body(source: str, brace_index: int) -> str:
    if brace_index < 0 or brace_index >= len(source) or source[brace_index] != "{":
        return ""
    depth = 0
    for index in range(brace_index, len(source)):
        char = source[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return source[brace_index + 1:index]
    return ""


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
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|~>])", lambda match: stash(match.group(1)), text)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text)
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


REF_DEF_LINE_RE = re.compile(r"^ {0,3}\[([^\]\n]+)\]:[ \t]*(?:<[^>\n]+>|\S+)")
FENCE_LINE_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")


def split_table_cells(line: str) -> list[str]:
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


def is_table_separator_line(line: str) -> bool:
    if "-" not in line:
        return False
    if "|" not in line and not line.strip().startswith(":"):
        return False
    cells = split_table_cells(line)
    return bool(cells) and all(re.fullmatch(r":?-{3,}:?", cell.strip()) for cell in cells)


def markdown_coverage_units(markdown: str) -> tuple[list[tuple[str, str]], list[str]]:
    lines = markdown.replace("\r\n", "\n").split("\n")
    units: list[tuple[str, str]] = []
    references: list[str] = []
    buffer: list[str] = []

    def flush_text() -> None:
        nonlocal buffer
        if not buffer:
            return
        cleaned: list[str] = []
        open_ticks = 0
        for raw in buffer:
            line = raw.strip()
            if open_ticks == 0:
                while re.match(r"^\s*>", line):
                    line = re.sub(r"^\s*>\s?", "", line, count=1)
                line = re.sub(r"^\s*(?:[-*+]|\d+[.)])\s+", "", line)
            cleaned.append(line)
            cursor = 0
            while cursor < len(line):
                if line[cursor] == "`":
                    run = 1
                    while cursor + run < len(line) and line[cursor + run] == "`":
                        run += 1
                    if open_ticks == 0:
                        open_ticks = run
                    elif run == open_ticks:
                        open_ticks = 0
                    cursor += run
                else:
                    cursor += 1
        plain = plain_markdown("\n".join(cleaned))
        if plain:
            units.append(("text", plain))
        buffer = []

    i = 0
    n = len(lines)
    while i < n:
        line = lines[i]
        fence = FENCE_LINE_RE.match(line)
        if fence:
            flush_text()
            marker = fence.group(1)
            fence_char = marker[0]
            close_re = re.compile(r"^ {0,3}" + re.escape(fence_char) + "{" + str(len(marker)) + r",}\s*$")
            i += 1
            code_lines: list[str] = []
            while i < n and not close_re.match(lines[i]):
                code_lines.append(lines[i])
                i += 1
            i += 1
            plain_code = normalize("\n".join(code_lines))
            if plain_code:
                units.append(("code", plain_code))
            continue
        if not line.strip():
            flush_text()
            i += 1
            continue
        if re.match(r"^ {0,3}#{1,6}[ \t]+", line):
            flush_text()
            i += 1
            continue
        if re.match(r"^ {0,3}((\*[ \t]*){3,}|(-[ \t]*){3,}|(_[ \t]*){3,})$", line):
            flush_text()
            i += 1
            continue
        if REF_DEF_LINE_RE.match(line):
            flush_text()
            references.append(line.strip())
            i += 1
            continue
        if i + 1 < n and "|" in line and is_table_separator_line(lines[i + 1]):
            flush_text()
            rows = [line]
            i += 2
            while i < n and lines[i].strip() and "|" in lines[i] and not FENCE_LINE_RE.match(lines[i]) and not re.match(r"^ {0,3}#{1,6}[ \t]+", lines[i]):
                if REF_DEF_LINE_RE.match(lines[i]):
                    break
                rows.append(lines[i])
                i += 1
            for row in rows:
                for cell in split_table_cells(row):
                    plain_cell = plain_markdown(cell)
                    if plain_cell:
                        units.append(("cell", plain_cell))
            continue
        buffer.append(line)
        i += 1
    flush_text()
    return units, references


def verify_markdown_coverage(source_markdown: str, page_text: str, label: str, raw_html: str | None = None) -> None:
    units, references = markdown_coverage_units(source_markdown)
    expect(bool(units), f"coverage: no content units extracted from {label}")
    for kind, plain in units:
        expect(
            plain in page_text,
            f"coverage: {label} missing {kind} content: {plain[:100]!r}",
        )
    for reference in references:
        expect(
            reference not in page_text,
            f"coverage: {label} renders Markdown reference definition visibly: {reference[:100]!r}",
        )
    if raw_html is not None:
        for alt, _ in re.findall(r"!\[([^\]]*)\]\(([^)]+)\)", source_markdown):
            expect(
                f'alt="{html.escape(alt, quote=True)}"' in raw_html,
                f"coverage: {label} missing image alt text {alt!r}",
            )


class PageScanner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ids: list[str] = []
        self.links: list[tuple[str, str, str]] = []
        self.anchors: list[dict[str, str]] = []
        self.scripts: list[tuple[str | None, bool]] = []
        self.stylesheets: list[str] = []
        self.canonical: list[str] = []
        self.meta: dict[str, list[str]] = {}
        self.title_parts: list[str] = []
        self.in_title = False
        self.script_depth = 0
        self.inline_script = False
        self._current_script_src: str | None = None
        self.tag_stack: list[tuple[str, int]] = []
        self.tag_errors: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value or "" for name, value in attrs}
        if tag == "a":
            self.anchors.append(attributes)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "link" and attributes.get("rel", "").strip().lower() == "canonical":
            self.canonical.append(attributes.get("href", ""))
        elif "href" in attributes:
            self.links.append((tag, "href", attributes["href"]))
        if "src" in attributes:
            self.links.append((tag, "src", attributes["src"]))
        if "srcset" in attributes:
            for candidate in attributes["srcset"].split(","):
                candidate = candidate.strip().split(" ")[0]
                if candidate:
                    self.links.append((tag, "srcset", candidate))
        if tag == "meta":
            key = (attributes.get("property") or attributes.get("name") or "").lower()
            if key:
                self.meta.setdefault(key, []).append(attributes.get("content", ""))
        if tag == "title":
            self.in_title = True
        if tag == "script":
            self.script_depth += 1
            self._current_script_src = attributes.get("src") or None
            self.scripts.append((self._current_script_src, False))
            if not self._current_script_src:
                self.inline_script = True
        if tag == "link" and "stylesheet" in attributes.get("rel", "").split():
            self.stylesheets.append(attributes.get("href", ""))
        if tag not in HTML_VOID_TAGS:
            self.tag_stack.append((tag, self.getpos()[0]))

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag == "script":
            self.script_depth = max(0, self.script_depth - 1)
        elif tag not in HTML_VOID_TAGS and self.tag_stack and self.tag_stack[-1][0] == tag:
            self.tag_stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "title":
            self.in_title = False
        if tag == "script":
            self.script_depth = max(0, self.script_depth - 1)
        if tag in HTML_VOID_TAGS:
            return
        line = self.getpos()[0]
        if not self.tag_stack:
            self.tag_errors.append(f"stray </{tag}> at line {line}")
            return
        open_tag, open_line = self.tag_stack[-1]
        if open_tag == tag:
            self.tag_stack.pop()
            return
        self.tag_errors.append(f"<{open_tag}> opened at line {open_line} closed by </{tag}> at line {line}")
        for index in range(len(self.tag_stack) - 1, -1, -1):
            if self.tag_stack[index][0] == tag:
                del self.tag_stack[index:]
                break

    def handle_data(self, data: str) -> None:
        if self.in_title:
            self.title_parts.append(data)
        if self.script_depth and not self._current_script_src and data.strip():
            self.inline_script = True


def scan_pages() -> dict[str, dict]:
    scanned: dict[str, dict] = {}
    for path in sorted(SITE.rglob("*.html")):
        raw = path.read_text(encoding="utf-8")
        scanner = PageScanner()
        scanner.feed(raw)
        scanner.close()
        tag_errors = list(scanner.tag_errors)
        for tag, line in scanner.tag_stack:
            tag_errors.append(f"<{tag}> opened at line {line} is never closed")
        rel = path.relative_to(SITE).as_posix()
        scanned[rel] = {
            "raw": raw,
            "ids": scanner.ids,
            "links": scanner.links,
            "anchors": scanner.anchors,
            "scripts": scanner.scripts,
            "stylesheets": scanner.stylesheets,
            "canonical": scanner.canonical,
            "meta": scanner.meta,
            "title": "".join(scanner.title_parts).strip(),
            "inline_script": scanner.inline_script,
            "tag_errors": tag_errors,
        }
    return scanned

def check_html_balance(scanned: dict[str, dict]) -> None:
    for rel in sorted(scanned):
        errors_for_page = scanned[rel]["tag_errors"]
        expect(not errors_for_page, f"{rel}: unbalanced HTML tags: {'; '.join(errors_for_page[:3])}")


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
    for css_path in sorted((SITE / "assets").rglob("*.css")):
        css = css_path.read_text(encoding="utf-8")
        rel_css = css_path.relative_to(SITE).as_posix()
        expect("@import" not in css, f"{rel_css}: @import found")
        expect(not re.search(r"url\(\s*['\"]?(?:https?:)?//", css), f"{rel_css}: remote CSS url() found")
        for url_match in re.finditer(r"""url\(\s*(?:"([^"]*)"|'([^']*)'|([^)\s]*))\s*\)""", css):
            value = next((group for group in url_match.groups() if group is not None), "").strip()
            if value.startswith("data:"):
                continue
            target = (css_path.parent / value).resolve()
            expect(target.exists() and str(target).startswith(str(SITE.resolve())), f"{rel_css}: missing CSS url({value})")
    font_files = (
        "assets/fonts/familjen-grotesk/font.css",
        "assets/fonts/familjen-grotesk/latin.woff2",
        "assets/fonts/familjen-grotesk/OFL.txt",
        "assets/fonts/ibm-plex-mono/font.css",
        "assets/fonts/ibm-plex-mono/plex-mono-400.woff2",
        "assets/fonts/ibm-plex-mono/plex-mono-500.woff2",
        "assets/fonts/ibm-plex-mono/OFL.txt",
    )
    for rel_font in font_files:
        font_path = SITE / rel_font
        if not expect(font_path.is_file(), f"fonts: missing {rel_font}"):
            continue
        data = font_path.read_bytes()
        if rel_font.endswith(".woff2"):
            expect(data.startswith(b"wOF2"), f"fonts: {rel_font} is not a WOFF2 file")
        elif rel_font.endswith("OFL.txt"):
            text = data.decode("utf-8", "replace")
            expect("SIL Open Font License" in text and "1.1" in text, f"fonts: {rel_font} is not the OFL 1.1 license")
    for rel_img in ("assets/favicon.png", "assets/img/nife-logo-dark.png", "assets/img/nife-logo-light.png"):
        img_path = SITE / rel_img
        if expect(img_path.is_file(), f"branding: missing {rel_img}"):
            expect(img_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"), f"branding: {rel_img} is not a PNG")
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


MARKETING_PAGES = [
    "index.html",
    "language.html",
    "libraries.html",
    "manager.html",
    "performance.html",
    "examples.html",
    "download.html",
]

EXPECTED_MARKETING_CURRENT = {
    "index.html": [],
    "language.html": ["language.html"],
    "libraries.html": ["libraries.html"],
    "manager.html": ["manager.html"],
    "performance.html": ["performance.html"],
    "examples.html": ["examples.html"],
    "download.html": ["download.html", "download.html"],
}


EXAMPLE_SCREENSHOT_SIZES = {
    "landscape.png": (800, 450),
    "orbit.png": (640, 360),
    "prism.png": (800, 500),
    "vulkan.png": (800, 600),
}


PNG_MAX_DIMENSION = 16384


def png_dimensions(path: Path) -> tuple[int, int] | None:
    try:
        data = path.read_bytes()
    except OSError:
        return None
    if len(data) < len(b"\x89PNG\r\n\x1a\n") + 25 or not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    offset = 8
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


class ImageScanner(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.images: list[dict] = []
        self._prose_stack: list[bool] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value or "" for name, value in attrs}
        if tag == "article":
            self._prose_stack.append("prose" in attributes.get("class", "").split())
        if tag == "img":
            self.images.append({
                "attrs": attributes,
                "in_prose": any(self._prose_stack),
                "line": self.getpos()[0],
            })

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self.handle_starttag(tag, attrs)
        if tag == "article" and self._prose_stack:
            self._prose_stack.pop()

    def handle_endtag(self, tag: str) -> None:
        if tag == "article" and self._prose_stack:
            self._prose_stack.pop()


def canonical_site_asset_path(site_dir: Path, rel: str, src: str) -> str | None:
    if not src or src.startswith(("http://", "https://", "//", "data:")):
        return None
    root = site_dir.resolve()
    target = ((root / rel).parent / unquote(urlsplit(src).path)).resolve()
    try:
        return target.relative_to(root).as_posix()
    except ValueError:
        return None


def image_dimensions_problem(attrs: dict[str, str], natural_dimensions: tuple[int, int]) -> str | None:
    width_text = attrs.get("width", "").strip()
    height_text = attrs.get("height", "").strip()
    if not re.fullmatch(r"[1-9]\d*", width_text) or not re.fullmatch(r"[1-9]\d*", height_text):
        return "must declare positive width and height"
    width = int(width_text)
    height = int(height_text)
    natural_width, natural_height = natural_dimensions
    if (width, height) == (natural_width, natural_height):
        return None
    if attrs.get("loading", "").lower() == "lazy":
        return f"lazy image dimensions {width}x{height} must equal intrinsic PNG {natural_width}x{natural_height}"
    expected_height = width * natural_height / natural_width
    expected_width = height * natural_width / natural_height
    if abs(height - expected_height) > 1.0 and abs(width - expected_width) > 1.0:
        return f"width/height {width}x{height} must match PNG {natural_width}x{natural_height} intrinsic dimensions or preserve its aspect ratio"
    return None


def collect_example_screenshot_occurrences(scanned: dict[str, dict], site_dir: Path) -> dict[str, list[dict]]:
    canonical_paths = {f"assets/img/screenshots/{name}" for name in EXAMPLE_SCREENSHOT_SIZES}
    occurrences: dict[str, list[dict]] = {}
    raw = scanned.get("docs/examples.html", {}).get("raw")
    if not raw:
        return occurrences
    scanner = ImageScanner()
    scanner.feed(raw)
    scanner.close()
    for image in scanner.images:
        canonical = canonical_site_asset_path(site_dir, "docs/examples.html", image["attrs"].get("src", ""))
        if canonical in canonical_paths:
            occurrences.setdefault(canonical, []).append(image)
    return occurrences


def check_image_dimensions(scanned: dict[str, dict]) -> None:
    for rel in sorted(scanned):
        scanner = ImageScanner()
        scanner.feed(scanned[rel]["raw"])
        scanner.close()
        is_docs = rel.startswith("docs/")
        site_root = SITE.resolve()
        for image in scanner.images:
            attrs = image["attrs"]
            src = attrs.get("src", "")
            line = image["line"]
            width_text = attrs.get("width", "").strip()
            height_text = attrs.get("height", "").strip()
            width_positive = bool(re.fullmatch(r"[1-9]\d*", width_text))
            height_positive = bool(re.fullmatch(r"[1-9]\d*", height_text))
            lazy = attrs.get("loading", "").lower() == "lazy"
            if lazy:
                if not expect(
                    width_positive and height_positive,
                    f"{rel}:{line}: lazy image {src!r} must reserve positive width and height",
                ):
                    continue
            if not (is_docs or lazy):
                continue
            if src.startswith(("http://", "https://", "//", "data:")):
                continue
            if not lazy and not expect(
                width_positive and height_positive,
                f"{rel}:{line}: docs image {src!r} must declare positive width and height",
            ):
                continue
            if not (width_positive and height_positive):
                continue
            canonical = canonical_site_asset_path(SITE, rel, src)
            if not expect(canonical is not None, f"{rel}:{line}: image {src!r} missing local asset"):
                continue
            target = site_root / canonical
            if not expect(target.is_file(), f"{rel}:{line}: image {src!r} missing local asset"):
                continue
            dimensions = png_dimensions(target)
            if dimensions is None:
                expect(False, f"{rel}:{line}: image {src!r} is not a valid PNG")
                continue
            problem = image_dimensions_problem(attrs, dimensions)
            expect(
                problem is None,
                f"{rel}:{line}: image {src!r} {problem}",
            )
    examples_occurrences = collect_example_screenshot_occurrences(scanned, SITE)
    for name, expected_dimensions in EXAMPLE_SCREENSHOT_SIZES.items():
        canonical = f"assets/img/screenshots/{name}"
        asset_path = SITE / canonical
        asset_dimensions = png_dimensions(asset_path) if asset_path.is_file() else None
        expect(asset_dimensions == expected_dimensions, f"examples: asset {name} PNG dimensions {asset_dimensions} do not match {expected_dimensions}")
        occurrences = examples_occurrences.get(canonical, [])
        if not expect(len(occurrences) == 1, f"examples: docs/examples.html must contain exactly one canonical {canonical} image, found {len(occurrences)}"):
            continue
        attrs = occurrences[0]["attrs"]
        expect(
            (attrs.get("width"), attrs.get("height")) == (str(expected_dimensions[0]), str(expected_dimensions[1])),
            f"examples: docs/examples.html {name} dimensions {attrs.get('width')}x{attrs.get('height')} do not match {expected_dimensions[0]}x{expected_dimensions[1]}",
        )
    for png_path in sorted(SITE.rglob("*.png")):
        rel_png = png_path.relative_to(SITE).as_posix()
        expect(png_dimensions(png_path) is not None, f"png: invalid PNG asset {rel_png}")


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    crc = zlib.crc32(chunk_type + data) & 0xFFFFFFFF
    return struct.pack(">I", len(data)) + chunk_type + data + struct.pack(">I", crc)


def _minimal_png(width: int, height: int) -> bytes:
    signature = b"\x89PNG\r\n\x1a\n"
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (
        signature
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(b"\x00"))
        + _png_chunk(b"IEND", b"")
    )


def _check_image_dimension_self_tests() -> None:
    global SITE, passed
    with tempfile.TemporaryDirectory(prefix="nife-png-selftest-") as temp_root:
        root = Path(temp_root)
        valid = _minimal_png(800, 450)
        boundary = _minimal_png(16384, 1)
        signature = b"\x89PNG\r\n\x1a\n"
        ihdr_bytes = struct.pack(">IIBBBBB", 800, 450, 8, 2, 0, 0, 0)
        ihdr_chunk = _png_chunk(b"IHDR", ihdr_bytes)
        idat_chunk = _png_chunk(b"IDAT", zlib.compress(b"\x00"))
        iend_chunk = _png_chunk(b"IEND", b"")
        bad_ihdr_crc = ihdr_chunk[:-1] + bytes([ihdr_chunk[-1] ^ 0xFF])
        bad_idat_crc = idat_chunk[:-1] + bytes([idat_chunk[-1] ^ 0xFF])
        bad_iend_crc = iend_chunk[:-1] + bytes([iend_chunk[-1] ^ 0xFF])
        bogus_ihdr_length = signature + _png_chunk(b"IHDR", ihdr_bytes + b"\x00") + idat_chunk + iend_chunk
        huge_chunk_length = bytearray(valid)
        huge_chunk_length[8 + 25:8 + 29] = b"\xff\xff\xff\xff"
        fixtures = {
            "valid": (valid, (800, 450)),
            "boundary_max": (boundary, (16384, 1)),
        }
        invalid_fixtures = {
            "truncated_header": valid[:20],
            "truncated_chunk": valid[:-6],
            "corrupt_signature": bytes([valid[0] ^ 0xFF]) + valid[1:],
            "bogus_ihdr_length": bogus_ihdr_length,
            "bad_ihdr_crc": signature + bad_ihdr_crc + idat_chunk + iend_chunk,
            "bad_idat_crc": signature + ihdr_chunk + bad_idat_crc + iend_chunk,
            "bad_iend_crc": signature + ihdr_chunk + idat_chunk + bad_iend_crc,
            "huge_chunk_length": bytes(huge_chunk_length),
            "missing_iend": signature + ihdr_chunk + idat_chunk,
            "trailing_bytes": valid + b"junk",
            "zero_width": _minimal_png(0, 450),
            "zero_height": _minimal_png(800, 0),
            "over_max_width": _minimal_png(16385, 450),
            "over_max_height": _minimal_png(800, 16385),
            "huge_dimensions": _minimal_png(4294967295, 4294967295),
        }
        paths: dict[str, Path] = {}
        for name, (data, _) in fixtures.items():
            path = root / f"{name}.png"
            path.write_bytes(data)
            paths[name] = path
        for name, data in invalid_fixtures.items():
            path = root / f"{name}.png"
            path.write_bytes(data)
            paths[name] = path
        for label, helper in (("build", site_build.png_dimensions), ("check", png_dimensions)):
            for name, (_, expected) in fixtures.items():
                expect(helper(paths[name]) == expected, f"png self-test: {label} helper must accept fixture {name}")
            for name in invalid_fixtures:
                expect(helper(paths[name]) is None, f"png self-test: {label} helper must reject fixture {name}")

        natural = (800, 450)
        expect(image_dimensions_problem({"width": "800", "height": "450"}, natural) is None, "image self-test: exact intrinsic dimensions must pass")
        expect(image_dimensions_problem({"width": "800", "height": "450", "loading": "lazy"}, natural) is None, "image self-test: exact intrinsic lazy dimensions must pass")
        expect(image_dimensions_problem({"width": "190", "height": "107"}, natural) is None, "image self-test: resized raw HTML dimensions with rounding must pass")
        expect(image_dimensions_problem({"width": "400", "height": "225"}, natural) is None, "image self-test: resized raw HTML aspect ratio must pass")
        expect(image_dimensions_problem({"width": "190", "height": "107", "loading": "lazy"}, natural) is not None, "image self-test: lazy images must require exact intrinsic dimensions")
        expect(image_dimensions_problem({"width": "190", "height": "100"}, natural) is not None, "image self-test: non-aspect resized dimensions must fail")
        expect(image_dimensions_problem({"width": "800"}, natural) is not None, "image self-test: missing height must fail")
        expect(image_dimensions_problem({"width": "0", "height": "450"}, natural) is not None, "image self-test: zero dimensions must fail")

        temp_site = root / "site"
        (temp_site / "docs").mkdir(parents=True)
        screenshots_dir = temp_site / "assets" / "img" / "screenshots"
        screenshots_dir.mkdir(parents=True)
        for name, (width, height) in EXAMPLE_SCREENSHOT_SIZES.items():
            (screenshots_dir / name).write_bytes(_minimal_png(width, height))
        resized_path = temp_site / "assets" / "img" / "resized.png"
        resized_path.write_bytes(_minimal_png(800, 450))
        expect(
            canonical_site_asset_path(temp_site, "docs/examples.html", "../assets/img/screenshots/landscape.png")
            == "assets/img/screenshots/landscape.png",
            "image self-test: canonical example asset path resolution failed",
        )
        expect(
            canonical_site_asset_path(temp_site, "docs/examples.html", "../assets/img/screenshots/./landscape.png")
            == "assets/img/screenshots/landscape.png",
            "image self-test: alternate path spelling must resolve to canonical asset",
        )
        expect(
            canonical_site_asset_path(temp_site, "docs/examples.html", "../assets/img/other/landscape.png")
            != "assets/img/screenshots/landscape.png",
            "image self-test: suffix-only match must not resolve to canonical example asset",
        )
        expect(canonical_site_asset_path(temp_site, "docs/examples.html", "https://example.com/landscape.png") is None, "image self-test: external image must not resolve to local asset")
        expect(canonical_site_asset_path(temp_site, "docs/examples.html", "../../outside.png") is None, "image self-test: escaping image path must be rejected")
        expect(
            canonical_site_asset_path(temp_site, "examples.html", "assets/img/screenshots/landscape.png?v=2#shot")
            == "assets/img/screenshots/landscape.png",
            "image self-test: marketing site asset path with query/hash must resolve to local PNG",
        )
        expect(
            canonical_site_asset_path(temp_site, "docs/language/index.html", "../../assets/img/screenshots/landscape.png")
            == "assets/img/screenshots/landscape.png",
            "image self-test: nested docs relative path must resolve to local PNG",
        )

        duplicate_scanned = {
            "docs/examples.html": {
                "raw": (
                    '<article class="prose">'
                    '<p><img src="../assets/img/screenshots/landscape.png" width="800" height="450" loading="lazy"></p>'
                    '<p><img src="../assets/img/screenshots/./landscape.png" width="800" height="450" loading="lazy"></p>'
                    '<p><img src="../assets/img/other/landscape.png" width="800" height="450" loading="lazy"></p>'
                    "</article>"
                )
            }
        }
        duplicate_occurrences = collect_example_screenshot_occurrences(duplicate_scanned, temp_site)
        expect(
            len(duplicate_occurrences.get("assets/img/screenshots/landscape.png", [])) == 2,
            "image self-test: duplicate canonical example screenshot occurrences must both be collected",
        )
        expect("assets/img/other/landscape.png" not in duplicate_occurrences, "image self-test: non-canonical suffix path must not be collected")

        nife_root = root / "nife"
        (nife_root / "assets" / "screenshots").mkdir(parents=True)
        (nife_root / "assets" / "screenshots" / "landscape.png").write_bytes(valid)
        saved_nife_dir = site_build.NIFE_DIR
        saved_asset_map = dict(site_build.ASSET_MAP)
        try:
            site_build.NIFE_DIR = nife_root
            site_build.ASSET_MAP = {"assets/screenshots/landscape.png": "assets/img/screenshots/landscape.png"}
            sanitize_ctx = site_build.LinkContext("docs/examples.html", "../", "examples/README.md")
            sanitized = site_build.sanitize_html(
                '<p><img src="../assets/screenshots/landscape.png" width="190" alt="Resized screenshot"></p>',
                sanitize_ctx,
            )
        finally:
            site_build.NIFE_DIR = saved_nife_dir
            site_build.ASSET_MAP = saved_asset_map
        expect(
            'src="../assets/img/screenshots/landscape.png"' in sanitized
            and 'width="190"' in sanitized
            and 'height="107"' in sanitized,
            f"image self-test: resized raw HTML sanitizer output wrong: {sanitized!r}",
        )
        sanitized_scanner = ImageScanner()
        sanitized_scanner.feed(sanitized)
        sanitized_scanner.close()
        if expect(len(sanitized_scanner.images) == 1, "image self-test: sanitized resized HTML image missing"):
            expect(
                image_dimensions_problem(sanitized_scanner.images[0]["attrs"], (800, 450)) is None,
                "image self-test: sanitized resized HTML dimensions must pass checker",
            )

        canonical_images = "".join(
            f'<p><img src="../assets/img/screenshots/{name}" alt="{name}" width="{width}" height="{height}" loading="lazy" decoding="async"></p>'
            for name, (width, height) in EXAMPLE_SCREENSHOT_SIZES.items()
        )
        valid_raw = (
            '<article class="prose">'
            + canonical_images
            + '<p><img src="../assets/img/resized.png" width="190" height="107" alt="resized raw HTML"></p>'
            + "</article>"
        )

        def run_check(scanned_local: dict[str, dict], site_local: Path) -> tuple[list[str], int]:
            global SITE, passed
            saved_site = SITE
            saved_errors_len = len(errors)
            saved_passed = passed
            try:
                SITE = site_local
                check_image_dimensions(scanned_local)
                new_errors = list(errors[saved_errors_len:])
                new_checks = passed - saved_passed
            finally:
                SITE = saved_site
                del errors[saved_errors_len:]
                passed = saved_passed
            return new_errors, new_checks

        accepted_errors, accepted_checks = run_check({"docs/examples.html": {"raw": valid_raw}}, temp_site)
        expect(
            not accepted_errors and accepted_checks > 0,
            f"image self-test: canonical screenshots plus resized raw HTML must pass: {accepted_errors[:2]}",
        )
        duplicate_raw = valid_raw.replace(
            "</article>",
            '<p><img src="../assets/img/screenshots/landscape.png" alt="duplicate" width="800" height="450" loading="lazy"></p></article>',
        )
        duplicate_errors, _ = run_check({"docs/examples.html": {"raw": duplicate_raw}}, temp_site)
        expect(
            any("exactly one canonical" in message for message in duplicate_errors),
            "image self-test: duplicate canonical example screenshot must fail the checker",
        )
        bad_ratio_raw = valid_raw.replace('width="190" height="107"', 'width="190" height="100"')
        bad_ratio_errors, _ = run_check({"docs/examples.html": {"raw": bad_ratio_raw}}, temp_site)
        expect(
            any("preserve its aspect ratio" in message for message in bad_ratio_errors),
            "image self-test: non-aspect resized raw HTML must fail the checker",
        )
        lazy_resized_raw = valid_raw.replace(
            '<img src="../assets/img/resized.png" width="190" height="107" alt="resized raw HTML">',
            '<img src="../assets/img/resized.png" width="190" height="107" alt="resized raw HTML" loading="lazy">',
        )
        lazy_resized_errors, _ = run_check({"docs/examples.html": {"raw": lazy_resized_raw}}, temp_site)
        expect(
            any("lazy image dimensions" in message for message in lazy_resized_errors),
            "image self-test: resized lazy image must fail exact-intrinsic check",
        )
        marketing_valid_raw = (
            '<section class="shots">'
            '<img src="assets/img/screenshots/landscape.png" alt="Landscape" width="800" height="450" loading="lazy">'
            '<img src="assets/img/screenshots/orbit.png?v=2#shot" alt="Orbit" width="640" height="360" loading="lazy">'
            "</section>"
        )
        marketing_valid_errors, marketing_valid_checks = run_check(
            {"docs/examples.html": {"raw": valid_raw}, "examples.html": {"raw": marketing_valid_raw}},
            temp_site,
        )
        expect(
            not marketing_valid_errors and marketing_valid_checks > 0,
            f"image self-test: valid marketing lazy images must pass: {marketing_valid_errors[:2]}",
        )
        marketing_wrong_raw = marketing_valid_raw.replace('width="800" height="450"', 'width="400" height="225"')
        marketing_wrong_errors, _ = run_check(
            {"docs/examples.html": {"raw": valid_raw}, "examples.html": {"raw": marketing_wrong_raw}},
            temp_site,
        )
        expect(
            any("lazy image dimensions" in message for message in marketing_wrong_errors),
            "image self-test: wrong positive lazy size in marketing page must fail exact-intrinsic check",
        )
        marketing_external_errors, _ = run_check(
            {
                "docs/examples.html": {"raw": valid_raw},
                "examples.html": {"raw": '<img src="https://example.com/landscape.png" width="800" height="450" loading="lazy">'},
            },
            temp_site,
        )
        expect(
            not marketing_external_errors,
            f"image self-test: external lazy image must skip local PNG lookup after positive dims: {marketing_external_errors[:2]}",
        )
        marketing_missing_errors, _ = run_check(
            {
                "docs/examples.html": {"raw": valid_raw},
                "examples.html": {"raw": '<img src="assets/img/screenshots/missing.png" width="800" height="450" loading="lazy">'},
            },
            temp_site,
        )
        expect(
            any("missing local asset" in message for message in marketing_missing_errors),
            "image self-test: missing local marketing lazy asset must fail",
        )


class HeaderLinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.in_header = False
        self.links: list[tuple[str, str | None]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {name.lower(): value or "" for name, value in attrs}
        if tag == "header":
            self.in_header = True
        elif tag == "a" and self.in_header:
            self.links.append((attributes.get("href", ""), attributes.get("aria-current")))

    def handle_endtag(self, tag: str) -> None:
        if tag == "header":
            self.in_header = False


def canonical_site_url(rel: str) -> str:
    return SITE_BASE_URL if rel == "index.html" else SITE_BASE_URL + rel


def check_discovery_metadata(scanned: dict[str, dict]) -> None:
    robots_path = SITE / "robots.txt"
    if expect(robots_path.is_file(), "discovery: robots.txt missing"):
        robots = robots_path.read_text(encoding="utf-8")
        lines = [line.strip() for line in robots.splitlines() if line.strip()]
        expect("User-agent: *" in lines, "discovery: robots.txt must allow all user agents")
        expect("Allow: /" in lines, "discovery: robots.txt must allow crawling with Allow: /")
        disallow = [line.split(":", 1)[1].strip() for line in lines if line.lower().startswith("disallow:")]
        expect(all(rule == "" for rule in disallow), f"discovery: robots.txt blocks crawling: {disallow}")
        expect(f"Sitemap: {SITEMAP_URL}" in lines, f"discovery: robots.txt missing Sitemap: {SITEMAP_URL}")

    sitemap_path = SITE / "sitemap.xml"
    if expect(sitemap_path.is_file(), "discovery: sitemap.xml missing"):
        try:
            root = ET.parse(sitemap_path).getroot()
        except (ET.ParseError, OSError) as error:
            expect(False, f"discovery: sitemap.xml is not valid XML: {error}")
        else:
            ns = f"{{{SITEMAP_NAMESPACE}}}"
            expect(root.tag == ns + "urlset", f"discovery: sitemap root must be urlset, found {root.tag}")
            expect(all(child.tag == ns + "url" for child in list(root)), "discovery: sitemap.xml contains unexpected elements")
            urls: list[str] = []
            for entry in root.findall(ns + "url"):
                loc = entry.find(ns + "loc")
                if expect(loc is not None and bool(loc.text and loc.text.strip()), "discovery: sitemap url entry missing loc"):
                    urls.append(loc.text.strip())
            expected_urls = sorted(canonical_site_url(rel) for rel in MARKETING_PAGES + REQUIRED_DOCS_PAGES)
            expect(len(urls) == len(MARKETING_PAGES + REQUIRED_DOCS_PAGES), f"discovery: sitemap must list exactly {len(MARKETING_PAGES + REQUIRED_DOCS_PAGES)} page URLs, found {len(urls)}")
            expect(urls == sorted(urls), "discovery: sitemap URLs are not sorted deterministically")
            expect(len(urls) == len(set(urls)), "discovery: sitemap contains duplicate URLs")
            expect(all(url.startswith(SITE_BASE_URL) for url in urls), f"discovery: sitemap URLs must start with {SITE_BASE_URL}")
            missing = sorted(set(expected_urls) - set(urls))
            extra = sorted(set(urls) - set(expected_urls))
            expect(not missing, f"discovery: sitemap missing page URLs: {missing}")
            expect(not extra, f"discovery: sitemap has unexpected page URLs: {extra}")
            expect(urls == expected_urls, "discovery: sitemap URLs do not match the sorted public page list")

    share_image_path = SITE / SOCIAL_IMAGE_URL.removeprefix(SITE_BASE_URL)
    expect(
        SOCIAL_IMAGE_URL.startswith(SITE_BASE_URL) and share_image_path.is_file() and share_image_path.read_bytes().startswith(b"\x89PNG\r\n\x1a\n"),
        f"discovery: share image missing or invalid at {SOCIAL_IMAGE_URL}",
    )
    for rel in MARKETING_PAGES + REQUIRED_DOCS_PAGES:
        if not expect(rel in scanned, f"discovery: missing page {rel}"):
            continue
        page = scanned[rel]
        meta = page["meta"]
        canonical = canonical_site_url(rel)
        og_type = "website" if rel in MARKETING_PAGES else "article"
        expect(page["canonical"] == [canonical], f"{rel}: canonical link must be {canonical}")
        expect(bool(page["title"]), f"{rel}: title missing for sharing metadata")
        descriptions = meta.get("description", [])
        description = descriptions[0] if len(descriptions) == 1 else ""
        expect(len(descriptions) == 1 and bool(description), f"{rel}: single meta description missing")
        expect(meta.get("og:title") == [page["title"]], f"{rel}: og:title does not match title")
        expect(meta.get("og:description") == [description], f"{rel}: og:description does not match description")
        expect(meta.get("og:type") == [og_type], f"{rel}: og:type must be {og_type}")
        expect(meta.get("og:site_name") == ["Nife"], f"{rel}: og:site_name must be Nife")
        expect(meta.get("og:url") == [canonical], f"{rel}: og:url must match canonical {canonical}")
        expect(meta.get("og:image") == [SOCIAL_IMAGE_URL], f"{rel}: og:image must be {SOCIAL_IMAGE_URL}")
        expect(meta.get("twitter:card") == ["summary_large_image"], f"{rel}: twitter:card must be summary_large_image")
        expect(meta.get("twitter:title") == [page["title"]], f"{rel}: twitter:title does not match title")
        expect(meta.get("twitter:description") == [description], f"{rel}: twitter:description does not match description")
        expect(meta.get("twitter:image") == [SOCIAL_IMAGE_URL], f"{rel}: twitter:image must be {SOCIAL_IMAGE_URL}")


def _download_platform_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["landing.js is missing"]
    match = re.search(r"\bvar\s+detectDownloadPlatform\s*=\s*function\s*\([^)]*\)\s*\{", js)
    body = _js_brace_body(js, match.end() - 1) if match else ""
    if not body:
        return ["detectDownloadPlatform function missing"]
    if re.search(r"navigator\.userAgent\s*\|\|\s*\"\"", body) is None or re.search(r"navigator\.platform\s*\|\|\s*\"\"", body) is None:
        problems.append("detectDownloadPlatform must read userAgent and platform")
    if re.search(r"\barchitectureText\s*=\s*userAgent\s*\+\s*\"\s*\"\s*\+\s*platformText\s*;", body) is None:
        problems.append("detectDownloadPlatform must combine userAgent and platformText as architectureText")
    non_x64 = re.search(r"\bnonX64\s*=\s*/([^\n/]+)/i\s*;", body)
    if non_x64 is None:
        problems.append("detectDownloadPlatform must define a nonX64 marker regex")
    else:
        for marker in ("aarch64", "arm64", "armv", "armhf", "armel", "i[3-6]86", "x86", "32-bit", "wow64", "ppc", "s390", "riscv", "mips"):
            if marker not in non_x64.group(1):
                problems.append(f"detectDownloadPlatform nonX64 regex must reject {marker}")
    x64 = re.search(r"\bx64\s*=\s*/([^\n/]+)/i\s*;", body)
    if x64 is None:
        problems.append("detectDownloadPlatform must define an x64 marker regex")
    else:
        markers = x64.group(1)
        if not re.search(r"x86\[_-\]\?64", markers) or "amd64" not in markers or "x64" not in markers:
            problems.append("detectDownloadPlatform x64 regex must accept x86-64/x86_64, amd64 and x64")
    windows_x64 = re.search(r"\bwindowsX64\s*=\s*/([^\n/]+)/i\s*;", body)
    if windows_x64 is None:
        problems.append("detectDownloadPlatform must define a windowsX64 marker regex")
    else:
        windows_markers = windows_x64.group(1)
        if (
            "Win64" not in windows_markers
            or not re.search(r"x86\[_-\]\?64", windows_markers)
            or "amd64" not in windows_markers
            or "x64" not in windows_markers
        ):
            problems.append("detectDownloadPlatform windowsX64 regex must accept Win64, x86-64/x86_64, amd64 and x64")
    guard = re.search(r'if\s*\(\s*nonX64\.test\(\s*architectureText\s*\)\s*\)\s*\{\s*return\s+"other"\s*;\s*\}', body)
    if guard is None:
        problems.append("detectDownloadPlatform must reject non-x64 architectures as other before Windows and Linux detection")
    if re.search(r'return\s+"linux"\s*;', body) is not None:
        problems.append("detectDownloadPlatform must not recommend Linux without x64 evidence")
    guarded_linux = re.findall(r'return\s+x64\.test\(\s*architectureText\s*\)\s*\?\s*"linux"\s*:\s*"other"\s*;', body)
    if len(guarded_linux) < 2:
        problems.append("detectDownloadPlatform must require x64 evidence in both userAgent and platform Linux branches")
    if re.search(r'return\s+"windows"\s*;', body) is not None:
        problems.append("detectDownloadPlatform must not recommend Windows without x64 evidence")
    guarded_windows = re.findall(r'return\s+windowsX64\.test\(\s*architectureText\s*\)\s*\?\s*"windows"\s*:\s*"other"\s*;', body)
    if len(guarded_windows) < 2:
        problems.append("detectDownloadPlatform must require x64 evidence in both userAgent and platform Windows branches")
    windows_branch = re.search(r"if\s*\(\s*/Windows\|Win32\|Win64", body)
    if guard is not None and windows_branch is not None and guard.start() > windows_branch.start():
        problems.append("detectDownloadPlatform must reject non-x64 architectures before Windows detection")
    linux_branch = re.search(r"if\s*\(\s*/Linux\|X11", body)
    if guard is not None and linux_branch is not None and guard.start() > linux_branch.start():
        problems.append("detectDownloadPlatform must reject non-x64 architectures before Linux detection")
    ordering = (
        ("Android/CrOS", r"if\s*\(\s*/Android\|iPhone\|iPad\|iPod\|CrOS/i\.test\(\s*userAgent\s*\)\s*\)"),
        ("non-x64 architecture", r"if\s*\(\s*nonX64\.test\(\s*architectureText\s*\)\s*\)"),
        ("Windows userAgent", r"if\s*\(\s*/Windows\|Win32\|Win64/i\.test\(\s*userAgent\s*\)\s*\)"),
        ("macOS userAgent", r"if\s*\(\s*/Macintosh\|Mac OS X\|Darwin/i\.test\(\s*userAgent\s*\)\s*\)"),
        ("Linux userAgent", r"if\s*\(\s*/Linux\|X11\|Ubuntu\|Fedora\|Debian\|Arch/i\.test\(\s*userAgent\s*\)\s*\)"),
        ("Windows platform", r"if\s*\(\s*/Win/i\.test\(\s*platformText\s*\)\s*\)"),
        ("macOS platform", r"if\s*\(\s*/Mac/i\.test\(\s*platformText\s*\)\s*\)"),
        ("Linux platform", r"if\s*\(\s*/Linux\|X11/i\.test\(\s*platformText\s*\)\s*\)"),
    )
    offsets: list[int] = []
    for label, pattern in ordering:
        found = re.search(pattern, body)
        if found is None:
            problems.append(f"detectDownloadPlatform is missing the {label} branch")
        else:
            offsets.append(found.start())
    if len(offsets) == len(ordering) and offsets != sorted(offsets):
        problems.append("detectDownloadPlatform must keep platform ordering with non-x64 before Windows/Linux and x64 required on fallback")
    return problems


def _check_download_platform_self_tests(js: str) -> None:
    problems = _download_platform_contract_problems(js)
    expect(not problems, "download self-test: committed landing.js must satisfy platform-detection contract: " + "; ".join(problems))
    guard = '      if (nonX64.test(architectureText)) {\n        return "other";\n      }\n'
    ua_linux = '        return x64.test(architectureText) ? "linux" : "other";'
    platform_linux = '      if (/Linux|X11/i.test(platformText)) {\n        return x64.test(architectureText) ? "linux" : "other";\n      }'
    ua_windows = '        return windowsX64.test(architectureText) ? "windows" : "other";'
    platform_windows = '      if (/Win/i.test(platformText)) {\n        return windowsX64.test(architectureText) ? "windows" : "other";\n      }'
    windows_branch = '      if (/Windows|Win32|Win64/i.test(userAgent)) {\n        return windowsX64.test(architectureText) ? "windows" : "other";\n      }\n'
    moved_guard = js.replace(guard, "", 1).replace(windows_branch, windows_branch + guard, 1)
    mutations = [
        ("removed non-x64 guard", js.replace(guard, "", 1), "reject non-x64 architectures"),
        ("moved non-x64 guard after Windows", moved_guard, "reject non-x64 architectures before Windows detection"),
        ("removed aarch64 marker", js.replace("aarch64|", "", 1), "nonX64 regex must reject aarch64"),
        ("removed wow64 marker", js.replace("wow64|", "", 1), "nonX64 regex must reject wow64"),
        ("removed amd64 marker", js.replace("|amd64", "", 1), "must accept x86-64/x86_64, amd64 and x64"),
        ("removed Win64 marker", js.replace("Win64|x64|amd64", "x64|amd64", 1), "windowsX64 regex must accept Win64"),
        ("unconditional Linux userAgent", js.replace(ua_linux, '        return "linux";', 1), "must not recommend Linux without x64 evidence"),
        ("unconditional Linux platform", js.replace(platform_linux, '      if (/Linux|X11/i.test(platformText)) {\n        return "linux";\n      }', 1), "require x64 evidence in both userAgent and platform Linux branches"),
        ("unconditional Windows userAgent", js.replace(ua_windows, '        return "windows";', 1), "must not recommend Windows without x64 evidence"),
        ("unconditional Windows platform", js.replace(platform_windows, '      if (/Win/i.test(platformText)) {\n        return "windows";\n      }', 1), "require x64 evidence in both userAgent and platform Windows branches"),
    ]
    for label, mutated, expected in mutations:
        expect(mutated != js, f"download self-test: {label} mutation must apply")
        if mutated == js:
            continue
        mutated_problems = _download_platform_contract_problems(mutated)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"download self-test: {label} mutation must fail platform-detection contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def _landing_command_contract_problems(css: str, js: str) -> list[str]:
    if not css:
        return ["landing.css is missing"]
    if not js:
        return ["landing.js is missing"]
    problems: list[str] = []
    clean_css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    rules = re.findall(r"\.specimen-command\s+code\s*\{([^{}]*)\}", clean_css)
    if not rules:
        problems.append("landing command CSS rule missing")
    else:
        base_rule = rules[0]
        if re.search(r"^[ \t]*white-space:\s*(?:pre-wrap|normal)\s*;", base_rule, re.M) is None:
            problems.append("landing command code must wrap at desktop widths")
        if re.search(r"^[ \t]*overflow-wrap:\s*(?:anywhere|break-word)\s*;", base_rule, re.M) is None:
            problems.append("landing command code must break long command tokens")
        if re.search(r"^[ \t]*overflow-x:\s*visible\s*;", base_rule, re.M) is None:
            problems.append("landing command code must keep horizontal overflow visible")
    for rule in rules:
        if re.search(r"(?:^|[;{\s])overflow(?:-x)?\s*:\s*(?:auto|scroll|hidden|clip)\s*;", rule) is not None:
            problems.append("landing command code must not clip or create a horizontally scrollable region")
        if re.search(r"^[ \t]*white-space:\s*nowrap\s*;", rule, re.M) is not None:
            problems.append("landing command code must not use nowrap")
        if re.search(r"scrollbar-width\s*:", rule) is not None:
            problems.append("landing command code must not hide scrollbars")
    if re.search(r"\.specimen-command\s+code::-webkit-scrollbar", clean_css) is not None:
        problems.append("landing command code must not hide webkit scrollbars")
    set_target = js_function_body(js, "setTarget")
    if not set_target:
        problems.append("setTarget function missing")
    elif re.search(r"commandEl\.textContent\s*=\s*data\.command\s*;[\s\S]*?commandEl\.scrollLeft\s*=\s*0\s*;", set_target) is None:
        problems.append("setTarget must reset command scrollLeft after replacing the command text")
    return problems


def _check_landing_command_self_tests(css: str, js: str) -> None:
    problems = _landing_command_contract_problems(css, js)
    expect(not problems, "landing command self-test: committed landing CSS/JS must satisfy command contract: " + "; ".join(problems))
    clean_css = re.sub(r"/\*[\s\S]*?\*/", "", css)
    base_match = re.search(r"\.specimen-command\s+code\s*\{[^{}]*\}", clean_css)
    if base_match is None:
        return
    base_rule = base_match.group(0)
    no_wrap = base_rule.replace("white-space: pre-wrap;", "white-space: nowrap;", 1)
    no_break = base_rule.replace("  overflow-wrap: anywhere;\n", "", 1)
    scrollable = base_rule.replace("overflow-x: visible;", "overflow-x: auto;", 1)
    mutations = [
        ("missing command wrapping", css.replace(base_rule, no_wrap, 1), js, "must wrap at desktop widths"),
        ("missing command word breaking", css.replace(base_rule, no_break, 1), js, "must break long command tokens"),
        ("scrollable command code", css.replace(base_rule, scrollable, 1), js, "must not clip or create a horizontally scrollable region"),
        ("missing scrollLeft reset", css, js.replace("      commandEl.scrollLeft = 0;\n", "", 1), "reset command scrollLeft"),
    ]
    for label, mutated_css, mutated_js, expected in mutations:
        expect(mutated_css != css or mutated_js != js, f"landing command self-test: {label} mutation must apply")
        if mutated_css == css and mutated_js == js:
            continue
        mutated_problems = _landing_command_contract_problems(mutated_css, mutated_js)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"landing command self-test: {label} mutation must fail command contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def check_marketing_pages(scanned: dict[str, dict]) -> str:
    for rel in MARKETING_PAGES:
        expect(rel in scanned, f"marketing: missing page {rel}")
    if any(rel not in scanned for rel in MARKETING_PAGES):
        return ""
    raws = {rel: scanned[rel]["raw"] for rel in MARKETING_PAGES}
    combined_raw = "\n".join(raws[rel] for rel in MARKETING_PAGES)
    combined_visible = "\n".join(strip_html_text(raws[rel]) for rel in MARKETING_PAGES)
    hrefs_by_page = {
        rel: {value for tag, attr, value in scanned[rel]["links"] if tag == "a" and attr == "href"}
        for rel in MARKETING_PAGES
    }
    combined_hrefs = set().union(*hrefs_by_page.values())
    meta_versions = re.findall(r'<meta name="nife-version" content="([^"]+)">', raws["index.html"])
    expect(len(meta_versions) == 1, "marketing: index nife-version meta tag missing or duplicated")
    version = meta_versions[0] if len(meta_versions) == 1 else ""
    versions = re.findall(r"Nife\s*<strong>([^<]+)</strong>\s*is out", raws["index.html"])
    expect(len(versions) == 1, "marketing: home release banner not found once")
    if versions and meta_versions:
        expect(versions[0] == meta_versions[0], f"marketing: home release banner {versions[0]} does not match nife-version meta {meta_versions[0]}")
    expect(bool(re.fullmatch(r"\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?", version)), f"marketing: version is not a stable semver-like release: {version!r}")

    landing_js = (SITE / "assets" / "js" / "landing.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "landing.js").is_file() else ""
    syntax_js = (SITE / "assets" / "js" / "syntax.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "syntax.js").is_file() else ""
    landing_css = (SITE / "assets" / "css" / "landing.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "landing.css").is_file() else ""
    pages_css = (SITE / "assets" / "css" / "pages.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "pages.css").is_file() else ""
    transitions_css = (SITE / "assets" / "css" / "transitions.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "transitions.css").is_file() else ""
    transitions_js = (SITE / "assets" / "js" / "transitions.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "transitions.js").is_file() else ""
    expect("assets/css/transitions.css" in combined_raw and "assets/js/transitions.js" in combined_raw, "marketing: shared page transition assets missing from pages")
    docs_css_for_anim = (SITE / "assets" / "css" / "docs.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "docs.css").is_file() else ""
    site_nav_closed = re.search(r"\n  \.site-nav\s*\{([^{}]*)\}", landing_css)
    site_nav_open = re.search(r"\n  body\.nav-open\s+\.site-nav\s*\{([^{}]*)\}", landing_css)
    expect(
        site_nav_closed is not None
        and site_nav_open is not None
        and re.search(r"opacity:\s*1", site_nav_open.group(1)) is not None
        and re.search(r"transform:\s*translateY\(0\)", site_nav_open.group(1)) is not None
        and re.search(r"transform:\s*translateY\(-24px\)", site_nav_closed.group(1)) is not None,
        "marketing css: mobile menu drop-down animation missing",
    )
    if site_nav_closed is not None and site_nav_open is not None:
        closed_decls = site_nav_closed.group(1)
        open_decls = site_nav_open.group(1)
        closed_transition = re.search(r"transition:\s*([^;]+);", closed_decls)
        open_transition = re.search(r"transition:\s*([^;]+);", open_decls)
        expect(
            "will-change: transform, opacity" in closed_decls
            and "clip-path" not in closed_decls
            and "clip-path" not in open_decls
            and closed_transition is not None
            and open_transition is not None
            and "transform" in closed_transition.group(1)
            and "opacity" in closed_transition.group(1)
            and "transform" in open_transition.group(1)
            and "opacity" in open_transition.group(1),
            "marketing css: menu animation must stay compositor-only (transform/opacity, no clip-path)",
        )
    nav_backdrop_rule = re.search(r"\.nav-backdrop\s*\{([^{}]*)\}", landing_css)
    expect(
        nav_backdrop_rule is not None
        and "backdrop-filter" not in nav_backdrop_rule.group(1)
        and re.search(r"transition:\s*opacity", nav_backdrop_rule.group(1)) is not None,
        "marketing css: menu backdrop must fade opacity without a blur filter",
    )
    expect(
        re.search(r"\.site-nav\s+a\s*\{[^{}]*will-change:\s*opacity,\s*transform", landing_css) is not None,
        "marketing css: menu links must stay on compositor-only opacity/transform transitions",
    )
    expect(
        re.search(r"body\.nav-open\s+\.nav-backdrop\s*\{[^{}]*opacity:\s*1", landing_css) is not None
        and re.search(r"@starting-style\s*\{[^{}]*body\.nav-open\s+\.nav-backdrop\s*\{[^{}]*opacity:\s*0", landing_css) is not None,
        "marketing css: menu backdrop fade open/close animation missing",
    )
    expect(
        re.search(r"\.nav-backdrop\s*\{[^{}]*opacity:\s*0", landing_css) is not None
        and re.search(r"\.nav-backdrop\s*\{[^{}]*transition:\s*opacity", landing_css) is not None,
        "marketing css: menu backdrop close fade missing",
    )
    landing_js_anim = (SITE / "assets" / "js" / "landing.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "landing.js").is_file() else ""
    expect("backdropHideTimer" in landing_js_anim and "prefers-reduced-motion" in landing_js_anim, "marketing js: delayed menu backdrop hide/reduced-motion guard missing")
    expect(
        re.search(r"\.search-dialog\s*\{[^{}]*transform:\s*translateY\(-22px\)\s+scale\(0\.96\)", docs_css_for_anim) is not None
        and re.search(r"@starting-style\s*\{[\s\S]*?\.search-dialog\[open\]\s*\{[^{}]*transform:\s*translateY\(-22px\)\s+scale\(0\.96\)", docs_css_for_anim) is not None
        and re.search(r"\.search-dialog\[open\]\s*\{[^{}]*transform:\s*translateY\(0\)\s+scale\(1\)", docs_css_for_anim) is not None,
        "docs css: search dialog drop-down open/close animation missing",
    )
    expect(
        "allow-discrete" in docs_css_for_anim
        and re.search(r"\.search-dialog\s*\{[^{}]*transition:[^{}]*opacity", docs_css_for_anim) is not None
        and re.search(r"\.search-dialog::backdrop\s*\{[^{}]*transition:[^{}]*opacity", docs_css_for_anim) is not None,
        "docs css: search dialog/backdrop close transition missing",
    )
    docs_js_anim = (SITE / "assets" / "js" / "site.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "site.js").is_file() else ""
    expect("navBackdropHideTimer" in docs_js_anim and "prefers-reduced-motion" in docs_js_anim, "docs js: delayed drawer backdrop hide/reduced-motion guard missing")
    expect("@view-transition" in transitions_css and "navigation: auto" in transitions_css, "transitions css: cross-document view transition rule missing")
    expect("::view-transition-old(root)" in transitions_css and "::view-transition-new(root)" in transitions_css, "transitions css: root view transition selectors missing")
    expect(
        re.search(r"::view-transition-old\(root\)\s*\{[^{}]*animation-name:\s*nife-page-out[^{}]*animation-duration:\s*200ms", transitions_css) is not None
        and re.search(r"::view-transition-new\(root\)\s*\{[^{}]*animation-name:\s*nife-page-in[^{}]*animation-delay:\s*160ms", transitions_css) is not None,
        "transitions css: page unload must finish before the delayed load entrance",
    )
    expect(re.search(r"::view-transition\s*\{[^{}]*background:", transitions_css) is not None, "transitions css: page transition unload backdrop missing")
    expect(
        "nife-fallback-in" in transitions_css
        and "nife-fallback-out" in transitions_css
        and re.search(r"html\.nife-page-enter\s+main", transitions_css) is not None
        and re.search(r"html\.nife-page-leave\s+\.docs-shell", transitions_css) is not None,
        "transitions css: fallback page animation missing or still fading the persistent header",
    )
    expect(
        re.search(r"\.site-header\s*\{[^{}]*view-transition-name:\s*site-header", transitions_css) is not None
        and re.search(r"::view-transition-group\(site-header\)\s*\{[^{}]*animation:\s*none", transitions_css) is not None
        and re.search(r"::view-transition-old\(site-header\)\s*\{[^{}]*opacity:\s*0", transitions_css) is not None
        and re.search(r"::view-transition-new\(site-header\)\s*\{[^{}]*animation:\s*none", transitions_css) is not None,
        "transitions css: persistent site header view-transition contract missing",
    )
    expect("nife-fallback-out 200ms" in transitions_css and "LEAVE_MS = 200" in transitions_js, "transitions css/js: fallback unload animation duration mismatch")
    expect("prefers-reduced-motion" in transitions_css and "animation: none !important" in transitions_css, "transitions css: reduced-motion override missing")
    landing_reduce = landing_css[landing_css.rfind("@media (prefers-reduced-motion: reduce)"):]
    expect(".site-nav" in landing_reduce and "transition: none !important" in landing_reduce and "transform: none !important" in landing_reduce, "marketing css: reduced-motion menu drop-down override missing")
    docs_reduce = docs_css_for_anim[docs_css_for_anim.rfind("@media (prefers-reduced-motion: reduce)"):]
    expect(".search-dialog[open]::backdrop" in docs_reduce and "animation: none !important" in docs_reduce and ".search-dialog::backdrop" in docs_reduce and "transition: none !important" in docs_reduce, "docs css: reduced-motion search backdrop override missing")
    expect("onpagereveal" in transitions_js and "startViewTransition" in transitions_js, "transitions js: native cross-document support detection missing")
    expect("nife-page-enter" in transitions_js and "nife-page-leave" in transitions_js, "transitions js: fallback page classes missing")
    expect("prefers-reduced-motion" in transitions_js and "hasAttribute(\"download\")" in transitions_js, "transitions js: reduced-motion or download link guard missing")
    expect("url.origin !== window.location.origin" in transitions_js, "transitions js: external link guard missing")
    check_language_cobalt_contrast(landing_css, pages_css)
    check_marketing_token_contrast(landing_css, pages_css)
    expect("prefers-reduced-motion" in landing_css and "prefers-reduced-motion" in landing_js, "marketing: reduced-motion guard missing")
    expect("pointer: fine" in landing_js, "marketing: fine-pointer parallax guard missing")
    landing_command_problems = _landing_command_contract_problems(landing_css, landing_js)
    expect(not landing_command_problems, "marketing: landing command contract failed: " + "; ".join(landing_command_problems))
    _check_landing_command_self_tests(landing_css, landing_js)
    expect("tokenizeNife" in syntax_js and "highlightAll" in syntax_js and "tok-kw" in syntax_js, "marketing: shared Nife syntax highlighter missing")
    expect(".tok-kw" in pages_css and ".source-code .tok-kw" in pages_css and ".code-sheet .tok-kw" in pages_css, "marketing: landing syntax token colors missing")
    expect(
        ".source-code .tok-com" in pages_css and ".code-sheet .tok-com" in pages_css and ".section-ink .tok-com" in pages_css,
        "marketing: landing comment token colors missing",
    )

    for rel in MARKETING_PAGES:
        raw = raws[rel]
        page = scanned[rel]
        visible = strip_html_text(raw)
        hrefs = hrefs_by_page[rel]
        expect('data-page="landing"' in raw, f"{rel}: missing data-page=landing")
        expect('<html lang="en" data-nife-version="' in raw, f"{rel}: lang or version attribute not set")
        expect('data-theme=' not in raw, f"{rel}: dead data-theme attribute remains")
        expect('data-page-id="' in raw, f"{rel}: missing data-page-id")
        expect("<title>" in raw and "Nife" in raw.split("<title>", 1)[1].split("</title>", 1)[0], f"{rel}: title missing Nife")
        expect('name="description"' in raw, f"{rel}: meta description missing")
        expect(f'<meta name="nife-version" content="{version}">' in raw, f"{rel}: nife-version meta missing or wrong")
        expect(f'data-nife-version="{version}"' in raw, f"{rel}: data-nife-version does not match nife-version meta")
        expect('data-nav-breakpoint="981"' in raw, f"{rel}: nav breakpoint must be 981")
        expect('data-label-close="Close navigation"' in raw, f"{rel}: mobile nav close label missing")
        expect(raw.count("data-nav-inert") >= 6, f"{rel}: background inert markers missing")
        expect("data-nav-toggle" in raw, f"{rel}: missing mobile nav toggle")
        expected_current = EXPECTED_MARKETING_CURRENT[rel]
        expected_count = len(expected_current)
        page_marker_count = raw.count('aria-current="page"')
        expect(page_marker_count == expected_count, f"{rel}: expected {expected_count} aria-current=page markers, found {page_marker_count}")
        expect(raw.count("aria-current") == expected_count, f"{rel}: unexpected aria-current marker")
        header_parser = HeaderLinkParser()
        header_parser.feed(raw)
        header_parser.close()
        current_hrefs = [href for href, current in header_parser.links if current is not None]
        expect(current_hrefs == expected_current, f"{rel}: header aria-current links {current_hrefs} do not match {expected_current}")
        expect(all(current == "page" for _, current in header_parser.links if current is not None), f"{rel}: header aria-current value must be page")
        missing_current = [href for href, current in header_parser.links if current is None and href in expected_current]
        expect(not missing_current, f"{rel}: expected header links missing aria-current: {missing_current}")
        expect("assets/js/syntax.js" in raw and "assets/js/landing.js" in raw and "assets/js/transitions.js" in raw, f"{rel}: missing local marketing JS")
        expect("assets/js/transitions.js?v=" in raw, f"{rel}: versioned page transition script missing")
        expect("assets/js/theme.js" not in raw and "assets/js/docs.js" not in raw and "assets/js/site.js" not in raw, f"{rel}: marketing page must not depend on docs/theme JS")
        expect("assets/css/landing.css" in raw and "assets/css/pages.css" in raw and "assets/css/transitions.css" in raw, f"{rel}: missing local marketing CSS")
        expect("assets/css/transitions.css?v=" in raw, f"{rel}: versioned page transition stylesheet missing")
        expect("assets/fonts/familjen-grotesk/font.css" in raw and "assets/fonts/ibm-plex-mono/font.css" in raw, f"{rel}: local font CSS links missing")
        expect('rel="icon" href="assets/favicon.png"' in raw, f"{rel}: real-logo favicon PNG missing")
        expect("assets/favicon.svg" not in raw, f"{rel}: legacy SVG favicon still linked")
        expect(raw.count('src="assets/img/nife-logo-dark.png"') >= 2, f"{rel}: real Nife logo missing from header/footer")
        expect('class="brand-mark"' not in raw and 'class="brand-word"' not in raw, f"{rel}: synthetic CSS brand mark remains")
        expect('src="assets/img/nife-logo-light.png"' not in raw, f"{rel}: dark-theme pages must use dark logo asset")
        expect("<kbd>/</kbd>" not in raw, f"{rel}: dead '/' search shortcut must not be advertised")
        expect("NifeInstaller.exe" not in raw, f"{rel}: removed NifeInstaller.exe referenced")
        for legacy in ("class=\"eyebrow", "class=\"badge", "data-back-to-top", "data-theme-toggle", "pill-dot", "hero-chip", "proof-strip", "docs-card", "class=\"pill"):
            expect(legacy not in raw, f"{rel}: legacy or prohibited markup remains: {legacy}")
        authored = re.sub(r"<pre\b.*?</pre>", " ", raw, flags=re.S)
        expect("\u2014" not in authored, f"{rel}: em dash found in authored page text")
        for heading in re.findall(r"<h[1-6]\b[^>]*>(.*?)</h[1-6]>", raw, re.S):
            plain_heading = re.sub(r"<br\s*/?>", "", heading, flags=re.I)
            expect("<" not in plain_heading, f"{rel}: heading contains nested markup: {heading[:80]!r}")
        expect(len(re.findall(r"@@PLACEHOLDER@@|\{\{[A-Z0-9_]+\}\}", raw)) == 0, f"{rel}: unresolved template placeholder")
        expect('href="docs/index.html"' in raw or f'href="{ "docs/index.html" }"' in raw, f"{rel}: docs home link missing")
        expect("<main id=\"main-content\"" in raw, f"{rel}: main landmark missing")
        expect('<img class="brand-logo"' in raw, f"{rel}: logo image class missing")

    # Home page: short overview and navigation hub only.
    index_raw = raws["index.html"]
    index_visible = strip_html_text(index_raw)
    index_hrefs = hrefs_by_page["index.html"]
    expect("<h1" in index_raw and "hero-title" in index_raw, "index: hero h1 missing")
    expect("data-target=\"linux\"" in index_raw and "data-target=\"windows\"" in index_raw and "aria-pressed=" in index_raw, "index: compile target switch missing")
    expect("data-specimen" in index_raw and "data-depth=" in index_raw, "index: hero specimen parallax markers missing")
    for section_id in ("why", "manager", "explore"):
        expect(f'id="{section_id}"' in index_raw, f"index: missing section #{section_id}")
    for page in ("language.html", "libraries.html", "manager.html", "performance.html", "examples.html", "download.html", "docs/index.html"):
        expect(page in index_hrefs, f"index: missing link to {page}")
    for moved in ("documentation", "screenshots", "performance", "examples", "download", "language", "libraries"):
        expect(f'id="{moved}"' not in index_raw, f"index: long-form section #{moved} should live on its own page")
    expect("/releases/download/" not in index_raw, "index: download links must live on download.html and manager.html")
    expect("no LLVM" in index_visible and "no external linker" in index_visible, "index: direct-output technical phrase missing")
    expect("48 libraries" in index_visible, "index: 48 libraries claim missing")
    expect("Installation Manager" in index_visible and "id=\"manager\"" in index_raw, "index: Installation Manager promotion missing")
    expect("manager.html" in index_hrefs, "index: Installation Manager page link missing")
    expect("https://github.com/DauphinDM/nife-installation-manager" in index_hrefs, "index: Installation Manager repository link missing")
    expect("https://github.com/DauphinDM/nife-installation-manager/releases/latest" not in index_hrefs, "index: Installation Manager must link the local page, not a GitHub release page")

    # Language page: why comparison + Nife syntax slices.
    lang_raw = raws["language.html"]
    lang_visible = strip_html_text(lang_raw)
    lang_hrefs = hrefs_by_page["language.html"]
    expect("<h1 id=\"page-title\">Language</h1>" in lang_raw, "language: missing h1")
    expect('id="why"' in lang_raw and 'id="language"' in lang_raw, "language: comparison or code sections missing")
    expect("LLVM" in lang_visible and "linker" in lang_visible, "language: direct-output comparison missing")
    expect("docs/language/index.html" in lang_hrefs and "docs/language/rules.html" in lang_hrefs, "language: language docs links missing")
    expect("docs/reference/limits.html" in lang_hrefs, "language: limits link missing")
    expect('class="language-nife"' in lang_raw, "language: Nife code samples missing")

    # Libraries page.
    lib_raw = raws["libraries.html"]
    lib_hrefs = hrefs_by_page["libraries.html"]
    expect("<h1 id=\"page-title\">Libraries</h1>" in lib_raw, "libraries: missing h1")
    expect('class="language-nife"' in lib_raw, "libraries: Nife sample missing")
    group_names = [html.unescape(name) for name in re.findall(r'data-library-group="([^"]+)"', lib_raw)]
    expect(len(group_names) == 10, f"libraries: expected 10 library groups, found {len(group_names)}")
    expect(sorted(group_names) == sorted(EXPECTED_GROUPS), f"libraries: library groups mismatch {group_names}")
    for group in group_names:
        anchor = "docs/reference/catalog.html#group-" + site_build.slugify(group)
        expect(anchor in lib_hrefs, f"libraries: group link missing {anchor}")
    expect("docs/reference/catalog.html" in lib_hrefs and "docs/reference/libraries.html" in lib_hrefs, "libraries: catalog or API link missing")
    expect('<span class="group-count">1 modules</span>' not in lib_raw, "libraries: singular group count must say '1 module'")
    expect('<span class="group-count">1 module</span>' in lib_raw, "libraries: singular group count missing '1 module'")
    expect("48" in strip_html_text(lib_raw) and "10 groups" in strip_html_text(lib_raw), "libraries: 48 modules / 10 groups claim missing")

    # Installation Manager page.
    mgr_raw = raws["manager.html"]
    mgr_visible = strip_html_text(mgr_raw)
    mgr_hrefs = hrefs_by_page["manager.html"]
    mgr_anchors = scanned["manager.html"]["anchors"]
    expect("<h1 id=\"page-title\">Nife Installation Manager</h1>" in mgr_raw, "manager: missing h1")
    expect(MANAGER_VERSION in mgr_visible, "manager: manager version copy missing")
    manager_download_base = f"{MANAGER_RELEASE_DOWNLOAD_BASE}/v{MANAGER_VERSION}/"
    expected_manager_downloads = {manager_download_base + filename for filename in expected_manager_assets(MANAGER_VERSION)}
    for url in sorted(expected_manager_downloads):
        expect(url in mgr_hrefs, f"manager: missing exact manager download link {url}")
    for attrs in mgr_anchors:
        href = attrs.get("href", "")
        if href in expected_manager_downloads:
            expect("download" in attrs, f"manager: download link missing download attribute: {href}")
            expect(attrs.get("target") != "_blank", f"manager: download link must not open a new context: {href}")
    expect(f"{MANAGER_RELEASE_TAG_BASE}/v{MANAGER_VERSION}" not in mgr_hrefs, "manager: direct download page must not require a GitHub release page")
    for asset in ("assets/img/manager/manager-dark.png", "assets/img/manager/manager-light.png"):
        expect(asset in mgr_raw and 'width="1200" height="780"' in mgr_raw, f"manager: screenshot asset/dimensions missing: {asset}")
    expect("GTK 3" in mgr_visible and "Windows x64" in mgr_visible, "manager: supported platform copy missing")
    expect("SHA-256" in mgr_visible or "SHA256SUMS" in mgr_visible, "manager: checksum copy missing")
    expect("docs/packaging.html" in mgr_hrefs, "manager: installation docs link missing")
    expect(f"https://github.com/{MANAGER_REPO}" in mgr_hrefs, "manager: source repository link missing")
    expect("not code-signed" in mgr_visible.lower() or "unsigned" in mgr_visible.lower(), "manager: Windows signing caveat missing")
    expect("https://github.com/DauphinDM/nife-installation-manager/releases/latest" not in mgr_hrefs, "manager: page must not link manager release page as download")

    # Performance page.
    perf_raw = raws["performance.html"]
    perf_visible = strip_html_text(perf_raw)
    perf_hrefs = hrefs_by_page["performance.html"]
    expect("<h1 id=\"page-title\">Performance</h1>" in perf_raw, "performance: missing h1")
    for token in PERF_TOKENS:
        expect(token in perf_visible, f"performance: value missing: {token}")
    expect('aria-label="Nife wins 7, Rust wins 4, ties 4"' in perf_raw, "performance: Rust parity tally missing")
    expect("python3 tests/bench.py --nifec build/nifec --runs 5" in perf_visible, "performance: bench.py command missing")
    expect("python3 tests/rust_parity.py --nifec build/nifec --runs 11" in perf_visible, "performance: rust_parity.py command missing")
    expect('class="language-sh"' in perf_raw, "performance: reproducible shell code block missing")
    expect("docs/performance.html" in perf_hrefs, "performance: docs link missing")

    # Examples/screenshots/engine page.
    ex_raw = raws["examples.html"]
    ex_hrefs = hrefs_by_page["examples.html"]
    expect("<h1 id=\"page-title\">Examples</h1>" in ex_raw, "examples: missing h1")
    for name in ("landscape.png", "orbit.png", "prism.png", "vulkan.png"):
        expect(f"assets/img/screenshots/{name}" in ex_raw, f"examples: screenshot {name} not referenced")
    expect('id="screenshots"' in ex_raw and 'id="examples"' in ex_raw, "examples: screenshot/example sections missing")
    for target in ("docs/examples.html", "docs/engine.html"):
        expect(target in ex_hrefs, f"examples: missing link {target}")
    expect('class="language-sh"' in ex_raw, "examples: engine verify command missing")

    # Download page: platform detection, all platform buttons, all assets, manager promotion.
    dl_raw = raws["download.html"]
    dl_visible = strip_html_text(dl_raw)
    dl_hrefs = hrefs_by_page["download.html"]
    expect("<h1 id=\"page-title\">Download Nife " + version + "</h1>" in dl_raw, "download: missing h1 with version")
    for panel in ("linux", "windows", "other"):
        expect(f'data-platform-panel="{panel}"' in dl_raw, f"download: missing platform panel {panel}")
        expect(f'data-platform-select="{panel}"' in dl_raw, f"download: missing platform selector {panel}")
    expect('data-platform-status' in dl_raw, "download: platform detection status missing")
    expect("navigator.userAgent" in landing_js and "setPlatform" in landing_js and "detectDownloadPlatform" in landing_js, "download: platform detection JS missing")
    download_platform_problems = _download_platform_contract_problems(landing_js)
    expect(not download_platform_problems, "download: platform detection contract failed: " + "; ".join(download_platform_problems))
    _check_download_platform_self_tests(landing_js)
    expect('role="group"' in dl_raw and 'aria-pressed="true"' in dl_raw, "download: platform selector ARIA missing")
    base = f"https://github.com/DauphinDM/nife/releases/download/v{version}/"
    expected_assets = expected_release_assets(version)
    expected_downloads = {base + filename for filename in expected_assets}
    for url in sorted(expected_downloads):
        expect(url in dl_hrefs, f"download: missing exact download link {url}")
    actual_downloads = {href for rel in MARKETING_PAGES for href in hrefs_by_page[rel] if "/releases/download/" in href and f"/{MANAGER_REPO}/" not in href}
    expect(actual_downloads == expected_downloads, f"download: release download links inconsistent with v{version}: extra={sorted(actual_downloads - expected_downloads)}, missing={sorted(expected_downloads - actual_downloads)}")
    actual_manager_downloads = {href for rel in MARKETING_PAGES for href in hrefs_by_page[rel] if f"/{MANAGER_REPO}/releases/download/" in href}
    expect(actual_manager_downloads == expected_manager_downloads, f"download: manager download links inconsistent with v{MANAGER_VERSION}: extra={sorted(actual_manager_downloads - expected_manager_downloads)}, missing={sorted(expected_manager_downloads - actual_manager_downloads)}")
    for manager_asset in ("AppImage", "Setup"):
        matched = [url for url in actual_manager_downloads if manager_asset in url]
        expect(bool(matched) and any(url in dl_hrefs for url in matched), f"download: direct Installation Manager {manager_asset} download missing")
    expect("manager.html" in dl_hrefs, "download: link to the Installation Manager page missing")
    expected_tag = f"https://github.com/DauphinDM/nife/releases/tag/v{version}"
    expect(expected_tag in dl_hrefs, "download: release tag link missing")
    actual_tags = {href for href in combined_hrefs if "/releases/tag/" in href and f"/{MANAGER_REPO}/" not in href}
    expect(actual_tags == {expected_tag}, f"marketing: release tag links inconsistent with v{version}: {sorted(actual_tags)}")
    expect("https://github.com/DauphinDM/nife/releases/latest" in dl_hrefs, "download: latest release link missing")
    for link in (
        f"https://github.com/{MANAGER_REPO}",
        "https://dauphindm.github.io/nife-packages/",
        "https://github.com/DauphinDM/arc-nife",
        "https://github.com/DauphinDM/homebrew-nife",
        "https://github.com/DauphinDM/scoop-nife",
        "https://github.com/DauphinDM/nife",
    ):
        expect(link in combined_hrefs, f"marketing: ecosystem link missing {link}")
    expect("https://github.com/DauphinDM/nife-installation-manager/releases/latest" not in combined_hrefs, "marketing: Installation Manager must not link the GitHub release page instead of direct files")
    expect("https://github.com/DauphinDM/nife-installation-manager/releases/latest" not in dl_raw, "download: Installation Manager release-page link remains")
    expect("6956B753A5C1751DA32C42AB6CB270459AF64E01" in dl_visible, "download: package signing fingerprint missing")
    for command in (
        "brew tap DauphinDM/nife && brew trust --formula dauphindm/nife/nife && brew install nife",
        "scoop bucket add nife https://github.com/DauphinDM/scoop-nife && scoop install nife",
        "nix build github:DauphinDM/nife#nife",
    ):
        expect(command in dl_visible, f"download: package-manager command missing: {command}")
    expect("not code-signed" in dl_visible.lower(), "download: Windows code-signing caveat missing")
    expect("wine" in dl_visible.lower(), "download: Wine verification caveat missing")
    expect("native windows execution is unverified" in dl_visible.lower() or "native windows execution remains unverified" in dl_visible.lower(), "download: native Windows caveat missing")
    expect("Installation Manager" in dl_visible and "Neat" in dl_visible, "download: Installation Manager feature copy missing")
    expect("data-platform-panel=\"windows\"" in dl_raw and "hidden" in dl_raw, "download: non-default platform panels must be hidden initially")
    for filename in expected_assets:
        expect(filename in dl_visible, f"download: release filename missing: {filename}")

    # Cross-page landing checks.
    for rel in MARKETING_PAGES:
        for attrs in scanned[rel]["anchors"]:
            href = attrs.get("href", "")
            if "/releases/download/" not in href:
                continue
            expect("download" in attrs, f"{rel}: direct download link missing download attribute: {href}")
            expect(attrs.get("target") != "_blank", f"{rel}: direct download link must stay in the current page: {href}")
    expect(combined_raw.count("class=\"language-nife\"") >= 5, "marketing: expected at least 5 Nife code samples across marketing pages")
    for phrase in ("no LLVM", "no external linker"):
        expect(phrase in combined_visible, f"marketing: technical phrase missing: {phrase}")
    expect("48 libraries" in combined_visible, "marketing: 48 libraries claim missing")
    return version

def _docs_disabled_catalog_link_contrasts(docs_css: str, base_css: str) -> dict[str, float]:
    rules = _parse_css_stylesheets([base_css, docs_css])
    html = _css_element("html", states=("root",))
    body = _css_element("body", ("docs-page",), parent=html)
    variables = _resolve_element_chain(rules, (), body)[-1]["variables"]
    css = re.sub(r"/\*[\s\S]*?\*/", "", docs_css)
    contrasts: dict[str, float] = {}
    for state, suffix in (("normal", ""), ("hover", ":hover")):
        match = re.search(
            rf"\.prose\s+\.module-meta\s+a\[aria-disabled=\"true\"\]{re.escape(suffix)}\s*\{{([^{{}}]*)\}}",
            css,
        )
        if match is None:
            if state == "normal":
                raise ValueError("disabled inline catalog link color rule missing")
            continue
        declarations = _css_declarations(match.group(1))
        if "color" not in declarations:
            raise ValueError(f"disabled inline catalog link {state} color missing")
        foreground = _parse_css_color(declarations["color"][0], variables)
        for background_name, background_expression in (("ink", "var(--ink)"), ("ink-soft", "var(--ink-soft)")):
            background = _parse_css_color(background_expression, variables)
            contrasts[f"{state}-{background_name}"] = _contrast_ratio(foreground, background)
    return contrasts


def _docs_search_contrast_targets() -> dict[str, _CssElement]:
    html = _css_element("html", states=("root",))
    body = _css_element("body", ("docs-page",), parent=html)
    dialog = _css_element("dialog", ("search-dialog",), element_id="search-dialog", parent=body, attributes=(("open", ""),))
    box = _css_element("div", ("search-box",), parent=dialog)
    form = _css_element("form", ("search-form",), parent=box)
    search_input = _css_element("input", parent=form, states=("focus", "focus-visible"))
    placeholder = _CssElement(
        search_input.tag,
        search_input.classes,
        search_input.element_id,
        search_input.states,
        "placeholder",
        search_input,
        search_input.attributes,
    )
    results = _css_element("ul", ("search-results",), element_id="search-results", parent=box)
    targets: dict[str, _CssElement] = {"placeholder": placeholder}

    def add_result_targets(prefix: str, states: tuple[str, ...], selected: bool) -> None:
        classes = ("search-result", "is-selected") if selected else ("search-result",)
        result = _css_element(
            "li",
            classes,
            element_id="search-option-0",
            parent=results,
            states=states,
            attributes=(("aria-selected", "true" if selected else "false"),),
        )
        top = _css_element("span", ("search-result-top",), parent=result)
        title = _css_element("span", ("search-result-title",), parent=top)
        section = _css_element("span", ("search-result-section",), parent=top)
        snippet = _css_element("span", ("search-result-snippet",), parent=result)
        targets[f"{prefix} title"] = title
        targets[f"{prefix} section"] = section
        targets[f"{prefix} snippet"] = snippet
        targets[f"{prefix} title mark"] = _css_element("mark", parent=title)
        targets[f"{prefix} snippet mark"] = _css_element("mark", parent=snippet)

    add_result_targets("normal", (), False)
    add_result_targets("hover", ("hover",), False)
    add_result_targets("selected", (), True)
    add_result_targets("selected hover", ("hover",), True)
    return targets


def _evaluate_docs_search_contrast(docs_css: str, base_css: str = "") -> dict[str, object]:
    rules = _parse_css_stylesheets([base_css, docs_css] if base_css else [docs_css])
    evaluation: dict[str, object] = {"errors": [], "results": {}}
    for name, target in _docs_search_contrast_targets().items():
        try:
            entries = _resolve_element_chain(rules, (), target)
            color = entries[-1]["color"]
            if name == "placeholder" and "color" not in entries[-1]["winners"]:
                color = _parse_css_color("#757575", {})
            opacity = 1.0
            for entry in entries:
                opacity *= entry.get("opacity", 1.0)
            color = (color[0], color[1], color[2], color[3] * opacity)
            evaluation["results"][name] = _contrast_ratio(color, entries[-1]["background"])
        except (KeyError, ValueError) as error:
            evaluation["errors"].append(f"{name} contrast could not be resolved: {error}")
    return evaluation


def _docs_search_evaluation_passes(evaluation: dict[str, object]) -> bool:
    results = evaluation["results"]
    return (
        not evaluation["errors"]
        and len(results) == len(_docs_search_contrast_targets())
        and all(ratio >= 4.5 - 1e-9 for ratio in results.values())
    )


_DOCS_SEARCH_CONTRAST_SELF_TEST_CSS = """
:root {
  --ink: #0e0e11;
  --bone: #f4f0e6;
  --bone-light: #fbf8ef;
  --blue: #2845ff;
  --lime: #dfff57;
  --muted-light: rgba(14, 14, 17, 0.64);
}
.search-dialog { background: var(--bone); color: var(--ink); }
.search-form { background: var(--bone-light); color: var(--ink); }
.search-form input { background: transparent; color: var(--ink); }
.search-form input::placeholder { color: var(--muted-light); opacity: 1; }
.search-result { color: var(--ink); }
.search-result:hover { background: rgba(40, 69, 255, 0.06); }
.search-result.is-selected, .search-result[aria-selected="true"] { background: var(--blue); color: var(--bone); }
.search-result-title { color: var(--ink); }
.search-result-section { color: var(--muted-light); }
.search-result-snippet { color: var(--muted-light); }
.search-result[aria-selected="true"] .search-result-title { color: var(--bone); }
.search-result[aria-selected="true"] .search-result-section { color: var(--lime); }
.search-result[aria-selected="true"] .search-result-snippet { color: rgba(244, 240, 230, 0.94); }
.search-result mark { background: rgba(40, 69, 255, 0.12); color: #1e37e6; }
.search-result[aria-selected="true"] mark { background: var(--lime); color: var(--ink); }
"""


def _check_docs_search_contrast_self_tests() -> None:
    base = _DOCS_SEARCH_CONTRAST_SELF_TEST_CSS
    base_eval = _evaluate_docs_search_contrast(base)
    expect(_docs_search_evaluation_passes(base_eval), "docs search contrast self-test: baseline fixture must pass")

    attribute_selector = _parse_css_selector('.search-result[aria-selected="true"]')
    class_selector = _parse_css_selector(".search-result.is-selected")
    hover_selector = _parse_css_selector(".search-result:hover")
    expect(
        attribute_selector is not None
        and class_selector is not None
        and hover_selector is not None
        and _selector_specificity(attribute_selector[0]) == (0, 2, 0)
        and _selector_specificity(attribute_selector[0]) == _selector_specificity(class_selector[0])
        and _selector_specificity(attribute_selector[0]) == _selector_specificity(hover_selector[0]),
        "docs search contrast self-test: attribute selectors must rank as class-level specificity against classes and :hover",
    )
    attribute_only_selected = base.replace(
        '.search-result.is-selected, .search-result[aria-selected="true"] { background: var(--blue); color: var(--bone); }',
        '.search-result[aria-selected="true"] { background: var(--blue); color: var(--bone); }',
    )
    expect(
        attribute_only_selected != base,
        "docs search contrast self-test: attribute-only selected mutation must apply",
    )
    attribute_only_eval = _evaluate_docs_search_contrast(attribute_only_selected)
    attribute_only_selected_hover = attribute_only_eval["results"].get("selected hover snippet")
    expect(
        _docs_search_evaluation_passes(attribute_only_eval)
        and attribute_only_selected_hover is not None
        and abs(attribute_only_selected_hover - 4.9838) < 0.01,
        "docs search contrast self-test: attribute-only selected rule must beat :hover and pass near 4.98:1",
    )

    old_placeholder = base.replace(
        ".search-form input::placeholder { color: var(--muted-light); opacity: 1; }",
        ".search-form input::placeholder { color: rgba(14, 14, 17, 0.5); opacity: 1; }",
    )
    expect(old_placeholder != base, "docs search contrast self-test: placeholder mutation must apply")
    placeholder_eval = _evaluate_docs_search_contrast(old_placeholder)
    placeholder_ratio = placeholder_eval["results"].get("placeholder")
    expect(
        placeholder_ratio is not None
        and abs(placeholder_ratio - 3.5648) < 0.01
        and not _docs_search_evaluation_passes(placeholder_eval),
        "docs search contrast self-test: old placeholder must fail near 3.57:1",
    )

    deleted_placeholder = base.replace(
        ".search-form input::placeholder { color: var(--muted-light); opacity: 1; }",
        "",
    )
    expect(
        deleted_placeholder != base,
        "docs search contrast self-test: placeholder deletion mutation must apply",
    )
    deleted_eval = _evaluate_docs_search_contrast(deleted_placeholder)
    deleted_ratio = deleted_eval["results"].get("placeholder")
    expect(
        deleted_ratio is not None
        and abs(deleted_ratio - 4.3388) < 0.01
        and not _docs_search_evaluation_passes(deleted_eval),
        "docs search contrast self-test: deleted placeholder rule must model UA #757575 and fail near 4.34:1",
    )

    faded_placeholder = base.replace(
        ".search-form input::placeholder { color: var(--muted-light); opacity: 1; }",
        ".search-form input::placeholder { color: var(--muted-light); opacity: 0.5; }",
    )
    expect(faded_placeholder != base, "docs search contrast self-test: placeholder opacity mutation must apply")
    faded_eval = _evaluate_docs_search_contrast(faded_placeholder)
    faded_ratio = faded_eval["results"].get("placeholder")
    expect(
        faded_ratio is not None
        and abs(faded_ratio - 2.1086) < 0.01
        and not _docs_search_evaluation_passes(faded_eval),
        "docs search contrast self-test: placeholder opacity must composite into foreground alpha and fail near 2.11:1",
    )

    old_mark = base.replace(
        ".search-result mark { background: rgba(40, 69, 255, 0.12); color: #1e37e6; }",
        ".search-result mark { background: rgba(40, 69, 255, 0.12); color: var(--blue); }",
    )
    expect(old_mark != base, "docs search contrast self-test: mark mutation must apply")
    mark_eval = _evaluate_docs_search_contrast(old_mark)
    normal_mark = mark_eval["results"].get("normal title mark")
    hover_title_mark = mark_eval["results"].get("hover title mark")
    hover_snippet_mark = mark_eval["results"].get("hover snippet mark")
    expect(
        normal_mark is not None and normal_mark >= 4.5 - 1e-9,
        "docs search contrast self-test: old blue mark still passes unhovered",
    )
    expect(
        hover_title_mark is not None
        and hover_snippet_mark is not None
        and abs(hover_title_mark - 4.1822) < 0.01
        and abs(hover_snippet_mark - 4.1822) < 0.01
        and not _docs_search_evaluation_passes(mark_eval),
        "docs search contrast self-test: old blue mark must fail hovered near 4.18:1",
    )

    old_snippet = base.replace(
        '.search-result[aria-selected="true"] .search-result-snippet { color: rgba(244, 240, 230, 0.94); }',
        '.search-result[aria-selected="true"] .search-result-snippet { color: rgba(244, 240, 230, 0.8); }',
    )
    expect(old_snippet != base, "docs search contrast self-test: selected snippet mutation must apply")
    snippet_eval = _evaluate_docs_search_contrast(old_snippet)
    selected_snippet = snippet_eval["results"].get("selected snippet")
    selected_hover_snippet = snippet_eval["results"].get("selected hover snippet")
    expect(
        selected_snippet is not None
        and selected_hover_snippet is not None
        and abs(selected_snippet - 4.0035) < 0.01
        and abs(selected_hover_snippet - 4.0035) < 0.01
        and not _docs_search_evaluation_passes(snippet_eval),
        "docs search contrast self-test: old selected snippet must fail near 4.00:1",
    )


def _catalog_placeholder_target() -> _CssElement:
    html = _css_element("html", states=("root",))
    body = _css_element("body", ("docs-page",), parent=html)
    layout = _css_element("div", ("docs-layout",), parent=body)
    main = _css_element("main", ("docs-content",), element_id="main-content", parent=layout)
    article = _css_element("article", ("prose",), parent=main)
    toolbar = _css_element("div", ("catalog-toolbar",), parent=article)
    wrap = _css_element("div", ("catalog-search-wrap",), parent=toolbar)
    input_element = _css_element("input", ("catalog-search-input",), element_id="catalog-search", parent=wrap)
    return _CssElement(
        input_element.tag,
        input_element.classes,
        input_element.element_id,
        input_element.states,
        "placeholder",
        input_element,
        input_element.attributes,
    )


def _evaluate_catalog_placeholder_contrast(docs_css: str, base_css: str = "") -> dict[str, object]:
    rules = _parse_css_stylesheets([base_css, docs_css] if base_css else [docs_css])
    evaluation: dict[str, object] = {"errors": [], "results": {}}
    try:
        entries = _resolve_element_chain(rules, (), _catalog_placeholder_target())
        input_entry = entries[-2]
        placeholder_entry = entries[-1]
        variables = placeholder_entry["variables"]
        color = placeholder_entry["color"]
        if "color" not in placeholder_entry["winners"]:
            color = _parse_css_color("#757575", {})
        opacity = 1.0
        for entry in entries:
            opacity *= entry.get("opacity", 1.0)
        foreground = (color[0], color[1], color[2], color[3] * opacity)
        raw_background = _winning_property(input_entry["winners"], ("background", "background-color"))
        input_background = (
            _parse_background_color(raw_background[1], input_entry["variables"])
            if raw_background is not None
            else (0.0, 0.0, 0.0, 0.0)
        )
        for name in ("ink", "ink-soft"):
            background = _composite_css_color(input_background, _parse_css_color(f"var(--{name})", variables))
            evaluation["results"][name] = _contrast_ratio(foreground, background)
    except (KeyError, ValueError) as error:
        evaluation["errors"].append(f"catalog placeholder contrast could not be resolved: {error}")
    return evaluation


def _catalog_placeholder_evaluation_passes(evaluation: dict[str, object]) -> bool:
    results = evaluation["results"]
    return (
        not evaluation["errors"]
        and len(results) == 2
        and all(ratio >= 4.5 - 1e-9 for ratio in results.values())
    )


_CATALOG_PLACEHOLDER_CONTRAST_SELF_TEST_CSS = """
:root {
  --ink: #0e0e11;
  --ink-soft: #1a1b22;
  --bone: #f4f0e6;
}
.docs-page { background: var(--ink); color: var(--bone); }
.search-form input::placeholder { color: rgba(14, 14, 17, 0.5); opacity: 1; }
.catalog-search-input { background: rgba(244, 240, 230, 0.045); color: var(--bone); }
.catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 1; }
"""


def _check_catalog_placeholder_contrast_self_tests() -> None:
    base = _CATALOG_PLACEHOLDER_CONTRAST_SELF_TEST_CSS
    parsed = _parse_css_selector(".catalog-search-input::placeholder")
    search_parsed = _parse_css_selector(".search-form input::placeholder")
    target = _catalog_placeholder_target()
    expect(
        parsed is not None
        and search_parsed is not None
        and _selector_matches(parsed, target)
        and not _selector_matches(search_parsed, target)
        and _selector_specificity(parsed[0]) == (0, 1, 1),
        "catalog placeholder contrast self-test: parser must match .catalog-search-input::placeholder only, not .search-form input::placeholder",
    )

    base_eval = _evaluate_catalog_placeholder_contrast(base)
    base_ink = base_eval["results"].get("ink")
    base_soft = base_eval["results"].get("ink-soft")
    expect(
        _catalog_placeholder_evaluation_passes(base_eval)
        and base_ink is not None
        and base_soft is not None
        and abs(base_ink - 5.6276) < 0.01
        and abs(base_soft - 5.234) < 0.01,
        "catalog placeholder contrast self-test: 0.56 bone baseline must pass near 5.63:1 on ink and 5.23:1 on ink-soft",
    )

    old_placeholder = base.replace(
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 1; }",
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.48); opacity: 1; }",
    )
    expect(old_placeholder != base, "catalog placeholder contrast self-test: old alpha mutation must apply")
    old_eval = _evaluate_catalog_placeholder_contrast(old_placeholder)
    old_ink = old_eval["results"].get("ink")
    old_soft = old_eval["results"].get("ink-soft")
    expect(
        old_ink is not None
        and old_soft is not None
        and abs(old_ink - 4.4756) < 0.01
        and abs(old_soft - 4.2397) < 0.01
        and not _catalog_placeholder_evaluation_passes(old_eval),
        "catalog placeholder contrast self-test: old 0.48 alpha must fail near 4.48:1 on ink and 4.24:1 on ink-soft",
    )

    faded_placeholder = base.replace(
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 1; }",
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 0.5; }",
    )
    expect(faded_placeholder != base, "catalog placeholder contrast self-test: opacity mutation must apply")
    faded_eval = _evaluate_catalog_placeholder_contrast(faded_placeholder)
    faded_ink = faded_eval["results"].get("ink")
    faded_soft = faded_eval["results"].get("ink-soft")
    expect(
        faded_ink is not None
        and faded_soft is not None
        and abs(faded_ink - 2.365) < 0.01
        and abs(faded_soft - 2.3588) < 0.01
        and not _catalog_placeholder_evaluation_passes(faded_eval),
        "catalog placeholder contrast self-test: opacity 0.5 must composite into foreground alpha and fail near 2.37:1",
    )

    deleted_placeholder = base.replace(
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 1; }",
        "",
    )
    expect(deleted_placeholder != base, "catalog placeholder contrast self-test: deleted rule mutation must apply")
    deleted_eval = _evaluate_catalog_placeholder_contrast(deleted_placeholder)
    deleted_ink = deleted_eval["results"].get("ink")
    deleted_soft = deleted_eval["results"].get("ink-soft")
    expect(
        deleted_ink is not None
        and deleted_soft is not None
        and abs(deleted_ink - 3.8391) < 0.01
        and abs(deleted_soft - 3.3306) < 0.01
        and not _catalog_placeholder_evaluation_passes(deleted_eval),
        "catalog placeholder contrast self-test: deleted rule must model UA #757575 and fail near 3.84:1 on ink and 3.33:1 on ink-soft",
    )

    boundary_placeholder = base.replace(
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.56); opacity: 1; }",
        ".catalog-search-input::placeholder { color: rgba(244, 240, 230, 0.52); opacity: 1; }",
    )
    expect(boundary_placeholder != base, "catalog placeholder contrast self-test: boundary mutation must apply")
    boundary_eval = _evaluate_catalog_placeholder_contrast(boundary_placeholder)
    boundary_ink = boundary_eval["results"].get("ink")
    boundary_soft = boundary_eval["results"].get("ink-soft")
    expect(
        _catalog_placeholder_evaluation_passes(boundary_eval)
        and boundary_ink is not None
        and boundary_soft is not None
        and abs(boundary_ink - 5.0285) < 0.01
        and abs(boundary_soft - 4.7188) < 0.01,
        "catalog placeholder contrast self-test: 0.52 alpha boundary must pass near 5.03:1 on ink and 4.72:1 on ink-soft",
    )


CATALOG_CARD_RE = re.compile(
    r'<article class="module-entry" data-module-card data-group="([^"]*)" data-search="([^"]*)">\s*'
    r'<div class="module-entry-head"><h3>([^<]*)</h3></div>'
)


def _expected_catalog_search_blob(item: dict) -> str:
    raw = " ".join([item["name"], item["group"], item["description"], *item.get("requires", [])]).lower()
    return " ".join(raw.split())


def _catalog_card_records(catalog_raw: str) -> list[tuple[str, str, str]]:
    return [
        (html.unescape(name), html.unescape(group), html.unescape(search_blob))
        for group, search_blob, name in CATALOG_CARD_RE.findall(catalog_raw)
    ]


def _catalog_search_blob_problems(cards: list[tuple[str, str, str]], catalog: list[dict] | None = None) -> list[str]:
    problems: list[str] = []
    expected = {item["name"]: item for item in catalog} if catalog is not None else {}
    seen: set[str] = set()
    for name, group, search_blob in cards:
        if not search_blob:
            problems.append(f"{name}: data-search is empty")
        if search_blob != " ".join(search_blob.split()):
            problems.append(f"{name}: data-search whitespace is not normalized")
        if search_blob != search_blob.lower():
            problems.append(f"{name}: data-search is not lowercase")
        if re.search(rf"\susing\s+{re.escape(name.lower())};\s+requires(?:\s.*)?$", search_blob):
            problems.append(f"{name}: data-search contains legacy using {name}; requires boilerplate")
        if catalog is None:
            continue
        if name in seen:
            problems.append(f"{name}: duplicate catalog card")
        seen.add(name)
        item = expected.get(name)
        if item is None:
            problems.append(f"{name}: card is not in the source catalog")
            continue
        if group != item["group"]:
            problems.append(f"{name}: data-group {group!r} does not match source group {item['group']!r}")
        wanted = _expected_catalog_search_blob(item)
        if search_blob != wanted:
            problems.append(f"{name}: data-search {search_blob!r} does not match expected authored blob {wanted!r}")
    if catalog is not None:
        for item in catalog:
            if item["name"] not in seen:
                problems.append(f"{item['name']}: source module is missing a catalog card")
    return problems


def _check_catalog_search_blob_self_tests() -> None:
    fixture = {
        "name": "Json",
        "group": "Data formats",
        "description": "Validate JSON and read object members",
        "requires": ["Utf8"],
    }
    good_blob = "json data formats validate json and read object members utf8"
    expect(_expected_catalog_search_blob(fixture) == good_blob, "catalog search self-test: expected authored blob formula mismatch")
    expect(
        not _catalog_search_blob_problems([("Json", "Data formats", good_blob)], [fixture]),
        "catalog search self-test: authored-fields fixture must pass",
    )
    old_blob = "json data formats validate json and read object members using json; requires utf8"
    old_problems = _catalog_search_blob_problems([("Json", "Data formats", old_blob)], [fixture])
    expect(
        any("legacy using Json; requires boilerplate" in problem for problem in old_problems)
        and any("does not match expected authored blob" in problem for problem in old_problems),
        "catalog search self-test: old using/requires boilerplate must fail both boilerplate and exact blob checks",
    )
    old_trailing = "option core optional values with presence checks and fallbacks using option; requires "
    trailing_problems = _catalog_search_blob_problems([("Option", "core", old_trailing)])
    expect(
        any("legacy using Option; requires boilerplate" in problem for problem in trailing_problems)
        and any("whitespace is not normalized" in problem for problem in trailing_problems),
        "catalog search self-test: old trailing-space boilerplate must fail boilerplate and whitespace checks",
    )
    legacy_suffix_blob = good_blob + " using json; requires utf8"
    suffix_problems = _catalog_search_blob_problems([("Json", "Data formats", legacy_suffix_blob)])
    expect(
        any("legacy using Json; requires boilerplate" in problem for problem in suffix_problems),
        "catalog search self-test: legacy using <name>; requires suffix must fail even when the authored prefix matches",
    )
    authored_words = {
        "name": "Using",
        "group": "core",
        "description": "Requires using values and requires checks",
        "requires": ["Requires"],
    }
    authored_words_blob = _expected_catalog_search_blob(authored_words)
    expect(
        "using" in authored_words_blob and "requires" in authored_words_blob,
        "catalog search self-test: authored using/requires words fixture must contain both words",
    )
    expect(
        not _catalog_search_blob_problems([("Using", "core", authored_words_blob)]),
        "catalog search self-test: authored using/requires words must pass standalone validation",
    )
    expect(
        not _catalog_search_blob_problems([("Using", "core", authored_words_blob)], [authored_words]),
        "catalog search self-test: authored using/requires words must pass exact source-aware validation",
    )
    missing_dependency = "json data formats validate json and read object members"
    expect(
        any("does not match expected authored blob" in problem for problem in _catalog_search_blob_problems([("Json", "Data formats", missing_dependency)], [fixture])),
        "catalog search self-test: missing dependency token must fail the exact authored blob check",
    )
    double_space = "option  core optional values with presence checks and fallbacks"
    expect(
        any("whitespace is not normalized" in problem for problem in _catalog_search_blob_problems([("Option", "core", double_space)])),
        "catalog search self-test: doubled spaces must fail the whitespace normalization check",
    )
    expect(
        any("data-search is empty" in problem for problem in _catalog_search_blob_problems([("Option", "core", "")])),
        "catalog search self-test: empty data-search must fail",
    )


def _sidebar_reveal_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    if re.search(r"""docsSidebar\s*=\s*document\.querySelector\(\s*["']\.docs-sidebar["']\s*\)""", js) is None:
        problems.append("sidebar reveal must query .docs-sidebar")
    reveal = js_function_body(js, "revealActiveSidebarLink")
    if not reveal:
        return problems + ["revealActiveSidebarLink function missing"]
    visible = js_function_body(js, "sidebarIsVisible")
    active_helper = js_function_body(js, "sidebarActiveLink")
    combined = reveal + "\n" + visible + "\n" + active_helper
    if ".sidebar-group a.is-active" not in combined or '[aria-current="page"]' not in combined:
        problems.append('sidebar reveal must locate the active page link with .sidebar-group a.is-active/[aria-current="page"]')
    if not re.search(r"getBoundingClientRect|offsetTop|offsetHeight|clientHeight", reveal):
        problems.append("sidebar reveal must use layout/offset metrics")
    clamp_source = reveal + "\n" + js_function_body(js, "sidebarMaxScroll")
    if "scrollHeight" not in clamp_source or "clientHeight" not in clamp_source:
        problems.append("sidebar reveal must clamp scrollTop to scrollHeight - clientHeight")
    explicit_clamp = re.search(r"\bnext\s*<\s*0\b", reveal) is not None and re.search(r"\bnext\s*>\s*maxScroll\b", reveal) is not None
    if not explicit_clamp and re.search(r"Math\.(?:min|max)\s*\([^;]*maxScroll", reveal) is None:
        problems.append("sidebar reveal must clamp scrollTop to [0, maxScroll]")
    if re.search(r"\b(?:margin|padding|gap)\s*=\s*8\b", reveal) is None:
        problems.append("sidebar reveal must use an 8px margin")
    if re.search(r"\bdocsSidebar\.scrollTop\s*=(?!=)", reveal) is None:
        problems.append("sidebar reveal must assign docsSidebar.scrollTop")
    no_scroll_helpers = "\n".join(
        js_function_body(js, name)
        for name in (
            "revealActiveSidebarLink",
            "requestSidebarReveal",
            "revealSidebarOnOpen",
            "markSidebarUserScroll",
            "sidebarScrolledExternally",
            "sidebarLinkOffset",
            "resetSidebarAutoScroll",
            "clearSidebarInputPending",
            "armSidebarScrollInput",
            "sidebarPendingInputMoved",
            "sidebarScrollbarPointer",
            "handleSidebarPointerInput",
            "handleSidebarKeyInput",
        )
    )
    if "scrollIntoView" in no_scroll_helpers:
        problems.append("sidebar reveal must not use scrollIntoView")
    if re.search(r"\.focus\s*\(", no_scroll_helpers) or re.search(r"window\.scroll(?:To|By)?\s*\(", no_scroll_helpers):
        problems.append("sidebar reveal must not change focus or window scroll")
    hidden_guard = (
        ("sidebarIsVisible" in reveal or (("hasLayout" in reveal or "getClientRects" in reveal) and "visibility" in reveal))
        and ("hasLayout" in visible or "getClientRects" in visible)
        and "visibility" in visible
        and "display" in visible
        and "clientHeight" in visible
    )
    if not hidden_guard:
        problems.append("sidebar reveal must skip a hidden/unlaid-out sidebar")
    if "sidebarHead" not in reveal or "sticky" not in reveal or "fixed" not in reveal or re.search(r"\.bottom\b", reveal) is None or "position" not in reveal:
        problems.append("sidebar reveal must account for the sticky .sidebar-head bottom inset")
    reset_body = js_function_body(js, "resetSidebarAutoScroll")
    if (
        not reset_body
        or re.search(r"\bsidebarHasAutoScroll\s*=\s*false\b", reset_body) is None
        or "sidebarAutoScrollTop" not in reset_body
        or "sidebarAutoMaxScroll" not in reset_body
    ):
        problems.append("resetSidebarAutoScroll must clear and refresh the auto-scroll baseline")
    hidden_reset = False
    for match in re.finditer(r"if\s*\(([^{}]*)\)\s*\{([^{}]*)\}", reveal):
        condition, body = match.group(1), match.group(2)
        if re.search(r"!\s*(?:visible\b|sidebarIsVisible\b)", condition) and "resetSidebarAutoScroll" in body:
            hidden_reset = True
            break
    if not hidden_reset:
        problems.append("sidebar reveal must reset the auto-scroll baseline when hidden or non-overflowing")
    if re.search(r"if\s*\(\s*maxScroll\s*!==\s*sidebarAutoMaxScroll\s*\)\s*\{\s*resetSidebarAutoScroll\s*\(\s*\)\s*;\s*\}", reveal) is None:
        problems.append("sidebar reveal must reset the auto-scroll baseline when maxScroll changes")
    if re.search(r"if\s*\([^{}]*sidebarUserScrolled[^{}]*\)\s*\{\s*return\s*;", reveal) is None:
        problems.append("sidebar reveal must respect manual sidebar scroll state")
    mark = js_function_body(js, "markSidebarUserScroll")
    if re.search(r"\bsidebarUserScrolled\s*=\s*true\b", mark) is None:
        problems.append("sidebar reveal must track manual sidebar scroll input")
    arm = js_function_body(js, "armSidebarScrollInput")
    arm_gate = "sidebarMaxScroll()" in arm and (
        re.search(r"sidebarMaxScroll\s*\(\s*\)\s*<=\s*0", arm) is not None or re.search(r"maxScroll\s*<=\s*0\b", arm) is not None
    )
    if not arm or not arm_gate:
        problems.append("sidebar input must be gated on scrollable sidebar (maxScroll > 0)")
    if not arm or "sidebarInputPending" not in arm or "sidebarInputBaseTop" not in arm or re.search(r"sidebarUserScrolled\s*=\s*true", arm) is not None:
        problems.append("sidebar input must arm pending user scroll instead of latching manual state")
    if not arm or "sidebarInputBaseMax" not in arm or re.search(r"sidebarInputBaseMax\s*!==\s*maxScroll", arm) is None or "sidebarInputBaseMax = maxScroll" not in arm:
        problems.append("sidebar pending input must record and refresh maxScroll baseline")
    pending_helper = js_function_body(js, "sidebarPendingInputMoved")
    if (
        not pending_helper
        or re.search(r"sidebarMaxScroll\s*\(\s*\)\s*!==\s*sidebarInputBaseMax", pending_helper) is None
        or "clearSidebarInputPending()" not in pending_helper
        or re.search(r"scrollTop\s*-\s*sidebarInputBaseTop", pending_helper) is None
    ):
        problems.append("sidebar pending input must discard on maxScroll change before confirming scroll movement")
    link_offset = js_function_body(js, "sidebarLinkOffset")
    if not link_offset or re.search(r"linkRect\.top\s*-\s*sidebarRect\.top\s*\+\s*docsSidebar\.scrollTop", link_offset) is None:
        problems.append("sidebar auto-link offset must be relative to sidebar content")
    if "sidebarLinkOffset" not in js_function_body(js, "sidebarScrolledExternally"):
        problems.append("sidebar external scroll check must use content-relative active-link offset")
    if reveal.count("sidebarLinkOffset(activeLink)") < 2 or re.search(r"getBoundingClientRect\(\)\.top\s*\+\s*docsSidebar\.scrollTop", reveal) is not None:
        problems.append("sidebar reveal must store content-relative active-link offset")
    if "sidebarPendingInputMoved()" not in reveal:
        problems.append("sidebar reveal must confirm pending user input only when scrollTop moves")
    pointer_helper = js_function_body(js, "sidebarScrollbarPointer")
    if (
        not pointer_helper
        or re.search(r"event\.target\s*!==\s*docsSidebar", pointer_helper) is None
        or "sidebarMaxScroll()" not in pointer_helper
        or "clientX" not in pointer_helper
        or "rect.right" not in pointer_helper
        or "offsetWidth" not in pointer_helper
        or "clientWidth" not in pointer_helper
    ):
        problems.append("sidebar pointer input must be limited to the scrollbar edge")
    pointer_handler = js_function_body(js, "handleSidebarPointerInput")
    if "armSidebarScrollInput" not in pointer_handler or "markSidebarUserScroll" in pointer_handler:
        problems.append("sidebar pointer input must arm pending scroll instead of latching manual state")
    key_handler = js_function_body(js, "handleSidebarKeyInput")
    if (
        not key_handler
        or "docsSidebar.contains(document.activeElement)" not in key_handler
        or "sidebarMaxScroll() <= 0" not in key_handler
        or "isSidebarScrollKey" not in key_handler
        or "armSidebarScrollInput" not in key_handler
        or "markSidebarUserScroll" in key_handler
    ):
        problems.append("sidebar keyboard input must require focus and scrollability and arm pending scroll")
    listener_groups = (
        ("wheel", (r'docsSidebar\.addEventListener\(\s*["\']wheel["\']',)),
        ("touch", (r'docsSidebar\.addEventListener\(\s*["\']touchstart["\']', r'docsSidebar\.addEventListener\(\s*["\']touchmove["\']')),
        ("pointer", (r'docsSidebar\.addEventListener\(\s*["\']pointerdown["\']', r'docsSidebar\.addEventListener\(\s*["\']mousedown["\']')),
        ("keyboard", (r'docsSidebar\.addEventListener\(\s*["\']keydown["\']',)),
        ("scroll", (r'docsSidebar\.addEventListener\(\s*["\']scroll["\']',)),
    )
    for label, patterns in listener_groups:
        if not any(re.search(pattern, js) for pattern in patterns):
            problems.append(f"sidebar reveal must track manual {label} input on the sidebar")
    for event_name in ("wheel", "touchstart", "touchmove"):
        if re.search(rf'docsSidebar\.addEventListener\(\s*["\']{event_name}["\']\s*,\s*armSidebarScrollInput\b', js) is None:
            problems.append(f"sidebar {event_name} input must arm pending user scroll")
    if re.search(r'docsSidebar\.addEventListener\(\s*["\'](?:wheel|touchstart|touchmove|pointerdown|mousedown|keydown)["\']\s*,\s*markSidebarUserScroll\b', js) is not None:
        problems.append("sidebar input listeners must not latch manual scroll without actual movement")
    if "isSidebarScrollKey" not in js:
        problems.append("sidebar reveal must track scroll keys on the sidebar")
    scroll_listener = re.search(r'docsSidebar\.addEventListener\(\s*["\']scroll["\']\s*,\s*function\s*\([^)]*\)\s*\{', js)
    scroll_body = _js_brace_body(js, scroll_listener.end() - 1) if scroll_listener else ""
    if scroll_listener is None:
        problems.append("sidebar scroll listener missing")
    else:
        if "armSidebarScrollInput" in scroll_body or re.search(r"sidebarUserScrolled\s*=\s*true\b", scroll_body) is not None:
            problems.append("sidebar scroll listener must confirm pending input through markSidebarUserScroll")
        if "sidebarPendingInputMoved()" not in scroll_body or "markSidebarUserScroll" not in scroll_body:
            problems.append("sidebar scroll listener must confirm pending user input only when scrollTop moves")
        if "requestSidebarReveal" not in scroll_body:
            problems.append("sidebar scroll listener must queue auto reveal when no manual movement occurred")
    setup_match = None
    for match in re.finditer(r"if\s*\(\s*docsSidebar\s*\)\s*\{", js):
        if "revealActiveSidebarLink()" in _js_brace_body(js, match.end() - 1):
            setup_match = match
            break
    if setup_match is None:
        problems.append("sidebar reveal must run on init")
    fonts_handler = re.search(r"document\.fonts\.ready\.then\s*\(\s*function\s*\(\)\s*\{([\s\S]*?)\n\s*\}\);", js)
    if fonts_handler is None or re.search(r"(?:requestSidebarReveal|revealActiveSidebarLink)\s*\(", fonts_handler.group(1)) is None:
        problems.append("document.fonts.ready must trigger sidebar reveal")
    resize_handler = re.search(r'window\.addEventListener\(\s*"resize"\s*,\s*function\s*\(\)\s*\{([\s\S]*?)\n  \}\);', js)
    if resize_handler is None or re.search(r"(?:requestSidebarReveal|revealActiveSidebarLink)\s*\(", resize_handler.group(1)) is None:
        problems.append("resize must trigger sidebar reveal")
    if re.search(r"new\s+ResizeObserver\s*\(\s*requestSidebarReveal\s*\)", js) is None or re.search(r"\.observe\s*\(\s*docsSidebar\s*\)", js) is None:
        problems.append("ResizeObserver must trigger sidebar reveal on sidebar reflow")
    open_observer = re.search(r"new\s+MutationObserver\s*\(\s*function\s*\([^)]*\)\s*\{", js)
    if open_observer is None:
        problems.append("MutationObserver must trigger sidebar reveal when the drawer opens")
    else:
        observer_body = _js_brace_body(js, open_observer.end() - 1)
        if "nav-open" not in observer_body or "revealSidebarOnOpen" not in observer_body:
            problems.append("MutationObserver must trigger sidebar reveal when the drawer opens")
    if re.search(r"\.observe\s*\(\s*document\.body\s*,\s*\{[^}]*attributes\s*:\s*true[^}]*attributeFilter\s*:\s*\[\s*[\"']class[\"']\s*\]", js) is None:
        problems.append("drawer observer must watch body class changes")
    open_body = js_function_body(js, "revealSidebarOnOpen")
    if not open_body or "revealActiveSidebarLink" not in open_body or "requestAnimationFrame" not in open_body or "nav-open" not in open_body:
        problems.append("drawer open must reveal before/after visibility settle with rAF retry")
    for match in re.finditer(r'window\.addEventListener\(\s*["\']scroll["\'][^\n]*', js):
        if "sidebar" in match.group(0).lower():
            problems.append("window scrolling must not trigger sidebar reveal")
    if "sidebar" in js_function_body(js, "updateScrollState").lower():
        problems.append("window scrolling must not trigger sidebar reveal")
    return problems


def _check_sidebar_reveal_self_tests(js: str) -> None:
    problems = _sidebar_reveal_contract_problems(js)
    expect(not problems, "sidebar self-test: committed docs.js must satisfy reveal contract: " + "; ".join(problems))
    no_scroll = re.sub(r"docsSidebar\.scrollTop\s*=\s*next\s*;", "void next;", js, count=1)
    with_scroll_into_view = js.replace(
        "var maxScroll = sidebarMaxScroll();",
        "activeLink.scrollIntoView();\n    var maxScroll = sidebarMaxScroll();",
        1,
    )
    no_margin = js.replace("var margin = 8;", "var margin = 0;", 1)
    no_hidden_guard = js.replace("if (!visible || maxScroll <= 0) {", "if (maxScroll <= 0) {", 1)
    no_manual_guard = js.replace(
        "if (!docsSidebar || sidebarUserScrolled) {\n      return;\n    }\n    var visible = sidebarIsVisible();",
        "if (!docsSidebar) {\n      return;\n    }\n    var visible = sidebarIsVisible();",
        1,
    )
    no_hidden_reset = js.replace(
        "if (!visible || maxScroll <= 0) {\n      resetSidebarAutoScroll();\n      clearSidebarInputPending();\n      return;\n    }",
        "if (!visible || maxScroll <= 0) {\n      return;\n    }",
        1,
    )
    no_max_scroll_reset = js.replace(
        "if (maxScroll !== sidebarAutoMaxScroll) {\n      resetSidebarAutoScroll();\n    }",
        "",
        1,
    )
    no_scrollability_gate = js.replace(
        "    var maxScroll = sidebarMaxScroll();\n    if (maxScroll <= 0) {\n      return;\n    }\n",
        "    var maxScroll = sidebarMaxScroll();\n",
        1,
    )
    no_pending_latch = js.replace(
        "    if (!sidebarInputPending || sidebarInputBaseMax !== maxScroll) {\n      sidebarInputPending = true;\n      sidebarInputBaseTop = docsSidebar.scrollTop;\n      sidebarInputBaseMax = maxScroll;\n    }",
        "    sidebarUserScrolled = true;",
        1,
    )
    no_pending_max_baseline = js.replace(
        "if (!sidebarInputPending || sidebarInputBaseMax !== maxScroll) {",
        "if (!sidebarInputPending) {",
        1,
    )
    no_pending_max_check = js.replace(
        "    if (sidebarMaxScroll() !== sidebarInputBaseMax) {\n      clearSidebarInputPending();\n      return false;\n    }\n",
        "",
        1,
    )
    no_link_offset_relative = js.replace(
        "return linkRect.top - sidebarRect.top + docsSidebar.scrollTop;",
        "return linkRect.top + docsSidebar.scrollTop;",
        1,
    )
    no_pointer_restriction = js.replace(
        "if (!docsSidebar || event.target !== docsSidebar || sidebarMaxScroll() <= 0) {",
        "if (false) {",
        1,
    )
    direct_wheel_latch = js.replace(
        'docsSidebar.addEventListener("wheel", armSidebarScrollInput',
        'docsSidebar.addEventListener("wheel", markSidebarUserScroll',
        1,
    )
    no_scroll_pending_confirm = js.replace(
        "if (sidebarPendingInputMoved()) {",
        "if (false) {",
        2,
    )
    no_sticky_head = js.replace('headStyle.position === "sticky" || headStyle.position === "fixed"', "false", 1)
    no_resize_observer = js.replace("new ResizeObserver(requestSidebarReveal)", "new ResizeObserver(function () {})", 1)
    no_fonts_hook = re.sub(
        r"(document\.fonts\.ready\.then\(function \(\) \{\n      relandInitialHashTarget\(\);\n      requestTocClearanceUpdate\(\);\n)      requestSidebarReveal\(\);\n",
        r"\1",
        js,
        count=1,
    )
    no_open_observer = js.replace("revealSidebarOnOpen();", "void 0;", 1)
    mutations = [
        ("missing scrollTop assignment", no_scroll, "must assign docsSidebar.scrollTop"),
        ("scrollIntoView call", with_scroll_into_view, "must not use scrollIntoView"),
        ("missing 8px margin", no_margin, "8px margin"),
        ("missing hidden guard", no_hidden_guard, "must reset the auto-scroll baseline when hidden or non-overflowing"),
        ("missing manual scroll guard", no_manual_guard, "must respect manual sidebar scroll state"),
        ("missing hidden/non-overflow baseline reset", no_hidden_reset, "must reset the auto-scroll baseline when hidden or non-overflowing"),
        ("missing max-scroll baseline reset", no_max_scroll_reset, "must reset the auto-scroll baseline when maxScroll changes"),
        ("missing scrollability gate", no_scrollability_gate, "gated on scrollable sidebar"),
        ("missing pending input latch", no_pending_latch, "arm pending user scroll instead of latching manual state"),
        ("missing pending max-scroll baseline", no_pending_max_baseline, "record and refresh maxScroll baseline"),
        ("missing pending max-scroll validation", no_pending_max_check, "discard on maxScroll change before confirming scroll movement"),
        ("viewport-relative sidebar link offset", no_link_offset_relative, "relative to sidebar content"),
        ("missing pointer edge restriction", no_pointer_restriction, "limited to the scrollbar edge"),
        ("direct wheel manual latch", direct_wheel_latch, "must not latch manual scroll without actual movement"),
        ("missing scroll input confirmation", no_scroll_pending_confirm, "must confirm pending user input only when scrollTop moves"),
        ("missing sticky head inset", no_sticky_head, "sticky .sidebar-head bottom inset"),
        ("missing ResizeObserver", no_resize_observer, "ResizeObserver must trigger sidebar reveal"),
        ("missing fonts hook", no_fonts_hook, "document.fonts.ready must trigger sidebar reveal"),
        ("missing drawer-open observer hook", no_open_observer, "MutationObserver must trigger sidebar reveal"),
    ]
    for label, mutated, expected in mutations:
        expect(mutated != js, f"sidebar self-test: {label} mutation must apply")
        if mutated == js:
            continue
        mutated_problems = _sidebar_reveal_contract_problems(mutated)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"sidebar self-test: {label} mutation must fail reveal contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def _toc_link_click_context(js: str) -> tuple[str, str]:
    if not js:
        return "", ""
    for loop in re.finditer(r"tocLinks\.forEach\(\s*function\s*\(\s*(\w+)\s*\)\s*\{", js):
        loop_body = _js_brace_body(js, loop.end() - 1)
        candidate = re.search(
            rf"{re.escape(loop.group(1))}\.addEventListener\(\s*[\"']click[\"']\s*,\s*function\s*\(\s*(\w+)\s*\)\s*\{{",
            loop_body,
        )
        if candidate is not None:
            return loop.group(1), _js_brace_body(loop_body, candidate.end() - 1)
    return "", ""


def _mobile_toc_close_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    link_var, callback = _toc_link_click_context(js)
    if not callback:
        return ["TOC link click handler missing"]
    guard = re.search(r"if\s*\([^)]*defaultPrevented[^)]*\)\s*\{\s*return\s*;\s*\}", callback)
    if guard is None:
        problems.append("TOC link click handler must ignore modified and non-primary clicks before closing the mobile TOC")
        after_guard = callback
    else:
        after_guard = callback[guard.end():]
    close_var = re.search(
        rf"(\w+)\s*=\s*{re.escape(link_var)}\.closest\(\s*[\"'](?:details)?\.toc-mobile[\"']\s*\)\s*;",
        after_guard,
    )
    if close_var is None:
        problems.append("mobile TOC clicks must close the containing .toc-mobile details")
    elif re.search(rf"\b{re.escape(close_var.group(1))}\.open\s*=\s*false\s*;", after_guard[close_var.end():]) is None:
        problems.append("mobile TOC clicks must set the containing details open to false")
    return problems


def _check_mobile_toc_close_self_tests(js: str) -> None:
    problems = _mobile_toc_close_contract_problems(js)
    expect(not problems, "mobile TOC close self-test: committed docs.js must satisfy close contract: " + "; ".join(problems))
    _link_var, callback = _toc_link_click_context(js)
    close_assignment = re.search(r"\w+\.open\s*=\s*false\s*;", callback)
    expect(close_assignment is not None, "mobile TOC close self-test: link click close assignment must be present to mutate")
    if close_assignment is not None:
        mutated_callback = callback[:close_assignment.start()] + callback[close_assignment.end():]
        mutated = js.replace(callback, mutated_callback, 1)
        expect(mutated != js, "mobile TOC close self-test: removing close assignment mutation must apply")
        mutated_problems = _mobile_toc_close_contract_problems(mutated)
        expect(
            any(
                phrase in problem
                for problem in mutated_problems
                for phrase in ("must set the containing details open to false", "must close the containing .toc-mobile details")
            ),
            "mobile TOC close self-test: removing close assignment must fail close contract (got: "
            + ("; ".join(mutated_problems) or "none")
            + ")",
        )


def check_docs_ux(scanned: dict[str, dict], version: str) -> None:
    docs_css_path = SITE / "assets" / "css" / "docs.css"
    docs_css = docs_css_path.read_text(encoding="utf-8") if docs_css_path.is_file() else ""
    base_css = (SITE / "assets" / "css" / "base.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "base.css").is_file() else ""
    docs_js_path = SITE / "assets" / "js" / "docs.js"
    docs_js = docs_js_path.read_text(encoding="utf-8") if docs_js_path.is_file() else ""
    expect("grid-template-columns: minmax(0, 1fr)" in docs_css, "docs css: prose list column guard missing")
    expect("overflow-wrap: anywhere" in docs_css, "docs css: long URL wrapping missing")
    expect("html[data-theme" not in docs_css, "docs css: light/dark theme palette remains")
    expect("--doc-bg: var(--ink)" in docs_css and "--doc-paper: var(--bone-light)" in docs_css, "docs css: fixed Cobalt Night ink/paper palette missing")
    expect(".prose .code-block .tok-kw" in docs_css and ".prose .code-block .tok-str" in docs_css, "docs css: paper code token palette missing")
    expect(".doc-note" in docs_css and ".prose a.doc-index-row" in docs_css and ".prose .module-entry" in docs_css, "docs css: editorial docs components missing")
    expect("scroll-padding-top" in base_css, "docs css: global anchor scroll offset missing")
    expect("scroll-margin-top" not in docs_css, "docs css: docs targets duplicate the global anchor scroll offset")
    docs_css_rules = re.sub(r"/\*[\s\S]*?\*/", "", docs_css)
    docs_media_1040 = "\n".join(re.findall(r"@media\s*\(max-width:\s*1040px\)\s*\{([\s\S]*?)\n\}", docs_css_rules))
    docs_media_760 = "\n".join(re.findall(r"@media\s*\(max-width:\s*760px\)\s*\{([\s\S]*?)\n\}", docs_css_rules))
    expect(re.search(r"\.docs-header\s+\.docs-menu-toggle\s*\{[^{}]*display:\s*none", docs_css_rules) is not None, "docs css: docs menu toggle must be hidden on desktop")
    expect(re.search(r"\.docs-header\s+\.docs-menu-toggle\s*\{[^{}]*display:\s*inline-flex", docs_media_1040) is not None, "docs css: docs menu toggle must show on drawer breakpoints")
    expect(re.search(r"\.docs-header-title\s*\{[^{}]*display:\s*none", docs_media_1040) is None, "docs css: Docs title must stay visible beside the toggle")
    expect(re.search(r"\.docs-header\s+\.brand\s*(?:,\s*\.docs-header-title\s*)?\{[^{}]*display:\s*none", docs_media_1040) is not None, "docs css: full logo must hide when the docs sidebar toggle is shown")
    expect(".docs-menu-mark" in docs_css_rules and ".docs-menu-label" not in docs_css_rules, "docs css: icon-only toggle mark styling missing")
    expect(re.search(r"\.docs-header\s+\.docs-menu-toggle\s*\{[^{}]*justify-content:\s*center", docs_css_rules) is not None, "docs css: icon-only docs toggle must center the mark")
    expect(".docs-title-version" not in docs_css_rules and ".sidebar-version" not in docs_css_rules, "docs css: unused version menu rules remain")
    home_link_css = re.search(r"\.docs-home-link\s*\{([^{}]*)\}", docs_css_rules)
    expect(home_link_css is not None, "docs css: home glyph button styles missing")
    if home_link_css is not None:
        home_link_decls = home_link_css.group(1)
        expect(
            re.search(r"justify-content:\s*center", home_link_decls) is not None
            and re.search(r"border-radius:\s*50%", home_link_decls) is not None
            and re.search(r"width:\s*40px", home_link_decls) is not None
            and re.search(r"height:\s*40px", home_link_decls) is not None,
            "docs css: home button must be a centered circular glyph",
        )
    expect(
        re.search(r"body\.nav-open\s+\.nav-backdrop\s*\{[^{}]*opacity:\s*1", docs_css_rules) is not None
        and re.search(r"@starting-style\s*\{[^{}]*body\.nav-open\s+\.nav-backdrop\s*\{[^{}]*opacity:\s*0", docs_css_rules) is not None,
        "docs css: drawer backdrop open/close animation missing",
    )
    expect("cubic-bezier" in docs_css_rules and re.search(r"body\.nav-open\s+\.docs-sidebar\s+\.sidebar-group:nth-child\(7\)\s*\{[^{}]*transition-delay", docs_css_rules) is not None, "docs css: eased drawer slide/staggered sidebar reveal missing")
    prose_img_rule = re.search(r"\.prose\s+img\s*\{([^{}]*)\}", docs_css_rules)
    prose_img_css = prose_img_rule.group(1) if prose_img_rule else ""
    expect(
        re.search(r"^[ \t]*height:\s*auto\s*;", prose_img_css, re.M) is not None
        and re.search(r"^[ \t]*max-width:\s*100%\s*;", prose_img_css, re.M) is not None,
        "docs css: prose images must stay responsive with max-width:100% and height:auto",
    )
    docs_toc_rule = re.search(r"\.docs-toc\s*\{([^{}]*)\}", docs_css_rules)
    docs_toc_css = docs_toc_rule.group(1) if docs_toc_rule else ""
    expect(re.search(r"^[ \t]*align-self:\s*stretch\s*;", docs_toc_css, re.M) is not None, "docs css: desktop TOC grid column must stretch so the sticky outline can travel")
    toc_sticky_rule = re.search(r"\.toc-sticky\s*\{([^{}]*)\}", docs_css_rules)
    toc_sticky_css = toc_sticky_rule.group(1) if toc_sticky_rule else ""
    expect(re.search(r"^[ \t]*position:\s*sticky\s*;", toc_sticky_css, re.M) is not None, "docs css: sticky TOC position declaration missing")
    expect(re.search(r"^[ \t]*top:\s*calc\(\s*var\(--header-space\)\s*\+\s*22px\s*\)\s*;", toc_sticky_css, re.M) is not None, "docs css: sticky TOC top offset must use --header-space + 22px")
    max_height = re.search(r"^[ \t]*max-height:\s*([^;]+);", toc_sticky_css, re.M)
    max_height_expr = max_height.group(1) if max_height else ""
    expect("calc(" in max_height_expr and "100vh" in max_height_expr and "var(--header-space)" in max_height_expr and re.search(r"var\(--toc-footer-clearance\s*,\s*\d+px\)", max_height_expr) is not None, "docs css: sticky TOC max-height must subtract --header-space and a measured --toc-footer-clearance")
    expect(re.search(r"^[ \t]*overflow-y:\s*auto\s*;", toc_sticky_css, re.M) is not None, "docs css: sticky TOC internal scroll declaration missing")
    mobile_toc = re.search(r"@media\s*\(max-width:\s*1180px\)\s*,\s*\(max-height:\s*(\d+)px\)\s*\{([\s\S]*?)\n\}", docs_css_rules)
    expect(mobile_toc is not None, "docs css: narrow/short-height mobile TOC media query missing")
    if mobile_toc is not None:
        toc_height_limit = int(mobile_toc.group(1))
        mobile_toc_css = mobile_toc.group(2)
        expect(toc_height_limit >= 300, f"docs css: short-height mobile TOC threshold must cover 300px viewports, found {toc_height_limit}px")
        expect(re.search(r"\.docs-layout\s*\{[^{}]*grid-template-columns:\s*minmax\(0,\s*1fr\)", mobile_toc_css) is not None, "docs css: narrow/short layout must collapse to one column")
        expect(re.search(r"\.docs-toc\s*\{[^{}]*display:\s*none", mobile_toc_css) is not None, "docs css: desktop TOC must hide at 1180px or short heights")
        expect(re.search(r"\.toc-mobile\s*\{[^{}]*display:\s*block", mobile_toc_css) is not None, "docs css: mobile TOC must show at 1180px or short heights")
    search_dialog = re.search(r"\.search-dialog\s*\{([^{}]*)\}", docs_css_rules)
    search_dialog_css = search_dialog.group(1) if search_dialog else ""
    expect(re.search(r"^[ \t]*height:\s*[^;]*100dvh", search_dialog_css, re.M) is not None, "docs css: search dialog height must be viewport-relative (100dvh) so top margin does not push it offscreen")
    expect(re.search(r"^[ \t]*max-height:\s*[^;]*100dvh", search_dialog_css, re.M) is not None, "docs css: search dialog max-height must be viewport-relative")
    search_box = re.search(r"\.search-box\s*\{([^{}]*)\}", docs_css_rules)
    search_box_css = search_box.group(1) if search_box else ""
    expect(re.search(r"^[ \t]*min-height:\s*0\s*;", search_box_css, re.M) is not None, "docs css: search box must shrink inside the dialog")
    search_results = re.search(r"\.search-results\s*\{([^{}]*)\}", docs_css_rules)
    search_results_css = search_results.group(1) if search_results else ""
    expect(re.search(r"^[ \t]*position:\s*relative\s*;", search_results_css, re.M) is not None, "docs css: search results must be the offset parent for option reveal")
    expect(re.search(r"^[ \t]*min-height:\s*0\s*;", search_results_css, re.M) is not None, "docs css: search results min-height must shrink at short heights")
    expect(re.search(r"^[ \t]*align-content:\s*start\s*;", search_results_css, re.M) is not None, "docs css: search results grid must pack rows at the start")
    expect(re.search(r"^[ \t]*grid-auto-rows:\s*max-content\s*;", search_results_css, re.M) is not None, "docs css: search result rows must keep natural content height")
    expect(re.search(r"^[ \t]*overflow-y:\s*auto\s*;", search_results_css, re.M) is not None, "docs css: search results must scroll in their own area")
    expect(vh_fallbacks_before_dvh(search_dialog_css), "docs css: base search dialog height/max-height must declare a vh fallback before 100dvh")
    for search_part in (".search-head", ".search-form", ".search-status", ".search-empty", ".search-footer"):
        part_rule = re.search(re.escape(search_part) + r"\s*\{([^{}]*)\}", docs_css_rules)
        part_css = part_rule.group(1) if part_rule else ""
        expect(re.search(r"^[ \t]*flex:\s*none\s*;", part_css, re.M) is not None, f"docs css: {search_part} chrome must not shrink inside the search dialog")
    short_search = re.search(r"@media\s*\(max-height:\s*(\d+)px\)\s*\{([\s\S]*?)\n\}", docs_css_rules)
    expect(short_search is not None, "docs css: short-height search dialog media query missing")
    if short_search is not None:
        expect(int(short_search.group(1)) >= 320, f"docs css: short-height search media query must cover 320px viewports, found {short_search.group(1)}px")
        short_search_css = short_search.group(2)
        expect(re.search(r"\.search-dialog\s*\{[^{}]*height:\s*[^;]*100dvh", short_search_css) is not None, "docs css: short-height search dialog must fit the viewport height")
        short_dialog = re.search(r"\.search-dialog\s*\{([^{}]*)\}", short_search_css)
        short_dialog_css = short_dialog.group(1) if short_dialog else ""
        expect(vh_fallbacks_before_dvh(short_dialog_css), "docs css: short-height search dialog height/max-height must declare a vh fallback before 100dvh")
        expect(re.search(r"\.search-head\s*\{[^{}]*padding", short_search_css) is not None, "docs css: short-height search header must compact padding")
        expect(re.search(r"\.search-footer\s*\{[^{}]*padding", short_search_css) is not None, "docs css: short-height search footer must compact padding")
    mobile_search = re.search(r"@media\s*\(max-width:\s*480px\)\s*\{([\s\S]*?)\n\}", docs_css_rules)
    if mobile_search is not None:
        expect(re.search(r"\.search-dialog\s*\{[^{}]*height:\s*[^;]*100dvh", mobile_search.group(1)) is not None, "docs css: mobile search dialog height must account for its top margin")
        mobile_dialog = re.search(r"\.search-dialog\s*\{([^{}]*)\}", mobile_search.group(1))
        mobile_dialog_css = mobile_dialog.group(1) if mobile_dialog else ""
        expect(vh_fallbacks_before_dvh(mobile_dialog_css), "docs css: mobile search dialog height/max-height must declare a vh fallback before 100dvh")
    expect(bool(docs_js), "docs js: missing docs.js")
    for token in ("scrollPaddingTop", "scrollHeight", "atScrollEnd", "landInitialHashTarget", "relandInitialHashTarget", "aria-current", '"location"', "getClientRects", "defaultPrevented", "metaKey", "ctrlKey", "shiftKey", "altKey", "button !== 0"):
        expect(token in docs_js, f"docs js: TOC scrollspy missing {token}")
    expect(re.search(r"function\s+updateTocClearance[\s\S]*?docsFooter\.getBoundingClientRect\(\)[\s\S]*?setProperty\(\s*\"--toc-footer-clearance\"", docs_js) is not None, "docs js: TOC footer clearance must be measured from .docs-footer and stored in --toc-footer-clearance")
    for token in ("ResizeObserver", "document.fonts", "requestTocClearanceUpdate"):
        expect(token in docs_js, f"docs js: TOC clearance refresh missing {token}")
    reveal_toc_body = js_function_body(docs_js, "revealTocLink")
    apply_active_body = js_function_body(docs_js, "applyActive")
    reveal_current_body = js_function_body(docs_js, "revealActiveTocLink")
    update_clearance_body = js_function_body(docs_js, "updateTocClearance")
    update_state_body = js_function_body(docs_js, "updateScrollState")
    resize_handler = re.search(r"window\.addEventListener\(\s*\"resize\"\s*,\s*function\s*\(\)\s*\{([\s\S]*?)\n  \}\);", docs_js)
    expect(re.search(r"\btocSticky\.scrollTop\s*=(?!=)", reveal_toc_body) is not None, "docs js: revealTocLink must assign tocSticky.scrollTop")
    expect(re.search(r"\brevealTocLink\s*\(", apply_active_body) is not None, "docs js: applyActive must invoke revealTocLink")
    expect(re.search(r"activeRoot\s*(?:===|!==)\s*docsToc", reveal_current_body) is not None and re.search(r"\brevealTocLink\s*\(", reveal_current_body) is not None, "docs js: revealActiveTocLink must scope to the desktop TOC and invoke revealTocLink")
    expect(re.search(r"setProperty\(\s*\"--toc-footer-clearance\"[\s\S]*?tocRevealPending\s*=\s*true", update_clearance_body) is not None, "docs js: updateTocClearance must queue an active TOC re-reveal after measuring")
    expect(re.search(r"applyActive\(\s*current\s*\)[\s\S]*?if\s*\(\s*tocRevealPending\s*\)[\s\S]*?\brevealActiveTocLink\s*\(", update_state_body) is not None, "docs js: updateScrollState must re-reveal the active desktop TOC link after reflow")
    expect(resize_handler is not None and "requestTocClearanceUpdate()" in resize_handler.group(1), "docs js: resize handler must refresh TOC clearance and reveal")
    sidebar_problems = _sidebar_reveal_contract_problems(docs_js)
    expect(not sidebar_problems, "docs js: sidebar reveal contract failed: " + "; ".join(sidebar_problems))
    _check_sidebar_reveal_self_tests(docs_js)
    expect(re.search(r"filterCatalog\s*=\s*function[\s\S]*?requestScrollUpdate\(\);", docs_js) is not None, "docs js: catalog filter does not refresh scrollspy")
    filter_catalog = re.search(r"filterCatalog\s*=\s*function[\s\S]*?catalogSearch\.addEventListener\(\s*\"input\"\s*,\s*filterCatalog\s*\)", docs_js)
    filter_body = filter_catalog.group(0) if filter_catalog else ""
    expect(filter_catalog is not None, "docs js: catalog filter setup missing")
    expect(re.search(r"querySelectorAll\(\s*\"\.catalog-jump-link\"\s*\)", docs_js) is not None and re.search(r"catalogJumpLinks\.forEach\s*\(", filter_body) is not None, "docs js: catalog filter must sync .catalog-jump-link controls")
    expect(re.search(r"tocLinks\.forEach\s*\(", filter_body) is not None, "docs js: catalog filter must sync .toc-link controls")
    expect("querySelectorAll(\"[data-module-card] a[href^='#group-']\")" in docs_js and re.search(r"catalogInlineGroupLinks\.forEach\s*\(", filter_body) is not None, "docs js: catalog filter must sync module-card group and dependency links")
    expect(re.search(r"\.hidden\s*=(?!=)", filter_body) is not None, "docs js: catalog filter must toggle hidden on filtered group links")
    expect(re.search(r"setAttribute\(\s*\"aria-hidden\"\s*,\s*\"true\"\s*\)", filter_body) is not None and re.search(r"removeAttribute\(\s*\"aria-hidden\"\s*\)", filter_body) is not None, "docs js: catalog filter must toggle aria-hidden on filtered group links")
    expect(re.search(r"setAttribute\(\s*\"aria-disabled\"\s*,\s*\"true\"\s*\)", filter_body) is not None and re.search(r"removeAttribute\(\s*\"aria-disabled\"\s*\)", filter_body) is not None, "docs js: catalog filter must toggle aria-disabled on inline group links")
    expect(re.search(r"setAttribute\(\s*\"tabindex\"\s*,\s*\"-1\"\s*\)", filter_body) is not None and re.search(r"removeAttribute\(\s*\"tabindex\"\s*\)", filter_body) is not None, "docs js: catalog filter must toggle tabindex on inline group links")
    expect(re.search(r"guardCatalogGroupClick\s*=\s*function[\s\S]*?event\.preventDefault\(\)", docs_js) is not None and re.search(r"addEventListener\(\s*\"click\"\s*,\s*guardCatalogGroupClick\s*\)", docs_js) is not None and re.search(r"addEventListener\(\s*\"auxclick\"\s*,\s*guardCatalogGroupClick\s*\)", docs_js) is not None and "catalogInlineGroupLinks" in docs_js, "docs js: hidden catalog group links must prevent default click and auxclick navigation")
    expect(re.search(r"tocRevealPending\s*=\s*true", filter_body) is not None, "docs js: catalog filter must queue active TOC reveal after link visibility changes")
    sync_hash_body = js_function_body(docs_js, "syncHashTarget")
    click_handler = re.search(r"tocLinks\.forEach\(\s*function\s*\(link\)\s*\{\s*link\.addEventListener\(\s*\"click\"[\s\S]*?function\s+syncHashTarget", docs_js)
    expect(click_handler is not None and re.search(r"hasLayout\(\s*tocTargetById\(\s*id\s*\)\s*\)[\s\S]*?applyActive\(\s*id\s*\)", click_handler.group(0)) is not None, "docs js: TOC clicks must require target layout before applyActive")
    mobile_toc_problems = _mobile_toc_close_contract_problems(docs_js)
    expect(not mobile_toc_problems, "docs js: mobile TOC close contract failed: " + "; ".join(mobile_toc_problems))
    _check_mobile_toc_close_self_tests(docs_js)
    expect(re.search(r"hasLayout\(\s*tocTargetById\(\s*id\s*\)\s*\)[\s\S]*?applyActive\(\s*id\s*\)", sync_hash_body) is not None, "docs js: hash sync must require target layout before applyActive")
    land_hash_body = js_function_body(docs_js, "landInitialHashTarget")
    reland_hash_body = js_function_body(docs_js, "relandInitialHashTarget")
    instant_scroll_body = js_function_body(docs_js, "scrollToTargetInstantly")
    clear_hash_body = js_function_body(docs_js, "clearInitialHashLanding")
    user_scroll_body = js_function_body(docs_js, "markInitialHashUserScroll")
    key_scroll_body = js_function_body(docs_js, "markInitialHashKeyScroll")
    scrollbar_scroll_body = js_function_body(docs_js, "markInitialHashScrollbarScroll")
    fonts_ready_handler = re.search(r"document\.fonts\.ready\.then\s*\(\s*function\s*\(\)\s*\{([\s\S]*?)\n\s*\}\);", docs_js)
    pageshow_handler = re.search(r"window\.addEventListener\(\s*\"pageshow\"\s*,\s*function\s*\(\)\s*\{([\s\S]*?)\n  \}\);", docs_js)
    expect(
        re.search(r"\binitialHash\s*=", land_hash_body) is not None
        and re.search(r"\binitialHashTarget\s*=\s*target\b", land_hash_body) is not None
        and re.search(r"\binitialHashLandedY\s*=", land_hash_body) is not None
        and re.search(r"\binitialHashBottomClamped\s*=\s*desired\s*>=\s*maxScroll\s*-\s*1\b", land_hash_body) is not None
        and re.search(r"\binitialHashUserScrolled\s*=\s*false\b", land_hash_body) is not None
        and re.search(r"scrollToTargetInstantly\s*\(\s*target\s*\)", land_hash_body) is not None,
        "docs js: initial hash landing must record the hash, target, landed scroll position, bottom-clamped state and reset user-scroll state",
    )
    expect(
        re.search(r"previousBehavior\s*=\s*root\.style\.scrollBehavior", instant_scroll_body) is not None
        and re.search(r"scrollBehavior\s*=\s*\"auto\"", instant_scroll_body) is not None
        and re.search(r"try\s*\{[\s\S]*?target\.scrollIntoView\s*\(\s*\{\s*block:\s*\"start\"\s*\}\s*\)[\s\S]*?\}\s*finally\s*\{[\s\S]*?root\.style\.scrollBehavior\s*=\s*previousBehavior\s*;", instant_scroll_body) is not None,
        "docs js: deep-link landing must force instant block:start scrolling and restore scrollBehavior in finally",
    )
    expect(
        re.search(r"window\.location\.hash[\s\S]*?!==\s*initialHash", reland_hash_body) is not None
        and re.search(r"if\s*\(\s*initialHashUserScrolled\s*\)\s*\{\s*return\s*;\s*\}", reland_hash_body) is not None
        and re.search(r"hasLayout\s*\(\s*target\s*\)", reland_hash_body) is not None
        and re.search(r"Math\.abs\s*\(\s*scrollTop\s*-\s*initialHashLandedY\s*\)", reland_hash_body) is not None
        and re.search(r"Math\.abs\s*\(\s*scrollTop\s*-\s*expected\s*\)", reland_hash_body) is not None
        and re.search(r"var\s+tolerance\s*=\s*initialHashBottomClamped\s*\|\|\s*desired\s*>=\s*maxScroll\s*-\s*1\s*\?\s*32\s*:\s*2\s*;", reland_hash_body) is not None
        and re.search(r"maxScroll\s*<=\s*1", reland_hash_body) is not None
        and re.search(r"scrollToTargetInstantly\s*\(\s*target\s*\)[\s\S]*?requestScrollUpdate\s*\(", reland_hash_body) is not None,
        "docs js: font-settled hash re-landing must guard hash, layout, non-scrollable pages, user scroll input and anchor-lag tolerance before updating",
    )
    expect(
        re.search(r"initialHash\s*=\s*\"\"", clear_hash_body) is not None
        and re.search(r"initialHashUserScrolled\s*=\s*false\b", clear_hash_body) is not None
        and re.search(r"clearInitialHashLanding\s*\(\s*\)", sync_hash_body) is not None,
        "docs js: hash changes must cancel pending initial-hash re-landing and clear user-scroll state",
    )
    expect(
        re.search(r"initialHashUserScrolled\s*=\s*true\b", user_scroll_body) is not None
        and re.search(r"initialHashUserScrolled\s*=\s*true\b", key_scroll_body) is not None
        and all(token in key_scroll_body for token in ('"ArrowDown"', '"ArrowUp"', '"PageDown"', '"PageUp"', '"Home"', '"End"'))
        and re.search(r"initialHashUserScrolled\s*=\s*true\b", scrollbar_scroll_body) is not None
        and re.search(r"scrollbarWidth\s*=\s*window\.innerWidth\s*-\s*root\.clientWidth", scrollbar_scroll_body) is not None
        and re.search(r"edgeWidth\s*=\s*scrollbarWidth\s*>\s*0\s*\?\s*scrollbarWidth\s*:\s*16", scrollbar_scroll_body) is not None
        and re.search(r"event\.clientX\s*>=\s*window\.innerWidth\s*-\s*edgeWidth", scrollbar_scroll_body) is not None
        and re.search(r"addEventListener\(\s*\"wheel\"\s*,\s*markInitialHashUserScroll", docs_js) is not None
        and re.search(r"addEventListener\(\s*\"touchstart\"\s*,\s*markInitialHashUserScroll", docs_js) is not None
        and re.search(r"addEventListener\(\s*\"touchmove\"\s*,\s*markInitialHashUserScroll", docs_js) is not None
        and re.search(r"addEventListener\(\s*\"keydown\"\s*,\s*markInitialHashKeyScroll", docs_js) is not None
        and re.search(r"addEventListener\(\s*\"pointerdown\"\s*,\s*markInitialHashScrollbarScroll", docs_js) is not None
        and re.search(r"addEventListener\(\s*\"mousedown\"\s*,\s*markInitialHashScrollbarScroll", docs_js) is not None,
        "docs js: initial hash re-land must track wheel, touch, scroll-key and scrollbar-drag user scroll input",
    )
    expect(
        fonts_ready_handler is not None
        and re.search(r"relandInitialHashTarget\s*\(\s*\)[\s\S]*?requestTocClearanceUpdate\s*\(\s*\)", fonts_ready_handler.group(1)) is not None,
        "docs js: document.fonts.ready must re-land the initial hash target before refreshing TOC clearance",
    )
    expect(
        pageshow_handler is not None and "relandInitialHashTarget" not in pageshow_handler.group(1),
        "docs js: pageshow must not re-land the initial hash target",
    )
    expect(re.search(r"\.prose\s+a\.catalog-jump-link\[hidden\][^{]*\{[^}]*display:\s*none", docs_css) is not None and re.search(r"\.toc-link\[hidden\][^{]*\{[^}]*display:\s*none", docs_css) is not None, "docs css: filtered catalog jump and TOC links must be display none")
    disabled_contrasts: dict[str, float] = {}
    try:
        disabled_contrasts = _docs_disabled_catalog_link_contrasts(docs_css, base_css)
    except (KeyError, ValueError) as error:
        expect(False, f"docs css: disabled inline catalog group link contrast could not be evaluated: {error}")
    for state in ("normal", "hover"):
        for background_name in ("ink", "ink-soft"):
            key = f"{state}-{background_name}"
            if key in disabled_contrasts:
                ratio = disabled_contrasts[key]
                expect(ratio >= 4.5, f"docs css: disabled inline catalog group link {state} contrast on {background_name} is {ratio:.2f}:1; expected at least 4.5:1")
    search_contrasts: dict[str, object] = {}
    try:
        search_contrasts = _evaluate_docs_search_contrast(docs_css, base_css)
    except (KeyError, ValueError) as error:
        expect(False, f"docs css: search dialog contrast could not be evaluated: {error}")
    for message in search_contrasts.get("errors", []):
        expect(False, f"docs css: search dialog contrast: {message}")
    for name, ratio in search_contrasts.get("results", {}).items():
        expect(ratio >= 4.5 - 1e-9, f"docs css: search dialog {name} contrast is {ratio:.2f}:1; expected at least 4.5:1")
    _check_docs_search_contrast_self_tests()
    catalog_placeholder: dict[str, object] = {}
    try:
        catalog_placeholder = _evaluate_catalog_placeholder_contrast(docs_css, base_css)
    except (KeyError, ValueError) as error:
        expect(False, f"docs css: catalog placeholder contrast could not be evaluated: {error}")
    for message in catalog_placeholder.get("errors", []):
        expect(False, f"docs css: catalog placeholder contrast: {message}")
    for background_name in ("ink", "ink-soft"):
        ratio = catalog_placeholder.get("results", {}).get(background_name)
        if expect(ratio is not None, f"docs css: catalog placeholder contrast on {background_name} missing"):
            expect(ratio >= 4.5 - 1e-9, f"docs css: catalog placeholder contrast on {background_name} is {ratio:.2f}:1; expected at least 4.5:1")
    _check_catalog_placeholder_contrast_self_tests()
    _check_catalog_search_blob_self_tests()
    expect(re.search(r"\.prose\s+\.module-meta\s+a\[aria-disabled=\"true\"\]\s*\{[^}]*cursor:\s*not-allowed", docs_css) is not None and re.search(r"\.prose\s+\.module-meta\s+a\[aria-disabled=\"true\"\][^{]*\{[^}]*text-decoration-style:\s*dotted", docs_css) is not None, "docs css: disabled inline catalog group links must use non-actionable dotted styling")
    for hidden in ("docs/reference/readme.html", "docs/packaging-linux.html", "docs/packaging-windows.html", "docs/release-guide.html", "docs/compiler.html", "docs/testing.html", "docs/shaders.html"):
        expect(not (SITE / hidden).exists(), f"docs: hidden internal page still generated: {hidden}")
    for rel in REQUIRED_DOCS_PAGES:
        if not expect(rel in scanned, f"docs: missing page {rel}"):
            continue
        page = scanned[rel]
        raw = page["raw"]
        depth_prefix = "../" * (len(rel.split("/")) - 1)
        expect('data-page="docs"' in raw, f"{rel}: missing data-page=docs")
        expect('data-theme=' not in raw, f"{rel}: docs must be fixed dark without data-theme")
        expect('<meta name="theme-color" content="#0e0e11">' in raw, f"{rel}: fixed ink theme-color missing")
        expect(f'data-root="{depth_prefix}"' in raw, f"{rel}: data-root should be {depth_prefix!r}")
        expect(f'data-nife-version="{version}"' in raw, f"{rel}: data-nife-version does not match {version}")
        expect(f'<meta name="nife-version" content="{version}">' in raw, f"{rel}: nife-version meta missing")
        expect('data-nav-breakpoint="1041"' in raw, f"{rel}: nav breakpoint must be 1041")
        expect(raw.count("data-nav-inert") >= 6, f"{rel}: background inert markers missing")
        expect("<main id=\"main-content\"" in raw, f"{rel}: main landmark missing")
        expect('class="docs-sidebar"' in raw, f"{rel}: docs sidebar missing")
        expect('class="breadcrumbs"' in raw, f"{rel}: breadcrumbs missing")
        expect('class="page-head"' in raw, f"{rel}: page head missing")
        expect('class="prose"' in raw, f"{rel}: prose article missing")
        expect('id="search-dialog"' in raw, f"{rel}: search dialog missing")
        expect('data-search-open' in raw, f"{rel}: search trigger missing")
        expect('role="combobox"' in raw and 'aria-controls="search-results"' in raw and 'aria-autocomplete="list"' in raw, f"{rel}: search combobox ARIA missing")
        expect('role="listbox"' in raw and 'aria-label="Search results"' in raw, f"{rel}: search listbox ARIA missing")
        expect('data-search-empty' in raw, f"{rel}: search empty-state element missing")
        expect(f'href="{depth_prefix}download.html"' in raw and f'href="{depth_prefix}libraries.html"' in raw, f"{rel}: docs header links to split pages missing")
        expect(f'href="{depth_prefix}manager.html"' in raw, f"{rel}: docs header/sidebar link to the Installation Manager page missing")
        expect("https://github.com/DauphinDM/nife-installation-manager/releases/latest" not in raw, f"{rel}: docs must link the local manager page, not the GitHub release page")
        expect('class="brand-logo"' in raw and "assets/img/nife-logo-dark.png" in raw, f"{rel}: real Nife logo missing")
        expect('class="docs-menu-mark"' in raw and f'src="{depth_prefix}assets/favicon.png"' in raw, f"{rel}: docs mobile toggle must show the Nife icon")
        expect('class="docs-menu-label"' not in raw, f"{rel}: docs mobile toggle must not contain the Docs word")
        docs_toggle_tag = re.search(r'<button class="icon-btn docs-menu-toggle[^>]*>[\s\S]*?</button>', raw)
        expect(docs_toggle_tag is not None and ">Docs<" not in docs_toggle_tag.group(0), f"{rel}: docs toggle must contain only the Nife icon")
        docs_title_tag = re.search(r'<a class="docs-header-title"[^>]*>[\s\S]*?</a>', raw)
        expect(docs_title_tag is not None and ">Docs<" in docs_title_tag.group(0), f"{rel}: Docs title must remain beside the toggle")
        expect('class="docs-title-version"' not in raw and 'class="sidebar-version"' not in raw, f"{rel}: docs menu version number must be removed")
        header_section = re.search(r'<header class="site-header docs-header">[\s\S]*?</header>', raw)
        expect(header_section is not None and f"v{version}" not in header_section.group(0), f"{rel}: docs menu bar must not show the version number")
        expect('rel="icon" href="' in raw and "assets/favicon.png" in raw and "assets/favicon.svg" not in raw, f"{rel}: real-logo favicon PNG missing")
        expect("data-nav-toggle" in raw and 'data-label-close="Close documentation navigation"' in raw, f"{rel}: mobile nav toggle labels missing")
        expect("data-back-to-top" not in raw and "toc-top" not in raw, f"{rel}: back-to-top control remains")
        for attrs in page["anchors"]:
            href = attrs.get("href", "")
            if "/releases/download/" not in href:
                continue
            expect("download" in attrs, f"{rel}: direct download link missing download attribute: {href}")
            expect(attrs.get("target") != "_blank", f"{rel}: direct download link must stay in the current page: {href}")
        expect("data-theme-toggle" not in raw and "assets/js/theme.js" not in raw and "theme-toggle" not in raw, f"{rel}: docs theme toggle or theme.js remains")
        expect("class=\"eyebrow" not in raw and "class=\"source-badge" not in raw, f"{rel}: legacy eyebrow or source badge remains")
        for legacy in ("class=\"badge", "class=\"doc-stats", "class=\"doc-stat", "class=\"doc-card", "class=\"catalog-chip", "class=\"catalog-chips", "class=\"module-grid", "class=\"module-card", "i-sun", "i-moon", "theme-icon-sun", "theme-icon-moon"):
            expect(legacy not in raw, f"{rel}: legacy docs markup remains: {legacy}")
        expect("assets/js/syntax.js" in raw and "assets/js/site.js" in raw and "assets/js/docs.js" in raw and "assets/js/transitions.js" in raw, f"{rel}: missing local JS")
        expect("assets/js/transitions.js?v=" in raw, f"{rel}: versioned page transition script missing")
        expect("assets/css/base.css" in raw and "assets/css/docs.css" in raw and "assets/css/transitions.css" in raw, f"{rel}: missing local CSS")
        expect("assets/css/transitions.css?v=" in raw, f"{rel}: versioned page transition stylesheet missing")
        expect("assets/css/docs.css?v=" in raw and "assets/css/base.css?v=" in raw, f"{rel}: versioned docs stylesheets missing")
        home_link_tag = re.search(r'<a class="docs-home-link" href="([^"]+)" aria-label="Back to Nife home"[^>]*>[\s\S]*?</a>', raw)
        expect(home_link_tag is not None and home_link_tag.group(1) == f"{depth_prefix}index.html", f"{rel}: docs header must include a home glyph link back to the Nife home page")
        if home_link_tag is not None:
            home_link_html = home_link_tag.group(0)
            expect('#i-home' in home_link_html and home_link_html.count("<svg") == 1, f"{rel}: docs home glyph must render the house icon")
            expect(">Home<" not in home_link_html and "<span" not in home_link_html, f"{rel}: docs home glyph must be icon-only with no text label")
        if header_section is not None:
            header_html = header_section.group(0)
            search_pos = header_html.find('class="docs-search-trigger"')
            home_pos = header_html.find('class="docs-home-link"')
            expect(search_pos != -1 and home_pos > search_pos, f"{rel}: docs home glyph must sit to the right of the search trigger")
        expect("assets/fonts/familjen-grotesk/font.css" in raw and "assets/fonts/ibm-plex-mono/font.css" in raw, f"{rel}: missing local font CSS links")
        expect("{}" not in raw and "{{" not in raw, f"{rel}: unresolved template placeholder")
        expect(not re.search(r"\bTODO\b|\bTBD\b|Lorem ipsum", raw), f"{rel}: placeholder marker found")
        expect(len(re.findall(r'class="toc-link ', raw)) >= 2, f"{rel}: in-page TOC missing or empty")
        expect(raw.count('class="nav-num"') == len(HOME_DOC_INDEX_HREFS), f"{rel}: expected {len(HOME_DOC_INDEX_HREFS)} numbered sidebar pages, found {raw.count('class=\"nav-num\"')}")
        if rel == "docs/index.html":
            expect('class="heading-num"' not in raw, f"{rel}: docs home headings must stay unnumbered")
        else:
            expect('class="heading-num"' in raw, f"{rel}: numbered section headings missing")
        expect('class="page-nav"' in raw, f"{rel}: previous/next navigation missing")
        expect('aria-current="page"' in raw and 'class="is-active" aria-current="page"' in raw, f"{rel}: active sidebar state missing")
        expect(re.search(r"<h1>[^<].*?</h1>", raw) is not None, f"{rel}: page h1 missing")
        body = article_text(raw)
        expect(len(body) >= 300, f"{rel}: article content too short ({len(body)} chars)")
        expect(not re.search(r"\[[^\]\n]{1,160}\]:\s*https?://", body), f"{rel}: visible unconsumed Markdown reference definition")
        expect(not re.search(r"\]\([^)\s]+\)", body), f"{rel}: visible unconsumed Markdown link syntax")
        if rel == "docs/index.html":
            expect('rel="next"' in raw and 'rel="prev"' not in raw, f"{rel}: home prev/next links wrong")
            for token in ('class="docs-home"', 'class="docs-home-lead"', 'class="docs-home-meta"', 'class="doc-index"', 'class="doc-index-row"', 'class="doc-index-num"'):
                expect(token in raw, f"{rel}: editorial docs-home markup missing: {token}")
            expect('class="source-list"' not in raw and 'class="source-repo"' not in raw, f"{rel}: contributor-facing source list must be hidden")
            expect(raw.count('class="doc-index-row"') == 15, f"{rel}: expected 15 doc-index rows, found {raw.count('class="doc-index-row"')}")
            row_hrefs = set(re.findall(r'<a class="doc-index-row" href="([^"]+)"', raw))
            expected_row_hrefs = {depth_prefix + target for target in HOME_DOC_INDEX_HREFS}
            expect(row_hrefs == expected_row_hrefs, f"{rel}: doc-index row links mismatch: missing {sorted(expected_row_hrefs - row_hrefs)}, extra {sorted(row_hrefs - expected_row_hrefs)}")
            expect('class="callout' not in raw and 'doc-stats' not in raw and 'doc-card' not in raw, f"{rel}: legacy callout/stat/card markup remains")
            expect('id="start-here"' in raw and 'id="go-deeper"' in raw, f"{rel}: home section anchors missing")
            home_hrefs = {value for tag, attr, value in page["links"] if tag == "a" and attr == "href"}
            for target in LANDING_DOC_LINKS + ["docs/reference/catalog.html", "docs/language/built-ins.html", "docs/language/rules.html", "docs/reference/abi.html", "docs/reference/limits.html"]:
                expect(depth_prefix + target in home_hrefs, f"{rel}: docs link missing {target}")
            expect("modules in" in raw and "11" in raw and "Linux ELF64" in raw and "Windows PE32+" in raw, f"{rel}: docs-home facts missing")
        elif rel == "docs/reference/catalog.html":
            for token in ('class="catalog-intro"', 'class="catalog-jump"', 'class="catalog-jump-link"', 'class="module-list"', 'class="module-entry"', 'class="module-using"', 'data-module-card', 'data-catalog-group', 'data-catalog-search', 'data-catalog-status', 'data-catalog-empty'):
                expect(token in raw, f"{rel}: catalog hook or editorial markup missing: {token}")
            for legacy in ('class="catalog-chip', 'class="catalog-chips', 'class="module-grid', 'class="module-card', 'class="badge', 'class="callout'):
                expect(legacy not in raw, f"{rel}: legacy catalog markup remains: {legacy}")
            expect(raw.count("data-module-card") == 48, f"{rel}: expected 48 module entries, found {raw.count('data-module-card')}")
            expect('<span class="catalog-group-count">1 modules</span>' not in raw, f"{rel}: singular catalog group count must say '1 module'")
            catalog_cards = _catalog_card_records(raw)
            expect(len(catalog_cards) == 48, f"{rel}: expected 48 catalog data-search cards, found {len(catalog_cards)}")
            catalog_search_problems = _catalog_search_blob_problems(catalog_cards)
            expect(not catalog_search_problems, f"{rel}: catalog data-search invalid: " + "; ".join(catalog_search_problems))
        elif rel == "docs/performance.html":
            expect('class="fact-list"' in raw and 'class="fact-row"' in raw, f"{rel}: editorial fact-list missing")
            expect('doc-stats' not in raw and 'doc-stat' not in raw, f"{rel}: legacy stat strip remains")
        elif rel == "docs/changelog.html":
            expect('rel="prev"' in raw and 'rel="next"' not in raw, f"{rel}: last page prev/next links wrong")
        else:
            expect('rel="prev"' in raw and 'rel="next"' in raw, f"{rel}: prev/next links missing")
        expect('id="sources"' not in raw if rel == "docs/index.html" else True, f"{rel}: contributor sources anchor must be absent on docs home")


def check_nav_focus_contract() -> None:
    docs_css_path = SITE / "assets" / "css" / "docs.css"
    docs_css = docs_css_path.read_text(encoding="utf-8") if docs_css_path.is_file() else ""
    site_js_path = SITE / "assets" / "js" / "site.js"
    site_js = site_js_path.read_text(encoding="utf-8") if site_js_path.is_file() else ""
    docs_css_rules = re.sub(r"/\*[\s\S]*?\*/", "", docs_css)

    sidebar_rules = re.findall(r"\.docs-sidebar\s*\{([^{}]*)\}", docs_css_rules)
    expect(
        any(re.search(r"^[ \t]*visibility:\s*hidden\s*;", rule, re.M) is not None for rule in sidebar_rules),
        "nav focus: docs sidebar must stay visibility hidden while closed",
    )
    open_sidebar = re.search(r"body\.nav-open\s+\.docs-sidebar\s*\{([^{}]*)\}", docs_css_rules)
    expect(
        open_sidebar is not None and re.search(r"^[ \t]*visibility:\s*visible\s*;", open_sidebar.group(1), re.M) is not None,
        "nav focus: body.nav-open must show the docs sidebar",
    )

    reduced_blocks = re.findall(r"@media\s*\(\s*prefers-reduced-motion\s*:\s*reduce\s*\)\s*\{([\s\S]*?)\n\}", docs_css_rules)
    expect(bool(reduced_blocks), "nav focus: docs reduced-motion block missing")
    immediate_selectors = []
    for block in reduced_blocks:
        for selectors, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
            if re.search(r"transition\s*:\s*none\s*!important\s*;", declarations):
                immediate_selectors.append(" ".join(selectors.split()))
    immediate_selector_text = ", ".join(immediate_selectors)
    expect(
        re.search(r"(?:^|,\s*)(?:body\.nav-open\s+)?\.docs-sidebar(?:\s*,|\s*$)", immediate_selector_text) is not None,
        "nav focus: reduced-motion docs sidebar must disable transitions with !important so visibility flips synchronously",
    )
    expect(
        re.search(r"(?:^|,\s*)(?:body\.nav-open\s+)?\.docs-sidebar\s+\*(?:\s*,|\s*$)", immediate_selector_text) is not None,
        "nav focus: reduced-motion docs sidebar descendants must disable transitions so inherited visibility flips synchronously",
    )
    reduced_animation_selectors = []
    for block in reduced_blocks:
        for selectors, declarations in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
            if re.search(r"animation\s*:\s*none\s*!important\s*;", declarations):
                reduced_animation_selectors.extend(" ".join(part.split()) for part in selectors.split(","))
    reduced_animation_text = ", ".join(reduced_animation_selectors)
    expect(
        ".docs-sidebar" in reduced_animation_text and ".docs-sidebar *" in reduced_animation_text and "body.nav-open .nav-backdrop" in reduced_animation_text,
        "nav focus: reduced-motion docs sidebar descendants and backdrop must disable opening animations",
    )

    expect(bool(site_js), "nav focus: assets/js/site.js missing")
    visible_body = js_function_body(site_js, "visibleFocusable")
    initial_body = js_function_body(site_js, "initialNavFocus")
    fallback_body = js_function_body(site_js, "fallbackNavFocus")
    schedule_body = js_function_body(site_js, "scheduleInitialNavFocus")
    set_nav_body = js_function_body(site_js, "setNav")
    clear_retry_body = js_function_body(site_js, "clearRetry")
    expect(bool(visible_body), "nav focus: visibleFocusable function missing")
    expect(bool(initial_body), "nav focus: initialNavFocus function missing")
    expect(bool(fallback_body), "nav focus: fallbackNavFocus function missing")
    expect(bool(schedule_body), "nav focus: scheduleInitialNavFocus function missing")
    expect(bool(set_nav_body), "nav focus: setNav function missing")
    expect(bool(clear_retry_body), "nav focus: clearRetry function missing")
    expect(
        re.search(r"getComputedStyle\(\s*element\s*\)\.visibility\s*!==\s*\"hidden\"", visible_body) is not None,
        "nav focus: visibleFocusable must reject computed visibility:hidden elements",
    )
    expect(
        re.search(r"closeButton\s*&&\s*drawerElements\.indexOf\(\s*closeButton\s*\)\s*!==\s*-1", initial_body) is not None
        and re.search(r"return\s+drawerElements\[0\]\s*\|\|\s*navToggle\s*;", initial_body) is not None,
        "nav focus: initialNavFocus must prefer the visible close button, then the first visible drawer link, then the toggle",
    )
    expect(
        re.search(r"\bvar\s+generation\s*=\s*navOpenGeneration\s*;", schedule_body) is not None
        and re.search(
            r"if\s*\(\s*generation\s*!==\s*navOpenGeneration\s*\|\|\s*!body\.classList\.contains\(\s*\"nav-open\"\s*\)\s*\)\s*\{\s*return\s*;\s*\}",
            schedule_body,
        ) is not None,
        "nav focus: initial focus retries must guard on the open-state generation token and nav-open state",
    )
    expect(
        "requestAnimationFrame" in schedule_body and "setTimeout" in schedule_body,
        "nav focus: initial focus must retry via animation frame and timeout until the drawer is focusable",
    )
    expect(
        re.search(r"\bvar\s+target\s*=\s*initialNavFocus\(\s*\)\s*;", schedule_body) is not None
        and re.search(r"if\s*\(\s*target\s*&&\s*target\s*!==\s*navToggle\s*\)", schedule_body) is not None
        and re.search(r"\battempts\s*\+=\s*1\b", schedule_body) is not None
        and re.search(r"\battempts\s*<\s*maxAttempts\b", schedule_body) is not None,
        "nav focus: initial focus retries must focus close/first drawer element while visible and bound retries before fallback",
    )
    expect(
        re.search(r"\bvar\s+fallbackTarget\s*=\s*fallbackNavFocus\(\s*\)\s*;", schedule_body) is not None
        and re.search(r"if\s*\(\s*fallbackTarget\s*\)\s*\{\s*focusTarget\(\s*fallbackTarget\s*\)\s*;\s*\}", schedule_body) is not None,
        "nav focus: retry budget exhaustion must use fallbackNavFocus and focus only its safe result",
    )
    expect(
        re.search(r"function\s+attempt\s*\(\s*\)\s*\{\s*clearRetry\(\s*\)\s*;", schedule_body) is not None
        and "cancelAnimationFrame" in clear_retry_body
        and "clearTimeout" in clear_retry_body,
        "nav focus: initial focus attempt and cleanup must cancel pending frame and timeout handles",
    )
    expect(
        re.search(r"\bvar\s+drawerTarget\s*=\s*initialNavFocus\(\s*\)\s*;", fallback_body) is not None
        and re.search(r"if\s*\(\s*drawerTarget\s*&&\s*drawerTarget\s*!==\s*navToggle\s*\)", fallback_body) is not None
        and "navDrawer.getClientRects().length > 0" in fallback_body
        and 'window.getComputedStyle(navDrawer).visibility !== "hidden"' in fallback_body
        and '!navDrawer.hasAttribute("inert")' in fallback_body
        and '!navDrawer.closest("[inert]")' in fallback_body
        and re.search(r'navDrawer\.setAttribute\(\s*"tabindex"\s*,\s*"-1"\s*\)', fallback_body) is not None
        and re.search(r"\bnavDrawerTabindexAdded\s*=\s*true\s*;", fallback_body) is not None,
        "nav focus: fallback must re-check visible drawer targets and make a rendered non-inert drawer container focusable",
    )
    expect(
        "navToggle.getClientRects().length > 0" in fallback_body
        and 'window.getComputedStyle(navToggle).visibility !== "hidden"' in fallback_body
        and '!navToggle.hasAttribute("inert")' in fallback_body
        and '!navToggle.closest("[inert]")' in fallback_body,
        "nav focus: toggle fallback must require a rendered visible non-inert toggle",
    )
    expect(
        "target.focus()" in schedule_body,
        "nav focus: initial focus retry path must invoke focus",
    )
    expect(
        re.search(r"\bnavOpenGeneration\s*\+=\s*1\s*;", set_nav_body) is not None
        and re.search(r"\bscheduleInitialNavFocus\(\s*\)\s*;", set_nav_body) is not None,
        "nav focus: setNav must invalidate stale focus retries and schedule initial focus on open",
    )
    expect(
        re.search(r"if\s*\(\s*navDrawerTabindexAdded\s*&&\s*navDrawer\s*\)\s*\{\s*navDrawer\.removeAttribute\(\s*\"tabindex\"\s*\)\s*;\s*navDrawerTabindexAdded\s*=\s*false\s*;\s*\}", set_nav_body) is not None,
        "nav focus: closing the drawer must remove the fallback tabindex",
    )
    expect(
        re.search(r"event\.key\s*===\s*\"Escape\"[\s\S]*?setNav\(\s*false\s*,\s*true\s*\)", site_js) is not None,
        "nav focus: Escape must close the drawer and restore focus",
    )


def check_copy_feedback(scanned: dict[str, dict]) -> None:
    shell_template = (ROOT / "templates" / "site_shell.html").read_text(encoding="utf-8") if (ROOT / "templates" / "site_shell.html").is_file() else ""
    docs_template = (ROOT / "templates" / "docs_page.html").read_text(encoding="utf-8") if (ROOT / "templates" / "docs_page.html").is_file() else ""
    icons_template = (ROOT / "templates" / "icons.html").read_text(encoding="utf-8") if (ROOT / "templates" / "icons.html").is_file() else ""
    for label, template in (("templates/site_shell.html", shell_template), ("templates/docs_page.html", docs_template)):
        expect(bool(template), f"copy feedback: {label} missing")
        for token in ("data-copy-status", 'role="status"', 'aria-live="polite"', 'aria-atomic="true"', "copy-status", "sr-only"):
            expect(token in template, f"copy feedback: {label} missing {token}")
    expect('id="icon-alert"' in shell_template, "copy feedback: marketing icon sprite missing alert symbol")
    expect('id="i-alert"' in icons_template, "copy feedback: docs icon sprite missing alert symbol")

    base_css = (SITE / "assets" / "css" / "base.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "base.css").is_file() else ""
    landing_css = (SITE / "assets" / "css" / "landing.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "landing.css").is_file() else ""
    docs_css = (SITE / "assets" / "css" / "docs.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "docs.css").is_file() else ""
    for rel, css in (("assets/css/base.css", base_css), ("assets/css/landing.css", landing_css), ("assets/css/docs.css", docs_css)):
        expect(".copy-status" in css, f"copy feedback: {rel} missing polite live region utility")
        expect("prefers-reduced-motion" in css, f"copy feedback: {rel} missing reduced-motion guard")
    expect(".copy-btn.is-copy-error" in base_css, "copy feedback: base.css missing copy error state")
    expect(".copy-btn.is-copy-error .icon-check" in base_css and ".copy-btn.is-copy-error .icon-error" in base_css, "copy feedback: base.css error icon state missing")
    for token in (".copy-btn.is-copy-error", ".specimen-bar .copy-btn.is-copy-error", ".section-lime .copy-btn.is-copy-error", ".download-extra .copy-btn.is-copy-error", "#a3260a"):
        expect(token in landing_css, f"copy feedback: landing.css missing {token}")
    for token in (".prose .code-block .copy-btn.is-copy-error", ".module-using .copy-btn.is-copy-error", ".module-using .copy-btn .copy-label", "#a3260a"):
        expect(token in docs_css, f"copy feedback: docs.css missing {token}")

    landing_js = (SITE / "assets" / "js" / "landing.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "landing.js").is_file() else ""
    site_js = (SITE / "assets" / "js" / "site.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "site.js").is_file() else ""
    for name, js in (("landing.js", landing_js), ("site.js", site_js)):
        expect(bool(js), f"copy feedback: {name} missing")
        for token in ('"[data-copy-status]"', '"is-copied"', '"is-copy-error"', '"aria-label"', '"Copied"', '"Failed"', "execCommand(\"copy\")", "clearTimeout", "getSelection", ".focus("):
            expect(token in js, f"copy feedback: {name} missing {token}")
        expect(not re.search(r"classList\.(?:add|toggle)\(\s*[\"']is-copied", js), f"copy feedback: {name} adds success class directly outside the state mapping")
        expect("data-copy-state" in js, f"copy feedback: {name} missing accessible copy state marker")
        expect(re.search(r"copyOperation\s*\+=\s*1", js) is not None, f"copy feedback: {name} missing page-wide copy operation token increment")
        expect(len(re.findall(r"operationId\s*!==\s*copyOperation", js)) >= 2, f"copy feedback: {name} missing page-wide stale-operation guard")

    for rel in MARKETING_PAGES + REQUIRED_DOCS_PAGES:
        if rel not in scanned:
            continue
        raw = scanned[rel]["raw"]
        status_tags = re.findall(r"<[^>]*data-copy-status[^>]*>", raw)
        expect(len(status_tags) == 1, f"{rel}: expected one copy status live region, found {len(status_tags)}")
        if status_tags:
            status_tag = status_tags[0]
            expect('role="status"' in status_tag and 'aria-live="polite"' in status_tag and 'aria-atomic="true"' in status_tag, f"{rel}: copy status region must expose a polite atomic status role")
            expect("copy-status" in status_tag and "sr-only" in status_tag, f"{rel}: copy status region must be visually hidden")
        buttons = re.findall(r'(<button class="copy-btn"[^>]*data-copy[^>]*>)(.*?)</button>', raw, re.S)
        for open_tag, inner in buttons:
            expect('aria-label="Copy ' in open_tag, f"{rel}: copy button missing accessible Copy label")
            expect("icon-copy" in inner and "icon-check" in inner and "icon-error" in inner, f"{rel}: copy button missing copy/check/error icon states")
            expect("copy-label" in inner and ">Copy<" in inner, f"{rel}: copy button missing copy-label markup")
            alert_ref = "#i-alert" if rel in REQUIRED_DOCS_PAGES else "#icon-alert"
            expect(alert_ref in inner, f"{rel}: copy error icon does not reference {alert_ref}")
        if rel in MARKETING_PAGES and rel != "manager.html":
            expect(len(buttons) >= 1, f"{rel}: no copy buttons found")
        if rel == "docs/reference/catalog.html":
            expect(len(re.findall(r'<div class="module-using">', raw)) == 48, f"{rel}: expected 48 module-using rows")
            expect(raw.count('aria-label="Copy using ') == 48, f"{rel}: expected 48 module-using accessible labels")
            for block in re.findall(r'<div class="module-using">.*?</div>', raw, re.S):
                expect('aria-label="Copy using ' in block and "copy-label" in block and "icon-error" in block, f"{rel}: module-using copy button missing accessible label or error icon")


def _search_retry_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    if "website/site" in js:
        problems.append("search failure guidance must not reference website/site")

    load_index = js_function_body(js, "loadIndex")
    if not load_index:
        problems.append("loadIndex function missing")
    else:
        if "search-index.json" not in load_index or "fetch(" not in load_index:
            problems.append("loadIndex must fetch assets/search-index.json")
        ok_check = re.search(r"if\s*\(\s*!\s*response\.ok\s*\)", load_index)
        json_parse = re.search(r"response\.json\s*\(\s*\)", load_index)
        if ok_check is None or json_parse is None or ok_check.start() >= json_parse.start():
            problems.append("loadIndex must reject non-ok responses before parsing JSON")
        if "Array.isArray(data)" not in load_index:
            problems.append("loadIndex must reject non-array search index data")
        reset_body = js_function_body(js, "resetIndexRequest")
        if reset_body:
            if re.search(r"\bindexPromise\s*===\s*request\b", reset_body) is None or re.search(r"\bindexPromise\s*=\s*null\b", reset_body) is None:
                problems.append("resetIndexRequest must clear only the matching indexPromise")
        error_handlers = list(re.finditer(r"function\s*\(\s*error\s*\)", load_index))
        reject_tail = load_index[error_handlers[-1].start():] if error_handlers else ""
        if not reject_tail:
            problems.append("loadIndex must handle fetch/JSON rejection")
        else:
            if reset_body:
                clears_promise = re.search(r"resetIndexRequest\s*\(\s*request\s*\)", reject_tail) is not None
            else:
                clears_promise = re.search(r"\bindexPromise\s*=\s*null\b", reject_tail) is not None
            if not clears_promise:
                problems.append("loadIndex rejection must clear indexPromise")
            if re.search(r"\bindexData\s*=\s*null\b", reject_tail) is None:
                problems.append("loadIndex rejection must clear stale indexData")
            if re.search(r"\bthrow\s+error\b", reject_tail) is None:
                problems.append("loadIndex rejection must propagate the failure")

    message_body = js_function_body(js, "indexUnavailableMessage")
    if not message_body:
        problems.append("indexUnavailableMessage function missing")
    else:
        file_branch = re.search(
            r'if\s*\(\s*window\.location\.protocol\s*===\s*"file:"\s*\)\s*\{\s*return\s+"([^"]*)"\s*;\s*\}',
            message_body,
        )
        if file_branch is None:
            problems.append("indexUnavailableMessage must branch on location.protocol file:")
        else:
            file_message = file_branch.group(1)
            if "python3 -m http.server -d site 8000" not in file_message:
                problems.append("file: failure guidance must include python3 -m http.server -d site 8000")
            if "website/site" in file_message:
                problems.append("file: failure guidance must not use website/site")
        http_branch = re.search(r'\}\s*return\s+"([^"]*)"\s*;', message_body)
        if http_branch is None:
            problems.append("indexUnavailableMessage must provide HTTP failure guidance")
        else:
            http_message = http_branch.group(1)
            lowered = http_message.lower()
            if any(token in lowered for token in ("serve", "http.server", "python3", "website/site")):
                problems.append("HTTP failure guidance must not tell users to serve the site over HTTP")
            if "try again" not in lowered and "retry" not in lowered:
                problems.append("HTTP failure guidance must invite a retry")
            if "could not load" not in lowered and "unavailable" not in lowered:
                problems.append("HTTP failure guidance must state the search index could not load")

    show_failure = js_function_body(js, "showIndexFailure")
    if not show_failure:
        problems.append("showIndexFailure function missing")
    else:
        if re.search(r"searchStatus\.textContent\s*=\s*indexUnavailableMessage\s*\(\s*\)\s*;", show_failure) is None:
            problems.append("showIndexFailure must set status with textContent from indexUnavailableMessage")
        if "searchStatus.innerHTML" in js:
            problems.append("search status must not use innerHTML")
        clear_checks = (
            (r"\bresultEntries\s*=\s*\[\s*\]", "clear resultEntries"),
            (r'searchResults\.innerHTML\s*=\s*""', "clear rendered results"),
            (r"searchResults\.scrollTop\s*=\s*0", "reset results scroll"),
            (r'searchInput\.removeAttribute\s*\(\s*"aria-activedescendant"\s*\)', "clear aria-activedescendant"),
            (r'searchInput\.setAttribute\s*\(\s*"aria-expanded"\s*,\s*"false"\s*\)', "collapse aria-expanded"),
            (r"searchEmpty\.hidden\s*=\s*true", "hide no-match message"),
            (r"\bselectedIndex\s*=\s*-1", "clear selection"),
        )
        for pattern, label in clear_checks:
            if re.search(pattern, show_failure) is None:
                problems.append(f"showIndexFailure must {label}")

    run_search = js_function_body(js, "runSearch")
    if not run_search:
        problems.append("runSearch function missing")
    else:
        if "loadIndex()" not in run_search:
            problems.append("runSearch must call loadIndex so typing retries")
        if run_search.count("tokenId !== searchToken") < 2:
            problems.append("runSearch must ignore stale success and failure callbacks")
        if re.search(
            r"function\s*\(\s*\)\s*\{\s*if\s*\(\s*tokenId\s*!==\s*searchToken\s*\)\s*\{\s*return\s*;\s*\}\s*showIndexFailure\s*\(\s*\)\s*;\s*\}",
            run_search,
        ) is None:
            problems.append("runSearch failure must be token-guarded and call showIndexFailure")
        if re.search(r"renderResults\s*\(\s*top\s*,\s*query\s*,\s*tokens\s*\)", run_search) is None:
            problems.append("runSearch success must render results for the current query")
        if '"Searching…"' not in run_search:
            problems.append("runSearch must show loading status while searching")

    open_search = js_function_body(js, "openSearch")
    if not open_search:
        problems.append("openSearch function missing")
    else:
        if "loadIndex()" not in open_search:
            problems.append("openSearch must load the index on open/reopen")
        if 'searchStatus.textContent = "Loading search index…";' not in open_search:
            problems.append("openSearch must show loading status while retrying")
        if "showIndexFailure()" not in open_search:
            problems.append("openSearch failure must call showIndexFailure")
        if "updateIndexPageCount(entries)" not in open_search:
            problems.append("openSearch success must restore the docs page summary")
        if open_search.count("openToken !== searchToken") < 2:
            problems.append("openSearch status handlers must ignore stale retries")

    submit_match = re.search(r'searchForm\.addEventListener\(\s*"submit"\s*,\s*function\s*\([^)]*\)\s*\{', js)
    submit_body = _js_brace_body(js, submit_match.end() - 1) if submit_match else ""
    if not submit_body:
        problems.append("search form submit handler missing")
    else:
        if "event.preventDefault()" not in submit_body:
            problems.append("search form submit must prevent default")
        if "navigateTo(target)" not in submit_body:
            problems.append("search form submit must keep Enter navigation")
        if "runSearch(searchInput.value)" not in submit_body:
            problems.append("search form submit must retry the current query when there is no result")
        if "openSearch()" not in submit_body:
            problems.append("search form submit must retry an empty failed search")
    return problems


def _check_search_retry_self_tests(js: str) -> None:
    problems = _search_retry_contract_problems(js)
    expect(not problems, "search self-test: committed docs.js must satisfy retry contract: " + "; ".join(problems))
    cached_rejection = re.sub(r"resetIndexRequest\(request\);\s*(?=indexData = null;)", "", js, count=1)
    no_ok_check = js.replace("if (!response.ok)", "if (false)", 1)
    wrong_path = js.replace("python3 -m http.server -d site 8000", "python3 -m http.server -d website/site 8000", 1)
    misleading_http = js.replace(
        "Could not load the search index. Try again.",
        "Search index unavailable. Serve the site over HTTP and try again.",
        1,
    )
    missing_enter = js.replace(
        "      if (searchInput.value.trim()) {\n        runSearch(searchInput.value);\n      } else if (!indexData) {\n        openSearch();\n      }",
        "      if (searchInput.value.trim()) {\n        return;\n      } else if (!indexData) {\n        openSearch();\n      }",
        1,
    )
    missing_loading = js.replace(
        'searchStatus.textContent = "Loading search index…";',
        'searchStatus.textContent = "Type to search every docs page - titles, headings and full text.";',
        1,
    )
    mutations = [
        ("cached rejected promise", cached_rejection, "clear indexPromise"),
        ("missing non-ok check", no_ok_check, "reject non-ok responses before parsing JSON"),
        ("wrong file guidance path", wrong_path, "python3 -m http.server -d site 8000"),
        ("misleading HTTP guidance", misleading_http, "must not tell users to serve the site over HTTP"),
        ("missing Enter retry", missing_enter, "retry the current query"),
        ("missing reopen loading status", missing_loading, "loading status"),
    ]
    for label, mutated, expected in mutations:
        expect(mutated != js, f"search self-test: {label} mutation must apply")
        if mutated == js:
            continue
        mutated_problems = _search_retry_contract_problems(mutated)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"search self-test: {label} mutation must fail retry contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def _search_drawer_close_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    open_search = js_function_body(js, "openSearch")
    if not open_search:
        problems.append("openSearch function missing")
    else:
        close_call = re.search(r"\bcloseOpenDrawer\s*\(\s*\)\s*;", open_search)
        show_modal = re.search(r"\bshowModal\s*\(\s*\)", open_search)
        if close_call is None:
            problems.append("openSearch must close an open docs drawer before showing the dialog")
        elif show_modal is None:
            problems.append("openSearch must still call showModal")
        elif close_call.start() > show_modal.start():
            problems.append("openSearch must call closeOpenDrawer() before showModal()")
        still_open_guard = re.search(
            r"if\s*\(\s*document\.body\.classList\.contains\(\s*\"nav-open\"\s*\)\s*\)\s*\{\s*(?:unlockPageScroll\(\)\s*;\s*)?return\s*;\s*\}",
            open_search,
        )
        if still_open_guard is None:
            problems.append("openSearch must return instead of stacking the dialog if the drawer is still open")
        elif show_modal is not None and still_open_guard.start() > show_modal.start():
            problems.append("openSearch must check the drawer state before showModal()")
    close_drawer = js_function_body(js, "closeOpenDrawer")
    if not close_drawer:
        problems.append("closeOpenDrawer function missing")
    else:
        if re.search(r"document\.body\.classList\.contains\(\s*\"nav-open\"\s*\)", close_drawer) is None:
            problems.append("closeOpenDrawer must only act while the docs drawer is open")
        if re.search(r"querySelectorAll\(\s*\"\[data-nav-close\]\"\s*\)", close_drawer) is None:
            problems.append("closeOpenDrawer must use the existing [data-nav-close] controls")
        if (
            re.search(r"getClientRects\(\)\.length\s*>\s*0", close_drawer) is None
            or re.search(r"getComputedStyle\([^)]*\)\.visibility\s*!==\s*\"hidden\"", close_drawer) is None
        ):
            problems.append("closeOpenDrawer must trigger only a rendered, visible close control")
        if re.search(r"\.click\(\s*\)", close_drawer) is None:
            problems.append("closeOpenDrawer must click the visible close control so the site drawer close path handles state and focus")
        if re.search(r"classList\.(?:remove|toggle)\(\s*\"nav-open\"", close_drawer) is not None:
            problems.append("closeOpenDrawer must not strip nav-open directly instead of using the site close path")
        if re.search(r"\bsetNav\s*\(|\.inert\s*=|setAttribute\(\s*\"inert\"|\.hidden\s*=", close_drawer) is not None:
            problems.append("closeOpenDrawer must delegate drawer state cleanup to the site close path")
    return problems


def _check_search_drawer_close_self_tests(js: str) -> None:
    problems = _search_drawer_close_contract_problems(js)
    expect(not problems, "search self-test: committed docs.js must satisfy drawer-close contract: " + "; ".join(problems))
    guard = re.search(
        r"\n[ \t]*closeOpenDrawer\(\);\s*\n[ \t]*if\s*\(\s*document\.body\.classList\.contains\(\s*\"nav-open\"\s*\)\s*\)\s*\{\s*(?:unlockPageScroll\(\)\s*;\s*)?return\s*;\s*\}\s*\n",
        js,
    )
    expect(guard is not None, "search self-test: openSearch drawer guard must be present to mutate")
    if guard is not None:
        mutated = js[:guard.start()] + "\n" + js[guard.end():]
        expect(mutated != js, "search self-test: removing openSearch drawer guard mutation must apply")
        mutated_problems = _search_drawer_close_contract_problems(mutated)
        expect(
            any("close an open docs drawer before showing the dialog" in problem for problem in mutated_problems),
            "search self-test: removing openSearch drawer guard must fail drawer-close contract (got: "
            + ("; ".join(mutated_problems) or "none")
            + ")",
        )


def _search_scroll_lock_contract_problems(js: str, css: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    if not css:
        problems.append("docs.css is missing")
    else:
        clean_css = re.sub(r"/\*[\s\S]*?\*/", "", css)
        shared_rule = re.search(r"body\.nav-open\s*,\s*body\.search-open\s*\{([^{}]*)\}", clean_css)
        if shared_rule is None:
            problems.append("docs css: shared nav-open/search-open scroll lock rule missing")
        else:
            shared = shared_rule.group(1)
            if re.search(r"^[ \t]*overflow-anchor:\s*none\s*;", shared, re.M) is None:
                problems.append("docs css: shared scroll locks must disable scroll anchoring")
            if re.search(r"^[ \t]*padding-right:\s*var\(\s*--scroll-lock-compensation\s*,\s*0px\s*\)\s*;", shared, re.M) is None:
                problems.append("docs css: shared scroll locks must compensate scrollbar width with --scroll-lock-compensation")
        search_blocks = re.findall(r"body\.search-open\s*\{([^{}]*)\}", clean_css)
        search_decls = "\n".join(search_blocks)
        if re.search(r"^[ \t]*overflow:\s*hidden\s*;", search_decls, re.M) is None:
            problems.append("docs css: body.search-open must set overflow: hidden")
        if re.search(r"^[ \t]*overflow-anchor:\s*none\s*;", search_decls, re.M) is None:
            problems.append("docs css: body.search-open must keep scroll anchoring disabled")
        if re.search(r"^[ \t]*padding-right:\s*var\(\s*--scroll-lock-compensation\s*,\s*0px\s*\)\s*;", search_decls, re.M) is None:
            problems.append("docs css: body.search-open must keep scrollbar compensation")
        header_rule = re.search(r"body\.nav-open\s+\.site-header\s*,\s*body\.search-open\s+\.site-header\s*\{([^{}]*)\}", clean_css)
        if header_rule is None:
            problems.append("docs css: shared fixed-header scrollbar compensation rule missing")
        else:
            header_css = header_rule.group(1)
            if re.search(r"^[ \t]*width:\s*min\([^;]*--scroll-lock-compensation", header_css, re.M) is None:
                problems.append("docs css: fixed header width must compensate scrollbar width")
            if re.search(r"^[ \t]*transform:\s*translateX\([^;]*--scroll-lock-compensation", header_css, re.M) is None:
                problems.append("docs css: fixed header center must compensate scrollbar width")
        mobile_header = re.search(r"@media\s*\(\s*max-width:\s*760px\s*\)\s*\{([\s\S]*?)\n\}", clean_css)
        if (
            mobile_header is None
            or re.search(r"body\.nav-open\s+\.site-header\s*,\s*body\.search-open\s+\.site-header", mobile_header.group(1)) is None
            or re.search(r"calc\([^;]*24px[^;]*--scroll-lock-compensation", mobile_header.group(1)) is None
        ):
            problems.append("docs css: mobile fixed-header compensation must preserve its 24px inset")
        if re.search(r"@media\s*\(\s*prefers-reduced-motion:\s*reduce\s*\)\s*\{\s*body\s*,", clean_css) is None:
            problems.append("docs css: reduced-motion rules must disable body transitions for the scroll lock")

    scrollbar = js_function_body(js, "pageScrollbarWidth")
    if not scrollbar:
        problems.append("pageScrollbarWidth function missing")
    else:
        if re.search(r"window\.innerWidth\s*-\s*root\.clientWidth", scrollbar) is None:
            problems.append("pageScrollbarWidth must measure window.innerWidth - root.clientWidth")
        if "root.scrollHeight <= window.innerHeight" not in scrollbar:
            problems.append("pageScrollbarWidth must skip compensation for non-scrollable pages")
        if re.search(r"document\.createElement\(\s*\"div\"\s*\)", scrollbar) is None or re.search(r"probe\.offsetWidth\s*-\s*probe\.clientWidth", scrollbar) is None:
            problems.append("pageScrollbarWidth must probe scrollbar thickness while a drawer hides the page scrollbar")
    lock = js_function_body(js, "lockPageScroll")
    if not lock:
        problems.append("lockPageScroll function missing")
    else:
        if re.search(r"if\s*\(\s*searchScrollLocked\s*\)\s*\{\s*return\s*;\s*\}", lock) is None:
            problems.append("lockPageScroll must be guarded so repeated opens keep one lock state")
        if "pageScrollbarWidth()" not in lock:
            problems.append("lockPageScroll must measure page scrollbar width")
        if re.search(r"style\.setProperty\(\s*\"--scroll-lock-compensation\"", lock) is None:
            problems.append("lockPageScroll must publish --scroll-lock-compensation")
        if re.search(r"classList\.add\(\s*\"search-open\"\s*\)", lock) is None:
            problems.append("lockPageScroll must add body.search-open")
        if re.search(r"scrollTo|scrollIntoView|\.focus\s*\(|style\.overflow", lock):
            problems.append("lockPageScroll must not scroll, focus or set inline overflow")
    unlock = js_function_body(js, "unlockPageScroll")
    if not unlock:
        problems.append("unlockPageScroll function missing")
    else:
        if re.search(r"if\s*\(\s*!\s*searchScrollLocked\s*\)\s*\{\s*return\s*;\s*\}", unlock) is None:
            problems.append("unlockPageScroll must be idempotent for repeated or late close paths")
        if re.search(r"classList\.remove\(\s*\"search-open\"\s*\)", unlock) is None:
            problems.append("unlockPageScroll must remove only body.search-open")
        if re.search(
            r"if\s*\(\s*!\s*document\.body\.classList\.contains\(\s*\"nav-open\"\s*\)\s*\)\s*\{\s*document\.body\.style\.removeProperty\(\s*\"--scroll-lock-compensation\"\s*\)\s*;\s*\}",
            unlock,
        ) is None:
            problems.append("unlockPageScroll must keep the drawer's scroll compensation")
        if re.search(r"classList\.(?:remove|toggle)\(\s*\"nav-open\"", unlock):
            problems.append("unlockPageScroll must not remove drawer nav-open state")
        if re.search(r"style\.overflow|scrollTo|scrollIntoView|\.focus\s*\(", unlock):
            problems.append("unlockPageScroll must not remove body overflow directly, restore scroll or focus")
    drawer_sync = js_function_body(js, "syncDrawerScrollLock")
    if not drawer_sync:
        problems.append("syncDrawerScrollLock function missing")
    else:
        if re.search(r"classList\.contains\(\s*\"nav-open\"\s*\)", drawer_sync) is None or re.search(r"classList\.contains\(\s*\"search-open\"\s*\)", drawer_sync) is None:
            problems.append("syncDrawerScrollLock must track both nav-open and search-open owners")
        if "pageScrollbarWidth()" not in drawer_sync or "--scroll-lock-compensation" not in drawer_sync:
            problems.append("syncDrawerScrollLock must publish the shared --scroll-lock-compensation variable")
        if re.search(r"classList\.(?:remove|toggle)\(\s*\"nav-open\"|style\.overflow|scrollTo|scrollIntoView|\.focus\s*\(", drawer_sync):
            problems.append("syncDrawerScrollLock must not alter drawer state, inline overflow, scroll or focus")
    if re.search(r"new\s+MutationObserver\(\s*syncDrawerScrollLock\s*\)\.observe\(\s*document\.body\s*,\s*\{[^{}]*attributeFilter\s*:\s*\[\s*\"class\"\s*\]", js) is None:
        problems.append("drawer scroll lock must observe body class changes")
    if re.search(r"(?:^|\n)\s*syncDrawerScrollLock\(\)\s*;", js) is None:
        problems.append("drawer scroll lock must sync once on setup")
    focus_input = js_function_body(js, "focusSearchInput")
    if not focus_input:
        problems.append("focusSearchInput function missing")
    else:
        if "dialog.hasAttribute(\"open\")" not in focus_input:
            problems.append("focusSearchInput must skip focus when the dialog closed before the timer")
        if re.search(r"searchInput\.focus\(\s*\{\s*preventScroll:\s*true\s*\}\s*\)", focus_input) is None:
            problems.append("focusSearchInput must focus with preventScroll")
    open_search = js_function_body(js, "openSearch")
    if not open_search:
        problems.append("openSearch function missing")
    else:
        close_call = re.search(r"\bcloseOpenDrawer\(\)\s*;", open_search)
        handoff_lock = re.search(r"if\s*\(\s*drawerOpen\s*\)\s*\{\s*lockPageScroll\(\)\s*;\s*\}", open_search)
        if handoff_lock is None or close_call is None or handoff_lock.start() > close_call.start():
            problems.append("openSearch must lock page scroll before closeOpenDrawer() so the drawer handoff cannot jump")
        cancelled = re.search(
            r"if\s*\(\s*document\.body\.classList\.contains\(\s*\"nav-open\"\s*\)\s*\)\s*\{\s*unlockPageScroll\(\)\s*;\s*return\s*;\s*\}",
            open_search,
        )
        if cancelled is None:
            problems.append("openSearch must unlock a cancelled drawer handoff before returning")
        show_modal = re.search(r"\bshowModal\s*\(\s*\)", open_search)
        fallback_open = re.search(r"setAttribute\(\s*\"open\"\s*,\s*\"\"\s*\)", open_search)
        fallback_guard = re.search(
            r"if\s*\(\s*!\s*dialog\.hasAttribute\(\s*\"open\"\s*\)\s*\)\s*\{\s*searchReturnFocus\s*=\s*document\.activeElement\s*;\s*dialog\.setAttribute\(\s*\"open\"\s*,\s*\"\"\s*\)\s*;\s*\}",
            open_search,
        )
        if fallback_guard is None or len(re.findall(r"\bsearchReturnFocus\s*=", open_search)) != 1:
            problems.append("openSearch fallback must set return focus and open only when the dialog is closed")
        final_locks = [m for m in re.finditer(r"\blockPageScroll\(\)\s*;", open_search) if close_call is not None and m.start() > close_call.start()]
        if not final_locks:
            problems.append("openSearch must lock page scroll after the drawer check")
        else:
            if show_modal is None or final_locks[0].start() > show_modal.start():
                problems.append("openSearch must lock page scroll before showModal()")
            if fallback_open is None or final_locks[0].start() > fallback_open.start():
                problems.append("openSearch must lock page scroll before the fallback open path")
    close_search = js_function_body(js, "closeSearch")
    if not close_search:
        problems.append("closeSearch function missing")
    else:
        unlock_call = re.search(r"\bunlockPageScroll\(\)\s*;", close_search)
        close_call = re.search(r"dialog\.close\(\)|removeAttribute\(\s*\"open\"\s*\)", close_search)
        if unlock_call is None:
            problems.append("closeSearch must unlock page scroll")
        elif close_call is not None and unlock_call.start() < close_call.start():
            problems.append("closeSearch must unlock page scroll after closing the dialog")
        if "searchFocusTimer" not in close_search:
            problems.append("closeSearch must clear any pending search focus timer")
        if re.search(r"searchReturnFocus", close_search) is None or re.search(r"focus\(\s*\{\s*preventScroll:\s*true\s*\}\s*\)", close_search) is None:
            problems.append("closeSearch must restore fallback focus with preventScroll")
        fallback_close = re.search(
            r"else\s*\{\s*dialog\.removeAttribute\(\s*\"open\"\s*\)\s*;\s*searchInput\.value\s*=\s*\"\"\s*;\s*runSearch\(\s*\"\"\s*\)\s*;\s*\}",
            close_search,
        )
        if fallback_close is None:
            problems.append("closeSearch fallback must clear the search query and reset results/status when dialog.close is unavailable")
    navigate = js_function_body(js, "navigateTo")
    if not navigate or re.search(r"\bcloseSearch\(\)\s*;", navigate) is None:
        problems.append("navigateTo must close the search dialog and release the scroll lock")
    close_match = re.search(r'dialog\.addEventListener\(\s*"close"\s*,\s*function\s*\([^)]*\)\s*\{', js)
    close_body = _js_brace_body(js, close_match.end() - 1) if close_match else ""
    if not close_body:
        problems.append("search close event handler missing")
    else:
        if re.search(r"if\s*\(\s*dialog\.open\s*\)\s*\{\s*return\s*;\s*\}", close_body) is None:
            problems.append("search close event must ignore stale close events while the dialog is open again")
        if "unlockPageScroll()" not in close_body:
            problems.append("search close event must release the scroll lock")
    cancel_match = re.search(r'dialog\.addEventListener\(\s*"cancel"\s*,\s*function\s*\([^)]*\)\s*\{', js)
    cancel_body = _js_brace_body(js, cancel_match.end() - 1) if cancel_match else ""
    if not cancel_body:
        problems.append("search cancel event handler missing")
    elif "unlockPageScroll()" not in cancel_body:
        problems.append("search cancel event must release the scroll lock so Escape unlocks immediately")
    key_match = re.search(r'document\.addEventListener\(\s*"keydown"\s*,\s*function\s*\([^)]*\)\s*\{', js)
    key_body = _js_brace_body(js, key_match.end() - 1) if key_match else ""
    if not key_body:
        problems.append("document keydown handler missing")
    elif re.search(
        r'event\.key\s*===\s*"Escape"[\s\S]*?dialog\.hasAttribute\(\s*"open"\s*\)[\s\S]*?typeof dialog\.showModal\s*!==\s*"function"[\s\S]*?\bcloseSearch\(\)\s*;',
        key_body,
    ) is None:
        problems.append("fallback search dialog must close on Escape through closeSearch()")
    return problems


def _check_search_scroll_lock_self_tests(js: str, css: str) -> None:
    problems = _search_scroll_lock_contract_problems(js, css)
    expect(not problems, "search self-test: committed docs.js/css must satisfy scroll-lock contract: " + "; ".join(problems))
    mutations: list[tuple[str, str, str, str]] = []
    open_pre = "      if (drawerOpen) {\n        lockPageScroll();\n      }\n      closeOpenDrawer();"
    open_no_pre = js.replace(open_pre, "      closeOpenDrawer();", 1)
    mutations.append(("missing handoff pre-lock", open_no_pre, css, "openSearch must lock page scroll before closeOpenDrawer()"))
    open_guard = '      if (document.body.classList.contains("nav-open")) {\n        unlockPageScroll();\n        return;\n      }'
    open_no_unlock = js.replace(open_guard, '      if (document.body.classList.contains("nav-open")) {\n        return;\n      }', 1)
    mutations.append(("missing cancelled handoff unlock", open_no_unlock, css, "openSearch must unlock a cancelled drawer handoff"))
    open_lock = '      lockPageScroll();\n      if (typeof dialog.showModal === "function") {'
    open_no_lock = js.replace(open_lock, '      if (typeof dialog.showModal === "function") {', 1)
    mutations.append(("missing openSearch lock", open_no_lock, css, "openSearch must lock page scroll after the drawer check"))
    close_unlock = '      unlockPageScroll();\n      if (searchReturnFocus) {'
    close_no_unlock = js.replace(close_unlock, '      if (searchReturnFocus) {', 1)
    mutations.append(("missing closeSearch unlock", close_no_unlock, css, "closeSearch must unlock page scroll"))
    fallback_reset = '      } else {\n        dialog.removeAttribute("open");\n        searchInput.value = "";\n        runSearch("");\n      }\n'
    fallback_no_reset = '      } else {\n        dialog.removeAttribute("open");\n      }\n'
    mutations.append(("missing fallback search reset", js.replace(fallback_reset, fallback_no_reset, 1), css, "closeSearch fallback must clear the search query and reset results/status"))
    fallback_guard = '      } else if (!dialog.hasAttribute("open")) {\n        searchReturnFocus = document.activeElement;\n        dialog.setAttribute("open", "");\n      }\n'
    fallback_overwrite = '      } else {\n        searchReturnFocus = document.activeElement;\n        dialog.setAttribute("open", "");\n      }\n'
    mutations.append(("fallback reopen overwrites return focus", js.replace(fallback_guard, fallback_overwrite, 1), css, "openSearch fallback must set return focus and open only when the dialog is closed"))
    navigate_old = "      var samePage = samePageNavigationTarget(target);\n      closeSearch();\n      if (samePage) {"
    navigate_new = "      var samePage = samePageNavigationTarget(target);\n      if (samePage) {"
    mutations.append(("missing navigateTo close", js.replace(navigate_old, navigate_new, 1), css, "navigateTo must close the search dialog"))
    unlock_guard = "    function unlockPageScroll() {\n      if (!searchScrollLocked) {\n        return;\n      }\n      searchScrollLocked = false;"
    unlock_no_guard = "    function unlockPageScroll() {\n      searchScrollLocked = false;"
    mutations.append(("missing unlock idempotence", js.replace(unlock_guard, unlock_no_guard, 1), css, "unlockPageScroll must be idempotent"))
    drawer_keep = '      if (!document.body.classList.contains("nav-open")) {\n        document.body.style.removeProperty("--scroll-lock-compensation");\n      }'
    drawer_drop = '      document.body.style.removeProperty("--scroll-lock-compensation");'
    mutations.append(("unlock clears drawer compensation", js.replace(drawer_keep, drawer_drop, 1), css, "unlockPageScroll must keep the drawer's scroll compensation"))
    unlock_remove = '      document.body.classList.remove("search-open");'
    unlock_strip = '      document.body.classList.remove("search-open");\n      document.body.classList.remove("nav-open");'
    mutations.append(("unlock strips drawer nav-open", js.replace(unlock_remove, unlock_strip, 1), css, "unlockPageScroll must not remove drawer nav-open state"))
    close_guard_old = '    dialog.addEventListener("close", function () {\n      if (dialog.open) {\n        return;\n      }\n      unlockPageScroll();'
    close_guard_new = '    dialog.addEventListener("close", function () {\n      unlockPageScroll();'
    mutations.append(("missing stale close guard", js.replace(close_guard_old, close_guard_new, 1), css, "search close event must ignore stale close events"))
    cancel_old = '    dialog.addEventListener("cancel", function () {\n      window.clearTimeout(searchFocusTimer);\n      searchFocusTimer = 0;\n      unlockPageScroll();\n      searchInput.value = "";\n    });'
    cancel_new = '    dialog.addEventListener("cancel", function () {\n      window.clearTimeout(searchFocusTimer);\n      searchFocusTimer = 0;\n      searchInput.value = "";\n    });'
    mutations.append(("missing cancel unlock", js.replace(cancel_old, cancel_new, 1), css, "search cancel event must release the scroll lock"))
    drawer_sync_old = '    function syncDrawerScrollLock() {'
    drawer_sync_new = '    function disabledDrawerSync() {'
    mutations.append(("missing drawer sync function", js.replace(drawer_sync_old, drawer_sync_new, 1), css, "syncDrawerScrollLock function missing"))
    mutation_css_shared = "  overflow-anchor: none;\n  padding-right: var(--scroll-lock-compensation, 0px);\n}\n\nbody.search-open"
    mutation_css_shared_new = "  overflow-anchor: none;\n}\n\nbody.search-open"
    mutations.append(("missing CSS scrollbar compensation", js, css.replace(mutation_css_shared, mutation_css_shared_new, 1), "scrollbar compensation"))
    mutation_css_hidden = "body.search-open {\n  overflow: hidden;\n}"
    mutation_css_hidden_new = "body.search-open {\n  overflow: visible;\n}"
    mutations.append(("CSS lock overflow visible", js, css.replace(mutation_css_hidden, mutation_css_hidden_new, 1), "overflow: hidden"))
    mutation_css_header = "  transform: translateX(calc(-50% - var(--scroll-lock-compensation, 0px) / 2));"
    mutation_css_header_new = "  transform: translateX(-50%);"
    mutations.append(("missing header center compensation", js, css.replace(mutation_css_header, mutation_css_header_new, 1), "fixed header center must compensate"))
    mutation_css_reduced = "@media (prefers-reduced-motion: reduce) {\n  body,\n"
    mutation_css_reduced_new = "@media (prefers-reduced-motion: reduce) {\n"
    mutations.append(("missing reduced-motion body transition reset", js, css.replace(mutation_css_reduced, mutation_css_reduced_new, 1), "reduced-motion rules must disable body transitions"))
    for label, mutated_js, mutated_css, expected in mutations:
        expect(mutated_js != js or mutated_css != css, f"search self-test: {label} mutation must apply")
        if mutated_js == js and mutated_css == css:
            continue
        mutated_problems = _search_scroll_lock_contract_problems(mutated_js, mutated_css)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"search self-test: {label} mutation must fail scroll-lock contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def _search_tab_trap_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    selector_match = re.search(r"var\s+searchTabFocusableSelector\s*=\s*['\"]([^'\"]+)['\"]", js)
    controls_fn = js_function_body(js, "searchFocusableControls")
    if not controls_fn:
        problems.append("searchFocusableControls function missing")
    else:
        if selector_match is None:
            problems.append("searchFocusableControls must define a focusable selector")
        else:
            selector = selector_match.group(1)
            for token in ("a[href]", "button", "input", "select", "textarea", "[tabindex]"):
                if token not in selector:
                    problems.append(f"searchFocusableControls selector must include {token}")
        if re.search(r"dialog\.querySelectorAll\s*\(\s*searchTabFocusableSelector\s*\)", controls_fn) is None:
            problems.append("searchFocusableControls must query the live dialog")
        if re.search(r'matches\(\s*":disabled"\s*\)', controls_fn) is None:
            problems.append("searchFocusableControls must skip disabled controls")
        if "getClientRects" not in controls_fn:
            problems.append("searchFocusableControls must skip unrendered controls")
        if "visibility" not in controls_fn or "hidden" not in controls_fn:
            problems.append("searchFocusableControls must skip hidden controls")
        if re.search(r"tabIndex\s*<\s*0", controls_fn) is None:
            problems.append("searchFocusableControls must skip negative tabindex controls")
        if re.search(r'closest\(\s*"\[inert\]"\s*\)', controls_fn) is None:
            problems.append("searchFocusableControls must skip inert controls")
    handler = js_function_body(js, "handleSearchTabKeydown")
    if not handler:
        problems.append("handleSearchTabKeydown function missing")
    else:
        if re.search(r'!\s*dialog\.hasAttribute\(\s*"open"\s*\)', handler) is None:
            problems.append("handleSearchTabKeydown must ignore a closed dialog")
        if re.search(r'event\.key\s*!==\s*"Tab"', handler) is None:
            problems.append("handleSearchTabKeydown must only intercept Tab")
        for token in ("altKey", "ctrlKey", "metaKey", "isComposing"):
            if token not in handler:
                problems.append(f"handleSearchTabKeydown must ignore modified/IME keys ({token})")
        if re.search(r"keyCode\s*===\s*229", handler) is None:
            problems.append("handleSearchTabKeydown must ignore IME composition keyCode 229")
        if "defaultPrevented" not in handler:
            problems.append("handleSearchTabKeydown must respect already-handled keydown events")
        if re.search(r"var\s+controls\s*=\s*searchFocusableControls\s*\(\s*\)", handler) is None:
            problems.append("handleSearchTabKeydown must compute visible controls on each keydown")
        if (
            re.search(r"!\s*controls\.length", handler) is None
            or re.search(r"focusSearchControl\s*\(\s*dialog\s*\)", handler) is None
            or re.search(r'setAttribute\(\s*"tabindex"\s*,\s*"-1"\s*\)', handler) is None
        ):
            problems.append("handleSearchTabKeydown must fall back to focusing the dialog when no controls are visible")
        if (
            "event.shiftKey" not in handler
            or re.search(r"if\s*\(\s*current\s*<=\s*0\s*\)", handler) is None
            or "controls[controls.length - 1]" not in handler
        ):
            problems.append("handleSearchTabKeydown must wrap Shift+Tab from the first control to the last")
        if (
            re.search(r"current\s*===\s*-1\s*\|\|\s*current\s*===\s*controls\.length\s*-\s*1", handler) is None
            or "controls[0]" not in handler
        ):
            problems.append("handleSearchTabKeydown must wrap Tab from the last or out-of-scope focus to the first")
        if "event.preventDefault()" not in handler:
            problems.append("handleSearchTabKeydown must intercept wrapping Tab presses")
    if re.search(r'dialog\.addEventListener\(\s*"keydown"\s*,\s*handleSearchTabKeydown\s*\)', js) is None:
        problems.append("dialog keydown listener must use handleSearchTabKeydown")
    if re.search(r'document\.addEventListener\(\s*"keydown"\s*,\s*handleSearchTabKeydown\s*\)', js) is None:
        problems.append("document keydown fallback must use handleSearchTabKeydown")
    return problems


def _check_search_tab_trap_self_tests(js: str) -> None:
    problems = _search_tab_trap_contract_problems(js)
    expect(not problems, "search self-test: committed docs.js must satisfy dialog Tab trap contract: " + "; ".join(problems))
    mutations = [
        (
            "removed dialog Tab listener",
            js.replace('    dialog.addEventListener("keydown", handleSearchTabKeydown);\n', "", 1),
            "dialog keydown listener",
        ),
        (
            "removed document Tab fallback",
            js.replace('    document.addEventListener("keydown", handleSearchTabKeydown);\n', "", 1),
            "document keydown fallback",
        ),
        (
            "cached controls",
            js.replace("var controls = searchFocusableControls();", "var controls = [];", 1),
            "compute visible controls on each keydown",
        ),
        (
            "missing forward wrap",
            js.replace("if (current === -1 || current === controls.length - 1) {", "if (current === -1) {", 1),
            "wrap Tab from the last",
        ),
        (
            "missing reverse wrap",
            js.replace("if (current <= 0) {", "if (current <= -1) {", 1),
            "wrap Shift+Tab from the first",
        ),
        (
            "missing no-controls fallback",
            js.replace('dialog.setAttribute("tabindex", "-1");', "// removed fallback tabindex", 1),
            "fall back to focusing the dialog",
        ),
        (
            "missing IME guard",
            js.replace("        || event.isComposing\n", "", 1),
            "isComposing",
        ),
    ]
    for label, mutated, expected in mutations:
        expect(mutated != js, f"search self-test: {label} mutation must apply")
        if mutated == js:
            continue
        mutated_problems = _search_tab_trap_contract_problems(mutated)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"search self-test: {label} mutation must fail dialog Tab trap contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


def _search_result_focus_contract_problems(js: str) -> list[str]:
    problems: list[str] = []
    if not js:
        return ["docs.js is missing"]
    navigate = js_function_body(js, "navigateTo")
    if not navigate:
        problems.append("navigateTo function missing")
        return problems
    same_page = js_function_body(js, "samePageNavigationTarget")
    if not same_page:
        problems.append("samePageNavigationTarget function missing")
    else:
        if re.search(r"new\s+URL\s*\(\s*target\s*,\s*window\.location\.href\s*\)", same_page) is None:
            problems.append("same-page detection must resolve target against window.location.href")
        if re.search(r"resolved\.pathname\s*!==\s*window\.location\.pathname", same_page) is None:
            problems.append("same-page detection must compare resolved pathname with current pathname")
        if re.search(r"resolved\.search\s*!==\s*window\.location\.search", same_page) is None:
            problems.append("same-page detection must compare resolved search with current search")
        if re.search(r"resolved\.hash\.length\s*<\s*2", same_page) is None:
            problems.append("same-page detection must require a nonempty hash")
        if re.search(r"document\.getElementById\s*\(\s*decodeFragment\s*\(\s*resolved\.hash\.slice\s*\(\s*1\s*\)\s*\)\s*\)", same_page) is None:
            problems.append("same-page detection must resolve the decoded hash target element")
        if re.search(r"if\s*\(\s*!\s*element\s*\)\s*\{\s*return\s+null\s*;\s*\}", same_page) is None:
            problems.append("same-page detection must reject missing targets")
        if re.search(
            r"if\s*\(\s*!\s*hasLayout\s*\(\s*element\s*\)\s*&&\s*resetCatalogFilter\s*\)\s*\{\s*resetCatalogFilter\s*\(\s*\)\s*;\s*\}\s*if\s*\(\s*!\s*hasLayout\s*\(\s*element\s*\)\s*\)\s*\{\s*return\s+null\s*;\s*\}",
            same_page,
        ) is None:
            problems.append("same-page detection must clear an active catalog filter before rejecting an unlaid-out target")
        if re.search(r"return\s*\{\s*url\s*:\s*resolved\s*,\s*element\s*:\s*element\s*\}", same_page) is None:
            problems.append("same-page detection must return the resolved URL and target element")
    reset_match = re.search(r"resetCatalogFilter\s*=\s*function\s*\([^)]*\)\s*\{", js)
    reset_filter = _js_brace_body(js, reset_match.end() - 1) if reset_match else ""
    if not reset_filter:
        problems.append("resetCatalogFilter function missing")
    else:
        if re.search(r"catalogSearch\.value\s*=\s*\"\"\s*;", reset_filter) is None:
            problems.append("resetCatalogFilter must clear the catalog search input")
        if re.search(r"\bfilterCatalog\s*\(\s*\)\s*;", reset_filter) is None:
            problems.append("resetCatalogFilter must reapply the catalog filter to restore groups and counts")
    focus = js_function_body(js, "focusNavigationTarget")
    if not focus:
        problems.append("focusNavigationTarget function missing")
    else:
        if re.search(r'!\s*element\.hasAttribute\(\s*"tabindex"\s*\)', focus) is None or re.search(r'element\.setAttribute\(\s*"tabindex"\s*,\s*"-1"\s*\)', focus) is None:
            problems.append("focusNavigationTarget must add tabindex=-1 when the target lacks tabindex")
        if re.search(r"element\.focus\(\s*\{\s*preventScroll\s*:\s*true\s*\}\s*\)", focus) is None:
            problems.append("focusNavigationTarget must focus the target with preventScroll")
        if re.search(r"catch\s*\([^)]*\)\s*\{\s*element\.focus\(\s*\)\s*;\s*\}", focus) is None:
            problems.append("focusNavigationTarget must fall back to plain focus()")
    same_call = re.search(r"\bsamePageNavigationTarget\s*\(\s*target\s*\)\s*;", navigate)
    if same_call is None:
        problems.append("navigateTo must detect same-page targets before closing search")
    close_call = re.search(r"\bcloseSearch\s*\(\s*\)\s*;", navigate)
    if same_call is not None and close_call is not None and same_call.start() > close_call.start():
        problems.append("navigateTo must detect same-page targets before closing search")
    same_hash = re.search(r"var\s+sameHash\s*=\s*window\.location\.hash\s*===\s*samePage\.url\.hash\s*;", navigate)
    hash_update = re.search(r"window\.location\.hash\s*=\s*samePage\.url\.hash\s*;", navigate)
    sync_call = re.search(r"\bsyncHashTarget\s*\(\s*\)\s*;", navigate)
    instant_scroll = re.search(r"\bscrollToTargetInstantly\s*\(\s*samePage\.element\s*\)\s*;", navigate)
    focus_call = re.search(r"\bfocusNavigationTarget\s*\(\s*samePage\.element\s*\)\s*;", navigate)
    focus_return = re.search(r"\bfocusNavigationTarget\s*\(\s*samePage\.element\s*\)\s*;\s*return\s*;", navigate)
    cross_nav = re.search(r"window\.location\.href\s*=\s*target\s*;", navigate)
    if same_hash is None or hash_update is None:
        problems.append("navigateTo must update the same-page hash only when it differs")
    if sync_call is None:
        problems.append("navigateTo must run syncHashTarget for same-page navigation")
    if instant_scroll is None:
        problems.append("navigateTo must scroll same-hash targets without relying on a hashchange")
    if focus_call is None:
        problems.append("navigateTo must focus the same-page target after navigation")
    elif focus_return is None:
        problems.append("navigateTo must return after focusing the same-page target")
    if close_call is not None and focus_call is not None and focus_call.start() < close_call.start():
        problems.append("navigateTo must focus the same-page target after closeSearch restoration")
    if sync_call is not None and focus_call is not None and focus_call.start() < sync_call.start():
        problems.append("navigateTo must focus the same-page target after syncHashTarget")
    if cross_nav is None:
        problems.append("navigateTo must keep full navigation for cross-page and missing targets")
    elif focus_call is not None and cross_nav.start() < focus_call.start():
        problems.append("navigateTo must keep full navigation outside the same-page branch")
    return problems


def _check_search_result_focus_self_tests(js: str) -> None:
    problems = _search_result_focus_contract_problems(js)
    expect(not problems, "search self-test: committed docs.js must satisfy result-focus contract: " + "; ".join(problems))
    focus_call = "        focusNavigationTarget(samePage.element);\n"
    mutations = [
        (
            "removed same-page focus call",
            js.replace(focus_call, "", 1),
            "focus the same-page target",
        ),
        (
            "missing pathname comparison",
            js.replace("        || resolved.pathname !== window.location.pathname\n", "", 1),
            "compare resolved pathname",
        ),
        (
            "missing search comparison",
            js.replace("        || resolved.search !== window.location.search\n", "", 1),
            "compare resolved search",
        ),
        (
            "missing nonempty hash guard",
            js.replace("        resolved.hash.length < 2\n        || ", "", 1),
            "require a nonempty hash",
        ),
        (
            "missing tabindex fallback",
            js.replace('        element.setAttribute("tabindex", "-1");\n', "", 1),
            "add tabindex=-1",
        ),
        (
            "missing preventScroll",
            js.replace("element.focus({ preventScroll: true });", "element.focus();", 1),
            "preventScroll",
        ),
        (
            "missing syncHashTarget",
            js.replace("        syncHashTarget();\n", "", 1),
            "run syncHashTarget",
        ),
        (
            "missing hash update",
            js.replace("          window.location.hash = samePage.url.hash;\n", "", 1),
            "update the same-page hash",
        ),
        (
            "missing same-hash scroll",
            js.replace("          scrollToTargetInstantly(samePage.element);\n", "", 1),
            "scroll same-hash targets",
        ),
        (
            "missing catalog filter clear",
            js.replace(
                "      if (!hasLayout(element) && resetCatalogFilter) {\n        resetCatalogFilter();\n      }\n",
                "",
                1,
            ),
            "clear an active catalog filter",
        ),
        (
            "missing catalog input clear",
            js.replace('      catalogSearch.value = "";\n', "", 1),
            "clear the catalog search input",
        ),
        (
            "missing catalog filter reapply",
            js.replace(
                '      catalogSearch.value = "";\n      filterCatalog();\n',
                '      catalogSearch.value = "";\n',
                1,
            ),
            "reapply the catalog filter",
        ),
    ]
    for label, mutated, expected in mutations:
        expect(mutated != js, f"search self-test: {label} mutation must apply")
        if mutated == js:
            continue
        mutated_problems = _search_result_focus_contract_problems(mutated)
        expect(
            any(expected in problem for problem in mutated_problems),
            f"search self-test: {label} mutation must fail result-focus contract (got: {'; '.join(mutated_problems) or 'none'})",
        )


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
    syntax = (SITE / "assets" / "js" / "syntax.js").read_text(encoding="utf-8") if (SITE / "assets" / "js" / "syntax.js").is_file() else ""
    expect("tokenizeNife" in syntax and "tok-kw" in syntax and "highlightAll" in syntax, "highlight: shared Nife tokenizer missing from syntax.js")
    expect('setAttribute("role", "option")' in js, "search: results must use role=option")
    expect('setAttribute("aria-selected"' in js, "search: options must expose aria-selected")
    expect("aria-activedescendant" in js, "search: input must expose aria-activedescendant")
    expect('setAttribute("aria-expanded"' in js, "search: combobox must expose aria-expanded")
    expect("moveSelection" in js and "selectedIndex === -1" in js, "search: keyboard selection logic missing")
    expect('link.setAttribute("aria-selected"' not in js, "search: stale aria-selected on nested link remains")
    expect('resultEntries.length - 1' in js, "search: ArrowUp wrap-to-last logic missing")
    expect('event.key === "Escape"' in js and "closeSearch()" in js, "search: Escape close handling missing")
    reveal_search_body = js_function_body(js, "revealSearchOption")
    update_selection_body = js_function_body(js, "updateSelectionDom")
    render_results_body = js_function_body(js, "renderResults")
    run_search_body = js_function_body(js, "runSearch")
    expect(re.search(r"\bsearchResults\.scrollTop\s*(?:[+\-]?=)", reveal_search_body) is not None, "search: revealSearchOption must adjust only searchResults.scrollTop")
    expect(re.search(r"\brevealSearchOption\s*\(", update_selection_body) is not None, "search: selection must reveal options through revealSearchOption")
    expect("scrollIntoView" not in reveal_search_body and "scrollIntoView" not in update_selection_body, "search: keyboard selection must not call scrollIntoView on dialog ancestors")
    expect("getBoundingClientRect" not in reveal_search_body and "offsetTop" in reveal_search_body and "offsetHeight" in reveal_search_body and "clientHeight" in reveal_search_body, "search: revealSearchOption must use untransformed offset/scroll metrics")
    expect(re.search(r"searchResults\.innerHTML\s*=\s*\"\";\s*searchResults\.scrollTop\s*=\s*0\s*;", render_results_body) is not None, "search: renderResults must reset results scrollTop")
    expect(re.search(r"searchResults\.innerHTML\s*=\s*\"\";\s*searchResults\.scrollTop\s*=\s*0\s*;", run_search_body) is not None, "search: clearing results must reset results scrollTop")
    retry_problems = _search_retry_contract_problems(js)
    expect(not retry_problems, "search: retry contract failed: " + "; ".join(retry_problems))
    _check_search_retry_self_tests(js)
    drawer_close_problems = _search_drawer_close_contract_problems(js)
    expect(not drawer_close_problems, "search: drawer close contract failed: " + "; ".join(drawer_close_problems))
    _check_search_drawer_close_self_tests(js)
    scroll_lock_css = (SITE / "assets" / "css" / "docs.css").read_text(encoding="utf-8") if (SITE / "assets" / "css" / "docs.css").is_file() else ""
    scroll_lock_problems = _search_scroll_lock_contract_problems(js, scroll_lock_css)
    expect(not scroll_lock_problems, "search: scroll lock contract failed: " + "; ".join(scroll_lock_problems))
    _check_search_scroll_lock_self_tests(js, scroll_lock_css)
    tab_trap_problems = _search_tab_trap_contract_problems(js)
    expect(not tab_trap_problems, "search: dialog Tab trap contract failed: " + "; ".join(tab_trap_problems))
    _check_search_tab_trap_self_tests(js)
    result_focus_problems = _search_result_focus_contract_problems(js)
    expect(not result_focus_problems, "search: result focus contract failed: " + "; ".join(result_focus_problems))
    _check_search_result_focus_self_tests(js)


def check_source_sections(nife_dir: Path, landing_version: str) -> None:
    docs_dir = ROOT / "content"
    try:
        readme = (docs_dir / "README.md").read_text(encoding="utf-8")
        lib_readme = (docs_dir / "lib" / "README.md").read_text(encoding="utf-8")
        tests_readme = (docs_dir / "tests" / "README.md").read_text(encoding="utf-8")
        catalog = json.loads((nife_dir / "lib" / "catalog.json").read_text(encoding="utf-8"))
        nife_readme = (nife_dir / "README.md").read_text(encoding="utf-8")
        nife_lib_readme = (nife_dir / "lib" / "README.md").read_text(encoding="utf-8")
    except OSError as error:
        expect(False, f"source: cannot read docs or Nife sources: {error}")
        return
    source_version = (nife_dir / "VERSION").read_text(encoding="utf-8").strip()
    expect(source_version == landing_version, f"version: landing has {landing_version}, Nife VERSION is {source_version}")

    landing_raw = "\n".join((SITE / rel).read_text(encoding="utf-8") for rel in MARKETING_PAGES if (SITE / rel).is_file())
    for target, source in SINGLE_SOURCE_PAGES:
        source_text = (docs_dir / source).read_text(encoding="utf-8")
        if source_text.lstrip().startswith("# "):
            source_text = site_build.strip_h1(source_text)
        page_text = article_text((SITE / target).read_text(encoding="utf-8"))
        page_raw = (SITE / target).read_text(encoding="utf-8")
        headings = [(level, text) for level, text in markdown_headings(source_text) if level >= 2]
        expect(len(headings) >= 2, f"source: expected headings in {source}")
        for level, heading in headings:
            expect(heading in page_text, f"source: heading from {source} missing on {target}: {heading!r}")
        verify_markdown_coverage(source_text, page_text, f"{target} ({source})", page_raw)

    getting_started = article_text((SITE / "docs/getting-started.html").read_text(encoding="utf-8"))
    getting_started_raw = (SITE / "docs/getting-started.html").read_text(encoding="utf-8")
    for heading in ("Why Nife?", "Install", "Quick start"):
        expect(heading in getting_started, f"getting-started: missing {heading!r}")
    expect(f"releases/download/v{source_version}/nife-{source_version}-linux-x64.tar.gz" in getting_started_raw, "getting-started: Linux tarball download link missing")
    getting_started_source = site_build.extract_between(readme, "Why Nife?", "Language")
    verify_markdown_coverage(getting_started_source, getting_started, "docs/getting-started.html (README.md install/quick start)")

    language_guide = article_text((SITE / "docs/language/index.html").read_text(encoding="utf-8"))
    language_chunk = site_build.extract_section(readme, "Language")
    for level, heading in markdown_headings(language_chunk):
        if level == 3:
            expect(heading in language_guide, f"language guide: missing subsection {heading!r}")
    verify_markdown_coverage(language_chunk, language_guide, "docs/language/index.html (README.md Language)")

    builtins_text = article_text((SITE / "docs/language/built-ins.html").read_text(encoding="utf-8"))
    builtins_chunk = site_build.extract_section(lib_readme, "Built-ins")
    for level, heading in markdown_headings(builtins_chunk):
        if level == 3:
            expect(heading in builtins_text, f"built-ins: missing subsection {heading!r}")
    for marker in ("Args.Count()", "Str.Length(s)", "Buffer.New(size)", "F32.Bits(value)", "Console.WriteLine(value)", "File.Read(path, ref b)"):
        expect(marker in builtins_text, f"built-ins: content marker missing {marker}")
    verify_markdown_coverage(builtins_chunk, builtins_text, "docs/language/built-ins.html (lib/README.md Built-ins)")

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
        expect(
            body_plain in rules_text,
            f"rules: full body text missing for {title!r}: {body_plain[:100]!r}",
        )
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
    verify_markdown_coverage(libraries_chunk, libraries_text, "docs/reference/libraries.html (lib/README.md Reusable libraries)")
    catalog_text = article_text((SITE / "docs/reference/catalog.html").read_text(encoding="utf-8"))
    for item in catalog:
        expect(item["name"] in libraries_text or item["name"] in catalog_text, f"catalog module missing from docs: {item['name']}")

    abi_source = "\n\n".join([
        site_build.extract_section(lib_readme, "Shared libraries and exports"),
        site_build.extract_section(lib_readme, "Native calls"),
        site_build.extract_section(lib_readme, "Output formats"),
    ])
    abi_text = article_text((SITE / "docs/reference/abi.html").read_text(encoding="utf-8"))
    for section in ("Shared libraries and exports", "Native calls", "Output formats"):
        expect(section in abi_text, f"abi: missing section {section!r}")
    for marker in ("--shared", "extern(", "ET_DYN", "PE32+", "System V AMD64"):
        expect(marker in abi_text, f"abi: content marker missing {marker}")
    verify_markdown_coverage(abi_source, abi_text, "docs/reference/abi.html (lib/README.md ABI/output)")

    limits_source = "\n\n".join([
        site_build.extract_section(readme, "Limits"),
        site_build.extract_section((docs_dir / "src/README.md").read_text(encoding="utf-8"), "Known limits"),
        site_build.extract_section((docs_dir / "engine/README.md").read_text(encoding="utf-8"), "Limitations"),
        site_build.extract_section((docs_dir / "packaging/README.md").read_text(encoding="utf-8"), "License and signing"),
    ])
    limits_text = article_text((SITE / "docs/reference/limits.html").read_text(encoding="utf-8"))
    for heading in ("Limits", "Known limits", "Limitations", "License and signing"):
        expect(heading in limits_text, f"limits: missing section {heading!r}")
    for marker in ("No optimizing IR", "No LICENSE", "not code-signed", "C ABI", "dynamic trait objects"):
        expect(marker.lower() in limits_text.lower(), f"limits: marker missing {marker!r}")
    verify_markdown_coverage(limits_source, limits_text, "docs/reference/limits.html (README/src/engine/packaging limits)")

    cli_text = article_text((SITE / "docs/cli.html").read_text(encoding="utf-8"))
    for marker in ("--target", "--shared", "--lib-dir", "--list-libs", "Exit codes", "diagnostics"):
        expect(marker.lower() in cli_text.lower(), f"cli: marker missing {marker!r}")
    cli_source = site_build.extract_section(readme, "Command line")
    verify_markdown_coverage(cli_source, cli_text, "docs/cli.html (README.md Command line)")

    perf_source = site_build.extract_section(readme, "Performance") + "\n\n" + site_build.extract_section(tests_readme, "Benchmarks")
    perf_text = article_text((SITE / "docs/performance.html").read_text(encoding="utf-8"))
    for token in PERF_TOKENS:
        expect(token in perf_text, f"performance page: missing {token}")
    expect("tests/bench.py" in perf_text, "performance page: bench.py reference missing")
    verify_markdown_coverage(perf_source, perf_text, "docs/performance.html (README/tests benchmarks)")

    catalog_raw = (SITE / "docs/reference/catalog.html").read_text(encoding="utf-8")
    catalog_text = article_text(catalog_raw)
    expect(len(catalog) == 48, f"catalog: expected 48 modules, found {len(catalog)}")
    groups = []
    for item in catalog:
        if item["group"] not in groups:
            groups.append(item["group"])
        expect('data-module-card' in catalog_raw, "catalog: module entries missing")
        expect(f"using {item['name']};" in catalog_text, f"catalog: using directive missing for {item['name']}")
        expect(item["description"] in catalog_text, f"catalog: description missing for {item['name']}")
    expect(len(groups) == 10, f"catalog: expected 10 groups, found {len(groups)}")
    display_groups = [site_build.GROUP_DISPLAY.get(group, group) for group in groups]
    expect(sorted(display_groups) == sorted(EXPECTED_GROUPS), f"catalog: group names mismatch {display_groups}")
    for group in groups:
        name = site_build.GROUP_DISPLAY.get(group, group)
        anchor = "group-" + site_build.slugify(name)
        expect(f'id="{anchor}"' in catalog_raw, f"catalog: missing group anchor #{anchor}")
    expect(catalog_raw.count("data-module-card") == 48, f"catalog: expected 48 module entries, found {catalog_raw.count('data-module-card')}")
    catalog_cards = _catalog_card_records(catalog_raw)
    expect(len(catalog_cards) == 48, f"catalog: expected 48 card data-search attributes, found {len(catalog_cards)}")
    catalog_search_problems = _catalog_search_blob_problems(catalog_cards, catalog)
    expect(not catalog_search_problems, "catalog: data-search mismatch: " + "; ".join(catalog_search_problems))

    for section_heading, page in (("Built-ins", "docs/language/built-ins.html"), ("Reusable libraries", "docs/reference/libraries.html"), ("Shared libraries and exports", "docs/reference/abi.html")):
        expect(site_build.extract_section(lib_readme, section_heading) is not None, f"source: cannot read lib section {section_heading}")

    release_filename_checks = [
        f"nife-{source_version}-linux-x64.tar.gz",
        f"Nife-{source_version}-x86_64.AppImage",
        f"nife_{source_version}-1_amd64.deb",
        f"nife-{source_version}-1.x86_64.rpm",
        f"nife-{source_version}-1-x86_64.pkg.tar.zst",
        f"nife-{source_version}-windows-x64.zip",
        f"nife-{source_version}.tar.gz",
    ]
    for filename in release_filename_checks:
        expect(f"releases/download/v{source_version}/{filename}" in readme, f"source: README release pattern missing {filename}")
        expect(filename in landing_raw, f"landing: release filename text missing {filename}")

    snippet_checks = [
        ("Control flow and matching", "nife", None, nife_readme),
        ("Memory and ownership", "nife", None, nife_readme),
        ("Generics, constants, and interfaces", "nife", None, nife_readme),
        ("Operators and conversions", "nife", None, nife_readme),
    ]
    for section, language, needle, source_md in snippet_checks:
        code = site_build.find_block_in_section(source_md, section, language, needle=needle)
        expect(html.escape(code, quote=False) in landing_raw, f"landing: snippet from README section {section!r} does not match source")

    stack_blocks = [block for block in site_build.extract_fenced_blocks(site_build.extract_section(nife_lib_readme, "Stack")) if block["lang"] == "nife" and "Json.IsValidBytes" in block["code"]]
    expect(bool(stack_blocks), "source: library inspect example not found")
    if stack_blocks:
        expect(html.escape(stack_blocks[0]["code"], quote=False) in landing_raw, "landing: library sample snippet does not match lib/README.md")

def check_workflow_and_repo() -> None:
    for rel in (
        "build.py", "check.py", "README.md",
        "templates/landing.html", "templates/site_shell.html", "templates/docs_page.html", "templates/icons.html",
        "templates/pages/language.html", "templates/pages/libraries.html", "templates/pages/performance.html",
        "templates/pages/examples.html", "templates/pages/download.html", "templates/pages/manager.html",
        "static/css/base.css", "static/css/landing.css", "static/css/pages.css", "static/css/docs.css", "static/css/transitions.css",
        "static/js/landing.js", "static/js/syntax.js", "static/js/site.js", "static/js/docs.js", "static/js/transitions.js",
        "static/favicon.png", "static/img/nife-logo-dark.png", "static/img/nife-logo-light.png",
        "static/img/manager/manager-dark.png", "static/img/manager/manager-light.png",
        "static/fonts/familjen-grotesk/font.css", "static/fonts/familjen-grotesk/latin.woff2",
        "static/fonts/familjen-grotesk/OFL.txt", "static/fonts/ibm-plex-mono/font.css",
        "static/fonts/ibm-plex-mono/plex-mono-400.woff2", "static/fonts/ibm-plex-mono/plex-mono-500.woff2",
        "static/fonts/ibm-plex-mono/OFL.txt",
    ):
        expect((ROOT / rel).is_file(), f"repo: missing {rel}")
    template_rels = ["templates/landing.html", "templates/site_shell.html", "templates/docs_page.html",
                     "templates/pages/language.html", "templates/pages/libraries.html", "templates/pages/performance.html",
                     "templates/pages/examples.html", "templates/pages/download.html", "templates/pages/manager.html"]
    for rel in template_rels:
        template_path = ROOT / rel
        if not template_path.is_file():
            continue
        template = template_path.read_text(encoding="utf-8")
        expect("\u2014" not in template, f"repo: em dash found in {rel}")
        expect("class=\"eyebrow" not in template, f"repo: eyebrow class found in {rel}")
        expect("class=\"badge" not in template, f"repo: badge class found in {rel}")
        expect("data-back-to-top" not in template and "toc-top" not in template, f"repo: back-to-top control found in {rel}")
        expect("data-theme-toggle" not in template and "assets/js/theme.js" not in template, f"repo: theme toggle or theme.js found in {rel}")
        expect("data-theme=" not in template, f"repo: dead data-theme attribute found in {rel}")
    landing_template = ROOT / "templates" / "landing.html"
    if landing_template.is_file():
        landing_text = landing_template.read_text(encoding="utf-8")
        expect("data-theme-toggle" not in landing_text, "repo: landing template must not include a theme toggle")
        expect("assets/js/theme.js" not in landing_text and "assets/js/docs.js" not in landing_text, "repo: landing template must not load docs/theme JS")
    docs_template = ROOT / "templates" / "docs_page.html"
    if docs_template.is_file():
        docs_text = docs_template.read_text(encoding="utf-8")
        expect("data-theme=" not in docs_text and "data-theme-toggle" not in docs_text, "repo: docs template must be fixed dark without theme toggle")
        expect("assets/js/theme.js" not in docs_text, "repo: docs template must not load removed theme.js")
        for token in ("{{TITLE}}", "{{DESCRIPTION}}", "{{VERSION}}", "{{ASSET_VERSION}}", "{{ROOT}}", "{{PAGE_ID}}", "{{ICONS}}", "{{SIDEBAR}}", "{{BREADCRUMB_CURRENT_ATTR}}", "{{BREADCRUMB_GROUP}}", "{{MOBILE_TOC}}", "{{BODY}}", "{{PREV_NEXT}}", "{{TOC}}", "{{GITHUB}}"):
            expect(token in docs_text, f"repo: docs template placeholder missing: {token}")
        expect("{{ASSET_VERSION}}" in docs_text and "assets/js/transitions.js" in docs_text and "assets/css/transitions.css" in docs_text, "repo: docs template must load versioned page transitions")
    expect(getattr(site_build, "INSTALL_MANAGER_VERSION", "") == MANAGER_VERSION, f"repo: build.py INSTALL_MANAGER_VERSION must be {MANAGER_VERSION}")
    expect(not (ROOT / "static" / "js" / "theme.js").exists(), "repo: removed static/js/theme.js still exists")
    workflow_path = ROOT / ".github" / "workflows" / "pages.yml"
    if expect(workflow_path.is_file(), "workflow: .github/workflows/pages.yml missing"):
        workflow = workflow_path.read_text(encoding="utf-8")
        for token in ("configure-pages", "upload-pages-artifact", "deploy-pages", "pages: write", "id-token: write", "contents: read", "workflow_dispatch", "main", "concurrency", "path: site", "DauphinDM/nife", "ref: main", "--nife-dir", "--online"):
            expect(token in workflow, f"workflow: expected token missing: {token}")
        expect("ref: development" not in workflow, "workflow: must pin stable Nife main, not development")
    readme_path = ROOT / "README.md"
    if expect(readme_path.is_file(), "repo: README.md missing"):
        text = readme_path.read_text(encoding="utf-8")
        for token in ("python3 build.py", "python3 check.py", "python3 -m http.server -d site 8000", "--nife-dir", "--output", "--online", "Nife `main`", "Settings", "GitHub Actions", "site/"):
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
    with tempfile.TemporaryDirectory(prefix="nife-site-rebuild-") as temp_root:
        rebuilt_site = Path(temp_root) / "site"
        result = subprocess.run(
            [sys.executable, str(ROOT / "build.py"), "--nife-dir", str(nife_dir), "--output", str(rebuilt_site)],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
        )
        if not expect(result.returncode == 0, f"rebuild: build.py to temporary output failed ({result.returncode}): {result.stderr.strip()}"):
            return
        rebuilt_hash, rebuilt_manifest = site_digest(rebuilt_site)
    unchanged_hash, _ = site_digest(SITE)
    expect(unchanged_hash == before_hash, "rebuild: deterministic check mutated the committed site/ directory")
    expect(rebuilt_hash == before_hash, f"rebuild: committed site differs from a fresh rebuild (committed {before_hash[:12]}, rebuilt {rebuilt_hash[:12]})")
    if before_manifest != rebuilt_manifest:
        changed = sorted(set(before_manifest) ^ set(rebuilt_manifest))
        changed += sorted(key for key in set(before_manifest) & set(rebuilt_manifest) if before_manifest[key] != rebuilt_manifest[key])
        expect(False, f"rebuild: drifted files: {changed[:12]}")


def http_request(url: str, method: str = "GET", token: str | None = None, accept: str | None = None) -> tuple[int, str, bytes]:
    headers = {"User-Agent": "nife-website-check"}
    if accept:
        headers["Accept"] = accept
    if token and url.startswith("https://api.github.com/"):
        headers["Authorization"] = f"Bearer {token}"
    request = Request(url, method=method, headers=headers)
    with urlopen(request, timeout=25) as response:
        return response.status, response.geturl(), response.read()


def check_release_online(version: str) -> None:
    if not version:
        expect(False, "online: cannot validate release assets without a landing version")
        return
    tag = f"v{version}"
    token = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    api_url = f"{RELEASE_API}/tags/{tag}"
    try:
        status, _, body = http_request(api_url, token=token, accept="application/vnd.github+json")
    except HTTPError as error:
        if error.code == 404:
            expect(False, f"online: GitHub release {tag} not found; v{version} is not published as a stable release (unreleased versions must not be advertised)")
        else:
            detail = ""
            try:
                detail = error.read().decode("utf-8", "replace")[:200]
            except Exception:
                detail = ""
            expect(False, f"online: GitHub API returned HTTP {error.code} for {tag}: {detail or error.reason}")
        return
    except (URLError, TimeoutError, OSError) as error:
        expect(False, f"online: cannot reach GitHub API for {tag}: {error}")
        return
    if not expect(status == 200, f"online: GitHub API returned HTTP {status} for {tag}"):
        return
    try:
        release = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        expect(False, f"online: invalid GitHub API response for {tag}: {error}")
        return
    expect(isinstance(release, dict), f"online: unexpected release payload for {tag}")
    if not isinstance(release, dict):
        return
    expect(release.get("tag_name") == tag, f"online: release tag mismatch: {release.get('tag_name')!r} != {tag!r}")
    expect(release.get("draft") is False, f"online: GitHub release {tag} is still a draft")
    expect(release.get("prerelease") is False, f"online: GitHub release {tag} is marked prerelease, not stable")
    expect(bool(release.get("published_at")), f"online: GitHub release {tag} has no published_at timestamp")

    assets = release.get("assets") if isinstance(release.get("assets"), list) else []
    assets_by_name = {asset.get("name"): asset for asset in assets if isinstance(asset, dict)}
    for filename in expected_release_assets(version):
        expected_url = f"{RELEASE_DOWNLOAD_BASE}/{tag}/{filename}"
        asset = assets_by_name.get(filename)
        if not expect(asset is not None, f"online: GitHub release {tag} is missing asset {filename}"):
            continue
        expect(asset.get("browser_download_url") == expected_url, f"online: asset {filename} has unexpected download URL {asset.get('browser_download_url')!r}")
        try:
            status, final_url, _ = http_request(expected_url, method="HEAD", accept="application/octet-stream")
        except HTTPError as error:
            expect(False, f"online: download {filename} returned HTTP {error.code}")
            continue
        except (URLError, TimeoutError, OSError) as error:
            expect(False, f"online: cannot reach download {filename}: {error}")
            continue
        expect(status in (200, 206), f"online: download {filename} returned HTTP {status}")
        expect(final_url.startswith("https://"), f"online: download {filename} redirected to non-HTTPS URL {final_url!r}")

    latest_url = f"https://github.com/{GITHUB_REPO}/releases/latest"
    try:
        status, final_url, _ = http_request(latest_url, method="HEAD", accept="text/html")
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        expect(False, f"online: cannot resolve latest GitHub release: {error}")
    else:
        expect(status == 200, f"online: latest release request returned HTTP {status}")
        expect(
            final_url.rstrip("/").endswith(f"/releases/tag/{tag}"),
            f"online: GitHub latest release resolves to {final_url.rsplit('/', 1)[-1]!r}, expected {tag!r}; build from stable Nife main",
        )

    manager_tag = f"v{MANAGER_VERSION}"
    manager_api_url = f"{MANAGER_RELEASE_API}/tags/{manager_tag}"
    try:
        status, _, body = http_request(manager_api_url, token=token, accept="application/vnd.github+json")
    except HTTPError as error:
        expect(False, f"online: manager GitHub release {manager_tag} returned HTTP {error.code}")
        return
    except (URLError, TimeoutError, OSError) as error:
        expect(False, f"online: cannot reach GitHub API for manager {manager_tag}: {error}")
        return
    if not expect(status == 200, f"online: manager GitHub API returned HTTP {status} for {manager_tag}"):
        return
    try:
        manager_release = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as error:
        expect(False, f"online: invalid GitHub API response for manager {manager_tag}: {error}")
        return
    expect(isinstance(manager_release, dict), f"online: unexpected manager release payload for {manager_tag}")
    if isinstance(manager_release, dict):
        expect(manager_release.get("tag_name") == manager_tag, f"online: manager release tag mismatch: {manager_release.get('tag_name')!r} != {manager_tag!r}")
        expect(manager_release.get("draft") is False, f"online: manager GitHub release {manager_tag} is still a draft")
        expect(manager_release.get("prerelease") is False, f"online: manager GitHub release {manager_tag} is marked prerelease")
        expect(bool(manager_release.get("published_at")), f"online: manager GitHub release {manager_tag} has no published_at timestamp")
        manager_assets = manager_release.get("assets") if isinstance(manager_release.get("assets"), list) else []
        manager_assets_by_name = {asset.get("name"): asset for asset in manager_assets if isinstance(asset, dict)}
        for filename in expected_manager_assets(MANAGER_VERSION):
            expected_url = f"{MANAGER_RELEASE_DOWNLOAD_BASE}/{manager_tag}/{filename}"
            asset = manager_assets_by_name.get(filename)
            if not expect(asset is not None, f"online: manager release {manager_tag} is missing asset {filename}"):
                continue
            expect(asset.get("browser_download_url") == expected_url, f"online: manager asset {filename} has unexpected download URL {asset.get('browser_download_url')!r}")
            try:
                status, final_url, _ = http_request(expected_url, method="HEAD", accept="application/octet-stream")
            except HTTPError as error:
                expect(False, f"online: manager download {filename} returned HTTP {error.code}")
                continue
            except (URLError, TimeoutError, OSError) as error:
                expect(False, f"online: cannot reach manager download {filename}: {error}")
                continue
            expect(status in (200, 206), f"online: manager download {filename} returned HTTP {status}")
            expect(final_url.startswith("https://"), f"online: manager download {filename} redirected to non-HTTPS URL {final_url!r}")
    manager_latest_url = f"https://github.com/{MANAGER_REPO}/releases/latest"
    try:
        status, final_url, _ = http_request(manager_latest_url, method="HEAD", accept="text/html")
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        expect(False, f"online: cannot resolve latest manager GitHub release: {error}")
    else:
        expect(status == 200, f"online: latest manager release request returned HTTP {status}")
        expect(
            final_url.rstrip("/").endswith(f"/releases/tag/{manager_tag}"),
            f"online: manager latest release resolves to {final_url.rsplit('/', 1)[-1]!r}, expected {manager_tag!r}",
        )


def main(argv: list[str] | None = None) -> int:
    global SITE
    parser = argparse.ArgumentParser(description="Validate the generated Nife website.")
    parser.add_argument("--nife-dir", default=str(DEFAULT_NIFE_DIR), help="Path to a Nife source checkout (default: ../nife).")
    parser.add_argument("--site", default=str(SITE), help="Generated site directory to validate (default: site/).")
    parser.add_argument("--no-rebuild", action="store_true", help="Skip the deterministic rebuild check.")
    parser.add_argument("--require-source", action="store_true", help="Fail if the Nife source checkout is missing.")
    parser.add_argument("--online", action="store_true", help="Validate the release tag, download assets and latest-release redirect on GitHub.")
    args = parser.parse_args(argv)
    SITE = Path(args.site).expanduser().resolve()
    nife_dir = Path(args.nife_dir).expanduser().resolve()
    has_source = (nife_dir / "VERSION").is_file() and (nife_dir / "README.md").is_file() and (nife_dir / "lib" / "catalog.json").is_file()

    if not expect(SITE.is_dir(), f"output directory missing: {SITE}"):
        print_failures()
        return 1
    if args.require_source and not has_source:
        expect(False, f"Nife source checkout required but missing at {nife_dir}")

    scanned = scan_pages()
    check_html_balance(scanned)
    expect("index.html" in scanned, "landing: site/index.html missing")
    version = ""
    if "index.html" in scanned:
        version = check_marketing_pages(scanned)
    check_docs_ux(scanned, version)
    check_nav_focus_contract()
    check_copy_feedback(scanned)
    check_discovery_metadata(scanned)
    check_links(scanned)
    check_image_dimensions(scanned)
    _check_image_dimension_self_tests()
    check_no_external_assets(scanned)
    check_search_index(scanned)
    check_workflow_and_repo()

    if args.online:
        check_release_online(version)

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
    summary_parts: list[str] = []
    if has_source:
        summary_parts.append(f"Nife {version} source coverage")
        if not args.no_rebuild:
            summary_parts.append("deterministic rebuild")
    else:
        summary_parts.append("standalone site checks")
    if args.online:
        summary_parts.append(f"GitHub releases v{version} and manager v{MANAGER_VERSION} assets verified online")
    print(f"PASS: {passed} checks passed — " + "; ".join(summary_parts) + ".")
    return 0


def print_failures() -> None:
    for message in errors[:80]:
        print(f"  - {message}")


if __name__ == "__main__":
    sys.exit(main())
