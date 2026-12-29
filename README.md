# D.S. Morgan portfolio

Flask portfolio and CV with a private admin catalog for papers, projects, and
proofs. The public pages are `/` (introduction, selected work, research and
notes, a CV summary), `/work` (Research: the published catalog), `/cv` (the
CV, its PDF, and a form for references or a tailored CV), `/contact`, and
`/studies` (areas of study, linked from the CV). Titles, meta descriptions, and
the sitemap come from `PAGES` in `app/pages.py`. Papers, projects, and proofs
are managed through the admin and listed on the Research page with an optional
summary. Profile text lives in `app/templates/pages/`. The admin is
intentionally not linked from public pages.

## The CV

The CV: see tools/cv/README.md.

It has one source, `app/content/cv.toml`. The `/cv` page, the CV rows and the
"At a glance" card on the home page, and the downloadable PDF
(`app/static/cv/drew-schaffner-cv.pdf`, linked as "Curriculum vitae (PDF)")
are all built from it. The PDF is typeset with `uv run python
tools/cv/build.py` after every edit; the tests fail if it is out of date.

## References and tailored CVs

The CV itself is public. Visitors who want references, or a version tailored
to a particular role, use the form on `/cv` (name, email, organization,
reason; role, phone, and message optional). Each request is saved to
`cv_requests` and emailed to you through Resend with `Reply-To` set to the
requester, so you answer by replying. The requester receives no automatic copy.
Requests appear on the admin dashboard, where you can mark them handled;
requests whose email failed are flagged there.

Spam protection: Cloudflare Turnstile, a hidden honeypot field, and a limit of
three requests per hour per visitor (stored as a salted hash, never a raw IP).
Settings (all optional locally; set them in production):

```sh
FLASK_RESEND_API_KEY=re_...
FLASK_CV_REQUEST_FROM="D.S. Morgan <form@updates.dsmorgan.com>"  # verified Resend domain
FLASK_CV_REQUEST_TO=drew@dsmorgan.com
FLASK_TURNSTILE_SITE_KEY=...
FLASK_TURNSTILE_SECRET_KEY=...
FLASK_TRUST_CF_CONNECTING_IP=true  # only when served behind Cloudflare
```

Without Resend keys, requests are saved only; without Turnstile keys, the
widget and check are skipped. Cloudflare's test keys
(`1x00000000000000000000AA` / `1x0000000000000000000000000000000AA`) always pass.

## Design system

The plain design: a white page, black text, one system sans-serif typeface (no
web fonts), signal red (`#c93a12`) as the only colour, a 760px reading column,
thin grey rules and small uppercase section labels. No background image and no
animation. Dark mode follows the visitor's system setting
(`prefers-color-scheme`); there is no switch and nothing is saved. Two
`<meta name="theme-color">` tags (light `#ffffff`, dark `#121212`) keep the
browser chrome in step. The running head is a small red dot, the name and the
sections; the footer is the name and email. The favicon is the red dot on
white, `app/static/favicon.svg`.

The home page: the opening (name, role, what I build, what I'm looking for,
the CV button and links), a row of four facts, "Selected work" as four case
studies (each a Problem / Built / Result / Stack list; the HMDA study uses
Question / Method / Finding / Stack), "Also", "Research and notes", and the CV
in brief, a table rendered from `cv.toml`. The MCP case study has an inline
SVG diagram drawn twice, across for wide screens and down for screens up to
640px; `site.css` shows one and hides the other with `display: none`, so a
screen reader reads it once.

### The kit (shared with maths.dsmorgan.com)

These files are mirrored byte for byte in the maths.dsmorgan.com repository.
Do not edit them here alone: change both copies together.

- `css/tokens.css` - the palette (light, dark and print) and the type stacks:
  `--page`, `--fg`, `--dim`, `--mute`, `--rule`, `--rule-strong`, `--accent`,
  `--tint`, `--hl`, `--font-sans`, `--font-mono`, `--measure` and the rest.
- `css/kit.css` - the red dot before the name (`.site-mark`) and the keyboard
  bar.
- `js/keys.js` - a Neovim-style keyboard layer: `j`/`k` move, Enter opens,
  `/` searches where a page has a search field, Esc hides the bar.

Markup contract: `data-key-item` on everything `j`/`k` should visit (the case
studies, Also and research entries on `/`, the entries on `/work`, the roles
on `/cv`), and the `#keybar` status line in `base.html`.

### Site styles and templates

CSS is loaded in this order:

- `css/tokens.css` and `css/kit.css` - the shared kit above.
- `css/site.css` - everything else: the page, running head and footer,
  sections and rows, the home page, inner pages and the Research catalogue,
  forms, the admin, narrow screens and print.
- `css/cv.css` - the CV page and the request-received page, loaded last.
  The CV reads like the printed PDF, and printing it gives the CV alone.

Templates: `layout.html` is the shared document; `base.html` adds the running
head, the footer and the keyboard bar for public pages; `admin/base.html` is
the admin, with the same type and colours but no keyboard layer. `macros.html`
holds inner page heads, flash messages, and form fields (errors tied to their
field with `aria-describedby`).

The Content Security Policy allows scripts and styles from the site itself
only, so templates must never contain inline `<script>` bodies, `<style>`
blocks or `style=` attributes (the tests check every page); inline SVG is
styled with classes from `site.css`. The Turnstile widget on `/cv` is always
drawn light.

To add a page, add a `Page` to `PAGES` and a route in `app/pages.py`, and a
template that extends `base.html`, opens with the `page_head` macro and puts
its matter in `<section class="sec">` blocks.

## Local development

