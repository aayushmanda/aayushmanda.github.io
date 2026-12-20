#!/usr/bin/env python3
"""Single-source-of-truth sync for shared HTML chrome (<head> assets and <nav>).

Usage:
  python3 scripts/sync_chrome.py --write   # sync all HTML pages in place
  python3 scripts/sync_chrome.py --check   # exit non-zero if any page has drifted
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

SITE_ORIGIN = "https://aayushmanda.github.io"

VERSIONS = {
    "/css/style.css": "44",
    "/css/deck.css": "42",
    "/assets/theme-toggle.js": "11",
    "/assets/back-to-top.js": "10",
    "/assets/enhance.js": "1",
    "/assets/lorenz.js": "15",
    "/assets/slides.js": "9",
    "/assets/handcoded-slides.js": "19",
    "/assets/obfuscate.js": "10",
}

FONT_HREF = (
    "https://fonts.googleapis.com/css2?"
    "family=Source+Sans+3:ital,wght@0,400;0,500;0,600;0,700;1,400&display=swap"
)

DECK_PAGES = {
    "research_blog/preference-rankings.html",
}

NAV_ITEMS = [
    ("/", "Home"),
    ("/papers/", "Papers"),
    ("/teaching/", "Academic Activities"),
    ("/research_blog/", "Research Blog"),
]


def active_nav_href(rel: str) -> str | None:
    if rel == "index.html":
        return "/"
    if rel.startswith("papers/"):
        return "/papers/"
    if rel.startswith("teaching/"):
        return "/teaching/"
    if rel.startswith("research_blog/"):
        return "/research_blog/"
    return None


def canonical_url(rel: str, txt: str) -> str | None:
    if rel == "404.html":
        return None
    if re.search(r'<meta[^>]+name="robots"[^>]+content="[^"]*noindex', txt):
        return None
    url_path = "/" + (rel[:-10] if rel.endswith("index.html") else rel)
    return SITE_ORIGIN + url_path


def build_head_assets(rel: str, txt: str) -> str:
    lines = [
        '    <meta name="author" content="Aayushman">',
        '    <meta name="theme-color" content="#ffffff" media="(prefers-color-scheme: light)">',
        '    <meta name="theme-color" content="#101319" media="(prefers-color-scheme: dark)">',
    ]
    canon = canonical_url(rel, txt)
    if canon:
        lines.append(f'    <link rel="canonical" href="{canon}">')
    lines.extend(
        [
            '    <link rel="icon" href="/assets/favicon.svg" type="image/svg+xml">',
            '    <link rel="alternate" type="application/rss+xml" title="Aayushman" href="/feed.xml">',
            '    <link rel="sitemap" type="application/xml" href="/sitemap.xml">',
            "    <script>",
            "      try {",
            '        var t = localStorage.getItem("theme");',
            '        if (t === "dark" || t === "light") {',
            '          document.documentElement.setAttribute("data-theme", t);',
            '          document.querySelector(\'meta[name="color-scheme"]\').content = t;',
            '          var tc = t === "dark" ? "#101319" : "#ffffff";',
            '          document.querySelectorAll(\'meta[name="theme-color"]\').forEach(function (m) { m.content = tc; });',
            "        }",
            "      } catch (e) {}",
            "    </script>",
            '    <link rel="preconnect" href="https://fonts.googleapis.com">',
            '    <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>',
            f'    <link href="{FONT_HREF}" rel="stylesheet">',
            f'    <link rel="stylesheet" href="/css/style.css?v={VERSIONS["/css/style.css"]}">',
        ]
    )
    if rel in DECK_PAGES:
        lines.append(
            f'    <link rel="stylesheet" href="/css/deck.css?v={VERSIONS["/css/deck.css"]}">'
        )
    return "\n".join(lines)


def build_nav(rel: str) -> str:
    active = active_nav_href(rel)
    links = []
    for href, label in NAV_ITEMS:
        curr = ' aria-current="page"' if href == active else ""
        links.append(f'      <a href="{href}"{curr}>{label}</a>')
    return "\n".join(
        [
            '    <nav class="site-nav" aria-label="Primary">',
            *links,
            '      <button class="theme-toggle" type="button">',
            '        <svg class="icon-sun" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"/></svg>',
            '        <span class="visually-hidden icon-sun">Switch to light theme</span>',
            '        <svg class="icon-moon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79Z"/></svg>',
            '        <span class="visually-hidden icon-moon">Switch to dark theme</span>',
            "      </button>",
            "    </nav>",
        ]
    )


HEAD_RE = re.compile(
    r'(?:    <meta name="author" content="Aayushman">\n.*?)?'
    r'    <link rel="icon" href="/assets/favicon\.svg" type="image/svg\+xml">\n'
    r'.*?'
    r'    <link rel="stylesheet" href="/css/(?:style|deck)\.css\?v=\d+">(?:\n    <link rel="stylesheet" href="/css/deck\.css\?v=\d+">)?',
    re.S,
)

NAV_RE = re.compile(r'    <nav class="site-nav"[^>]*>.*?</nav>', re.S)


def sync_file(rel: str, txt: str) -> str:
    out = re.sub(
        r'<meta name="viewport" content="[^"]*">',
        '<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">',
        txt,
        count=1,
    )

    if 'http-equiv="refresh"' in out:
        return re.sub(
            r'href="/css/style\.css(?:\?v=\d+)?"',
            f'href="/css/style.css?v={VERSIONS["/css/style.css"]}"',
            out,
        )

    if 'property="og:url"' in out and 'property="og:site_name"' not in out:
        out = re.sub(
            r'(    <meta property="og:url" content="[^"]+">)',
            r'\1\n    <meta property="og:site_name" content="Aayushman">',
            out,
            count=1,
        )

    out, head_n = HEAD_RE.subn(lambda _: build_head_assets(rel, out), out, count=1)
    if head_n != 1:
        raise ValueError(f"{rel}: could not locate shared <head> asset block")

    out, nav_n = NAV_RE.subn(lambda _: build_nav(rel), out, count=1)
    if nav_n != 1:
        raise ValueError(f"{rel}: could not locate shared <nav> block")

    if (
        '/assets/back-to-top.js' in out
        and '/assets/enhance.js' not in out
        and rel not in DECK_PAGES
    ):
        out = re.sub(
            r'(    <script src="/assets/back-to-top\.js(?:\?v=\d+)?" defer></script>)',
            f'\\1\n    <script src="/assets/enhance.js?v={VERSIONS["/assets/enhance.js"]}" defer></script>',
            out,
            count=1,
        )

    for asset, ver in VERSIONS.items():
        if asset.endswith(".js"):
            out = re.sub(
                rf'src="{re.escape(asset)}(?:\?v=\d+)?"',
                f'src="{asset}?v={ver}"',
                out,
            )
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync shared HTML chrome across all pages.")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--write", action="store_true", help="Update HTML files in place.")
    mode.add_argument("--check", action="store_true", help="Fail if any HTML file is out of sync.")
    args = parser.parse_args()

    html_files = sorted(
        str(p.relative_to(ROOT))
        for p in ROOT.rglob("*.html")
        if ".git" not in p.parts
    )

    drifted: list[str] = []
    for rel in html_files:
        path = ROOT / rel
        before = path.read_text(encoding="utf-8")
        after = sync_file(rel, before)
        if after != before:
            drifted.append(rel)
            if args.write:
                path.write_text(after, encoding="utf-8")

    if args.check:
        if drifted:
            print("FAIL: HTML chrome out of sync (run `python3 scripts/sync_chrome.py --write`):", file=sys.stderr)
            for rel in drifted:
                print(f"  - {rel}", file=sys.stderr)
            return 1
        print(f"OK: shared HTML chrome in sync across {len(html_files)} pages.")
        return 0

    print(f"Synced {len(drifted)} of {len(html_files)} HTML pages.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
