#!/usr/bin/env python3
"""Compile the posts from posts.org into static HTML.

Each top-level Org heading in posts.org is one blog post; its subheadings are
the post's sections, and its property drawer holds SLUG / CREATED_DATE /
LAST_MODIFIED_DATE / DRAFT. Heading tags (`:tag1:tag2:`) become post tags.

This writes index.html (the Dired listing), posts/<slug>.html for every post,
one copy per theme (the default theme at the site root, the others under
<theme>/), pygments.css, and copies images. Run from this directory:
python3 build.py
"""

from __future__ import annotations

import math
import posixpath
import re
import shutil
from datetime import datetime
from html import escape
from pathlib import Path

from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.style import Style
from pygments.token import (
    Comment,
    Error,
    Generic,
    Keyword,
    Name,
    Number,
    Operator,
    Punctuation,
    String,
    Text,
)
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parent
ORG_FILE = ROOT / "posts.org"
IMAGE_DIR = ROOT / "images"
OUT_IMAGES = ROOT / "images"

# What dired's header line says. Purely cosmetic; change it if you move the blog.
SITE = {
    "path": "/home/sdobrau/blog/posts",
    "dirName": "posts",
    "user": "sdobrau",
    "group": "sdobrau",
    "totalLine": "  total used in directory 92 available 411G",
    # Shown only by the blog-layout (HR-friendly) themes.
    "name": "Serban Dobrau's blog",
    "tagline": "What I'm working on.",
    "github": "https://github.com/sdobrau",
}

# Every theme is one CSS token set plus a layout:
#   "dired" — the Emacs frame with permissions, mode line, echo area
#   "blog"  — a conventional blog index/post: site header, titles, dates, excerpts
THEMES = [
    {
        "name": "dired",
        "label": "dired · kaolin",
        "group": "technical",
        "groupLabel": "Technical",
        "layout": "dired",
        "themeColor": "#141e1b",
        "colorScheme": "dark",
    },
    {
        "name": "mono",
        "label": "mono · light",
        "group": "technical",
        "groupLabel": "Technical",
        "layout": "blog",
        "themeColor": "#fbfbf8",
        "colorScheme": "light",
    },
]
DEFAULT_THEME = "mono"

# Dired's two dot entries. In a static site "." reloads the listing, while ".."
# is only a visual nod to the parent directory (it isn't part of the preview).
DOT_ENTRIES = [
    {
        "name": ".",
        "links": "2",
        "size": "4.0K",
        "date": "2026-12-21 22:17",
        "href": "index.html",
        "title": "Re-read this directory",
    },
    {
        "name": "..",
        "links": "8",
        "size": "4.0K",
        "date": "2026-11-08 21:47",
        "href": None,
        "title": "Parent directory (not part of this preview)",
    },
]

FAVICON = (
    "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E"
    "%3Crect width='32' height='32' rx='4' fill='%23141e1b'/%3E"
    "%3Ctext x='16' y='16' text-anchor='middle' dominant-baseline='central' "
    "font-family='monospace' font-size='20' fill='%2368f3ca'%3ES%3C/text%3E"
    "%3C/svg%3E"
)

# kaolin-mono-dark palette (from kaolin-mono-dark-theme.el / kaolin-themes-lib.el)
BG2 = "#16211c"
FG2 = "#dcded9"
FG1 = "#e9eae7"
FG4 = "#c5c9c0"
COMMENT = "#587567"
KEYWORD = "#47ba99"
BUILTIN = "#90aea1"
STRING = "#65E6a7"
CONST = "#80bcb6"
NUM = "#dbac66"
TYPE = "#47ba99"
WARNING = "#dbac66"
ERR = "#cd5c60"
DONE = "#35bf88"


