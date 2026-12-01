# Copyright (c) 2026 Rivija Pesara Wijesundara
# SPDX-License-Identifier: MIT

#!/usr/bin/env python3
"""Build the blog into _site/.

    python3 build.py              build the site into _site/
    python3 build.py serve        build, serve it at http://localhost:8000 and rebuild on every save
    python3 build.py new "Title"  start a new post in content/posts/ (as a draft)

Add --drafts to include posts marked `draft: true`, and --port N to serve on another port.
Needs: pip3 install -r requirements.txt   (markdown, pygments, pyyaml)
"""

import datetime as dt
import hashlib
import html
import http.server
import json
import re
import shutil
import sys
import threading
import time
from email.utils import format_datetime
from pathlib import Path

import markdown
import yaml
from pygments import highlight
from pygments.formatters import HtmlFormatter
from pygments.lexers import TextLexer, get_lexer_by_name
from pygments.util import ClassNotFound

ROOT = Path(__file__).resolve().parent
CONTENT = ROOT / "content"
THEME = ROOT / "theme"
STATIC = ROOT / "static"
OUT = ROOT / "_site"

CODE_STYLE = "lovelace"  # Pygments colour scheme for code blocks
KATEX = "https://cdn.jsdelivr.net/npm/katex@0.16.11/dist"
FONTS = ("https://fonts.googleapis.com/css2?family=IBM+Plex+Mono:ital,wght@0,400;0,500;0,600;1,400"
         "&family=Source+Serif+4:ital,opsz,wght@0,8..60,400;0,8..60,600;1,8..60,400&display=swap")

e = html.escape


# ---------------------------------------------------------------- Markdown

# Fenced code blocks, inline code, then maths. Code is matched first so that a `$` inside
# code is never mistaken for maths.
TOKENS = re.compile(
    r"(?P<fence>^(?P<tick>```|~~~)[ \t]*(?P<info>[^\n]*)\n(?P<code>.*?)^(?P=tick)[ \t]*$)"
    r"|(?P<inline>`[^`\n]+`)"
    r"|(?P<display>\$\$.+?\$\$)"
    r"|(?P<math>(?<![\\$\w])\$(?=\S)[^$\n]+?(?<=\S)\$(?![\w$])|\\\(.+?\\\))",
    re.S | re.M)

_md = markdown.Markdown(
    extensions=["fenced_code", "codehilite", "tables", "toc", "attr_list",
                "footnotes", "sane_lists", "smarty", "md_in_html"],
    extension_configs={"codehilite": {"css_class": "hl", "guess_lang": False}})
_md_inline = markdown.Markdown(extensions=["smarty"])


def code_block(info, code):
    """Highlight one fenced block. The info string is a language, then optional title="..."."""
    lang = info.split()[0] if info.split() else ""
    title = re.search(r'title="([^"]*)"', info)
    try:
        lexer = get_lexer_by_name(lang) if lang else TextLexer()
    except ClassNotFound:
        lexer = TextLexer()
    body = highlight(code, lexer, HtmlFormatter(nowrap=True))
    attrs = f' data-lang="{e(lang)}"' if lang else ""
    if title:
        attrs += f' data-title="{e(title.group(1))}"'
    return f'<div class="hl"{attrs}><pre><code>{body}</code></pre></div>'


def render_markdown(text):
    """Markdown to HTML. Returns (html, has_maths)."""
    stash = []

    def hide(m):
        if m.group("inline"):
            return m.group(0)
        if m.group("fence"):
            stash.append(code_block(m.group("info"), m.group("code")))
            return f"\n\nSTASHED{len(stash) - 1}X\n\n"
        kind = "math display" if m.group("display") else "math"
        stash.append(f'<span class="{kind}">{e(m.group(0), quote=False)}</span>')
        return f"STASHED{len(stash) - 1}X"

    text = TOKENS.sub(hide, text)
    _md.reset()
    out = _md.convert(text)

    def show(m):
        return stash[int(m.group(1))]

    out = re.sub(r"<p>STASHED(\d+)X</p>",
                 lambda m: (show(m) if show(m).startswith("<div")
                            else f'<div class="math-block">{show(m)}</div>'), out)
    out = re.sub(r"STASHED(\d+)X", show, out)
    out = out.replace("<table>", '<div class="table-wrap"><table>').replace("</table>", "</table></div>")
    out = out.replace("<img ", '<img loading="lazy" ')
    return out, 'class="math' in out


