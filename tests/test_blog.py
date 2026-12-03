"""The static blog: Markdown in, HTML out, no API."""

import re
import unittest
from pathlib import Path

import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import build_blog  # noqa: E402


class MarkdownTests(unittest.TestCase):
    def test_film_link_and_youtube_embed(self):
        body = (
            'The first is a new film called [The Disruptors](https://disruptorsfilm.com/). Take a look.\n\n'
            "https://www.youtube.com/watch?v=uU6o2_UFSEY\n\n"
            "See https://www.youtube.com/watch?v=dQw4w9WgXcQ in a sentence.\n"
        )
        html = build_blog.render_markdown(body, "{root}")
        self.assertIn('<a href="https://disruptorsfilm.com/">The Disruptors</a>', html)
        self.assertIn("https://www.youtube-nocookie.com/embed/uU6o2_UFSEY", html)
        self.assertIn('href="https://www.youtube.com/watch?v=uU6o2_UFSEY"', html)
        self.assertIn("Watch this video on YouTube", html)
        self.assertEqual(html.count("<iframe"), 1)
        self.assertIn('href="https://www.youtube.com/watch?v=dQw4w9WgXcQ"', html)
        self.assertNotIn("nocookie.com/embed/dQw4w9WgXcQ", html)

    def test_youtube_forms_and_title(self):
        self.assertEqual(build_blog.youtube_id("https://youtu.be/uU6o2_UFSEY"), "uU6o2_UFSEY")
        self.assertEqual(build_blog.youtube_id("https://www.youtube.com/shorts/uU6o2_UFSEY"), "uU6o2_UFSEY")
        self.assertEqual(
            build_blog.youtube_id("https://www.youtube.com/watch?v=uU6o2_UFSEY&t=30s"),
            "uU6o2_UFSEY",
        )
        titled = build_blog.render_markdown(
            "[A film worth your time](https://www.youtube.com/watch?v=uU6o2_UFSEY)\n",
            "",
        )
        self.assertIn('title="A film worth your time"', titled)
        self.assertIn("<iframe", titled)

    def test_author_defaults_and_excerpt(self):
        post = build_blog.parse_front_matter("---\ntitle: Hello\ndate: 2026-12-02\n---\n\nOpening line.\n", Path("hello.md"))
        self.assertEqual(post["author"], "David Parkerson")
        self.assertEqual(post["excerpt"], "Opening line.")
        self.assertFalse(post["draft"])

    def test_cover_image_uses_site_path(self):
        html = build_blog.render_post({
            "title": "Covered",
            "date": "2026-12-02",
            "author": "David Parkerson",
            "excerpt": "Hi",
            "cover": "img/blog/photo.jpg",
            "body": "Hello.\n",
            "slug": "covered",
            "draft": False,
        })
        self.assertIn('class="blog-cover" src="{root}img/blog/photo.jpg"', html)
        self.assertIn("<p>Hello.</p>", html)

    def test_newest_post_first(self):
        posts = [
            {"title": "Older", "date": "2026-01-01", "draft": False},
            {"title": "Newer", "date": "2026-12-02", "draft": False},
            {"title": "Hidden", "date": "2026-12-03", "draft": True},
        ]
        ordered = build_blog.published_posts(posts)
        self.assertEqual([post["title"] for post in ordered], ["Newer", "Older"])


class BuiltBlogTests(unittest.TestCase):
    def test_real_post_is_published(self):
        posts = build_blog.published_posts(build_blog.load_posts())
        self.assertEqual(posts[0]["slug"], "rethinking-adhd-two-resources-worth-your-time")
        self.assertEqual(posts[0]["title"], "Rethinking ADHD: Two Resources Worth Your Time")
        self.assertEqual(posts[0]["date"], "2026-12-02")
        self.assertEqual(posts[0]["author"], "David Parkerson")
        page = (ROOT / "blog" / posts[0]["slug"] / "index.html").read_text()
        self.assertIn("Many are starting to rethink ADHD.", page)
        self.assertIn("The Disruptors", page)
        self.assertIn("https://disruptorsfilm.com/", page)
        self.assertIn("https://www.youtube-nocookie.com/embed/uU6o2_UFSEY", page)
        self.assertIn("Watch this video on YouTube", page)
        self.assertIn("The rest of this post is coming soon.", page)
        self.assertIn("Dec 2, 2026", page)
        self.assertIn("David Parkerson", page)
        self.assertIn('property="og:type" content="article"', page)
        self.assertIn('property="og:title"', page)
        self.assertIn('aria-current="page">Blog</a>', page)
        self.assertNotIn("Sample post", page)
        index = (ROOT / "blog" / "index.html").read_text()
        listing = index.split('<ul class="blog-list">', 1)[1].split("</ul>", 1)[0]
        self.assertIn("Rethinking ADHD: Two Resources Worth Your Time", listing)
        self.assertIn("Dec 2, 2026", listing)
        self.assertIn('href="rethinking-adhd-two-resources-worth-your-time/index.html"', index)

    def test_nav_and_sitemap(self):
        about = (ROOT / "about.html").read_text()
        self.assertIn(
            'About</a></li><li><a href="blog/index.html">Blog</a></li><li><a href="book.html">',
            about,
        )
        home = (ROOT / "index.html").read_text()
        self.assertIn('href="index.html" aria-current="page">Find local help</a>', home)
        self.assertIn('href="blog/index.html">Blog</a>', home)
        self.assertIn('href="../../../blog/index.html">Blog</a>', (ROOT / "tn/shelby-county/memphis/index.html").read_text())
        self.assertIn('href="../../blog/index.html">Blog</a>', (ROOT / "tn/shelby-county/index.html").read_text())
        self.assertIn('href="../blog/index.html">Blog</a>', (ROOT / "tn/index.html").read_text())
        missing = []
        for path in ROOT.rglob("*.html"):
            text = path.read_text()
            nav = re.search(r'<nav id="site-nav".*?</nav>', text, re.DOTALL)
            if not nav:
                continue
            if len(BLOG_HREFS.findall(nav.group(0))) != 1:
                missing.append(str(path.relative_to(ROOT)))
        self.assertEqual(missing, [])
        sitemap = (ROOT / "sitemap.xml").read_text()
        self.assertIn("/blog/</loc><lastmod>2026-12-02</lastmod>", sitemap)
        self.assertIn("/blog/rethinking-adhd-two-resources-worth-your-time/</loc><lastmod>2026-12-02</lastmod>", sitemap)
        self.assertIn("<lastmod>2026-11-23</lastmod>", sitemap)
        blog_at = sitemap.find("/blog/</loc>")
        book_at = sitemap.find("/book.html</loc>")
        self.assertLess(blog_at, book_at)


BLOG_HREFS = re.compile(r'href="(?:\.\./)*blog/index\.html"')


if __name__ == "__main__":
    unittest.main()
