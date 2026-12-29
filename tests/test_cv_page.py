"""The CV: app/content/cv.toml on the /cv page and in the PDF beside it.

None of this needs TeX. The PDF is checked through its record
(drew-schaffner-cv.pdf.sha256), which tools/cv/build.py writes when it
typesets the PDF: if cv.toml, the template or the build script changes and
the PDF is not rebuilt, the fingerprint no longer matches and CI fails.
"""

import importlib.util
import re
from datetime import datetime
from pathlib import Path

import pytest

from app.cv import CV_PATH, check, cv_employers, cv_month, cv_months, cv_years, load_cv
from tests.markup import parse

ROOT = Path(__file__).parent.parent
PDF_URL = "/static/cv/drew-schaffner-cv.pdf"
REBUILD = "the CV changed but the PDF did not: run uv run python tools/cv/build.py"
# A North American number in any of its usual shapes: (309) 555-0100,
# 309.555.0100, +1 309 555 0100, 3095550100.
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


@pytest.fixture
def cv():
    return load_cv()


def words(element):
    return " ".join(element.text().split())


def bare(url):
    return url.split("?")[0]


def cv_page(client):
    response = client.get("/cv")
    assert response.status_code == 200
    return parse(response.get_data(as_text=True))


def sections(doc):
    article = doc.find("article", class_="cv")
    return {
        s.find("h2").text(): s for s in article.find_all("section", class_="cv-section")
    }


# The page


def test_head_names_me_and_says_how_to_reach_me(client, cv):
    head = cv_page(client).find("header", class_="cv-head")
    assert head.find("h1", id="page-heading").text() == cv["name"]
    assert head.find("p", class_="cv-headline").text() == cv["headline"]
    # One plain line on the work, not a list of titles.
    assert "·" not in cv["headline"]
    contact = head.find("address", class_="cv-contact")
    where = words(contact.find("p", class_="cv-where"))
    assert where == f"{cv['location']} · {cv['availability']}"
    links = [(a.text(), a.attrs["href"]) for a in contact.find_all("a")]
    assert links == [
        (cv["email"], f"mailto:{cv['email']}"),
        ("dsmorgan.com", cv["website"]),
        ("LinkedIn", cv["linkedin"]),
        ("GitHub", cv["github"]),
    ]


def test_sections_come_in_order(client):
    doc = cv_page(client)
    # The headings an applicant tracking system expects, in a recruiter's order.
    assert list(sections(doc)) == [
        "Summary",
        "Experience",
        "Projects",
        "Skills",
        "Education",
        "Volunteer experience",
    ]
    request = doc.find("section", id="request")
    assert request.find("h2").text() == "References"


def test_summary_is_the_one_in_the_file(client, cv):
    summary = sections(cv_page(client))["Summary"]
    paragraphs = [p.text() for p in summary.find_all("p")]
    assert paragraphs == cv["summary"].split("\n\n")


def test_roles_are_grouped_under_each_employer_with_month_dates(client, cv):
    """Both Home Mortgage Specialists roles sit under one employer heading;
    each role has its title, its months and every one of its points."""
    blocks = sections(cv_page(client))["Experience"].find_all(
        "div", class_="cv-employer"
    )
    employers = cv_employers(cv["experience"])
    assert [b.find("h3").text() for b in blocks] == [
        "Home Mortgage Specialists, Inc.",
        "NerdyPros",
    ]
    assert [len(e["roles"]) for e in employers] == [2, 1]
    for block, employer in zip(blocks, employers):
        # The place, and with more than one role there the whole stay.
        stay = cv_months(employer["roles"][-1]["start"], employer["roles"][0]["end"])
        expected = employer["place"] + (
            f" · {stay}" if len(employer["roles"]) > 1 else ""
        )
        assert words(block.find("p", class_="cv-meta")) == expected
        roles = block.find_all("div", class_="cv-role")
        assert len(roles) == len(employer["roles"])
        for role, job in zip(roles, employer["roles"]):
            assert "data-key-item" in role.attrs  # j and k move between roles
            assert role.find("h4").text() == job["title"]
            dates = words(role.find("p", class_="cv-meta"))
            assert dates == cv_months(job["start"], job["end"])
            assert [words(li) for li in role.find_all("li")] == job["bullets"]
    # Nothing is hidden behind "Show more".
    assert cv_page(client).find("details") is None


def test_projects_are_shown(client, cv):
    shown = sections(cv_page(client))["Projects"]
    projects = shown.find_all("div", class_="cv-project")
    assert [p.find("h3").text() for p in projects] == [
        p["name"] for p in cv["projects"]
    ]
    for element, project in zip(projects, cv["projects"]):
        assert element.find("a").attrs["href"] == project["url"]
        assert words(element.find("p", class_="cv-desc")) == project["text"]


def rows(section):
    dl = section.find("dl", class_="cv-rows")
    return list(
        zip(
            [words(dt) for dt in dl.find_all("dt")],
            [words(dd) for dd in dl.find_all("dd")],
        )
    )


def lines(section):
    return [
        (words(li.find("span")), words(li.find("span", class_="cv-meta")))
        for li in section.find("ul", class_="cv-list").find_all("li")
    ]


