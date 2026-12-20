#!/usr/bin/env python3
"""Zero-dependency static site quality checker for aayushmanda.github.io."""

from __future__ import annotations

from html.parser import HTMLParser
import re
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

VOID_TAGS = {
    "area", "base", "br", "col", "embed", "hr", "img", "input",
    "link", "meta", "param", "source", "track", "wbr",
}


class MarkupValidator(HTMLParser):
    def __init__(self, rel: str, errors: list[str]) -> None:
        super().__init__(convert_charrefs=False)
        self.rel = rel
        self.errors = errors
        self.stack: list[str] = []
        self.in_svg = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, _ in attrs:
            if "\\" in name or '"' in name or "'" in name:
                self.errors.append(f"{self.rel}: malformed attribute name {name!r} on <{tag}>")
        if tag == "svg":
            self.in_svg += 1
        if tag not in VOID_TAGS and self.in_svg == 0:
            self.stack.append(tag)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        for name, _ in attrs:
            if "\\" in name or '"' in name or "'" in name:
                self.errors.append(f"{self.rel}: malformed attribute name {name!r} on <{tag}>")

    def handle_endtag(self, tag: str) -> None:
        if tag == "svg" and self.in_svg > 0:
            self.in_svg -= 1
            return
        if self.in_svg > 0 or tag in VOID_TAGS:
            return
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(
                f"{self.rel}: mismatched closing </{tag}> (open: {self.stack[-3:]})"
            )
            return
        self.stack.pop()

ROOT = Path(__file__).resolve().parent.parent
SITE_ORIGIN = "https://aayushmanda.github.io"

IGNORE_UNREF = {
    ".gitignore",
    "robots.txt",
    "sitemap.xml",
    "feed.xml",
    "README.md",
}
IGNORE_PREFIXES = (".git/", ".github/", "scripts/")


def is_ignored_path(rel: str) -> bool:
    if rel in IGNORE_UNREF or rel.startswith(IGNORE_PREFIXES):
        return True
    return Path(rel).name.startswith(".")