class KaolinMonoDarkStyle(Style):
    """Pygments tokens mapped onto the kaolin-mono-dark palette."""

    background_color = BG2
    default_style = ""

    styles = {
        Text: FG2,
        Text.Whitespace: FG2,
        Comment: f"noitalic {COMMENT}",
        Comment.Preproc: f"noitalic {BUILTIN}",
        Comment.Special: f"noitalic {BUILTIN}",
        Keyword: KEYWORD,
        Keyword.Constant: CONST,
        Keyword.Declaration: KEYWORD,
        Keyword.Namespace: KEYWORD,
        Keyword.Reserved: KEYWORD,
        Keyword.Type: CONST,
        Name: FG2,
        Name.Attribute: CONST,
        Name.Builtin: BUILTIN,
        Name.Builtin.Pseudo: CONST,
        Name.Class: CONST,
        Name.Constant: CONST,
        Name.Decorator: WARNING,
        Name.Entity: KEYWORD,
        Name.Exception: ERR,
        Name.Function: BUILTIN,
        Name.Function.Magic: BUILTIN,
        Name.Label: BUILTIN,
        Name.Namespace: CONST,
        Name.Other: FG2,
        Name.Property: CONST,
        Name.Tag: KEYWORD,
        Name.Variable: FG2,
        Name.Variable.Class: CONST,
        Name.Variable.Global: CONST,
        Name.Variable.Instance: FG2,
        Name.Variable.Magic: CONST,
        String: STRING,
        String.Doc: BUILTIN,
        String.Escape: WARNING,
        String.Interpol: WARNING,
        String.Regex: STRING,
        String.Symbol: STRING,
        Number: KEYWORD,
        Operator: KEYWORD,
        Operator.Word: KEYWORD,
        Punctuation: BUILTIN,
        Generic.Deleted: ERR,
        Generic.Emph: f"noitalic {FG4}",
        Generic.Error: ERR,
        Generic.Heading: CONST,
        Generic.Inserted: DONE,
        Generic.Output: FG4,
        Generic.Prompt: BUILTIN,
        Generic.Strong: f"nobold {FG1}",
        Generic.Subheading: CONST,
        Generic.Traceback: ERR,
        Error: ERR,
    }


def human_size(n: int) -> str:
    """Approximate GNU ls -h rounding (round up to one decimal)."""
    if n < 1024:
        return str(n)
    units = ["K", "M", "G", "T"]
    value = float(n)
    for unit in units:
        value /= 1024.0
        if value < 1024 or unit == units[-1]:
            rounded = math.ceil(value * 10 - 1e-9) / 10
            if rounded >= 1024 and unit != units[-1]:
                continue
            return f"{rounded:.1f}{unit}".replace(".0", "")
    return str(n)


def format_listing_date(dt: datetime) -> str:
    return dt.strftime("%Y-%m-%d %H:%M")


def format_human_date(dt: datetime) -> str:
    return f"{dt.strftime('%B')} {dt.day}, {dt.year}"


IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".avif"}
ORG_TAGS_RE = re.compile(r"\s+(:[A-Za-z0-9_@#%:]+:)\s*$")
ORG_PROP_RE = re.compile(r"^\s*:([A-Za-z0-9_+-]+):\s*(.*?)\s*$")
ORG_HEADING_RE = re.compile(r"^(\*+) (.*)$")
ORG_LIST_RE = re.compile(r"^([ \t]*)([-+*]|\d+[.)])[ \t]+(.*)$")
ORG_CAPTION_RE = re.compile(r"^#\+caption:\s*(.*)$", re.I)
ORG_LINK_LINE_RE = re.compile(r"^\[\[([^\[\]]+)\](?:\[([^\[\]]*)\])?\]$")
ORG_PLAIN_IMAGE_RE = re.compile(r"^images/\S+$")
ORG_LINK_RE = re.compile(r"\[\[([^\[\]]+)\](?:\[([^\[\]]*)\])?\]")
ORG_BLOCK_RE = re.compile(
    r"^[ \t]*#\+begin_(src|example)[ \t]*([^\n]*)\n(.*?)\n[ \t]*#\+end_\1[ \t]*$",
    re.S | re.M | re.I,
)


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "post"


def parse_org_timestamp(value: str | None) -> datetime | None:
    """Parse `[2026-05-10 Sun 18:13]`, `<...>`, or an ISO date/time string."""
    if not value:
        return None
    text = value.strip()
    m = re.match(
        r"^[\[<](\d{4}-\d{2}-\d{2})(?:[^\]>]*?(\d{1,2}:\d{2}))?[^\]>]*[\]>]$",
        text,
    )
    if m:
        stamp = f"{m.group(1)} {m.group(2) or '00:00'}"
        try:
            return datetime.strptime(stamp, "%Y-%m-%d %H:%M")
        except ValueError:
            return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00")).replace(tzinfo=None)
    except ValueError:
        return None


def split_heading(text: str) -> tuple[str, list[str]]:
    """Split an Org heading into (title, tags)."""
    text = text.strip()
    m = ORG_TAGS_RE.search(text)
    if not m:
        return text, []
    tags = [tag for tag in m.group(1).strip(":").split(":") if tag]
    return text[: m.start()].rstrip(), tags


def is_image_target(target: str) -> bool:
    if target.startswith("file:"):
        target = target[5:]
    return Path(target).suffix.lower() in IMAGE_EXTS


