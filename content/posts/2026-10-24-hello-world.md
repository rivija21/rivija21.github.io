---
title: "Hello, world"
date: 2026-10-24
tags: [meta]
cover: /covers/hello.svg
summary: A new home for my notes, projects and updates, styled like the terminal I spend most of my time in.
---

```sh
$ echo "hello, world"
hello, world
```

Welcome to my blog. I'm Rivija, an electronic and telecommunication engineering student at the University of Moratuwa, and this is where I'll write about what I'm building and learning.

Until today, this address showed a single page: a motivational poster about finding the perfect avocado at the supermarket. It was the first thing I ever put here, so it hasn't gone anywhere. [It has its own post now](/posts/that-special-moment/).

## What you'll find here

- **Posts** about my projects: hardware, signals, compilers and machine learning. Mostly the parts that surprised me.
- **[Updates](/updates/)**: one-line notes when something works (or breaks). The latest few are always in the sidebar.
- **[Projects](/projects/)**: everything I've built, for university and for fun, in one place.

## How this site works

Every post is a plain Markdown file with a few lines at the top:

```markdown title="content/posts/2026-10-24-hello-world.md"
---
title: "Hello, world"
date: 2026-10-24
tags: [meta]
---

Welcome to my blog...
```

A short Python script, `build.py`, turns those files into the pages you're reading. When I push to GitHub, GitHub Pages builds and publishes the site automatically. It even handles maths, which will come in handy:

$$e^{i\pi} + 1 = 0$$

Thanks for stopping by.