def inline_md(text):
    """One line of Markdown (links, emphasis, code) without the <p> around it."""
    _md_inline.reset()
    out = _md_inline.convert(str(text).strip())
    return re.sub(r"^<p>(.*)</p>$", r"\1", out, flags=re.S)


def plain_text(fragment):
    fragment = re.sub(r'<span class="math[^"]*">.*?</span>', "", fragment, flags=re.S)
    return html.unescape(re.sub(r"<[^>]+>", "", fragment)).strip()


def shorten(text, limit=230):
    if len(text) <= limit:
        return text
    return text[:limit].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


# ---------------------------------------------------------------- Content

def read_front_matter(path):
    text = path.read_text(encoding="utf-8")
    m = re.match(r"---[ \t]*\n(.*?)\n---[ \t]*\n", text, re.S)
    if not m:
        return {}, text
    try:
        meta = yaml.safe_load(m.group(1)) or {}
    except yaml.YAMLError as err:
        sys.exit(f"{path.relative_to(ROOT)}: the front matter between the --- lines isn't valid YAML.\n{err}")
    return meta, text[m.end():]


def as_date(value, path):
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    try:
        return dt.date.fromisoformat(str(value))
    except ValueError:
        sys.exit(f"{path.relative_to(ROOT)}: date must look like 2026-10-24, not {value!r}")


def tag_slug(tag):
    return re.sub(r"[^a-z0-9]+", "-", tag.lower().replace("+", "p")).strip("-")


def load_posts(drafts):
    posts = []
    for path in sorted((CONTENT / "posts").glob("*.md")):
        meta, body = read_front_matter(path)
        if meta.get("draft") and not drafts:
            continue
        named = re.match(r"(\d{4}-\d{2}-\d{2})-(.+)", path.stem)
        if not meta.get("title"):
            sys.exit(f"{path.relative_to(ROOT)}: add a title: line to the front matter")
        if not (meta.get("date") or named):
            sys.exit(f"{path.relative_to(ROOT)}: add a date: line, or start the file name with the date")
        slug = meta.get("slug") or (named.group(2) if named else path.stem)
        body_html, has_math = render_markdown(body)
        paragraphs = [plain_text(p) for p in re.findall(r"<p>(.*?)</p>", body_html, re.S)]
        words = len(re.findall(r"\w+", re.sub(r"^```.*?^```", "", body, flags=re.S | re.M)))
        posts.append({
            "title": str(meta["title"]),
            "date": as_date(meta.get("date") or named.group(1), path),
            "slug": slug,
            "url": f"/posts/{slug}/",
            "tags": [str(t).lower() for t in meta.get("tags") or []],
            "cover": meta.get("cover"),
            "summary": meta.get("summary") or shorten(next((p for p in paragraphs if len(p) > 40), "")),
            "html": body_html,
            "math": has_math,
            "minutes": max(1, round(words / 220)),
            "draft": bool(meta.get("draft")),
        })
    posts.sort(key=lambda p: (p["date"], p["title"]), reverse=True)
    return posts


def load_pages():
    pages = []
    for path in sorted((CONTENT / "pages").glob("*.md")):
        meta, body = read_front_matter(path)
        body_html, has_math = render_markdown(body)
        pages.append({"name": path.stem, "title": meta.get("title", path.stem.title()),
                      "description": meta.get("description", ""), "html": body_html, "math": has_math})
    return pages