def image_src(target: str) -> str:
    """Post pages live in posts/, so images are one directory up."""
    if target.startswith("file:"):
        target = target[5:]
    return f"../images/{Path(target).name}"


def image_html(target: str, alt: str) -> str:
    """Return clickable image HTML that opens a full-size preview."""
    src = escape(image_src(target))
    return (
        f'<a class="post-image-link" href="{src}" title="View full size">'
        f'<img src="{src}" alt="{escape(alt)}" /></a>'
    )


def org_inline(text: str) -> str:
    """Convert the inline Org markup used in posts to HTML."""
    tokens: list[str] = []

    def stash(html: str) -> str:
        tokens.append(html)
        return f"\x00{len(tokens) - 1}\x00"

    def link_repl(match: re.Match[str]) -> str:
        target = match.group(1).strip()
        desc = match.group(2)
        if target.startswith("file:"):
            target = target[5:]
        if is_image_target(target):
            alt = desc or Path(target).name
            return stash(image_html(target, alt))
        label = desc or target
        if re.match(r"https?://", target):
            return stash(
                f'<a href="{escape(target)}" target="_blank"'
                f' rel="noopener noreferrer">{escape(label)}</a>'
            )
        return stash(f'<a href="{escape(target)}">{escape(label)}</a>')

    text = ORG_LINK_RE.sub(link_repl, text)
    text = re.sub(
        r"~([^~\n]+)~",
        lambda m: stash(f"<code>{escape(m.group(1))}</code>"),
        text,
    )
    text = re.sub(
        r"=([^=\n]+)=",
        lambda m: stash(f"<code>{escape(m.group(1))}</code>"),
        text,
    )
    text = escape(text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<![\w/])/([^/\n]+?)/(?![\w/])", r"<em>\1</em>", text)
    return re.sub(
        r"\x00(\d+)\x00",
        lambda m: tokens[int(m.group(1))] if int(m.group(1)) < len(tokens) else "",
        text,
    )


def org_code_html(kind: str, args: str, code: str) -> str:
    lang = ""
    if kind == "src":
        parts = args.strip().split()
        lang = parts[0] if parts else ""
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    highlighted = highlight(code, lexer, HtmlFormatter(nowrap=True, style=KaolinMonoDarkStyle))
    label = f'<div class="code-lang" aria-hidden="true">{escape(lang)}</div>' if lang else ""
    return (
        f'<div class="codehilite">{label}<pre tabindex="0">'
        f"<code>{highlighted}</code></pre></div>"
    )


def _leading_width(text: str) -> int:
    expanded = text.expandtabs(4)
    return len(expanded) - len(expanded.lstrip(" "))


def _render_list(lines: list[str], i: int) -> tuple[str, int]:
    first = ORG_LIST_RE.match(lines[i])
    assert first is not None
    base_indent = _leading_width(first.group(1))
    ordered = first.group(2)[0].isdigit()
    items: list[dict] = []

    while i < len(lines):
        line = lines[i]
        if not line.strip():
            j = i
            while j < len(lines) and not lines[j].strip():
                j += 1
            if j < len(lines):
                nxt = ORG_LIST_RE.match(lines[j])
                if (
                    nxt
                    and _leading_width(nxt.group(1)) == base_indent
                    and nxt.group(2)[0].isdigit() == ordered
                ):
                    i = j
                    continue
            break
        m = ORG_LIST_RE.match(line)
        if m:
            indent = _leading_width(m.group(1))
            if indent < base_indent:
                break
            if indent == base_indent:
                if m.group(2)[0].isdigit() != ordered:
                    break
                items.append({"text": m.group(3), "children": []})
                i += 1
                continue
            if items:
                child, i = _render_list(lines, i)
                items[-1]["children"].append(child)
                continue
            break
        if items and line.startswith((" ", "\t")):
            items[-1]["text"] += " " + line.strip()
            i += 1
            continue
        break

    tag = "ol" if ordered else "ul"
    parts = []
    for item in items:
        text = item["text"]
        task = re.match(r"^\[([ xX])\]\s*(.*)$", text)
        if task:
            checked = task.group(1).lower() == "x"
            cls = "task-item is-done" if checked else "task-item"
            shown = "x" if checked else "\u00a0"
            box = (
                '<span class="task-box" aria-hidden="true">'
                '<span class="task-bracket">[</span>'
                f'<span class="task-mark">{shown}</span>'
                '<span class="task-bracket">]</span></span> '
            )
            inner = box + org_inline(task.group(2))
            parts.append(f'<li class="{cls}">{inner}{"".join(item["children"])}</li>')
        else:
            parts.append(f'<li>{org_inline(text)}{"".join(item["children"])}</li>')
    return f"<{tag}>" + "".join(parts) + f"</{tag}>", i


