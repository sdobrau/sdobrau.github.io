# myblog-dired

A static "Dired as a blog" prototype, painted in `kaolin-mono-dark`, with
switchable themes.

The home page is a static Dired buffer. Each file links to a plain HTML post
page compiled from the single Org file `posts.org`. There is no runtime build
step; the site is plain HTML and CSS apart from a tiny inline script that keeps
the page hidden until the bundled font has loaded.

## Look at it

Open `index.html` in a browser. It works straight from `file://`, or serve it
with anything:

```sh
xdg-open index.html
# or
python3 -m http.server 8000 --directory .
```

Previews: `preview-listing.png` and `preview-post.png` (Dired theme).

## Themes

Pick a theme from the links labelled `Theme:` in the mode line (Dired layouts)
or the site header (blog layouts). The choice persists across pages and posts.

| Theme | Layout | Notes |
| --- | --- | --- |
| `dired` | Dired | Default. `kaolin-mono-dark` palette, bundled Liberation Mono. |
| `mono` | Blog | Light, high-contrast monospace blog; technical but readable. |

Themes are palette tokens plus a layout. `styles.css` holds the base structure
and the `dired` palette; `themes.css` holds the alternate palettes and the
shared "blog" layout (site header with name/tagline/GitHub link, post titles,
dates, and generated excerpts). In the blog layout the Emacs chrome (mode line,
echo area, permissions, `dired` path) is hidden and each row shows the post's
title, date, and summary instead.

Theme switching also works without JavaScript. `build.py` generates a copy of
the site for every entry in `THEMES`: the default `dired` theme lives at the
site root, and the other theme lives under `mono/`. The picker is a row of
ordinary links labelled `Theme:` that jump between the copies of
the current page, so the selected theme persists as you navigate — no
`localStorage` or script needed. Each copy bakes its own `data-theme` and
`data-layout` into `<html>`.

## How it works without JS

- Listing rows are ordinary links to `posts/<slug>.html`.
- Post pages link back to `index.html` from the path at the top, the buffer name
  in the mode line, and the echo area at the bottom.
- The theme picker in the mode line and site header links to the same listing
  or post under each theme's directory (`../mono/posts/<slug>.html`, etc.).
- On narrow screens the permissions, owner, size, and date metadata collapses
  automatically.
- `.` reloads the listing; `..` is a visual placeholder because the parent
  directory isn't part of this preview.
- The first post is statically marked as the Dired point (`is-current`).
  Hovering or tabbing to a row highlights it. Per-row marks (`m`) are gone, since
  those require state.

## Blog source: `posts.org`

`posts.org` (next to `build.py`) holds every blog post as one top-level Org
heading. The subheadings inside it are the sections of that post.

```org
* Affine Cipher in Go :go:crypto:
:PROPERTIES:
:SLUG: affine-cipher-in-go
:CREATED_DATE: [2026-05-10 Sun 18:13]
:END:

** Introduction
...
```

- `SLUG` is the post's URL (`posts/<slug>.html`). If absent, the slug is
  derived from the heading title.
- `CREATED_DATE` and `LAST_MODIFIED_DATE` are inactive Org timestamps.
  `CREATED_DATE` sets the post's published date; `LAST_MODIFIED_DATE` is shown
  as an "updated" note on the post page when present.
- `DRAFT: true` marks a post as a draft (shown with a draft label).
- Tags go on the heading line, e.g. `:go:crypto:`. They are rendered as tag
  chips on each post page and in the blog-layout listings.
- Images are plain `images/FILE` lines, e.g. `images/flags.jpg`;
  `#+caption:` above an image becomes its alt text. `#+begin_src lang` blocks
  are highlighted with Pygments.

The Emacs hook lives in `~/.emacs.d/lisp/myblog-org.el` (loaded from
`init.el`). Before saving `posts.org`, for every top-level heading:

- if `CREATED_DATE` is missing, it is added with the current time;
- otherwise `LAST_MODIFIED_DATE` is set to the current time.

The `posts.org` buffer also gets a buffer-local `after-save-hook` that runs
`python3 ~/projects/myblog/build.py` after each save and, if the build succeeds,
stages the changes and creates a commit titled
`New blog-post: TITLE`, where `TITLE` is the title of the most recently created
top-level heading (the one with the newest `CREATED_DATE`). Build output goes to
the `*myblog-build*` buffer and git output to `*myblog-git*`; failures display
the relevant buffer. `M-x myblog/build-site` runs the build by hand and
`M-x myblog/commit-site` commits by hand. Only the `posts.org` buffer gets
these hooks; every other file saves normally.

## Rebuilding from the blog

```sh
python3 build.py
```

`build.py` reads `posts.org`, converts each top-level Org subtree to HTML, and
writes:

- `index.html` — the static Dired listing for the default theme
- `posts/<slug>.html` — one static page per post for the default theme
- `mono/` — a full copy of the site for the other theme
- `pygments.css` — Pygments token rules using `--syn-*` theme variables
- `images/FILE` — the images referenced by the posts live here, next to
  `posts.org`

It needs Python 3.11+ plus `Pygments`. The generated files are already checked
in, so viewing the prototype needs none of that.

The path shown in the Dired header (`/home/sdobrau/blog/posts`) and the cosmetic
directory dates/`total used` line are set at the top of `build.py`.

The name, tagline, and GitHub link shown by the blog-layout themes live in the
`SITE` dict at the top of `build.py`; edit them there and rebuild.

## Deploying to GitHub Pages

`.github/workflows/pages.yml` builds the site with `build.py` and deploys it
through GitHub Pages Actions on every push to `main` (it can also be run
manually from the Actions tab).

For the site to live at `https://sdobrau.github.io`, push this directory to the
`sdobrau.github.io` repository and remove the old Hugo workflow from it. In the
repository settings, set **Pages → Build and deployment → Source** to
**GitHub Actions**.

The workflow stages only the generated site (`index.html`, `posts/`, `images/`,
theme directories, `fonts/`, `styles.css`, `themes.css`, `pygments.css`, and
`.nojekyll`) for upload, so `posts.org`, `.agent-context/`, previews, and build
tooling are not published. If the repository is named something else, Pages
serves it under `https://sdobrau.github.io/<repo>/` instead of at the root.

## Theme notes

Colours in `styles.css` are taken directly from the installed
`kaolin-mono-dark-theme.el` and `kaolin-themes-lib.el`:

- background `bg1` `#141e1b`, foreground `fg3` `#cfd2cb`, current line `bg3` `#1b2822`
- directories `keyword` `#40826d`; Dired header `header` `#90aea1`
- read / write / exec permissions `#49bdb0` / `#cd9575` / `#cd5c60`
- dates and numbers `#47ba99`; file names `#e9eae7`; `.org` suffix `#80bcb6`
- mode line `bg2` `#16211c` with `bg3` box border; buffer id `#40826d`
- strings `#65e6a7`, title/const `#80bcb6`, warning `#dbac66`

The Emacs config turns off `kaolin-themes-bold` and `kaolin-themes-italic`, so
the Dired themes use neither: hierarchy comes from colour and size. The listing
dates use `long-iso` style like the Dired switches in `init.el`. The blog-layout
themes use real font weights/serif/sans stacks, and keep syntax colours and
code blocks in the bundled monospace face.

Liberation Mono is bundled in `fonts/` so the monospace layout stays consistent.
It is the font Emacs is actually using here (`emacsclient` reports
`"Liberation Mono"`, 9pt, regular), rather than the X/fontconfig fallback guess.