def load_updates():
    """content/updates.log: one update per line, `YYYY-MM-DD  text`. Lines starting with # are notes."""
    path = CONTENT / "updates.log"
    items = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        date, _, text = line.partition(" ")
        items.append({"date": as_date(date, path), "html": inline_md(text)})
    items.sort(key=lambda u: u["date"], reverse=True)
    return items


def load_projects():
    return yaml.safe_load((CONTENT / "projects.yaml").read_text(encoding="utf-8")) or []


# ---------------------------------------------------------------- Templates

def ps1(command):
    return f'<p class="cmd"><span class="ps1">$</span> {e(command)}</p>'


def avatar(cfg, extra=""):
    cls = f"avatar {extra}".strip()
    if cfg.get("avatar"):
        return f'<img class="{cls}" src="{e(cfg["avatar"])}" alt="{e(cfg["name"])}" width="96" height="96">'
    return f'<span class="{cls} avatar-initials" aria-hidden="true">{e(cfg.get("initials", ""))}</span>'


def links_html(cfg):
    items = "".join(f'<li><a href="{e(link["url"])}">{e(link["label"])}</a></li>' for link in cfg.get("links", []))
    return f'<ul class="links">{items}</ul>'


def meta_html(post):
    tags = "".join(f'<a class="tag" href="/tags/{tag_slug(t)}/">#{e(t)}</a>' for t in post["tags"])
    draft = '<span class="draft">draft</span>' if post["draft"] else ""
    return (f'<p class="meta"><time datetime="{post["date"]}">{post["date"]}</time>'
            f'{tags}<span>{post["minutes"]} min read</span>{draft}</p>')


def box(command, body):
    return (f'<section class="box"><h2 class="box-title"><span class="ps1">$</span> {e(command)}</h2>'
            f'<div class="box-body">{body}</div></section>')


def sidebar_html(cfg, site, show_who):
    parts = []
    if show_who:
        parts.append(box("whoami", (
            f'<div class="who">{avatar(cfg, "small")}<div><div class="who-name">{e(cfg["name"])}</div>'
            f'<div class="who-role">{e(cfg["short_role"])}</div></div></div>'
            f'<p>{inline_md(cfg["bio"])}</p><a href="/about/">more about me →</a>')))
    if site["updates"]:
        n = cfg.get("sidebar_updates", 5)
        items = "".join(f'<li><time datetime="{u["date"]}">{u["date"]}</time>{u["html"]}</li>'
                        for u in site["updates"][:n])
        parts.append(box(f"tail -n {n} updates.log",
                         f'<ul class="updates">{items}</ul><a class="box-more" href="/updates/">cat updates.log →</a>'))
    if site["tags"]:
        items = "".join(f'<li><a href="/tags/{tag_slug(t)}/">#{e(t)}</a><span class="count">{len(ps)}</span></li>'
                        for t, ps in site["tags"])
        parts.append(box("ls tags/", f'<ul class="tag-list">{items}</ul>'))
    if site["projects"]:
        items = "".join(f'<li><a href="/projects/#{e(p["id"])}">{e(p["name"])}/</a></li>' for p in site["projects"])
        parts.append(box("ls projects/", f'<ul class="project-list">{items}</ul>'))
    return f'<aside class="sidebar" aria-label="Sidebar">{"".join(parts)}</aside>'