def org_to_html(body: str) -> str:
    """Convert the Org body of one post into HTML."""
    blocks: list[str] = []

    def stash_block(match: re.Match[str]) -> str:
        code = re.sub(r"(?m)^,(?=\*|#\+)", "", match.group(3))
        blocks.append(org_code_html(match.group(1).lower(), match.group(2), code))
        return f"\n\n@@ORGBLOCK{len(blocks) - 1}@@\n\n"

    text = ORG_BLOCK_RE.sub(stash_block, body)
    lines = text.split("\n")
    out: list[str] = []
    para: list[str] = []
    caption: str | None = None
    i = 0

    def flush_para() -> None:
        nonlocal para
        if para:
            joined = " ".join(part.strip() for part in para).strip()
            if joined:
                out.append(f"<p>{org_inline(joined)}</p>")
            para = []

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        block = re.match(r"^@@ORGBLOCK(\d+)@@$", stripped)
        if block:
            flush_para()
            out.append(blocks[int(block.group(1))])
            i += 1
            continue
        if not stripped:
            flush_para()
            i += 1
            continue
        if stripped == ":PROPERTIES:":
            flush_para()
            i += 1
            while i < len(lines) and lines[i].strip() != ":END:":
                i += 1
            i += 1
            continue
        heading = ORG_HEADING_RE.match(line)
        if heading:
            flush_para()
            title, _tags = split_heading(heading.group(2))
            level = max(1, min(6, len(heading.group(1)) - 1))
            out.append(f"<h{level}>{org_inline(title)}</h{level}>")
            i += 1
            continue
        caption_m = ORG_CAPTION_RE.match(stripped)
        if caption_m:
            caption = caption_m.group(1).strip()
            i += 1
            continue
        if re.match(r"^-{5,}$", stripped):
            flush_para()
            out.append("<hr />")
            i += 1
            continue
        link_line = ORG_LINK_LINE_RE.match(stripped)
        if link_line and is_image_target(link_line.group(1).strip()):
            flush_para()
            target = link_line.group(1).strip()
            alt = (link_line.group(2) or caption or Path(target).name).strip()
            out.append(f'<p>{image_html(target, alt)}</p>')
            caption = None
            i += 1
            continue
        if ORG_PLAIN_IMAGE_RE.match(stripped) and is_image_target(stripped):
            flush_para()
            alt = (caption or Path(stripped).name).strip()
            out.append(f'<p>{image_html(stripped, alt)}</p>')
            caption = None
            i += 1
            continue
        if stripped.lower() == "#+begin_quote":
            flush_para()
            inner: list[str] = []
            i += 1
            while i < len(lines) and lines[i].strip().lower() != "#+end_quote":
                inner.append(lines[i])
                i += 1
            i += 1
            out.append(f"<blockquote>{org_to_html(chr(10).join(inner))}</blockquote>")
            continue
        if ORG_LIST_RE.match(line):
            flush_para()
            list_html, i = _render_list(lines, i)
            out.append(list_html)
            continue
        if stripped.startswith("#+"):
            i += 1
            continue
        para.append(stripped)
        i += 1
    flush_para()
    return "\n".join(out)


def collect_images(*bodies: str) -> set[str]:
    images: set[str] = set()
    for body in bodies:
        for match in ORG_LINK_RE.finditer(body):
            target = match.group(1).strip()
            if target.startswith("file:"):
                target = target[5:]
            if Path(target).suffix.lower() in IMAGE_EXTS:
                images.add(Path(target).name)
        for line in body.splitlines():
            stripped = line.strip()
            if ORG_PLAIN_IMAGE_RE.match(stripped) and is_image_target(stripped):
                images.add(Path(stripped).name)
    return images


