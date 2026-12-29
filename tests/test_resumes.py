"""The one-page resumes in tools/cv/resumes.toml.

Each resume is the CV cut down for one kind of role: its own headline,
summary, bullets, projects and skills, with the contact line, titles,
employers, dates and education taken from app/content/cv.toml. These checks
need no TeX; `uv run python tools/cv/build.py --resumes` typesets them.
"""

import importlib.util
import re
import tomllib
from datetime import datetime
from pathlib import Path

import pytest

from app.cv import CV_PATH, load_cv

ROOT = Path(__file__).parent.parent
HEADLINES = [
    "Forward Deployed Engineer",
    "Software Engineer",
    "Full Stack Developer",
    "Data Scientist",
]
# Words and figures Drew has ruled out: unconfirmed numbers, words that make
# an audit sound like a breach, Azure, the university's abbreviation, and the
# filler recruiters skip.
RULED_OUT = re.compile(
    r"exfiltrat|forensic|99\.4|99\.99|\b45 ?%|\b10 ?%|azure|nwmsu|\bAI systems\b"
    r"|leverag|spearhead|synerg|cutting-edge|passionate|results-driven|seamless"
    r"|innovative|world-class|best-in-class|end-to-end|stakeholder",
    re.IGNORECASE,
)
PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")


@pytest.fixture(scope="module")
def build():
    """tools/cv/build.py, imported without running it."""
    spec = importlib.util.spec_from_file_location(
        "cv_build", ROOT / "tools/cv/build.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def resumes(build):
    return tomllib.loads(build.RESUMES_TOML.read_text(encoding="utf-8"))["resume"]


def roles(cv):
    return [(j["title"], j["organization"], j["start"], j["end"]) for j in cv]


def test_one_resume_for_each_kind_of_role(resumes):
    assert [resume["headline"] for resume in resumes] == HEADLINES


def test_each_is_the_cv_cut_down(build, resumes):
    cv = load_cv()
    for resume in resumes:
        tailored = build.tailor(cv, resume)
        for key in ("name", "location", "email", "website", "linkedin", "github"):
            assert tailored[key] == cv[key], (resume["headline"], key)
        assert tailored["education"] == cv["education"]
        assert roles(tailored["experience"]) == roles(cv["experience"])
        assert all(job["bullets"] for job in tailored["experience"])


def test_each_fits_a_page(resumes):
    for resume in resumes:
        bullets = [point for role in resume["bullets"].values() for point in role]
        assert 10 <= len(bullets) <= 14, resume["headline"]
        assert all(len(point.split()) <= 30 for point in bullets), resume["headline"]
        assert len(resume["summary"].split()) <= 55, resume["headline"]
        assert 3 <= len(resume["skills"]) <= 6, resume["headline"]
        assert len(resume.get("projects", [])) <= 2, resume["headline"]


def test_nothing_ruled_out(build):
    for path in (build.RESUMES_TOML, CV_PATH):
        text = path.read_text(encoding="utf-8")
        assert not RULED_OUT.findall(text), (path.name, RULED_OUT.findall(text))
        assert not PHONE.search(text), path.name


def test_skills_say_programming_not_languages(resumes):
    """Applicant tracking systems file a "Languages" row as spoken languages."""
    for resume in resumes:
        labels = [group["label"] for group in resume["skills"]]
        assert "Languages" not in labels, resume["headline"]


def test_resumes_render(build, resumes):
    cv = load_cv()
    built = datetime(2026, 12, 1).astimezone()
    for resume in resumes:
        layout = build.resume_layout(resume)
        tex = build.render(build.tailor(cv, resume), built, layout)
        assert f"pdftitle={{Drew Schaffner — {resume['headline']} Resume}}" in tex
        assert "\\documentclass[10pt]{article}" in tex
        texts = [resume["headline"], resume["summary"]]
        texts += [point for role in resume["bullets"].values() for point in role]
        texts += [group["value"] for group in resume["skills"]]
        texts += [project["text"] for project in resume.get("projects", [])]
        for text in texts:
            assert build.latex(text) in tex, (resume["headline"], text)
        assert not re.search(r"\\VAR\{|\\BLOCK\{|^\s*%%", tex, re.MULTILINE)


def test_a_resume_needs_bullets_for_every_role(build, resumes):
    resume = dict(resumes[0], bullets={"Data and Systems Analyst": ["Built it."]})
    with pytest.raises(ValueError, match="by title"):
        build.tailor(load_cv(), resume)


def test_resumes_are_named_for_the_role_and_kept_out_of_git(build, resumes):
    cv = load_cv()
    names = [build.resume_path(cv, resume).name for resume in resumes]
    assert names[0] == "Drew-Schaffner-Resume-Forward-Deployed-Engineer.pdf"
    assert names[3] == "Drew-Schaffner-Resume-Data-Scientist.pdf"
    # Sent to employers, never served: outside app/static, and ignored by git.
    assert "static" not in build.OUT_DIR.parts
    ignored = (ROOT / "tools/cv/.gitignore").read_text(encoding="utf-8").split()
    assert build.OUT_DIR.name + "/" in ignored