def shell(cfg, site, *, path, main, title=None, description=None, cwd=None,
          math=False, show_who=True, kind="website"):
    full_title = f"{title} · {cfg['title']}" if title else f"{cfg['title']} · {cfg['short_role']}"
    description = description or cfg["description"]
    cwd = cwd or ("~" if path == "/" else "~/" + path.strip("/"))
    section = ("/" if path == "/" or path.startswith(("/posts/", "/archive/", "/tags/"))
               else "/" + path.strip("/").split("/")[0] + "/")
    current = ' aria-current="page"'
    nav = "".join(f'<a href="{e(n["url"])}"{current if n["url"] == section else ""}>{e(n["label"])}</a>'
                  for n in cfg["nav"])
    maths = (f'<link rel="stylesheet" href="{KATEX}/katex.min.css">'
             f'<script defer src="{KATEX}/katex.min.js"></script>') if math else ""
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(full_title)}</title>
<meta name="description" content="{e(description)}">
<meta name="author" content="{e(cfg['author'])}">
<link rel="canonical" href="{cfg['url']}{path}">
<meta property="og:type" content="{kind}">
<meta property="og:title" content="{e(title or cfg['title'])}">
<meta property="og:description" content="{e(description)}">
<meta property="og:url" content="{cfg['url']}{path}">
<link rel="icon" href="/favicon.svg" type="image/svg+xml">
<link rel="alternate" type="application/rss+xml" title="{e(cfg['title'])}" href="/feed.xml">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="{FONTS}">
<link rel="stylesheet" href="/assets/style.css?v={site['version']}">
{maths}<script defer src="/assets/site.js?v={site['version']}"></script>
</head>
<body>
<a class="skip" href="#main">Skip to content</a>
<header class="site-header">
  <div class="wrap header-inner">
    <a class="brand" href="/"><span class="host">{e(cfg['prompt_user'])}@{e(cfg['prompt_host'])}</span>:<span class="path">{e(cwd)}</span>$<span class="cursor" aria-hidden="true"></span></a>
    <nav class="nav" aria-label="Main">{nav}</nav>
  </div>
</header>
<div class="wrap layout">
<main id="main" class="main">
{main}
</main>
</div>
<footer class="site-footer">
  <div class="wrap">
    <p><span class="ps1">$</span> exit</p>
    <p>© {site['year']} {e(cfg['author'])} · <a href="/feed.xml">rss</a> · <a href="/archive/">archive</a> · <a href="{e(cfg['source'])}">source</a></p>
  </div>