def org_excerpt(body: str, limit: int = 180) -> str:
    """First bit of prose from an Org post, with markup/code/images stripped."""
    text = re.sub(
        r"^[ \t]*#\+begin_(src|example).*?^[ \t]*#\+end_\1[ \t]*$",
        "",
        body,
        flags=re.S | re.M | re.I,
    )
    text = re.sub(r"^#\+.*$", "", text, flags=re.M)
    text = re.sub(r"^\[\[[^\[\]]+\]\](?:\[[^\[\]]*\])?\]\]\s*$", "", text, flags=re.M)
    text = re.sub(r"^[ \t]*images/\S+[ \t]*$", "", text, flags=re.M)
    lines = []
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith(("*", ":", "|")) or re.match(r"^-{5,}$", line):
            continue
        line = re.sub(r"^([-+]|\d+[.)])\s+", "", line)
        line = re.sub(r"^\[[ xX]\]\s*", "", line)
        line = ORG_LINK_RE.sub(lambda m: m.group(2) or "", line)
        line = re.sub(r"~([^~\n]+)~", r"\1", line)
        line = re.sub(r"=([^=\n]+)=", r"\1", line)
        line = re.sub(r"(?<![\w*])\*([^*\n]+?)\*(?![\w*])", r"\1", line)
        line = re.sub(r"(?<![\w/])/([^/\n]+?)/(?![\w/])", r"\1", line)
        lines.append(line)
        if sum(len(item) for item in lines) > limit + 40:
            break
    joined = re.sub(r"\s+", " ", " ".join(lines)).strip()
    if len(joined) > limit:
        cut = joined[:limit].rsplit(" ", 1)[0].rstrip(",;:.- ")
        joined = cut + "…"
    return joined


def parse_org_posts(path: Path) -> list[dict]:
    """Split posts.org into post dicts (one per top-level heading)."""
    lines = path.read_text(encoding="utf-8").splitlines()
    chunks: list[dict] = []
    current = None
    for line in lines:
        if re.match(r"^\* ", line):
            current = {"heading": line, "lines": []}
            chunks.append(current)
        elif current is not None:
            current["lines"].append(line)

    posts = []
    for chunk in chunks:
        heading_text, tags = split_heading(chunk["heading"][2:])
        body_lines = chunk["lines"]
        idx = 0
        while idx < len(body_lines) and not body_lines[idx].strip():
            idx += 1
        props: dict[str, str] = {}
        if idx < len(body_lines) and body_lines[idx].strip() == ":PROPERTIES:":
            idx += 1
            while idx < len(body_lines) and body_lines[idx].strip() != ":END:":
                prop = ORG_PROP_RE.match(body_lines[idx])
                if prop:
                    props[prop.group(1).upper()] = prop.group(2).strip()
                idx += 1
            if idx < len(body_lines):
                idx += 1
        body = "\n".join(body_lines[idx:]).strip("\n")
        date = parse_org_timestamp(props.get("CREATED_DATE"))
        if date is None:
            date = datetime.fromtimestamp(path.stat().st_mtime).replace(
                second=0, microsecond=0
            )
        updated = parse_org_timestamp(props.get("LAST_MODIFIED_DATE"))
        slug = props.get("SLUG") or slugify(heading_text)
        draft = props.get("DRAFT", "").strip().lower() in {"t", "true", "yes", "1"}
        chunk_size = len("\n".join([chunk["heading"]] + body_lines).encode("utf-8"))
        posts.append(
            {
                "slug": slug,
                "file": f"{slug}.org",
                "title": heading_text,
                "tags": tags,
                "date": format_listing_date(date),
                "dateHuman": format_human_date(date),
                "dateIso": date.strftime("%Y-%m-%d"),
                "updatedHuman": format_human_date(updated) if updated else None,
                "updatedIso": updated.strftime("%Y-%m-%d") if updated else None,
                "draft": draft,
                "size": human_size(chunk_size),
                "bytes": chunk_size,
                "summary": props.get("SUMMARY") or org_excerpt(body),
                "html": org_to_html(body),
                "source": body,
            }
        )
    return posts


# HTML -----------------------------------------------------------------------


SYNTAX_VARS = {
    "#16211C": "--syn-bg",
    "#DCDED9": "--syn-text",
    "#E9EAE7": "--syn-strong",
    "#C5C9C0": "--syn-muted",
    "#587567": "--syn-comment",
    "#47BA99": "--syn-keyword",
    "#80BCB6": "--syn-const",
    "#90AEA1": "--syn-builtin",
    "#65E6A7": "--syn-string",
    "#DBAC66": "--syn-warning",
    "#CD5C60": "--syn-error",
    "#35BF88": "--syn-done",
    "#FFFFCC": "--syn-hll",
    "#FFFFC0": "--syn-hll",
    "#000000": "--syn-text",
}


def pygments_css() -> str:
    """Pygments token rules, with palette colours replaced by CSS variables so
    every theme can restyle syntax highlighting."""
    formatter = HtmlFormatter(style=KaolinMonoDarkStyle)
    css = formatter.get_style_defs(".codehilite")

    def to_var(match: re.Match[str]) -> str:
        var = SYNTAX_VARS.get(match.group(0).upper())
        return f"var({var})" if var else match.group(0)

    css = re.sub(r"#[0-9A-Fa-f]{6}", to_var, css)
    return (
        "/* Generated by build.py — Pygments tokens as theme variables. */\n"
        + css
        + "\n"
    )


