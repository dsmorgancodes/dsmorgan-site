# The CV and the resumes

The CV has one source: `app/content/cv.toml`. The `/cv` page reads it
directly (and re-reads it whenever it changes). The PDF for applications,
`app/static/cv/drew-schaffner-cv.pdf`, is typeset from the same file, but it
has to be rebuilt by hand after every edit. The site does not link it.

The one-page resumes are cut from the same CV: see "The resumes" below.

## Changing the CV

1. Edit `app/content/cv.toml`. Write plain text: no HTML and no LaTeX. Dates
   are `"YYYY-MM"` or `"YYYY"`; an empty `end` means "present".
2. Run the site (see the main README) and read `/cv`.
3. Rebuild the PDF:

   ```sh
   uv run python tools/cv/build.py
   ```

   It says how many pages it set. Two is the most the CV may run to; the
   build stops at three.
4. Open `app/static/cv/drew-schaffner-cv.pdf` and read it through.
5. Commit `cv.toml`, the PDF and `drew-schaffner-cv.pdf.sha256` together.

If you skip step 3, the tests fail (`test_pdf_was_built_from_the_current_sources`
in `tests/test_cv_page.py`). The `.sha256` file beside the PDF records a
fingerprint of `cv.toml`, `cv.tex.jinja` and `build.py`, and the test compares
it with the files in front of it. CI has no TeX, so it cannot rebuild the PDF;
it can only notice that nobody did.

Two more ways to run the build:

- `uv run python tools/cv/build.py --check` only says whether the PDF is
  current. It needs no TeX.
- `uv run python tools/cv/build.py --force` rebuilds even when nothing changed.

## The resumes

`tools/cv/resumes.toml` holds four one-page resumes, one for each kind of role
Drew applies for: Forward Deployed Engineer, Software Engineer, Full Stack
Developer and Data Scientist. Each gives only what changes with the role: the
headline, the summary, the bullets under each job (keyed by its title in
`cv.toml`), the projects and the skills. The contact line, job titles,
employers, dates, education and volunteer role come from `cv.toml`, so a fix
there reaches every resume.

```sh
uv run python tools/cv/build.py --resumes
```

typesets all four into `tools/cv/out/`, named like
`Drew-Schaffner-Resume-Data-Scientist.pdf`, and says how full each page is.
A resume that runs past one page is not written; shorten a bullet or two.
`tools/cv/out/` is ignored by git: the resumes go to employers and are never
served. `tests/test_resumes.py` checks the file without TeX: one resume per
role, every job covered, the bullet and word budgets, and the words and
figures that are ruled out.

## What the build needs

TeX Live (MacTeX on a Mac) with `latexmk`, `pdflatex` and the `tex-gyre`,
`microtype` and `needspace` packages; a full installation has all of them.
To check:

```sh
kpsewhich tgheros.sty microtype.sty needspace.sty
```

Jinja2 comes with Flask, so `uv sync` covers the Python side.

## How it works

- `build.py` reads `cv.toml`, fills in `cv.tex.jinja` and runs latexmk in
  `tools/cv/build/` (ignored by git). If TeX stops with an error, the build
  prints the first lines of it; the full `.tex` and `.log` are in that folder.
- Every value from `cv.toml` and `resumes.toml` is escaped on its way into
  LaTeX, so `&`, `%`, `$`, `#`, `_`, braces and the rest print exactly as
  written.
- The CV and the resumes share the template. Their type size, margins and
  gaps are the two layouts near the top of `build.py` (`CV_LAYOUT` and
  `RESUME_LAYOUT`); the colours are near the top of `cv.tex.jinja`.
- The PDFs are US Letter, one column, set in TeX Gyre Heros (the Helvetica in
  the site's font stack) with microtype. Section headings are capitals over a
  hairline, each role has its title and dates on one line and its employer on
  the next, and signal red marks only the bullets.
- They are made to be read by programs as well as people: real text behind
  every glyph (so they copy, search and go through applicant tracking
  systems), no ligatures, whole words with no hyphenation, tags that give the
  reading order, clickable links, a title ("Drew Schaffner — CV" or
  "— Resume") and the author in the metadata, and the PDF/A-2u archival
  profile. (The profile is declared by LaTeX and has not been checked with an
  outside validator.)
- When a PDF was built ("Updated December 2026") is in its metadata, not on
  the page. Set `SOURCE_DATE_EPOCH` (seconds since 1970) to rebuild a
  byte-identical file.

## Deliberate oddities

- In the template, a TOML key that shares its name with a Python dict method
  (`items`, `keys`, `values`, `get`) must be read with `["..."]`, because
  `group.items` means the method. That is why the skills use `value`.
- Headings are letterspaced under 5 percent. Much more, and the programs that
  read CVs see "E X P E R I E N C E".
- The skills row is labelled "Programming", not "Languages": applicant
  tracking systems file a "Languages" row as spoken languages.
- The centred dot between items (`\sep`) places pdfTeX's invisible "fake
  spaces" by hand: placed automatically after a symbol from another font,
  they nudge the next word out of position.
