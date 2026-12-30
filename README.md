# myblog

## Viewing the site

Open `index.html` in a browser, or serve the directory:

```sh
xdg-open index.html
# or
python3 -m http.server 8000 --directory .
```

Switch themes with the links labelled `Theme:`. The selection persists as you
navigate between pages.

## Writing a post

Edit `posts.org`. Each top-level Org heading is one post, and its subheadings
are that post's sections.

```org
* Affine Cipher in Go :go:crypto:
:PROPERTIES:
:SLUG: affine-cipher-in-go
:CREATED_DATE: [2026-05-10 Sun 18:13]
:END:

** Introduction
...
```

- `SLUG` sets the post URL (`posts/<slug>.html`). If omitted, it is derived
  from the heading title.
- `CREATED_DATE` is the published date, as an inactive Org timestamp.
- `LAST_MODIFIED_DATE` is optional; when present it is shown as an updated
  note on the post page.
- `DRAFT: true` marks the post as a draft.
- Tags go on the heading line, e.g. `:go:crypto:`.
- Put images in `images/` and reference them as plain `images/FILE` lines.
  A `#+caption:` line above an image becomes its alt text.
- Use `#+begin_src LANG` blocks for syntax-highlighted code.

## Saving and committing

From Emacs, saving `posts.org` automatically:

1. Sets `CREATED_DATE` on top-level headings that do not have one.
2. Sets `LAST_MODIFIED_DATE` to the current time on headings that already have
   `CREATED_DATE`, but only when that post's content changed since the last
   save.
3. Rebuilds the site with `python3 build.py`.
4. If the save added a new top-level heading, stages and commits the result as
   `New blog-post: TITLE`, where `TITLE` is the top-level heading with the
   newest `CREATED_DATE`. Saves without a new heading rebuild the site but do
   not commit.

Build output goes to the `*myblog-build*` buffer and Git output to
`*myblog-git*`; failures display the relevant buffer. The Emacs hook lives in
`~/.emacs.d/lib/my-blog/myblog-org.el`.

Run the same steps manually with:

- `M-x myblog/build-site` — rebuild the site.
- `M-x myblog/commit-site` — stage and commit the rebuilt site.

## Building manually

```sh
python3 build.py
```

This requires Python 3.11+ and Pygments. It reads `posts.org` and writes:

- `index.html` — the listing for the default theme (`mono`)
- `posts/<slug>.html` — post pages for the default theme
- `dired/` — the site copy for the other theme
- `pygments.css` — syntax-highlighting styles

The generated files are checked in, so viewing the site does not require
Python or Pygments.

## Customising

Edit the `SITE` dict (name, tagline, GitHub link, cosmetic Dired header) or the
`THEMES` list at the top of `build.py`, then rebuild.

## Deploying

Push to `main`. The workflow in `.github/workflows/pages.yml` runs
`python3 build.py` and deploys the generated site through GitHub Pages.