def theme_root(theme_name: str) -> str:
    """Site-relative directory for a theme; the default theme lives at the root."""
    return "" if theme_name == DEFAULT_THEME else f"{theme_name}/"


def theme_href(current_theme: str, page_rel: str, target_theme: str) -> str:
    """Relative link from one theme's copy of a page to another theme's copy."""
    current_path = theme_root(current_theme) + page_rel
    target_path = theme_root(target_theme) + page_rel
    current_dir = posixpath.dirname(current_path) or "."
    return posixpath.relpath(target_path, current_dir)


def page_head(title: str, asset_prefix: str = "", theme_name: str = DEFAULT_THEME) -> str:
    theme = next(t for t in THEMES if t["name"] == theme_name)
    return f"""<!doctype html>
<html lang="en" data-theme="{theme["name"]}" data-layout="{theme["layout"]}">
  <head>
    <meta charset="utf-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1" />
    <meta name="color-scheme" content="{theme["colorScheme"]}" />
    <meta name="theme-color" content="{theme["themeColor"]}" />
    <title>{escape(title)}</title>
    <link rel="icon" href="{FAVICON}" />
    <link rel="preload" href="{asset_prefix}fonts/LiberationMono-Regular.ttf" as="font" type="font/ttf" crossorigin />
    <script>
      if (document.fonts && document.fonts.ready) {{
        document.documentElement.classList.add("fonts-loading");
        document.fonts.ready.then(function () {{
          document.documentElement.classList.remove("fonts-loading");
        }});
      }}
    </script>
    <link rel="stylesheet" href="{asset_prefix}pygments.css" />
    <link rel="stylesheet" href="{asset_prefix}styles.css" />
    <link rel="stylesheet" href="{asset_prefix}themes.css" />
  </head>
"""


def theme_picker(theme_name: str, page_rel: str) -> str:
    links = []
    for theme in THEMES:
        href = theme_href(theme_name, page_rel, theme["name"])
        current = ' aria-current="true"' if theme["name"] == theme_name else ""
        links.append(
            f'<a href="{escape(href)}" title="{escape(theme["label"])}"{current}>'
            f'{escape(theme["name"])}</a>'
        )
    return f"""<span class="theme-picker" role="group" aria-label="Site theme">
          <span class="theme-picker-label">Theme: </span>
          {" ".join(links)}
        </span>"""


def site_header(prefix: str = "", theme_name: str = DEFAULT_THEME, page_rel: str = "index.html") -> str:
    return f"""      <header class="site-header">
        <div class="site-header-top">
          <a class="site-title" href="{prefix}index.html">{escape(SITE["name"])}</a>
          <nav class="site-nav" aria-label="Site">
            <a href="{escape(SITE["github"])}" rel="me">GitHub</a>
            {theme_picker(theme_name, page_rel)}
          </nav>
        </div>
        <p class="site-tagline">{escape(SITE["tagline"])}</p>
      </header>
"""


def mode_line(
    buffer_label: str,
    position: str,
    mode_name: str,
    buffer_href: str | None = None,
    theme_name: str = DEFAULT_THEME,
    page_rel: str = "index.html",
) -> str:
    if buffer_href:
        buffer = (
            f'<a class="ml-buffer" href="{buffer_href}" '
            f'title="Back to dired listing">{escape(buffer_label)}</a>'
        )
    else:
        buffer = f'<span class="ml-buffer">{escape(buffer_label)}</span>'
    return f"""      <div class="mode-line" aria-label="Mode line">
        <span class="ml-flags">-UUU:----F1</span>
        <span class="ml-buffer-wrap">{buffer}</span>
        <span class="ml-position">{escape(position)}</span>
        <span class="ml-mode">{escape(mode_name)}</span>
        {theme_picker(theme_name, page_rel)}
      </div>
"""


def perm_html(perm: str) -> str:
    chars = []
    for index, char in enumerate(perm):
        if index == 0:
            cls = "p-dir" if char == "d" else "p-type"
        elif char == "r":
            cls = "p-read"
        elif char == "w":
            cls = "p-write"
        elif char == "x":
            cls = "p-exec"
        else:
            cls = "p-none"
        chars.append(f'<span class="{cls}">{escape(char)}</span>')
    return "".join(chars)


