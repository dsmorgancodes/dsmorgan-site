"""The CV, from one file: app/content/cv.toml.

The /cv page, the site footer and the PDF all read this file, so they can
never disagree. Templates get it as ``cv``, and the PDF's path under static/
as ``cv_pdf``. Filters: ``cv_months`` ("Aug 2021 – Jun 2024", "Jun 2024 –
present"), ``cv_month`` ("Aug 2026"), ``cv_years`` ("2021–2024") and
``cv_employers``, which groups roles at the same employer under it.
tools/cv/build.py typesets the PDF from the same file.
"""

import re
import tomllib
from datetime import date
from functools import lru_cache
from itertools import groupby
from pathlib import Path

CV_PATH = Path(__file__).parent / "content" / "cv.toml"
PDF = "cv/drew-schaffner-cv.pdf"  # in app/static; tools/cv/build.py writes it

# What the pages and the PDF print. A missing value fails the tests loudly
# rather than leaving a gap on the live site.
REQUIRED = ("name", "headline", "summary", "email", "experience", "education", "skills")
TABLES = {
    "experience": ("start", "title", "organization", "bullets"),
    "projects": ("name", "url", "text"),
    "volunteer": ("start", "title", "organization"),
    "education": ("start", "degree", "institution"),
    "skills": ("label", "value"),
}
DATE = re.compile(r"\d{4}(-(0[1-9]|1[0-2]))?")


class CVError(ValueError):
    pass


def check(data: dict) -> list[str]:
    """Everything wrong with a parsed cv.toml, one sentence each ([] if nothing)."""
    problems = [f"{key} is missing" for key in REQUIRED if not data.get(key)]
    for table, keys in TABLES.items():
        entries = data.get(table, [])
        if not isinstance(entries, list):
            problems.append(f"{table} must be a list of [[{table}]] tables")
            continue
        for number, entry in enumerate(entries, start=1):
            where = f"[[{table}]] number {number}"
            problems += [f"{where} has no {key}" for key in keys if not entry.get(key)]
            for key in ("start", "end"):
                value = entry.get(key, "")
                if value and not DATE.fullmatch(str(value)):
                    problems.append(
                        f'{where}: {key} "{value}" is not "YYYY" or "YYYY-MM"'
                    )
    return problems


ADDRESSES = {
    "email",
    "website",
    "linkedin",
    "github",
    "url",
}  # printed exactly as written


def _typeset(value, key=""):
    """Straight apostrophes become typographic ones (company’s), as TeX sets
    them in the PDF, so the file can be typed on any keyboard."""
    if isinstance(value, str):
        return value if key in ADDRESSES else value.replace("'", "\u2019")
    if isinstance(value, list):
        return [_typeset(item) for item in value]
    if isinstance(value, dict):
        return {name: _typeset(item, name) for name, item in value.items()}
    return value


@lru_cache(maxsize=4)
def _parse(path: str, mtime_ns: int) -> dict:
    with open(path, "rb") as handle:
        data = tomllib.load(handle)
    problems = check(data)
    if problems:
        raise CVError(f"{path}: " + "; ".join(problems))
    return _typeset(data)


def load_cv(path: Path = CV_PATH) -> dict:
    """The parsed CV, re-read whenever the file changes."""
    return _parse(str(path), path.stat().st_mtime_ns)


def _year(value: str) -> str:
    return value[:4] if value else ""


def cv_years(start: str, end: str = "", present: str = "") -> str:
    """'2021–2024'; while it is current '2024–', or '2024–present' with
    present="present"."""
    first, last = _year(start), _year(end)
    if not last:
        return f"{first}–{present}"
    return first if first == last else f"{first}–{last}"


def cv_month(value: str) -> str:
    """'Aug 2026' from '2026-08'; a bare year stays as it is."""
    value = str(value)
    if len(value) >= 7:
        return date(int(value[:4]), int(value[5:7]), 1).strftime("%b %Y")
    return value


def cv_months(start: str, end: str = "") -> str:
    """'Aug 2021 – Jun 2024', or 'Jun 2024 – present'."""
    return f"{cv_month(start)} – {cv_month(end) if end else 'present'}"


def cv_employers(jobs: list[dict]) -> list[dict]:
    """Roles grouped by employer, in file order: each consecutive run of
    [[experience]] entries with the same organization becomes one
    {organization, place, roles} entry. Nothing is sorted."""
    return [
        {"organization": name, "place": roles[0].get("place", ""), "roles": roles}
        for name, group in groupby(jobs, key=lambda job: job["organization"])
        for roles in [list(group)]
    ]


def init_app(app):
    app.add_template_filter(cv_years)
    app.add_template_filter(cv_months)
    app.add_template_filter(cv_month)
    app.add_template_filter(cv_employers)

    @app.context_processor
    def cv_context():
        return {"cv": load_cv(), "cv_pdf": PDF}
