# rivija21.github.io

My blog: a light, terminal-flavoured classic blog. Posts are Markdown files; `build.py` turns
them into the site, and GitHub Pages publishes it on every push to `main`.

## Set up once

```sh
pip3 install -r requirements.txt
```

## Write

```sh
python3 build.py new "My new post"     # creates content/posts/YYYY-MM-DD-my-new-post.md (a draft)
python3 build.py serve --drafts        # preview at http://localhost:8000, rebuilds when you save
```

When the post is ready, delete its `draft: true` line, then commit and push. The site updates
about a minute later.

## Where things are

| What | Where |
| --- | --- |
| Posts | `content/posts/` — one Markdown file each; the date starts the file name |
| About page | `content/pages/about.md` (any `.md` here becomes `/<name>/`) |
| Updates (one-liners) | `content/updates.log` — `YYYY-MM-DD  text` per line |
| Projects | `content/projects.yaml` |
| Name, intro, links, menu | `config.yaml` |
| Pictures | `static/` (e.g. `static/covers/x.svg` is `/covers/x.svg`) |
| Look and feel | `theme/style.css` (colours at the top), `theme/site.js` |
| Publishing | `.github/workflows/deploy.yml` |

## Post front matter

```yaml
---
title: "My post"
date: 2026-10-24
tags: [hardware, dsp]
cover: /covers/my-picture.svg      # optional, shown on the home page and the post
summary: One or two sentences.     # optional, otherwise the first paragraph is used
draft: true                        # optional, hides the post unless you pass --drafts
---
```

Markdown extras: tables, footnotes, code blocks with a title (```` ```python title="file.py" ````),
and maths with `$...$` or `$$...$$` (rendered by KaTeX).

## License

This repository uses a dual-licensing model to separate the site engine/theme from personal written content:

* **Source Code & Theme (`MIT License`):** The build scripts (`build.py`), HTML templates, CSS stylesheets, JavaScript files, and site configuration are licensed under the [MIT License](LICENSE). You are free to fork, modify, and use the template for your own website.
* **Written Content & Media (`All Rights Reserved` / `CC BY-NC-SA 4.0`):** All blog posts, articles, essays, and personal images/diagrams (located in `posts/`, `content/`, and `assets/images/`) are governed by [LICENSE-CONTENT](LICENSE-CONTENT) and may not be republished as your own work.