</footer>
</body>
</html>
"""


def post_card(post):
    cover = (f'<a class="card-cover" href="{post["url"]}" tabindex="-1" aria-hidden="true">'
             f'<img src="{e(post["cover"])}" alt="" width="1200" height="520" loading="lazy"></a>'
             if post["cover"] else "")
    return (f'<article class="card">{cover}'
            f'<h2 class="card-title"><a href="{post["url"]}">{e(post["title"])}</a></h2>'
            f'{meta_html(post)}<p class="card-excerpt">{e(post["summary"])}</p>'
            f'<a class="card-more" href="{post["url"]}"><span class="ps1">$</span> cat {e(post["slug"])}.md</a>'
            f'</article>')


def listing(posts):
    rows = []
    for year in sorted({p["date"].year for p in posts}, reverse=True):
        items = "".join(
            f'<li><time datetime="{p["date"]}">{p["date"]}</time><a class="title" href="{p["url"]}">{e(p["title"])}</a>'
            f'<span class="tags">{" ".join("#" + e(t) for t in p["tags"])}</span></li>'
            for p in posts if p["date"].year == year)
        rows.append(f'<h2 class="year">{year}</h2><ul class="listing">{items}</ul>')
    return "".join(rows)


def home_page(cfg, site):
    posts = site["posts"]
    shown = posts[:cfg.get("home_posts", 10)]
    more = (f'<p class="card-more"><a href="/archive/">ls -l posts/ — all {len(posts)} posts →</a></p>'
            if len(posts) > len(shown) else "")
    main = f"""<section class="intro" aria-label="About me">
{ps1("whoami")}
<div class="intro-body">{avatar(cfg)}<div>
<h1>{e(cfg['name'])}</h1>
<p class="role">{e(cfg['role'])}</p>
<p>{inline_md(cfg['intro'])}</p>
{links_html(cfg)}
</div></div>
</section>
<section class="posts" aria-label="Latest posts">
{ps1("ls -t posts/")}
{"".join(post_card(p) for p in shown)}{more}
</section>"""
    return shell(cfg, site, path="/", main=main, show_who=False)


def post_page(cfg, site, post, newer, older):
    cover = (f'<figure class="post-cover"><img src="{e(post["cover"])}" alt="" width="1200" height="520"></figure>'
             if post["cover"] else "")
    pager = ""
    if older:
        pager += (f'<a class="older" href="{older["url"]}"><span class="dir">← older</span>'
                  f'{e(older["title"])}</a>')
    if newer:
        pager += (f'<a class="newer" href="{newer["url"]}"><span class="dir">newer →</span>'
                  f'{e(newer["title"])}</a>')
    main = f"""<article class="post">
{ps1(f"cat posts/{post['slug']}.md")}
<header class="post-header"><h1>{e(post['title'])}</h1>{meta_html(post)}</header>
{cover}
<div class="prose">
{post['html']}
</div>
<footer class="post-foot">
<p><span class="ps1">$</span> echo $EOF — thanks for reading. Questions or corrections? <a href="/about/#contact">Get in touch</a>.</p>
<nav class="pager" aria-label="More posts">{pager}</nav>
</footer>
</article>"""
    return shell(cfg, site, path=post["url"], main=main, title=post["title"],
                 description=post["summary"], math=post["math"], kind="article")


def text_page(cfg, site, page):
    main = f"""<article class="post">
{ps1(f"cat {page['name']}.md")}
<header class="post-header"><h1>{e(page['title'])}</h1></header>
<div class="prose">
{page['html']}
</div>
</article>"""
    return shell(cfg, site, path=f"/{page['name']}/", main=main, title=page["title"],
                 description=page["description"] or None, math=page["math"],
                 show_who=page["name"] != "about")


def archive_page(cfg, site):
    main = (f'{ps1("ls -l posts/")}<h1 class="page-title">Archive</h1>'
            f'<p class="lead">Everything I’ve written, newest first. {len(site["posts"])} posts so far.</p>'
            f'{listing(site["posts"])}')
    return shell(cfg, site, path="/archive/", main=main, title="Archive")


def tag_index_page(cfg, site):
    items = "".join(f'<li><a href="/tags/{tag_slug(t)}/">#{e(t)}</a><span class="count">{len(ps)} '
                    f'post{"s" if len(ps) != 1 else ""}</span></li>' for t, ps in site["tags"])
    main = f'{ps1("ls tags/")}<h1 class="page-title">Tags</h1><ul class="tag-index">{items}</ul>'
    return shell(cfg, site, path="/tags/", main=main, title="Tags")


def tag_page(cfg, site, tag, posts):
    command = f'grep -l "#{tag}" posts/*'
    main = (f'{ps1(command)}<h1 class="page-title">#{e(tag)}</h1>'
            f'<p class="lead">{len(posts)} post{"s" if len(posts) != 1 else ""} tagged #{e(tag)}. '
            f'<a href="/tags/">All tags</a></p>{listing(posts)}')
    return shell(cfg, site, path=f"/tags/{tag_slug(tag)}/", main=main, title=f"#{tag}")


def updates_page(cfg, site):
    items = "".join(f'<li><time datetime="{u["date"]}">{u["date"]}</time><span>{u["html"]}</span></li>'
                    for u in site["updates"])
    main = (f'{ps1("cat updates.log")}<h1 class="page-title">Updates</h1>'
            f'<p class="lead">Short notes on what I’m working on: one line each, newest first. '
            f'Longer stories go on the <a href="/">blog</a>.</p><ul class="log">{items}</ul>')
    return shell(cfg, site, path="/updates/", main=main, title="Updates")


def projects_page(cfg, site):
    cards = []
    for p in site["projects"]:
        tech = "".join(f"<li>{e(t)}</li>" for t in p.get("tech", []))
        links = []
        if p.get("repo"):
            links.append(f'<a href="{e(p["repo"])}">source ↗</a>')
        if p.get("post"):
            links.append(f'<a href="{e(p["post"])}">read the post</a>')
        if p.get("note"):
            links.append(f'<span class="note">{e(p["note"])}</span>')
        cards.append(f"""<article class="project" id="{e(p['id'])}">