def name_html(name: str, is_dir: bool) -> str:
    if is_dir:
        return escape(name)
    dot = name.rfind(".")
    if dot <= 0:
        return escape(name)
    return escape(name[:dot]) + f'<span class="suffix">{escape(name[dot:])}</span>'


def row_inner(entry: dict, *, is_dir: bool) -> str:
    return (
        '<span class="mark" aria-hidden="true"></span>'
        f'<span class="perm">{perm_html(entry["perm"])}</span>'
        f'<span class="links">{escape(entry["links"])}</span>'
        f'<span class="owner">{escape(SITE["user"])}</span>'
        f'<span class="group">{escape(SITE["group"])}</span>'
        f'<span class="size">{escape(entry["size"])}</span>'
        f'<span class="date">{escape(entry["date"])}</span>'
        f'<span class="name">{name_html(entry["name"], is_dir)}</span>'
    )


def listing_row(post: dict, *, current: bool = False) -> str:
    entry = {
        "name": post["file"],
        "perm": "-rw-r--r--",
        "links": "1",
        "size": post["size"],
        "date": post["date"],
    }
    href = f'posts/{escape(post["slug"])}.html'
    cls = "dired-row is-current" if current else "dired-row"
    tags = "".join(
        f'<span class="tag">#{escape(tag)}</span>' for tag in post.get("tags", [])
    )
    return (
        f'        <a class="{cls}" href="{href}" '
        f'aria-label="Open {escape(post["file"])}: {escape(post["title"])}">'
        f'{row_inner(entry, is_dir=False)}'
        f'<span class="row-title">{escape(post["title"])}</span>'
        f'<span class="row-date"><time datetime="{escape(post["dateIso"])}">'
        f'{escape(post["dateHuman"])}</time></span>'
        f'<span class="row-tags">{tags}</span>'
        f'<span class="row-excerpt">{escape(post["summary"])}</span>'
        f"</a>"
    )


def dot_row(entry: dict) -> str:
    data = {
        "name": entry["name"],
        "perm": "drwxr-xr-x",
        "links": entry["links"],
        "size": entry["size"],
        "date": entry["date"],
    }
    inner = row_inner(data, is_dir=True)
    if entry["href"]:
        return (
            f'        <a class="dired-row is-dir" href="{entry["href"]}" '
            f'aria-label="{escape(entry["title"])}" title="{escape(entry["title"])}">'
            f"{inner}</a>"
        )
    return (
        f'        <span class="dired-row is-dir is-static" '
        f'title="{escape(entry["title"])}">{inner}</span>'
    )


def render_listing(posts: list[dict], theme_name: str = DEFAULT_THEME) -> str:
    page_rel = "index.html"
    asset_prefix = "../" * (theme_root(theme_name) + page_rel).count("/")
    rows = [dot_row(entry) for entry in DOT_ENTRIES]
    rows.extend(
        listing_row(post, current=(index == 0)) for index, post in enumerate(posts)
    )
    rows_html = "\n".join(rows)
    echo = """      <div class="echo-area is-hint" role="note">
        <span class="hint"><span class="hint-desc">click a file to open its post</span></span>
      </div>"""
    return f"""{page_head(SITE["name"], asset_prefix, theme_name)}  <body>
    <div class="frame">
      <main class="buffer">
{site_header(theme_name=theme_name, page_rel=page_rel)}        <section class="listing" aria-label="Dired listing of blog posts">
          <header class="dired-header" aria-hidden="true">
            <div class="dired-line">  {escape(SITE["path"])}:</div>
            <div class="dired-line">{escape(SITE["totalLine"])}</div>
          </header>
{rows_html}
        </section>
      </main>
{mode_line(SITE["dirName"], "All", "(Dired by name)", theme_name=theme_name, page_rel=page_rel)}{echo}
    </div>
  </body>
</html>
"""


def image_lightbox() -> str:
    """Return the full-size image dialog and its click handler."""
    return """    <dialog class="image-lightbox" id="image-lightbox" aria-label="Full-size image">
      <button type="button" class="image-lightbox-close" aria-label="Close full-size image">&times;</button>
      <img class="image-lightbox-img" alt="" />
    </dialog>
    <script>
      (function () {
        var dialog = document.getElementById("image-lightbox");
        if (!dialog || typeof dialog.showModal !== "function") {
          return;
        }
        var dialogImg = dialog.querySelector(".image-lightbox-img");
        document.querySelectorAll(".post-body a.post-image-link").forEach(function (link) {
          link.addEventListener("click", function (event) {
            if (event.defaultPrevented || event.button !== 0 ||
                event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) {
              return;
            }
            var img = link.querySelector("img");
            if (!img) {
              return;
            }
            event.preventDefault();
            dialogImg.src = link.getAttribute("href");
            dialogImg.alt = img.getAttribute("alt") || "";
            dialog.showModal();
          });
        });
        dialog.addEventListener("click", function (event) {
          if (event.target === dialog ||
              event.target.closest(".image-lightbox-close")) {
            dialog.close();
          }
        });
      })();
    </script>
"""


