"""
Build the static blog from posts/*.md.

    python3 tools/build_blog.py

Reads Markdown files in posts/, writes blog/index.html and one folder per
post, refreshes those URLs in sitemap.xml, and adds a Blog link to any
existing page nav that does not have one yet.

Uses only the Python standard library. GitHub Pages serves the HTML as-is,
so commit the generated files with the Markdown. A full
`python3 tools/build_site.py` also calls add_pages() and includes the blog
in the pages it writes.
"""
import html
import json
import re
import shutil
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
POSTS = ROOT / "posts"
DEFAULT_AUTHOR = "David Parkerson"
ALLOWED_KEYS = {"title", "date", "author", "excerpt", "cover", "draft"}
SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")
NAV_RE = re.compile(
    r'(<nav id="site-nav" class="site-nav" aria-label="Main"><ul>)(.*?)(</ul></nav>)',
    re.DOTALL,
)
ABOUT_RE = re.compile(
    r'<a href="((?:\.\./)*)about\.html"(?: aria-current="page")?>About</a></li>'
)
BLOG_LINK_RE = re.compile(r'href="(?:\.\./)*blog/index\.html"[^>]*>Blog</a>')
INLINE_RE = re.compile(
    r"!\[(?P<alt>[^\]]*)\]\((?P<src>[^)\s]+)\)"
    r"|\[(?P<label>[^\]]+)\]\((?P<href>[^)\s]+)\)"
    r"|`(?P<code>[^`]+)`"
    r"|\*\*(?P<bold>[^*]+)\*\*"
    r"|(?<!\w)\*(?P<italic>[^*]+)\*(?!\w)"
    r"|(?P<url>https?://[^\s<]+)"
)


def esc(value):
    return html.escape(str(value), quote=True)


def site_info():
    data = json.loads((ROOT / "data" / "site.json").read_text())
    return data["baseUrl"].rstrip("/") + "/", data.get("siteName") or "ShareSchooling"