<p class="ls">drwxr-xr-x  {e(str(p.get('year', '')))}</p>
<h2>{e(p['name'])}<span class="slash">/</span></h2>
<p>{inline_md(p['what'])}</p>
<ul class="chips">{tech}</ul>
<p class="project-links">{" ".join(links)}</p>
</article>""")
    main = (f'{ps1("ls -l projects/")}<h1 class="page-title">Projects</h1>'
            f'<p class="lead">Things I’ve built, for university and for fun.</p>'
            f'<div class="projects">{"".join(cards)}</div>')
    return shell(cfg, site, path="/projects/", main=main, title="Projects")


def not_found_page(cfg, site):
    main = f"""<p class="cmd"><span class="ps1">$</span> cd <span id="missing-path"></span></p>
<p class="err">bash: cd: no such file or directory</p>
<h1 class="page-title">Page not found</h1>
<p class="lead">That page isn’t here. It may have moved, or the link has a typo.
Try the <a href="/">blog</a>, the <a href="/archive/">archive</a> or my <a href="/projects/">projects</a>.</p>"""
    return shell(cfg, site, path="/404.html", main=main, title="Not found", cwd="~/??")


def absolute(fragment, url):
    return re.sub(r'(src|href)="/', rf'\1="{url}/', fragment)


def feed_xml(cfg, site):
    def rfc822(d):
        return format_datetime(dt.datetime(d.year, d.month, d.day, 12, tzinfo=dt.timezone.utc))

    items = []
    for p in site["posts"][:20]:
        body = absolute(p["html"], cfg["url"]).replace("]]>", "]]]]><![CDATA[>")
        cats = "".join(f"<category>{e(t)}</category>" for t in p["tags"])
        items.append(f"""<item>
<title>{e(p['title'])}</title>
<link>{cfg['url']}{p['url']}</link>
<guid>{cfg['url']}{p['url']}</guid>
<pubDate>{rfc822(p['date'])}</pubDate>
<description>{e(p['summary'])}</description>{cats}
<content:encoded><![CDATA[{body}]]></content:encoded>
</item>""")
    latest = rfc822(site["posts"][0]["date"]) if site["posts"] else ""
    return f"""<?xml version="1.0" encoding="utf-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom" xmlns:content="http://purl.org/rss/1.0/modules/content/">