def main() -> int:
    errors: list[str] = []
    html_files = sorted(
        str(p.relative_to(ROOT))
        for p in ROOT.rglob("*.html")
        if not is_ignored_path(str(p.relative_to(ROOT)))
    )

    referenced: set[str] = set()
    asset_versions: dict[str, set[str]] = {}
    public_pages: set[str] = set()
    public_posts: set[str] = set()

    for rel in html_files:
        path = ROOT / rel
        txt = path.read_text(encoding="utf-8")
        is_redirect = 'http-equiv="refresh"' in txt
        is_noindex = bool(
            re.search(r'<meta[^>]+name="robots"[^>]+content="[^"]*noindex', txt)
        )

        # Markup structure & attribute sanity
        parser = MarkupValidator(rel, errors)
        parser.feed(txt)
        parser.close()
        if parser.stack:
            errors.append(f"{rel}: unclosed HTML tags: {parser.stack}")

        # Basic document requirements
        if not re.search(r'<html\b[^>]*\blang="en"', txt):
            errors.append(f"{rel}: missing lang=\"en\" on <html>")
        if '<meta name="viewport"' not in txt:
            errors.append(f"{rel}: missing viewport meta tag")
        if '<meta name="color-scheme"' not in txt:
            errors.append(f"{rel}: missing color-scheme meta tag")
        if not re.search(r"<title>[^<]+</title>", txt):
            errors.append(f"{rel}: missing or empty <title>")

        h1_count = len(re.findall(r"<h1\b", txt))
        if h1_count != 1:
            errors.append(f"{rel}: expected 1 <h1>, found {h1_count}")

        if not is_redirect:
            if 'type="application/rss+xml"' not in txt:
                errors.append(f"{rel}: missing RSS <link rel=\"alternate\">")
            if '<meta name="theme-color"' not in txt:
                errors.append(f"{rel}: missing theme-color meta tag")
            if '<main class="page" id="main-content">' not in txt:
                errors.append(f"{rel}: missing <main class=\"page\" id=\"main-content\">")
            if "class=\"skip-link" not in txt:
                errors.append(f"{rel}: missing skip-to-content link")
            if "aria-label=\"Primary navigation\"" in txt:
                errors.append(f"{rel}: redundant 'navigation' in nav aria-label")

        # Track public pages for sitemap/feed verification
        if not is_redirect and not is_noindex and rel != "404.html":
            url_path = "/" + (rel[:-10] if rel.endswith("index.html") else rel)
            expected_url = SITE_ORIGIN + url_path
            public_pages.add(expected_url)
            if f'<link rel="canonical" href="{expected_url}">' not in txt:
                errors.append(f"{rel}: missing or mismatched canonical link ({expected_url})")
            if rel.startswith("research_blog/") and rel != "research_blog/index.html":
                public_posts.add(expected_url)

        # Security: rel="noopener" on target="_blank"
        for m in re.finditer(r'<a\b[^>]*target="_blank"[^>]*>', txt):
            if "noopener" not in m.group(0):
                errors.append(f"{rel}: target=\"_blank\" without noopener: {m.group(0)}")

        # Images: alt, width, height
        for m in re.finditer(r"<img\b[^>]*>", txt):
            tag = m.group(0)
            if "alt=" not in tag:
                errors.append(f"{rel}: <img> missing alt: {tag}")
            if "width=" not in tag or "height=" not in tag:
                errors.append(f"{rel}: <img> missing width/height: {tag}")

        # Local link & asset resolution + cache-busting consistency
        for attr, val in re.findall(r'(href|src|srcset)="([^"]+)"', txt):
            if val.startswith(("http://", "https://", "mailto:", "#", "javascript:", "data:")):
                continue
            for item in val.split(","):
                raw = item.strip().split()[0]
                if not raw or raw.startswith(("http://", "https://", "mailto:", "#")):
                    continue
                base_url, _, query = raw.partition("?")
                if not base_url:
                    continue
                if query.startswith("v="):
                    asset_versions.setdefault(base_url, set()).add(query)
                if base_url.startswith("/"):
                    target = ROOT / base_url.lstrip("/")
                else:
                    target = (path.parent / base_url).resolve()
                try:
                    rel_target = str(target.relative_to(ROOT))
                except ValueError:
                    errors.append(f"{rel}: link escapes repo root: {raw}")
                    continue
                if target.is_dir():
                    index_file = target / "index.html"
                    if not index_file.exists():
                        errors.append(f"{rel}: broken directory link {attr}=\"{raw}\"")
                    else:
                        referenced.add(str(index_file.relative_to(ROOT)))
                elif not target.exists():
                    errors.append(f"{rel}: broken local link {attr}=\"{raw}\"")
                else:
                    referenced.add(rel_target)

    # Consistent asset ?v= versions across pages
    for asset, versions in sorted(asset_versions.items()):
        if len(versions) > 1:
            errors.append(f"inconsistent cache-busting versions for {asset}: {sorted(versions)}")

    # Validate sitemap.xml
    try:
        sm_root = ET.parse(ROOT / "sitemap.xml").getroot()
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        sitemap_urls = {el.text.strip() for el in sm_root.findall("sm:url/sm:loc", ns) if el.text}
        missing_sm = public_pages - sitemap_urls
        if missing_sm:
            errors.append(f"sitemap.xml missing public pages: {sorted(missing_sm)}")
    except Exception as exc:
        errors.append(f"sitemap.xml parse error: {exc}")

    # Validate feed.xml
    try:
        feed_txt = (ROOT / "feed.xml").read_text(encoding="utf-8")
        for m in re.finditer(r'<\?xml-stylesheet\b[^>]*\bhref="([^"]+)"', feed_txt):
            xsl_href = m.group(1)
            if xsl_href.startswith("/"):
                xsl_target = ROOT / xsl_href.lstrip("/")
                if not xsl_target.exists():
                    errors.append(f"feed.xml: broken xml-stylesheet href=\"{xsl_href}\"")
                else:
                    referenced.add(str(xsl_target.relative_to(ROOT)))
        feed_root = ET.fromstring(feed_txt)
        feed_urls = {el.text.strip() for el in feed_root.findall("./channel/item/link") if el.text}
        missing_feed = public_posts - feed_urls
        if missing_feed:
            errors.append(f"feed.xml missing public blog posts: {sorted(missing_feed)}")
    except Exception as exc:
        errors.append(f"feed.xml parse error: {exc}")

    # Check for unreferenced non-HTML files
    for p in sorted(ROOT.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(ROOT))
        if is_ignored_path(rel) or rel.endswith(".html"):
            continue
        if rel not in referenced:
            errors.append(f"unreferenced file: {rel}")

    if errors:
        print(f"FAIL: {len(errors)} issue(s) found:", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1

    print(
        f"OK: checked {len(html_files)} HTML pages, {len(referenced)} local references, "
        f"sitemap.xml ({len(public_pages)} public pages), and feed.xml ({len(public_posts)} posts)."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