```sh
uv sync
uv run flask --app app db upgrade
uv run flask --app app create-admin
uv run flask --app app run --debug
```

Configure `DATABASE_URL` with the direct Neon PostgreSQL connection string,
including SSL parameters, and `FLASK_SECRET_KEY` with a generated random key in
an untracked `.env` file. Never commit credentials. The Flask CLI loads `.env`;
other production entry points must receive environment variables from hosting.
The debug server is for local development only.

To preview without Neon, skip `.env` and use a throwaway SQLite file (PostgreSQL
URLs always use psycopg 3; any other URL is used as given):

```sh
export FLASK_SKIP_DOTENV=1 FLASK_SECRET_KEY=local-dev \
  DATABASE_URL=sqlite:////tmp/dsmorgan-preview.db
uv run flask --app app db upgrade
uv run flask --app app run --port 5101
```

## Publishing

Sign in at `/admin/login`. The dashboard lists published entries and drafts.
Use **Add entry** or **Edit** to manage title, type, original written date,
public link, optional Version Control URL, and publication status.
Only published entries appear on the Research page (`/work`). Links must use
HTTP or HTTPS.
An unknown written date may be left blank.

Delete opens a confirmation page. Its POST action removes only the catalog
record, never the linked document or source repository. Logout and all changes
require a CSRF token.

## Production

The app runs under gunicorn in a container (`Dockerfile`, `wsgi.py`,
`gunicorn.conf.py`) and listens on `$PORT` (default 8080), as Google Cloud Run
expects. Test the image locally:

```sh
docker build -t dsmorgan-site .
docker run --rm -p 8080:8080 --env-file .env dsmorgan-site
```

Required environment: `FLASK_SECRET_KEY` and `DATABASE_URL`. The app refuses to
start without them. Also set `FLASK_RESEND_API_KEY`, `FLASK_CV_REQUEST_FROM`,
`FLASK_CV_REQUEST_TO`, and the real `FLASK_TURNSTILE_SITE_KEY` /
`FLASK_TURNSTILE_SECRET_KEY` (Turnstile keys only work on their configured
hostnames). Optional: `WEB_CONCURRENCY` and `GUNICORN_THREADS` (defaults 1 and 8),
`FLASK_PROXY_HOPS` (default 1, for Cloud Run's front end), and
`FLASK_TRUST_CF_CONNECTING_IP` (only when traffic is proxied through Cloudflare).

Deploy to Cloud Run (project `dsmorgan-site`, region `us-central1`).
`FLASK_SECRET_KEY`, `DATABASE_URL`, and `FLASK_RESEND_API_KEY` come from
Secret Manager (`flask-secret-key`, `database-url`, `resend-api-key`):

```sh
gcloud run deploy dsmorgan-site --source . --region us-central1 \
  --max-instances=1 --min-instances=0
```

Settings persist between deploys. Emergency stop (blocks public traffic;
undo with `--ingress all`):

```sh
gcloud run services update dsmorgan-site --region us-central1 --ingress internal
```

Cloud Run reserves paths ending in `z`, so the health check is `/health`.

Run migrations from a trusted machine against Neon before deploying code that
needs them: `uv run flask --app app db upgrade`. The container never migrates.

Hardening built in:

- Secure, HttpOnly, SameSite cookies outside debug mode; HTTPS URLs.
- Content Security Policy and related security headers; HSTS over HTTPS only.
- Admin pages are never cached; static files get a `?v=` content hash and a
  one-year cache.
- Admin login locks out an address after 5 failures in 15 minutes.
- `/health`, `/robots.txt`, and `/sitemap.xml` (built from the page registry).

## Checks

```sh
uv run python -m pytest
uv run ruff check app tests
uv run ruff format --check app tests
```

GitHub Actions runs these checks and a Docker build on every push to `main`
and on pull requests. After both jobs pass, pushes to `main` also build and
publish a commit-tagged image to Artifact Registry, deploy it to Cloud Run, and
check `/health`. Pull requests never deploy. Deployments run one at a time;
existing environment variables, secret references, and instance limits are
preserved. No manual deploy command is needed for normal updates.

Deployment uses Workload Identity Federation, not a stored Google key.
The `github-actions` pool and `dsmorgan-site` provider in project
`dsmorgan-site` trust only push events on `main` from this repository's numeric
GitHub repository and owner IDs. The `github-deploy` service account can write
to the `cloud-run-source-deploy` Artifact Registry repository, update this
Cloud Run service, and act as its existing runtime service account. It has no
direct Secret Manager access.

Watch deployment status in GitHub's **Actions** tab or with `gh run list`.
If checks fail, the current live revision stays unchanged. A failed post-deploy
health check marks the workflow failed but does not automatically roll back;
use Cloud Run's revision traffic controls if a rollback is needed.
Schema migrations still need to run before pushing code that requires them.

Tests use an isolated in-memory SQLite database, not Neon. Model changes
still require reviewed Alembic migrations. The optional interactive explorer URL
requires migration `c8f3a2d5e6b1`; run `uv run flask --app app db upgrade` before
deploying this change. In the entry editor, keep the paper or project URL in the
main link field and add its graphical demonstration in **Interactive explorer URL
(optional)**. Published entries show a separate **Open explorer** link when provided.

Proof entries require migration `d9a4b3e6f7c2`. Run
`uv run flask --app app db upgrade` before deploying code using this type, then
select **Proof** in the entry editor and provide its URL in the main link field.
Proofs can also have an optional interactive explorer and Version Control link.
To downgrade this migration, first reclassify any proof entries as papers or
projects; the migration refuses to downgrade while proofs exist.