<channel>
<title>{e(cfg['title'])}</title>
<link>{cfg['url']}/</link>
<description>{e(cfg['description'])}</description>
<language>en</language>
<lastBuildDate>{latest}</lastBuildDate>
<atom:link href="{cfg['url']}/feed.xml" rel="self" type="application/rss+xml"/>
{"".join(items)}
</channel>
</rss>
"""


def sitemap_xml(cfg, paths):
    urls = "".join(f"<url><loc>{cfg['url']}{p}</loc></url>\n" for p in paths)
    return (f'<?xml version="1.0" encoding="utf-8"?>\n'
            f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n{urls}</urlset>\n')


# ---------------------------------------------------------------- Build

def build(drafts=False):
    cfg = yaml.safe_load((ROOT / "config.yaml").read_text(encoding="utf-8"))
    cfg["url"] = cfg["url"].rstrip("/")
    posts = load_posts(drafts)
    tags = {}
    for p in posts:
        for t in p["tags"]:
            tags.setdefault(t, []).append(p)

    style = (THEME / "style.css").read_text(encoding="utf-8")
    code_css = HtmlFormatter(style=CODE_STYLE).get_style_defs(".hl")
    css = f"/* Code colours: Pygments '{CODE_STYLE}' */\n{code_css}\n\n{style}"
    script = (THEME / "site.js").read_text(encoding="utf-8")
    site = {
        "posts": posts,
        "tags": sorted(tags.items(), key=lambda kv: (-len(kv[1]), kv[0])),
        "updates": load_updates(),
        "projects": load_projects(),
        "year": max([p["date"].year for p in posts] or [dt.date.today().year]),
        "version": hashlib.sha1((css + script).encode()).hexdigest()[:8],
    }

    tmp = ROOT / "_site.tmp"
    shutil.rmtree(tmp, ignore_errors=True)
    if STATIC.exists():
        shutil.copytree(STATIC, tmp)
    written = []

    def write(rel, text):
        target = tmp / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        if rel.endswith("index.html"):
            written.append("/" + rel[: -len("index.html")])

    write("assets/style.css", css)
    write("assets/site.js", script)
    write("index.html", home_page(cfg, site))
    for i, post in enumerate(posts):
        newer = posts[i - 1] if i > 0 else None
        older = posts[i + 1] if i + 1 < len(posts) else None
        write(f"posts/{post['slug']}/index.html", post_page(cfg, site, post, newer, older))
    for page in load_pages():
        write(f"{page['name']}/index.html", text_page(cfg, site, page))
    write("archive/index.html", archive_page(cfg, site))
    write("tags/index.html", tag_index_page(cfg, site))
    for tag, tagged in site["tags"]:
        write(f"tags/{tag_slug(tag)}/index.html", tag_page(cfg, site, tag, tagged))
    write("updates/index.html", updates_page(cfg, site))
    write("projects/index.html", projects_page(cfg, site))
    write("404.html", not_found_page(cfg, site))
    write("feed.xml", feed_xml(cfg, site))
    write("sitemap.xml", sitemap_xml(cfg, written))
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {cfg['url']}/sitemap.xml\n")
    write(".nojekyll", "")

    shutil.rmtree(OUT, ignore_errors=True)
    tmp.rename(OUT)
    return len(posts)


def snapshot():
    files = {}
    for path in [ROOT / "config.yaml", *CONTENT.rglob("*"), *THEME.rglob("*"), *STATIC.rglob("*")]:
        try:
            files[path] = path.stat().st_mtime
        except FileNotFoundError:
            pass
    return files


def watch(drafts):
    last = snapshot()
    while True:
        time.sleep(0.6)
        now = snapshot()
        if now != last:
            last = now
            try:
                build(drafts)
                print(f"rebuilt {time.strftime('%H:%M:%S')}")
            except (Exception, SystemExit) as err:
                print(f"build failed: {err}")


def serve(port, drafts):
    class Handler(http.server.SimpleHTTPRequestHandler):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, directory=str(OUT), **kwargs)

        def end_headers(self):
            self.send_header("Cache-Control", "no-store")
            super().end_headers()

        def send_error(self, code, message=None, explain=None):
            page = OUT / "404.html"
            if code != 404 or not page.exists():
                return super().send_error(code, message, explain)
            body = page.read_bytes()
            self.send_response(404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    threading.Thread(target=watch, args=(drafts,), daemon=True).start()
    server = http.server.ThreadingHTTPServer(("127.0.0.1", port), Handler)
    print(f"Serving http://localhost:{port}  (rebuilds when you save; Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


def new_post(title):
    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") or "untitled"
    today = dt.date.today().isoformat()
    path = CONTENT / "posts" / f"{today}-{slug}.md"
    if path.exists():
        sys.exit(f"{path.relative_to(ROOT)} already exists")
    path.write_text(f"""---
title: {json.dumps(title)}
date: {today}
tags: []
# cover: /covers/your-picture.svg
# summary: One or two sentences for the home page. Without it, the first paragraph is used.
draft: true   # delete this line when the post is ready to publish
---

Start writing here.
""", encoding="utf-8")
    print(f"Created {path.relative_to(ROOT)}")


def main(argv):
    drafts = "--drafts" in argv
    port = 8000
    if "--port" in argv:
        port = int(argv[argv.index("--port") + 1])
    words = [a for a in argv if not a.startswith("--") and not a.isdigit()]
    command = words[0] if words else "build"
    if command == "build":
        n = build(drafts)
        print(f"Built {n} posts into {OUT.relative_to(ROOT)}/")
    elif command == "serve":
        build(drafts)
        serve(port, drafts)
    elif command == "new" and len(words) > 1:
        new_post(" ".join(words[1:]))
    else:
        print(__doc__)


if __name__ == "__main__":
    main(sys.argv[1:])
