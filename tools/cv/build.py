"""Typeset the CV PDF from app/content/cv.toml, and the one-page resumes.

    uv run python tools/cv/build.py            rebuild the PDF if anything changed
    uv run python tools/cv/build.py --force    rebuild it anyway
    uv run python tools/cv/build.py --check    only say whether the PDF is current
    uv run python tools/cv/build.py --resumes  typeset the one-page resumes

cv.toml goes through cv.tex.jinja (Jinja2 with LaTeX-friendly delimiters) and
pdfLaTeX, by way of latexmk, into app/static/cv/drew-schaffner-cv.pdf. Beside
it, drew-schaffner-cv.pdf.sha256 records a fingerprint of the three sources
(cv.toml, the template and this script) and the PDF's own SHA-256.
tests/test_cv_page.py checks that record without TeX, so CI fails whenever
the CV changes and the PDF is not rebuilt.

The resumes are cut from the same CV: tools/cv/resumes.toml gives each one
its headline, summary, bullets, projects and skills, and everything else
(contact, titles, employers, dates, education) comes from cv.toml. They are
typeset with the same template in a tighter layout, must fit on one page, and
go to tools/cv/out/ (ignored by git): they are sent to employers, not served.

Building needs TeX Live (latexmk and pdflatex, with the tex-gyre, microtype
and needspace packages). --check needs nothing but Python.
"""

import argparse
import copy
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from datetime import date, datetime
from pathlib import Path

import jinja2

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CV_TOML = ROOT / "app" / "content" / "cv.toml"
TEMPLATE = HERE / "cv.tex.jinja"
SCRIPT = HERE / "build.py"
SOURCES = (CV_TOML, TEMPLATE, SCRIPT)

BUILD_DIR = HERE / "build"  # latexmk's working files; ignored by git
PDF = ROOT / "app" / "static" / "cv" / "drew-schaffner-cv.pdf"
RECORD = PDF.with_name(PDF.name + ".sha256")
MAX_PAGES = 2
REBUILD = "uv run python tools/cv/build.py"

RESUMES_TOML = HERE / "resumes.toml"
OUT_DIR = HERE / "out"  # the resumes; ignored by git
RESUME_PAGES = 1

# Type size, margins and gaps (TeX lengths) for cv.tex.jinja.
CV_LAYOUT = {
    "kind": "CV",
    "size": "11pt",
    "top": "0.6in",
    "bottom": "0.6in",
    "hmargin": "0.7in",
    "spread": "1.08",
    "section_gap": "10pt",
    "point_gap": "1.5pt",
    "role_gap": "4pt",
    "employer_gap": "8pt",
    "compact": False,  # True: each degree and volunteer role on one line
    "headline_is_title": False,  # True: the headline is the role, set larger
}
RESUME_LAYOUT = {
    **CV_LAYOUT,
    "kind": "Resume",
    "size": "10pt",
    "top": "0.45in",
    "bottom": "0.45in",
    "hmargin": "0.6in",
    "spread": "1.03",
    "section_gap": "7pt",
    "point_gap": "1pt",
    "role_gap": "3pt",
    "employer_gap": "5pt",
    "compact": True,
    "headline_is_title": True,
}


# The record beside the PDF ------------------------------------------------


def fingerprint(sources=SOURCES) -> str:
    """One SHA-256 over the sources. Each file is hashed with its name and
    length, so moving text from one to another still changes the result."""
    digest = hashlib.sha256()
    for path in sources:
        data = path.read_bytes().replace(b"\r\n", b"\n")
        digest.update(path.relative_to(ROOT).as_posix().encode() + b"\0")
        digest.update(str(len(data)).encode() + b"\0")
        digest.update(data)
    return digest.hexdigest()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_record(path: Path = RECORD) -> dict[str, str]:
    """{"sources": ..., "pdf": ..., "pages": ...}: the first word after each key."""
    record = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        words = line.split()
        if len(words) >= 2 and not line.startswith("#"):
            record[words[0]] = words[1]
    return record


