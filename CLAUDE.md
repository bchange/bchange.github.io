# CLAUDE.md

This file provides guidance to AI assistants working in this repository.

## Repository Overview

**`bchange.github.io`** is a GitHub Pages personal website for the user `bchange`. It is currently in an early/minimal state — only a `README.md` exists — and is ready to be developed into a full static site.

- **Live URL (once published):** `https://bchange.github.io`
- **Hosting:** GitHub Pages (automatic deployment from the `master` branch)
- **Current stack:** Plain repository, no framework yet configured

## Current State

The repository contains only:
- `README.md` — single-line title placeholder
- No static site generator, build system, CSS, or content yet

## Recommended Technology Stack

If building out a static site, the most common choices for GitHub Pages are:

1. **Jekyll** (native GitHub Pages support, no CI needed)
   - Add a `Gemfile` and `_config.yml` to enable
   - Run locally with `bundle exec jekyll serve`
   - Build with `bundle exec jekyll build`

2. **Hugo** (fast, no runtime dependency)
   - Requires a GitHub Actions workflow to build and deploy
   - Run locally with `hugo server`
   - Build with `hugo`

3. **Plain HTML/CSS** (simplest, no build step)
   - Create `index.html` at the repo root
   - Push to `master` and GitHub Pages serves it directly

Until a framework is chosen and configured, treat all files as plain static assets.

## Directory Conventions (to establish when building)

When setting up the site, follow these conventions:

```
bchange.github.io/
├── _posts/          # Blog posts (Jekyll: YYYY-MM-DD-title.md)
├── _layouts/        # Page layout templates
├── _includes/       # Reusable HTML snippets
├── _data/           # YAML/JSON data files
├── assets/
│   ├── css/         # Stylesheets
│   ├── js/          # JavaScript files
│   └── images/      # Images and media
├── _config.yml      # Jekyll site configuration
├── Gemfile          # Ruby dependencies (Jekyll)
├── index.md         # Homepage content
└── CLAUDE.md        # This file
```

## Git Workflow

- **Default branch:** `master` (GitHub Pages publishes from here)
- **Feature branches:** Use descriptive names, e.g. `feature/add-blog`, `fix/navigation-links`
- **Commit style:** Use clear imperative messages, e.g. `Add blog post on topic X`, `Fix broken link in footer`
- **Do not force-push to `master`**

### Branch naming for AI-assisted tasks

AI-generated branches follow the pattern `claude/<task-description>-<id>` (e.g. `claude/add-claude-documentation-9JKRW`). These should be reviewed and merged via PR before deleting.

## Development Commands

These do not yet exist — add them when the stack is chosen:

| Task | Command |
|------|---------|
| Install deps | `bundle install` (Jekyll) or `npm install` |
| Dev server | `bundle exec jekyll serve --livereload` |
| Production build | `bundle exec jekyll build` |
| Lint | _(not configured)_ |
| Tests | _(not configured)_ |

## Content Conventions

When creating content (once a framework is established):

- **Blog posts** (Jekyll): filename format `YYYY-MM-DD-slug.md` in `_posts/`
- **Front matter** (Jekyll): every post/page should include at minimum:
  ```yaml
  ---
  layout: post
  title: "Post Title"
  date: YYYY-MM-DD
  ---
  ```
- **Images:** store in `assets/images/`, reference with relative paths
- **Links:** prefer relative paths over absolute for internal links

## GitHub Pages Deployment

GitHub Pages automatically publishes from the `master` branch root. No CI/CD is currently configured.

If using a framework that requires a build step (Hugo, Next.js, etc.), a GitHub Actions workflow is needed:
- Store workflow in `.github/workflows/deploy.yml`
- Build the site and push output to `gh-pages` branch, or use the official `actions/deploy-pages` action

## What AI Assistants Should Know

- This is a personal site — keep changes conservative and consistent with the owner's intent
- Do not introduce third-party dependencies without a clear reason
- Do not commit secrets, API keys, or credentials to the repository
- When adding a new technology/framework, update this CLAUDE.md to reflect it
- Prefer editing existing files over creating new ones
- When creating new pages, follow the same front matter and naming conventions as existing ones
- This file should be kept up to date as the project evolves
