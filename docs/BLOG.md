# Adding a blog post

The blog is plain HTML served by GitHub Pages. It does not use the Render API. Posts are Markdown files. A small script turns them into pages.

## Add a post

1. Create one file, `posts/your-slug.md`. The file name is the address: that file becomes `/blog/your-slug/`. Use lowercase letters, numbers, and hyphens only.

2. Start the file with this header. `title` and `date` are required. The date is `YYYY-MM-DD` and the blog index lists newest first.

```markdown
---
title: Post title
date: 2026-12-02
author: David Parkerson
excerpt: One or two sentences for the blog index and for link previews.
cover: img/blog/photo.jpg
---

The post itself, in Markdown.
```

- `author` defaults to David Parkerson when you leave it out.
- `excerpt` defaults to the first paragraph. Write one when the first paragraph is long.
- `cover` is optional. It is the image on the blog index and in social previews. The path is from the site root, for example `img/blog/photo.jpg`. Put the image file in `img/blog/`.

3. Write the body in Markdown:

- Paragraphs, separated by a blank line
- `## Headings` and `### Smaller headings`
- `**bold**` and `*italic*`
- Links: `[The Disruptors](https://disruptorsfilm.com/)`
- Lists starting with `- ` or `1. `
- Quotes starting with `> `
- Images: `![Description of the photo](img/blog/photo.jpg)`

4. Run this from the repository root:

```bash
python3 tools/build_blog.py
```

It needs only the Python that comes with the computer. It rewrites `blog/index.html`, writes the post page, adds the post to `sitemap.xml`, and makes sure every page nav has a Blog link.

5. Commit the Markdown file, the generated files under `blog/`, and `sitemap.xml` if it changed. Open a pull request. Do not hand-edit the HTML under `blog/`. The next run replaces it.

To take a post down, delete its Markdown file and run the script again. The old folder is removed.

To hold a post back, add `draft: true` inside the header. Drafts are not published.

## YouTube videos

Put the video URL alone on its own line. The script turns that line into a responsive player from `youtube-nocookie.com` (no YouTube cookies until someone presses play) and a plain text link under it.

```markdown
https://www.youtube.com/watch?v=uU6o2_UFSEY
```

These forms work the same way when they are alone on a line:

- `https://youtu.be/uU6o2_UFSEY`
- `https://www.youtube.com/shorts/uU6o2_UFSEY`
- `https://www.youtube.com/embed/uU6o2_UFSEY`

To give the player a title, use a Markdown link alone on the line. The link text becomes the player title. The text link under the player still says "Watch this video on YouTube".

```markdown
[A short film worth your time](https://www.youtube.com/watch?v=uU6o2_UFSEY)
```

A YouTube URL inside a sentence stays an ordinary link. It is not embedded.

## What not to run

Use `python3 tools/build_blog.py` to publish a post. `python3 tools/build_site.py` also rebuilds the blog, and it rewrites every other page on the site. You do not need that for a post.