def write_record(pages: int, path: Path = RECORD) -> None:
    names = " ".join(source.relative_to(ROOT).as_posix() for source in SOURCES)
    path.write_text(
        "# Written by tools/cv/build.py; checked by tests/test_cv_page.py.\n"
        "# sources: the fingerprint of the files the PDF was built from.\n"
        "# pdf: the SHA-256 of the PDF itself.\n"
        f"sources {fingerprint()}  {names}\n"
        f"pdf {sha256(PDF)}  {PDF.name}\n"
        f"pages {pages}\n",
        encoding="utf-8",
    )


def problems() -> list[str]:
    """Why the PDF is out of date, or [] when it matches its sources."""
    if not PDF.exists():
        return [f"{PDF.relative_to(ROOT)} is missing."]
    if not RECORD.exists():
        return [f"{RECORD.relative_to(ROOT)} is missing."]
    record = read_record()
    found = []
    if record.get("sources") != fingerprint():
        found.append(
            "cv.toml, cv.tex.jinja or build.py changed since the PDF was built."
        )
    if record.get("pdf") != sha256(PDF):
        found.append("The PDF is not the one build.py wrote.")
    return found


# LaTeX from plain text -----------------------------------------------------

# Every character TeX treats specially, plus the pairs it would turn into
# ligatures (-- and ,,), so text from cv.toml prints exactly as written.
SPECIAL = {
    "\\": r"\textbackslash{}",
    "{": r"\{",
    "}": r"\}",
    "$": r"\$",
    "&": r"\&",
    "#": r"\#",
    "%": r"\%",
    "_": r"\_",
    "^": r"\textasciicircum{}",
    "~": r"\textasciitilde{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
    "|": r"\textbar{}",
    '"': r"\textquotedbl{}",
    "`": r"\textasciigrave{}",
    "[": "{[}",
    "]": "{]}",
    "\u00a0": "~",  # no-break space
    "\u00ad": r"\-",  # soft hyphen
    "\u2009": r"\,",  # thin space
    "\u202f": r"\,",  # narrow no-break space
}
SPECIAL_RE = re.compile("|".join(map(re.escape, SPECIAL)) + r"|-(?=-)|,(?=,)")


def latex(text: str) -> str:
    """Plain text as LaTeX that prints it unchanged."""
    return SPECIAL_RE.sub(lambda m: SPECIAL.get(m.group(), m.group() + "{}"), text)


class TeX(str):
    """Text that is LaTeX already; the template prints it as it is."""


def finalize(value):
    """Applied to every \\VAR{...}: escape it unless it is TeX already."""
    if value is None:
        raise ValueError("cv.tex.jinja printed None: a value is missing from cv.toml")
    return value if isinstance(value, TeX) else latex(str(value))


def href(url: str) -> TeX:
    """A URL as the first argument of \\href."""
    return TeX(re.sub(r"([\\#%{}])", r"\\\1", url))


def link_text(url: str) -> str:
    """How a URL reads on paper: https://www.linkedin.com/in/x/ -> linkedin.com/in/x."""
    return re.sub(r"^(?:[a-z]+:(?://)?)?(?:www\.)?", "", url).rstrip("/")


def years(start: str, end: str = "") -> str:
    """'2021–2024', '2024–present', or '2026' for a single year."""
    first, last = str(start)[:4], str(end)[:4]
    if not last:
        return f"{first}–present"
    return first if first == last else f"{first}–{last}"


def month(value: str) -> str:
    """'Aug 2026' from '2026-08', as the /cv page writes it; a bare year stays."""
    value = str(value)
    if len(value) >= 7:
        return date(int(value[:4]), int(value[5:7]), 1).strftime("%b %Y")
    return value


def months(start: str, end: str = "") -> str:
    """'Aug 2021 – Jun 2024', or 'Jun 2024 – present'."""
    return f"{month(start)} – {month(end) if end else 'present'}"