def render_post_page(post: dict, theme_name: str = DEFAULT_THEME) -> str:
    page_rel = f"posts/{post['slug']}.html"
    asset_prefix = "../" * (theme_root(theme_name) + page_rel).count("/")
    post_html = post["html"].replace(
        'src="../images/', f'src="{asset_prefix}images/'
    ).replace(
        'href="../images/', f'href="{asset_prefix}images/'
    )
    draft = (
        '\n              <span class="meta-sep" aria-hidden="true">·</span>'
        '\n              <span class="post-draft">draft</span>'
        if post["draft"]
        else ""
    )
    tags = "".join(
        f'<span class="tag">#{escape(tag)}</span>' for tag in post.get("tags", [])
    )
    tags_block = (
        f'\n              <span class="post-tags" aria-label="Tags">{tags}</span>'
        if tags
        else ""
    )
    updated = (
        '\n              <span class="meta-sep" aria-hidden="true">·</span>'
        f'\n              <span class="post-updated">updated '
        f'<time datetime="{escape(post["updatedIso"])}">{escape(post["updatedHuman"])}</time></span>'
        if post.get("updatedHuman")
        else ""
    )
    echo = """      <div class="echo-area is-hint" role="note">
        <a class="hint hint-link" href="../index.html"><span class="hint-key">←</span><span class="hint-desc">back to dired</span></a>
      </div>"""
    return f"""{page_head(f"{post['title']} — {SITE['name']}", asset_prefix, theme_name)}  <body>
    <div class="frame">
      <main class="buffer">
{site_header("../", theme_name, page_rel)}        <article class="post">
          <a class="post-path" href="../index.html" title="Back to all posts"><span class="path-dired"><span class="arrow" aria-hidden="true">←</span>{escape(SITE["path"])}/{escape(post["file"])}</span><span class="path-blog"><span class="arrow" aria-hidden="true">←</span>All posts</span></a>
          <div class="post-main">
            <h1 class="post-title">{escape(post["title"])}</h1>
            <div class="post-meta">
              <time class="post-date" datetime="{escape(post["dateIso"])}"><span class="date-dired">{escape(post["date"])}</span><span class="date-blog">{escape(post["dateHuman"])}</span></time>{draft}{updated}{tags_block}
            </div>
            <div class="post-body">{post_html}</div>
          </div>
        </article>
      </main>
{mode_line(post["file"], "Top", "(Org)", buffer_href="../index.html", theme_name=theme_name, page_rel=page_rel)}{echo}
    </div>
{image_lightbox()}  </body>
</html>
"""


def main() -> None:
    posts = []
    if ORG_FILE.exists():
        posts = parse_org_posts(ORG_FILE)
    else:
        print(f"warning: {ORG_FILE} not found")

    OUT_IMAGES.mkdir(exist_ok=True)
    for image in sorted(collect_images(*(post["source"] for post in posts))):
        src = IMAGE_DIR / image
        dst = OUT_IMAGES / image
        if not src.exists():
            print(f"warning: image not found: {src}")
        elif src.resolve() != dst.resolve():
            shutil.copy2(src, OUT_IMAGES / image)

    for theme in THEMES:
        theme_name = theme["name"]
        base = ROOT / theme_root(theme_name)
        posts_dir = base / "posts"
        posts_dir.mkdir(parents=True, exist_ok=True)
        for old in posts_dir.glob("*.html"):
            old.unlink()
        for post in posts:
            (posts_dir / f"{post['slug']}.html").write_text(
                render_post_page(post, theme_name), encoding="utf-8"
            )
        (base / "index.html").write_text(
            render_listing(posts, theme_name), encoding="utf-8"
        )

    (ROOT / "pygments.css").write_text(pygments_css(), encoding="utf-8")
    (ROOT / "theme.js").unlink(missing_ok=True)
    print(f"built {len(posts)} posts x {len(THEMES)} themes:")
    for post in posts:
        print(f"  posts/{post['slug']}.html  ({post['size']}, {post['date']})")


if __name__ == "__main__":
    main()