def test_every_skill_group_degree_and_volunteer_role_is_shown(client, cv):
    shown = sections(cv_page(client))
    assert rows(shown["Skills"]) == [
        (group["label"], group["value"]) for group in cv["skills"]
    ]
    assert lines(shown["Education"]) == [
        (
            f"{school['degree']}, {school['institution']} · {school['note']}",
            cv_month(school["end"]),
        )
        for school in cv["education"]
    ]
    assert lines(shown["Volunteer experience"]) == [
        (
            f"{role['title']}, {role['organization']}",
            cv_months(role["start"], role["end"]),
        )
        for role in cv["volunteer"]
    ]


def test_page_links_on_to_the_work_and_the_studies(client):
    shown = sections(cv_page(client))
    assert shown["Experience"].find_all("a") == []
    assert shown["Experience"].find("p", class_="cv-note") is None
    assert shown["Education"].find("a").attrs["href"] == "/studies"


def test_no_page_links_the_pdf(client):
    """Visitors already have the CV; the PDF is for applications, not the site."""
    for path in ("/", "/cv", "/contact", "/cv/requested"):
        doc = parse(client.get(path).get_data(as_text=True))
        hrefs = [bare(a.attrs.get("href", "")) for a in doc.find_all("a")]
        hrefs += [bare(link.attrs.get("href", "")) for link in doc.find_all("link")]
        assert PDF_URL not in hrefs, path
        assert doc.find("p", class_="cv-download") is None, path


def test_apostrophes_are_typeset_and_addresses_left_alone(client, cv):
    """cv.toml may use straight apostrophes; the page (like TeX) curls them."""
    raw = CV_PATH.read_text(encoding="utf-8")
    assert "company's" in raw
    assert "company’s" in " ".join(cv["experience"][0]["bullets"])

    def strings(value):
        if isinstance(value, str):
            yield value
        elif isinstance(value, dict):
            for item in value.values():
                yield from strings(item)
        elif isinstance(value, list):
            for item in value:
                yield from strings(item)

    assert not [text for text in strings(cv) if "'" in text]
    assert cv["linkedin"] == "https://www.linkedin.com/in/drew-schaffner-00990b224/"
    body = cv_page(client).find("article", class_="cv").text()
    assert "company’s client management system" in body
    assert "'" not in body


def test_cv_styles_load_after_the_site_styles(client):
    doc = cv_page(client)
    sheets = [
        bare(link.attrs["href"])
        for link in doc.find("head").find_all("link", rel="stylesheet")
    ]
    assert sheets[-1] == "/static/css/cv.css"
    assert sheets.index("/static/css/tokens.css") < sheets.index("/static/css/cv.css")
    css = client.get("/static/css/cv.css")
    assert css.status_code == 200
    # Only the shared tokens: the palette itself lives in tokens.css.
    assert not re.search(
        r"--(page|fg|dim|mute|accent|rule)\s*:", css.get_data(as_text=True)
    )
    css.close()


def test_request_form_keeps_every_field(client):
    form = (
        cv_page(client)
        .find("section", id="request")
        .find("form", class_="request-form")
    )
    assert (form.attrs["method"], form.attrs["action"]) == ("post", "/cv#request")
    assert "The PDF above" not in words(form.find("p", class_="intro"))
    controls = [
        e.attrs["name"] for e in form.iter() if e.tag in ("input", "select", "textarea")
    ]
    assert controls == [
        "csrf_token",
        "name",
        "email",
        "organization",
        "role",
        "phone",
        "reason",
        "message",
        "website",
        "submit",
    ]
    labels = [
        label.text() for label in form.find("div", class_="fields").find_all("label")
    ]
    assert labels == [
        "Full name",
        "Email",
        "Organization",
        "Role or title (optional)",
        "Phone (optional)",
        "Reason for request",
        "Message (optional)",
    ]
    assert form.find("input", id="website").parent.attrs["class"] == "honeypot"
    assert form.find("input", id="submit").attrs["value"] == "Send the request"


def test_requested_page_thanks_and_links_back(client):
    doc = parse(client.get("/cv/requested").get_data(as_text=True))
    main = doc.find("main")
    assert main.find("h1").text() == "Thank you."
    assert "I review each request personally and will reply by email." in words(main)
    assert [bare(a.attrs["href"]) for a in main.find_all("a")] == ["/cv"]


def test_no_phone_number_is_published(client, cv, build):
    """Requesters may leave a phone number; mine is never on the page or the PDF.
    The PDF is typeset from cv.toml through the template, and its fingerprint
    (below) proves it was built from these very files."""
    assert not {"phone", "mobile", "tel", "telephone"} & {key.lower() for key in cv}
    for source in (CV_PATH, build.TEMPLATE):
        assert not PHONE.search(source.read_text(encoding="utf-8")), source.name
    for path in ("/cv", "/cv/requested"):
        html = client.get(path).get_data(as_text=True)
        assert not PHONE.search(parse(html).find("body").text()), path
        assert "tel:" not in html


# The PDF