def environment() -> jinja2.Environment:
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(HERE),
        block_start_string=r"\BLOCK{",
        block_end_string="}",
        variable_start_string=r"\VAR{",
        variable_end_string="}",
        comment_start_string=r"\#{",
        comment_end_string="}",
        line_statement_prefix="%%",
        line_comment_prefix="%#",
        trim_blocks=True,
        lstrip_blocks=True,
        keep_trailing_newline=True,
        undefined=jinja2.StrictUndefined,
        finalize=finalize,
    )
    env.filters.update(
        href=href, link_text=link_text, years=years, month=month, months=months, tex=TeX
    )
    return env


def render(cv: dict, built: datetime, layout: dict = CV_LAYOUT) -> str:
    template = environment().get_template(TEMPLATE.name)
    return template.render(cv=cv, layout=layout, updated=f"{built:%B} {built.year}")


# The resumes ------------------------------------------------------------------


def tailor(cv: dict, resume: dict) -> dict:
    """The CV cut down to one resume from resumes.toml: its own headline,
    summary, bullets, projects and skills; the rest exactly as in cv.toml."""
    titles = [job["title"] for job in cv["experience"]]
    bullets = resume["bullets"]
    if sorted(bullets) != sorted(titles):
        raise ValueError(
            f"the {resume['headline']} resume needs bullets for exactly these "
            f"roles, by title: {', '.join(titles)}"
        )
    tailored = copy.deepcopy(cv)
    tailored["headline"] = resume["headline"]
    tailored["summary"] = resume["summary"]
    tailored["availability"] = resume.get("availability", cv["availability"])
    for job in tailored["experience"]:
        job["bullets"] = bullets[job["title"]]
    tailored["projects"] = resume.get("projects", [])
    tailored["skills"] = resume["skills"]
    if not resume.get("volunteer", True):
        tailored.pop("volunteer", None)
    return tailored


def resume_layout(resume: dict) -> dict:
    """RESUME_LAYOUT, with the role in the PDF's title ("Drew Schaffner —
    Data Scientist Resume"), so two open resumes can be told apart."""
    return {**RESUME_LAYOUT, "kind": f"{resume['headline']} Resume"}


def resume_path(cv: dict, resume: dict) -> Path:
    """tools/cv/out/Drew-Schaffner-Resume-Data-Scientist.pdf, and so on."""
    name = f"{cv['name']} Resume {resume['headline']}"
    return OUT_DIR / (re.sub(r"[^A-Za-z0-9]+", "-", name).strip("-") + ".pdf")


def load_toml(path: Path) -> dict:
    try:
        with path.open("rb") as handle:
            return tomllib.load(handle)
    except tomllib.TOMLDecodeError as error:
        sys.exit(f"{path.relative_to(ROOT)} is not valid TOML: {error}")


def build_resumes(cv: dict, built: datetime) -> int:
    """Typeset every resume in resumes.toml into OUT_DIR; 1 if any did not fit."""
    resumes = load_toml(RESUMES_TOML)["resume"]
    OUT_DIR.mkdir(exist_ok=True)
    failed = 0
    for resume in resumes:
        path = resume_path(cv, resume)
        try:
            tex = render(tailor(cv, resume), built, resume_layout(resume))
        except (ValueError, jinja2.UndefinedError) as error:
            sys.exit(f"tools/cv/resumes.toml: {error}")
        job = path.stem.lower()
        pages, fill = typeset(tex, built, job)
        if pages > RESUME_PAGES:
            print(f"{path.name}: {pages} pages; it must fit on one. Not written.")
            failed = 1
            continue
        shutil.copyfile(BUILD_DIR / f"{job}.pdf", path)
        print(f"Wrote {path.relative_to(ROOT)} (1 page, {fill}).")
    return failed


# Building -------------------------------------------------------------------


def build_time() -> datetime:
    """Now, or SOURCE_DATE_EPOCH when it is set (for a reproducible PDF)."""
    epoch = os.environ.get("SOURCE_DATE_EPOCH")
    moment = datetime.fromtimestamp(int(epoch)) if epoch else datetime.now()
    return moment.astimezone()