def youtube_id(url):
    """Return an 11-character YouTube id, or None."""
    patterns = (
        r"(?:[?&]v=)([A-Za-z0-9_-]{11})(?:&|$)",
        r"youtu\.be/([A-Za-z0-9_-]{11})(?:[?&#]|$)",
        r"youtube(?:-nocookie)?\.com/(?:embed|shorts)/([A-Za-z0-9_-]{11})(?:[?&#]|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, url)
        if match and YOUTUBE_ID_RE.fullmatch(match.group(1)):
            return match.group(1)
    return None


def standalone_youtube(line):
    """A YouTube URL, or a markdown link to one, alone on a line.

    Returns (video_id, title or None).
    """
    stripped = line.strip()
    linked = re.fullmatch(r"\[([^\]]+)\]\((https?://[^)\s]+)\)", stripped)
    if linked:
        video = youtube_id(linked.group(2))
        if video:
            title = linked.group(1).strip()
            if title and title != linked.group(2):
                return video, title
            return video, None
    if re.fullmatch(r"https?://\S+", stripped):
        video = youtube_id(stripped)
        if video:
            return video, None
    return None


def youtube_embed(video_id, title=None):
    if not YOUTUBE_ID_RE.fullmatch(video_id):
        raise ValueError(f"unsafe YouTube id: {video_id}")
    src = f"https://www.youtube-nocookie.com/embed/{video_id}"
    watch = f"https://www.youtube.com/watch?v={video_id}"
    frame_title = title or "YouTube video"
    return (
        '<figure class="video-embed">\n'
        '  <div class="video-frame">\n'
        f'    <iframe src="{esc(src)}" title="{esc(frame_title)}" loading="lazy" '
        'allow="accelerometer; autoplay; clipboard-write; encrypted-media; gyroscope; picture-in-picture; web-share" '
        'referrerpolicy="strict-origin-when-cross-origin" allowfullscreen></iframe>\n'
        "  </div>\n"
        f'  <figcaption><a href="{esc(watch)}">Watch this video on YouTube</a></figcaption>\n'
        "</figure>"
    )


def resolve_url(url, root):
    if url.startswith(("http://", "https://", "mailto:", "tel:", "#")):
        return url
    return root + url.lstrip("/")


def trim_url(url):
    trail = ""
    while url and url[-1] in ".,;:!?":
        trail = url[-1] + trail
        url = url[:-1]
    if url.endswith(")") and url.count("(") < url.count(")"):
        trail = ")" + trail
        url = url[:-1]
    return url, trail


def inline(text, root):
    parts = []
    pos = 0
    for match in INLINE_RE.finditer(text):
        parts.append(esc(text[pos:match.start()]))
        if match.group("alt") is not None:
            src = resolve_url(match.group("src"), root)
            parts.append(f'<img src="{esc(src)}" alt="{esc(match.group("alt"))}">')
        elif match.group("label") is not None:
            href = resolve_url(match.group("href"), root)
            parts.append(f'<a href="{esc(href)}">{esc(match.group("label"))}</a>')
        elif match.group("code") is not None:
            parts.append(f"<code>{esc(match.group('code'))}</code>")
        elif match.group("bold") is not None:
            parts.append(f"<strong>{inline(match.group('bold'), root)}</strong>")
        elif match.group("italic") is not None:
            parts.append(f"<em>{inline(match.group('italic'), root)}</em>")
        else:
            url, trail = trim_url(match.group("url"))
            parts.append(f'<a href="{esc(url)}">{esc(url)}</a>{esc(trail)}')
        pos = match.end()
    parts.append(esc(text[pos:]))
    return "".join(parts)


def is_block_start(line):
    stripped = line.lstrip()
    return (
        stripped.startswith("#")
        or stripped.startswith(">")
        or bool(re.match(r"[-*] ", stripped))
        or bool(re.match(r"\d+\. ", stripped))
        or standalone_youtube(stripped) is not None
    )


def render_markdown(body, root):
    lines = body.replace("\r\n", "\n").strip("\n").split("\n")
    blocks = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            i += 1
            continue
        video = standalone_youtube(line)
        if video:
            blocks.append(youtube_embed(video[0], video[1]))
            i += 1
            continue
        if line.startswith("### "):
            blocks.append(f"<h3>{inline(line[4:].strip(), root)}</h3>")
            i += 1
            continue
        if line.startswith("## "):
            blocks.append(f"<h2>{inline(line[3:].strip(), root)}</h2>")
            i += 1
            continue
        if line.startswith("# "):
            blocks.append(f"<h2>{inline(line[2:].strip(), root)}</h2>")
            i += 1
            continue
        if line.startswith("> "):
            quoted = []
            while i < len(lines) and lines[i].startswith("> "):
                quoted.append(lines[i][2:].strip())
                i += 1
            blocks.append(f"<blockquote><p>{inline(' '.join(quoted), root)}</p></blockquote>")
            continue
        if re.match(r"[-*] ", line):
            items = []
            while i < len(lines) and re.match(r"[-*] ", lines[i]):
                items.append(f"<li>{inline(lines[i][2:].strip(), root)}</li>")
                i += 1
            blocks.append("<ul>" + "".join(items) + "</ul>")
            continue
        if re.match(r"\d+\. ", line):
            items = []
            while i < len(lines) and re.match(r"\d+\. ", lines[i]):
                item = re.sub(r"^\d+\. ", "", lines[i]).strip()
                items.append(f"<li>{inline(item, root)}</li>")
                i += 1
            blocks.append("<ol>" + "".join(items) + "</ol>")
            continue
        paragraph = [line.strip()]
        i += 1
        while i < len(lines) and lines[i].strip() and not is_block_start(lines[i]):
            paragraph.append(lines[i].strip())
            i += 1
        blocks.append(f"<p>{inline(' '.join(paragraph), root)}</p>")
    return "\n".join(blocks)


def plain_excerpt(body, limit=180):
    for line in body.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or stripped.startswith(">"):
            continue
        if standalone_youtube(stripped):
            continue
        text = re.sub(r"!\[([^\]]*)\]\([^)]+\)", r"\1", stripped)
        text = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", text)
        text = re.sub(r"[*_`]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        if len(text) <= limit:
            return text
        cut = text[:limit].rsplit(" ", 1)[0]
        return cut + "…"
    return ""


def parse_front_matter(text, path):
    if not text.startswith("---\n"):
        raise ValueError(f"{path}: start the file with a --- front matter block")
    end = text.find("\n---\n", 3)
    if end < 0:
        raise ValueError(f"{path}: front matter is missing its closing ---")
    meta = {}
    for lineno, raw in enumerate(text[4:end].splitlines(), start=2):
        if not raw.strip():
            continue
        if ":" not in raw:
            raise ValueError(f"{path}:{lineno}: expected 'key: value'")
        key, value = raw.split(":", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        if key not in ALLOWED_KEYS:
            raise ValueError(f"{path}:{lineno}: unknown field '{key}'")
        if key in meta:
            raise ValueError(f"{path}:{lineno}: '{key}' is repeated")
        meta[key] = value
    body = text[end + 5:]
    if not meta.get("title"):
        raise ValueError(f"{path}: title is required")
    if not meta.get("date"):
        raise ValueError(f"{path}: date is required (YYYY-MM-DD)")
    try:
        date.fromisoformat(meta["date"])
    except ValueError as err:
        raise ValueError(f"{path}: date must be YYYY-MM-DD") from err
    draft_raw = meta.get("draft", "false").lower()
    if draft_raw not in {"true", "false", "yes", "no"}:
        raise ValueError(f"{path}: draft must be true or false")
    cover = meta.get("cover", "")
    if cover and not cover.startswith(("http://", "https://")):
        if cover.startswith("/") or ".." in cover.split("/") or "\\" in cover:
            raise ValueError(f"{path}: cover must be a site path like img/blog/photo.jpg")
    return {
        "title": meta["title"],
        "date": meta["date"],
        "author": meta.get("author") or DEFAULT_AUTHOR,
        "excerpt": meta.get("excerpt") or plain_excerpt(body),
        "cover": cover,
        "draft": draft_raw in {"true", "yes"},
        "body": body,
    }


def parse_post(path):
    slug = path.stem
    if not SLUG_RE.fullmatch(slug):
        raise ValueError(f"{path.name}: file name must be a lowercase slug, like my-post-title.md")
    post = parse_front_matter(path.read_text(), path.name)
    post["slug"] = slug
    if not post["excerpt"]:
        raise ValueError(f"{path.name}: add an excerpt or an opening paragraph")
    return post


def load_posts():
    if not POSTS.exists():
        return []
    posts = [parse_post(path) for path in sorted(POSTS.glob("*.md"))]
    slugs = [post["slug"] for post in posts]
    if len(slugs) != len(set(slugs)):
        raise ValueError("two posts resolve to the same slug")
    return posts


def published_posts(posts):
    live = [post for post in posts if not post["draft"]]
    return sorted(sorted(live, key=lambda post: post["title"].lower()), key=lambda post: post["date"], reverse=True)


def remove_stale(slugs):
    blog = ROOT / "blog"
    if not blog.exists():
        return
    for child in blog.iterdir():
        if child.is_dir() and child.name not in slugs:
            shutil.rmtree(child)


def share_tags(title, description, url, kind, published=None, author=None, image=None):
    _, name = site_info()
    tags = [
        f'<meta property="og:title" content="{esc(title)}">',
        f'<meta property="og:description" content="{esc(description)}">',
        f'<meta property="og:type" content="{kind}">',
        f'<meta property="og:url" content="{esc(url)}">',
        f'<meta property="og:site_name" content="{esc(name)}">',
        f'<meta name="twitter:title" content="{esc(title)}">',
        f'<meta name="twitter:description" content="{esc(description)}">',
    ]
    if author:
        tags.append(f'<meta name="author" content="{esc(author)}">')
        tags.append(f'<meta property="article:author" content="{esc(author)}">')
    if published:
        tags.append(f'<meta property="article:published_time" content="{published}">')
    if image:
        tags.append(f'<meta property="og:image" content="{esc(image)}">')
        tags.append('<meta name="twitter:card" content="summary_large_image">')
    else:
        tags.append('<meta name="twitter:card" content="summary">')
    return "\n  " + "\n  ".join(tags)


def absolute_cover(cover):
    if not cover:
        return ""
    if cover.startswith(("http://", "https://")):
        return cover
    base, _ = site_info()
    return base + cover.lstrip("/")


def render_index(posts):
    import build_site as site

    if not posts:
        return (
            '<div class="prose blog-index">\n'
            "  <h1>Blog</h1>\n"
            '  <p class="intro">No posts yet.</p>\n'
            "</div>"
        )
    cards = []
    for post in posts:
        cover = ""
        if post["cover"]:
            cover = f'<img class="blog-cover" src="{{root}}{esc(post["cover"])}" alt="">\n      '
        cards.append(
            "    <li class=\"blog-card\">\n"
            f"      {cover}"
            f'<p class="blog-date"><time datetime="{esc(post["date"])}">{esc(site.fmt_date(post["date"]))}</time></p>\n'
            f'      <h2><a href="{esc(post["slug"])}/index.html">{esc(post["title"])}</a></h2>\n'
            f'      <p class="excerpt">{esc(post["excerpt"])}</p>\n'
            f'      <p class="blog-more"><a href="{esc(post["slug"])}/index.html">Read the post</a></p>\n'
            "    </li>"
        )
    return (
        '<div class="prose blog-index">\n'
        "  <h1>Blog</h1>\n"
        '  <p class="intro">Notes and resources from David Parkerson.</p>\n'
        '  <ul class="blog-list">\n'
        + "\n".join(cards)
        + "\n  </ul>\n</div>"
    )


def render_post(post):
    import build_site as site

    cover = ""
    if post["cover"]:
        cover = f'  <img class="blog-cover" src="{{root}}{esc(post["cover"])}" alt="">\n'
    body = render_markdown(post["body"], "{root}")
    return (
        '<article class="prose blog-post">\n'
        '  <p class="blog-kicker"><a href="{root}blog/index.html">Blog</a></p>\n'
        f'  <h1>{esc(post["title"])}</h1>\n'
        '  <p class="blog-byline">'
        f'<time datetime="{esc(post["date"])}">{esc(site.fmt_date(post["date"]))}</time>'
        f' <span aria-hidden="true">·</span> {esc(post["author"])}</p>\n'
        f"{cover}"
        '  <div class="blog-body">\n'
        f"{body}\n"
        "  </div>\n"
        "</article>"
    )


def add_pages(posts=None):
    """Append the blog index and post pages to the site builder's page list."""
    import build_site as site

    if posts is None:
        posts = load_posts()
    live = published_posts(posts)
    remove_stale({post["slug"] for post in live})
    base, _ = site_info()
    index_desc = "Notes and resources from David Parkerson."
    site.page(
        "blog/index.html",
        "Blog | ShareSchooling",
        index_desc,
        render_index(live),
        extra_head=share_tags("Blog | ShareSchooling", index_desc, base + "blog/", "website"),
    )
    for post in live:
        url = base + f"blog/{post['slug']}/"
        title = f"{post['title']} | ShareSchooling"
        site.page(
            f"blog/{post['slug']}/index.html",
            title,
            post["excerpt"],
            render_post(post),
            extra_head=share_tags(
                title,
                post["excerpt"],
                url,
                "article",
                published=post["date"],
                author=post["author"],
                image=absolute_cover(post["cover"]),
            ),
        )
    return live


def write_blog_files():
    import build_site as site

    written = []
    for path, doc in site.PAGES:
        if not path.startswith("blog/"):
            continue
        out = ROOT / path
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(doc)
        written.append(path)
    return written


def add_blog_link(page_html):
    def repl(match):
        inner = match.group(2)
        if BLOG_LINK_RE.search(inner):
            return match.group(0)
        about = ABOUT_RE.search(inner)
        if not about:
            return match.group(0)
        link = f'<li><a href="{about.group(1)}blog/index.html">Blog</a></li>'
        updated = inner[:about.end()] + link + inner[about.end():]
        return match.group(1) + updated + match.group(3)

    return NAV_RE.sub(repl, page_html, count=1)


def patch_nav():
    changed = 0
    missing = []
    for path in sorted(ROOT.rglob("*.html")):
        rel = path.relative_to(ROOT)
        if not rel.parts or rel.parts[0] in {".git", "api", "tools", "docs", "posts"}:
            continue
        text = path.read_text()
        if 'id="site-nav"' not in text:
            continue
        updated = add_blog_link(text)
        if not BLOG_LINK_RE.search(updated):
            missing.append(str(rel))
        if updated != text:
            path.write_text(updated)
            changed += 1
    return changed, missing


def public_url(path):
    base, _ = site_info()
    if path.endswith("index.html"):
        path = path[: -len("index.html")]
    return base + path


def is_blog_sitemap_line(line):
    match = re.search(r"<loc>(.*?)</loc>", line)
    if not match:
        return False
    loc = match.group(1)
    return "/blog/" in loc or loc.rstrip("/").endswith("/blog")


def patch_sitemap(posts):
    path = ROOT / "sitemap.xml"
    original = path.read_text()
    lines = [line for line in original.splitlines() if not is_blog_sitemap_line(line)]
    newest = posts[0]["date"] if posts else date.today().isoformat()
    entries = [(public_url("blog/index.html"), newest)]
    entries.extend((public_url(f"blog/{post['slug']}/index.html"), post["date"]) for post in posts)
    fresh = [
        f"  <url><loc>{esc(loc)}</loc><lastmod>{lastmod}</lastmod></url>"
        for loc, lastmod in entries
    ]
    fresh.sort(key=lambda line: re.search(r"<loc>(.*?)</loc>", line).group(1))
    result = []
    index = 0
    for line in lines:
        match = re.search(r"<loc>(.*?)</loc>", line)
        if match:
            while index < len(fresh):
                loc = re.search(r"<loc>(.*?)</loc>", fresh[index]).group(1)
                if loc < match.group(1):
                    result.append(fresh[index])
                    index += 1
                else:
                    break
        result.append(line)
    if index < len(fresh):
        close = result.index("</urlset>") if "</urlset>" in result else len(result)
        result[close:close] = fresh[index:]
    text = "\n".join(result)
    if original.endswith("\n"):
        text += "\n"
    path.write_text(text)


def main():
    try:
        posts = load_posts()
        live = add_pages(posts)
        written = write_blog_files()
        changed, missing = patch_nav()
        patch_sitemap(live)
    except ValueError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    if missing:
        print("error: Blog link missing on " + ", ".join(missing), file=sys.stderr)
        return 1
    print(f"Blog: {len(live)} post(s), wrote {len(written)} page(s), updated nav on {changed} page(s).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