def test_pdf_was_built_from_the_current_sources(build):
    record = build.read_record()
    assert record["sources"] == build.fingerprint(), REBUILD
    assert record["pdf"] == build.sha256(build.PDF), (
        "the PDF is not the one build.py wrote"
    )
    assert 1 <= int(record["pages"]) <= build.MAX_PAGES
    assert build.problems() == []
    assert build.PDF.read_bytes()[:5] == b"%PDF-"


def test_template_prints_everything_in_the_file(build, cv):
    """Rendering needs no TeX, so CI catches a template that no longer fits cv.toml."""
    tex = build.render(cv, datetime(2026, 12, 1).astimezone())
    expected = [cv["name"], cv["summary"], cv["headline"]]
    for job in cv["experience"]:
        expected += [job["title"], job["organization"], job["place"], *job["bullets"]]
        expected += [build.months(job["start"], job["end"]), job.get("legal_name", "")]
    for project in cv["projects"]:
        expected += [project["name"], project["text"]]
    for role in cv["volunteer"]:
        expected += [role["title"], role["organization"]]
    for school in cv["education"]:
        expected += [school["degree"], school["institution"], school["note"]]
    for group in cv["skills"]:
        expected += [group["label"], group["value"]]
    for text in expected:
        assert build.latex(text) in tex, text
    assert "Updated December 2026" in tex  # in the metadata, not on the page
    assert "\\pagestyle{empty}" in tex
    # One column for applicant tracking systems: no margin column, real
    # capitals for headings, no ligatures, sans type like the site.
    assert "inmargin" not in tex and "ebgaramond" not in tex
    assert "\\DisableLigatures" in tex and "tgheros" in tex
    assert "pdftitle={Drew Schaffner — CV}" in tex
    assert not re.search(r"\\VAR\{|\\BLOCK\{|^\s*%%|built-in method", tex, re.MULTILINE)


@pytest.mark.parametrize(
    "text, tex",
    [
        ("R&D, 50% off, #1, $5", r"R\&D, 50\% off, \#1, \$5"),
        ("a_b {c} x^2 ~/bin", r"a\_b \{c\} x\textasciicircum{}2 \textasciitilde{}/bin"),
        ("C:\\path", r"C:\textbackslash{}path"),
        ("<a|b>", r"\textless{}a\textbar{}b\textgreater{}"),
        ('[note] said "so"', r"{[}note{]} said \textquotedbl{}so\textquotedbl{}"),
        ("1--2 and ,,", "1-{}-2 and ,{},"),
        ("no\u00a0break", "no~break"),
        (
            "plain words, 3.4 and ’quotes’ — kept",
            "plain words, 3.4 and ’quotes’ — kept",
        ),
    ],
)
def test_latex_escaping(build, text, tex):
    assert build.latex(text) == tex


def test_template_helpers(build):
    assert build.years("2024-06", "") == "2024–present"
    assert build.years("2021-08", "2024-06") == "2021–2024"
    assert build.years("2026-01", "2026-08") == "2026"
    assert build.months("2021-08", "2024-06") == "Aug 2021 – Jun 2024"
    assert build.months("2024-06", "") == "Jun 2024 – present"
    assert build.month("2026-08") == "Aug 2026"
    assert (
        build.link_text("https://www.linkedin.com/in/someone/")
        == "linkedin.com/in/someone"
    )
    assert build.link_text("https://dsmorgan.com") == "dsmorgan.com"
    assert build.href("https://x.test/a#b%20c") == r"https://x.test/a\#b\%20c"


# The file


def test_date_filters():
    assert cv_years("2024-06", "") == "2024–"
    assert cv_years("2024-06", "", present="present") == "2024–present"
    assert cv_years("2021-08", "2024-06") == "2021–2024"
    assert cv_years("2026", "2026-08") == "2026"
    assert cv_months("2021-08", "2024-06") == "Aug 2021 – Jun 2024"
    assert cv_months("2024-06", "") == "Jun 2024 – present"
    assert cv_month("2026-08") == "Aug 2026"
    assert cv_month("2026") == "2026"
    jobs = [
        {"organization": "A", "title": "2"},
        {"organization": "A", "title": "1"},
        {"organization": "B", "title": "3"},
    ]
    assert [(e["organization"], len(e["roles"])) for e in cv_employers(jobs)] == [
        ("A", 2),
        ("B", 1),
    ]


def test_cv_file_is_complete_and_checks_catch_mistakes(cv):
    assert check(cv) == []
    broken = {
        "name": "A",
        "headline": "B",
        "summary": "C",
        "email": "a@example.com",
        "experience": [{"start": "June 2024", "title": "T", "organization": "O"}],
        "education": [
            {"start": "2017", "degree": "D", "institution": "I", "end": "2021-13"}
        ],
        "skills": {"label": "Data", "value": "SQL"},
    }
    assert check(broken) == [
        "[[experience]] number 1 has no bullets",
        '[[experience]] number 1: start "June 2024" is not "YYYY" or "YYYY-MM"',
        '[[education]] number 1: end "2021-13" is not "YYYY" or "YYYY-MM"',
        "skills must be a list of [[skills]] tables",
    ]