def typeset(tex: str, built: datetime, job: str = "cv") -> tuple[int, str]:
    """Typeset tex with latexmk as BUILD_DIR/<job>.pdf; return its pages and
    how full the last page is ("94% full")."""
    if not shutil.which("latexmk"):
        sys.exit("latexmk was not found: install TeX Live (see tools/cv/README.md).")
    BUILD_DIR.mkdir(exist_ok=True)
    (BUILD_DIR / f"{job}.tex").write_text(tex, encoding="utf-8")
    env = {
        **os.environ,
        "SOURCE_DATE_EPOCH": str(int(built.timestamp())),
        "FORCE_SOURCE_DATE": "1",
    }
    command = [
        "latexmk",
        "-norc",
        "-pdf",
        "-interaction=nonstopmode",
        "-halt-on-error",
        "-file-line-error",
        f"{job}.tex",
    ]
    result = subprocess.run(  # the return code is read just below
        command, check=False, cwd=BUILD_DIR, env=env, capture_output=True, text=True
    )
    log_path = BUILD_DIR / f"{job}.log"
    log = log_path.read_text(errors="replace") if log_path.exists() else ""
    if result.returncode != 0:
        lines = log.splitlines() or result.stdout.splitlines()
        errors = [
            "\n".join(lines[i : i + 3])
            for i, line in enumerate(lines)
            if line.startswith("!") or re.match(rf"^\./{job}\.tex:\d+: ", line)
        ]
        sys.exit(
            f"pdfLaTeX could not typeset {job}.tex:\n\n"
            + ("\n\n".join(errors[:5]) or result.stdout[-2000:])
            + f"\n\nThe full log is {log_path.relative_to(ROOT)}."
        )
    overfull = len(re.findall(r"^Overfull \\hbox", log, flags=re.MULTILINE))
    if overfull:
        print(f"Warning: {overfull} line(s) stick out into the margin; see {job}.log.")
    written = re.search(rf"Output written on {job}\.pdf \((\d+) pages?", log)
    if not written:
        sys.exit(f"pdfLaTeX wrote no PDF; see {log_path.relative_to(ROOT)}.")
    fill = re.search(r"^CV-PAGE-FILL ([\d.]+)pt of ([\d.]+)pt", log, re.MULTILINE)
    full = f"{float(fill[1]) / float(fill[2]):.0%} full" if fill else "fill unknown"
    return int(written.group(1)), full


def compile_pdf(tex: str, built: datetime) -> int:
    """Typeset the CV and copy its PDF into place; return its pages."""
    pages, _ = typeset(tex, built)
    if pages > MAX_PAGES:
        sys.exit(f"The CV runs to {pages} pages; it must fit on {MAX_PAGES}.")
    PDF.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(BUILD_DIR / "cv.pdf", PDF)
    return pages


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        description="Typeset the CV PDF from app/content/cv.toml.",
        epilog="See tools/cv/README.md.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="only say whether the PDF matches its sources (needs no TeX)",
    )
    parser.add_argument(
        "--force", action="store_true", help="rebuild even if nothing changed"
    )
    parser.add_argument(
        "--resumes",
        action="store_true",
        help="typeset the one-page resumes in resumes.toml into tools/cv/out/",
    )
    args = parser.parse_args(argv)

    if args.resumes:
        return build_resumes(load_toml(CV_TOML), build_time())

    stale = problems()
    if args.check:
        for problem in stale:
            print(problem)
        print(f"Rebuild it with: {REBUILD}" if stale else "The CV PDF is current.")
        return 1 if stale else 0
    if not stale and not args.force:
        print("The CV PDF is already current (--force rebuilds it anyway).")
        return 0

    cv = load_toml(CV_TOML)
    built = build_time()
    try:
        tex = render(cv, built)
    except jinja2.UndefinedError as error:
        sys.exit(f"app/content/cv.toml is missing something the CV prints: {error}")
    pages = compile_pdf(tex, built)
    write_record(pages)
    size = PDF.stat().st_size // 1024
    print(
        f"Wrote {PDF.relative_to(ROOT)} ({pages} page{'s' * (pages != 1)}, "
        f"{size} KB) and {RECORD.name}."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
