"""The design: the plain page. White (or the visitor's own dark mode), black
text, one system typeface, signal red as the only colour, a 760px column and
thin rules; a light/dark switch, no background image, no web fonts, no animation. Plus
the keyboard layer, CSP-safe markup and the home page copy. The CV page's own
content is tested in tests/test_cv_page.py; here it only has to wear the same
layout."""

import re
from datetime import date
from pathlib import Path

import pytest

from app.extension import db
from app.models import PortfolioEntry
from app.pages import PAGES
from tests.markup import parse
from tests.test_catalog import entry_data, login, token

STATIC = Path(__file__).parent.parent / "app" / "static"
TEMPLATES = Path(__file__).parent.parent / "app" / "templates"
PUBLIC = ["/", "/work", "/cv", "/contact", "/studies", "/cv/requested", "/no-such-page"]
ADMIN = [
    "/admin",
    "/admin/entries/new",
    "/admin/entries/1/edit",
    "/admin/entries/1/delete",
]
HINTS = "j k move · ↵ open · / search · esc"
KIT = ["css/tokens.css", "css/kit.css", "js/keys.js"]
SHEETS = ["/static/css/tokens.css", "/static/css/kit.css", "/static/css/site.css"]
SITE_SHEETS = ["site.css", "cv.css"]
MATHS = "https://maths.dsmorgan.com"


def page(client, path):
    response = client.get(path)
    assert response.status_code == (404 if path == "/no-such-page" else 200)
    return response.get_data(as_text=True)


def admin_pages(client, app):
    with app.app_context():
        db.session.add(
            PortfolioEntry(
                title="An entry",
                entry_type="paper",
                link="https://example.com/a",
                published=True,
            )
        )
        db.session.commit()
    pages = [client.get("/admin/login").get_data(as_text=True)]
    login(client)
    for path in ADMIN:
        response = client.get(path)
        assert response.status_code == 200
        pages.append(response.get_data(as_text=True))
    return pages


def bare(url):
    return url.split("?")[0]


def head_assets(doc):
    """Scripts and stylesheets in <head>, in document order, without ?v= hashes."""
    assets = []
    for element in doc.find("head").iter():
        if element.tag == "script":
            assets.append(bare(element.attrs["src"]))
        elif element.tag == "link" and element.attrs.get("rel") == "stylesheet":
            assets.append(bare(element.attrs["href"]))
    return assets


def elements(element):
    return [child for child in element.children if not isinstance(child, str)]


def words(element):
    return " ".join(element.text().split())


def has_class(element, name):
    return name in element.attrs.get("class", "").split()


def stylesheet(name):
    """A stylesheet's text with its comments removed."""
    return re.sub(
        r"/\*.*?\*/", "", (STATIC / "css" / name).read_text(), flags=re.DOTALL
    )


def css_rules(css):
    """(selector, declarations) for every rule, including those inside @media blocks."""
    return [
        (" ".join(selector.split()), body)
        for selector, body in re.findall(r"([^{}]+)\{([^{}]*)\}", css)
    ]


def media_block(css, query):
    """The text inside one @media block."""
    start = css.index(f"@media {query} {{") + len(f"@media {query} {{")
    depth, end = 1, start
    while depth:
        depth += {"{": 1, "}": -1}.get(css[end], 0)
        end += 1
    return css[start : end - 1]


def declarations(css, selector):
    """Everything some CSS declares for one exact selector, in any block."""
    return "".join(body for found, body in css_rules(css) if found == selector)


def assert_csp_safe(html):
    """script-src and style-src are 'self' only: no inline code of any kind."""
    for element in parse(html).iter():
        assert element.tag != "style", "inline <style> block"
        assert "style" not in element.attrs, f"style= on <{element.tag}>"
        assert not [name for name in element.attrs if name.startswith("on")]
        if element.tag == "script":
            assert element.attrs.get("src"), "inline <script>"
            assert not element.text().strip()


# The document


@pytest.mark.parametrize("path", PUBLIC + ["/admin/login"])
def test_head_loads_the_kit_then_the_site(client, path):
    doc = parse(page(client, path))
    assets = head_assets(doc)
    assert assets[:3] == SHEETS
    # Light only: one white browser bar, and no theme script.
    head = doc.find("head")
    colours = [meta.attrs for meta in head.find_all("meta", name="theme-color")]
    assert colours == [{"name": "theme-color", "content": "#ffffff"}]
    assert head.find("meta", name="color-scheme").attrs["content"] == "light"
    assert "/static/js/theme.js" not in assets


@pytest.mark.parametrize("path", PUBLIC)
def test_no_dark_mode(client, path):
    """Light only: no switch, no theme script, no dark palette."""
    html = page(client, path)
    doc = parse(html)
    assert "data-theme" not in doc.find("html").attrs
    assert doc.find("button", class_="theme-switch") is None
    assert "theme.js" not in html
    assert client.get("/static/js/theme.js").status_code == 404


def test_kit_files_are_served_and_name_their_mirror(client):
    for name in KIT:
        response = client.get(f"/static/{name}")
        assert response.status_code == 200
        text = " ".join(response.get_data(as_text=True).split())
        assert "keep the two copies identical" in text
        response.close()
    keys = (STATIC / "js" / "keys.js").read_text()
    assert "localStorage" not in keys and "data-theme" not in keys
    tokens = (STATIC / "css" / "tokens.css").read_text()
    assert "prefers-color-scheme" not in tokens and "data-theme" not in tokens
    assert "color-scheme: light;" in tokens
    assert "@font-face" not in tokens


def test_site_styles_use_the_kit_palette():
    """tokens.css owns the palette and the type: the site sheets only use them."""
    for sheet in SITE_SHEETS:
        css = stylesheet(sheet)
        assert not re.search(
            r"--(page|fg|dim|mute|accent|rule|tint|hl|font-\w+)\s*:", css
        )
        assert "@font-face" not in css
        assert "url(" not in css, "no background images"
        assert "data-theme" not in css
        assert "@view-transition" not in css
        # Nothing moves except the Currently building banners.
        moving = re.findall(r"([^{}]+)\{[^}]*(?:transition|animation):(?! none)", css)
        banner = (".consultancy", ".product", ".banner-go", ".tm-", ".typed")
        for selector in moving:
            assert any(part in selector for part in banner), selector
        # No pills, except the one button shared by the two banners.
        pills = re.findall(r"([^{}]+)\{[^}]*border-radius: 999", css)
        assert [s.strip() for s in pills] in ([], [".banner-go"]), "no pills"


def test_favicon_is_a_red_dot_on_white(client):
    svg = client.get("/static/favicon.svg").get_data(as_text=True)
    assert 'fill="#ffffff"' in svg
    assert re.search(r'<circle [^>]*fill="#c93a12"', svg)
    assert "<style" not in svg and "<script" not in svg


def test_running_head_mark_is_the_red_dot(client):
    who = parse(page(client, "/")).find("a", class_="who")
    mark = elements(who)[0]
    assert mark.attrs == {"class": "site-mark", "aria-hidden": "true"}
    assert words(who) == "Drew Schaffner"


@pytest.mark.parametrize("path", PUBLIC)
def test_footer_has_the_name_email_and_links(client, path):
    footer = parse(page(client, path)).find("footer", class_="site-foot")
    assert footer.find("a", class_="foot-name").text() == "Drew Schaffner"
    links = {a.text(): a.attrs["href"] for a in footer.find_all("a")}
    assert links["drew@dsmorgan.com"] == "mailto:drew@dsmorgan.com"
    assert bare(links["Work"]) == "/#work"
    assert links["Maths"] == MATHS
    assert bare(links["CV"]) == "/cv"
    assert bare(links["Contact"]) == "/contact"
    assert links["NerdyPros"] == "https://nerdypros.com"
    assert links["tabmux"] == "https://tabmux.sh"
    assert {"GitHub", "LinkedIn"} <= set(links)


@pytest.mark.parametrize("path", PUBLIC)
def test_no_den_sheet_or_photograph(client, path):
    html = page(client, path)
    doc = parse(html)
    # The only pictures are logos: Northwest's beside the degree and
    # CoreGroup's in its banner, both on the home page.
    logos = [img.attrs.get("class") for img in doc.find_all("img")]
    assert logos in ([], ["nw-logo", "cg-mark"])
    for name in ("den", "den-grain", "sheet", "on-paper", "glance", "colophon"):
        assert doc.find(class_=name) is None, name
    for old in ("den-1800", "den-1000", "Brett Aukburg", "Pexels", "EB Garamond"):
        assert old not in html


def test_den_and_font_files_are_gone(client):
    for path in (
        "/static/img/den-1800.jpg",
        "/static/img/den-1000.jpg",
        "/static/img/den-LICENSE.txt",
        "/static/fonts/eb-garamond-latin.woff2",
        "/static/fonts/jetbrains-mono-latin.woff2",
        "/static/css/base.css",
        "/static/css/components.css",
        "/static/css/pages.css",
    ):
        assert client.get(path).status_code == 404, path
    assert not (STATIC / "img").exists()
    assert not (STATIC / "fonts").exists()


# The keyboard layer and the admin


@pytest.mark.parametrize("path", PUBLIC)
def test_keybar_on_public_pages(client, path):
    doc = parse(page(client, path))
    bar = doc.find("div", id="keybar")
    assert bar.attrs["class"] == "keybar"
    assert "hidden" in bar.attrs
    assert bar.find("span", class_="keybar-mode").text() == "NORMAL"
    assert bar.find("span", class_="keybar-file").text()
    assert bar.find("span", data_keybar_pos=True) is not None
    assert bar.find("span", class_="keybar-hints").text() == HINTS
    scripts = {bare(s.attrs["src"]): s for s in doc.find_all("script")}
    assert "defer" in scripts["/static/js/keys.js"].attrs


def test_admin_is_plain(client, app):
    for html in admin_pages(client, app):
        doc = parse(html)
        assert doc.find(id="keybar") is None
        assert doc.find(data_key_item=True) is None
        assert head_assets(doc) == SHEETS
        assert doc.find("span", class_="site-mark") is not None
        assert doc.find("span", class_="masthead-label").text() == "Admin"
        assert_csp_safe(html)


@pytest.mark.parametrize("path", PUBLIC)
def test_public_pages_need_no_inline_code(client, path):
    assert_csp_safe(page(client, path))


def test_cv_form_turnstile_is_light(client, app):
    app.config.update(TURNSTILE_SITE_KEY="site-key", TURNSTILE_SECRET_KEY="secret")
    cv = client.get("/cv")
    html = cv.get_data(as_text=True)
    assert_csp_safe(html)
    doc = parse(html)
    widget = doc.find("div", class_="cf-turnstile")
    assert widget.attrs["data-theme"] == "light"
    assert doc.find("form", class_="request-form").find(class_="cf-turnstile")
    scripts = [bare(s.attrs["src"]) for s in doc.find_all("script")]
    assert "https://challenges.cloudflare.com/turnstile/v0/api.js" in scripts
    assert "/static/js/turnstile-theme.js" not in scripts
    invalid = client.post("/cv", data={"csrf_token": token(cv), "email": "nope"})
    assert invalid.status_code == 400
    assert_csp_safe(invalid.get_data(as_text=True))


def test_content_security_policy_is_self_only(client):
    policy = client.get("/").headers["Content-Security-Policy"]
    directives = dict(part.split(" ", 1) for part in policy.split("; "))
    assert directives["script-src"] == "'self' https://challenges.cloudflare.com"
    assert directives["style-src"] == "'self'"
    assert "unsafe-inline" not in policy


# Earlier designs are gone


@pytest.mark.parametrize("path", PUBLIC)
def test_no_sky_shelf_or_lamp(client, path):
    html = page(client, path)
    doc = parse(html)
    assert doc.find("canvas") is None
    for element in doc.iter():
        assert not [name for name in element.attrs if name.startswith("data-sky")]
        assert "data-shelf" not in element.attrs
        for name in ("shelf", "spine", "lamp", "bookcase", "plank", "mark"):
            assert not has_class(element, name), name
    for old in ("sky.js", "shelf.js", "library.css", "stars-6", "run the night"):
        assert old not in html
    text = doc.find("body").text().lower()
    for giveaway in ("dusk", "twinkl", "the stars", "choose a volume"):
        assert giveaway not in text


def test_old_files_are_not_served(client):
    for path in (
        "/static/js/sky.js",
        "/static/data/stars-6.json",
        "/static/css/library.css",
        "/static/js/shelf.js",
        "/static/js/turnstile-theme.js",
        "/static/css/terminal.css",
        "/static/paper-grain.svg",
    ):
        assert client.get(path).status_code == 404, path
    assert not (STATIC / "data").exists()


def test_old_class_names_are_gone(client):
    for path in PUBLIC:
        html = page(client, path)
        for old in ("study-art", "catalog-card", "ledger", "ribbon", "page-turn"):
            assert old not in html


# The home page


def test_hero(client):
    hero = parse(page(client, "/")).find("section", class_="hero")
    assert hero.find("h1").text() == "Drew Schaffner"
    role = hero.find("p", class_="role")
    logo = role.find("img", class_="nw-logo")
    assert logo.attrs["src"].startswith("/static/brand/northwest-horizontal.png")
    assert logo.attrs["alt"] == "Northwest Missouri State University"
    assert words(role) == "Master’s in mathematics, 4.00 GPA"
    assert words(hero.find("p", class_="what")) == (
        "I build software, data pipelines and integrations for mortgage lenders, "
        "credit unions and local businesses, and fit them into the tools their "
        "staff already use."
    )
    assert words(hero.find("p", class_="seek")) == (
        "Open to forward deployed engineering, full stack and data science roles, "
        "remote or in the Midwest."
    )
    links = hero.find("p", class_="links").find_all("a")
    assert [(a.text(), bare(a.attrs["href"])) for a in links] == [
        ("drew@dsmorgan.com", "mailto:drew@dsmorgan.com"),
        ("GitHub", "https://github.com/dsmorgancodes"),
        ("LinkedIn", "https://www.linkedin.com/in/drew-schaffner-00990b224/"),
    ]


def test_nerdy_pros_banner(client):
    """One banner to the consultancy, dressed as nerdypros.com, in place of a
    row of figures."""
    doc = parse(page(client, "/"))
    assert doc.find("ul", class_="facts") is None
    banner = doc.find("a", class_="consultancy")
    assert banner.attrs["href"] == "https://nerdypros.com"
    assert words(banner) == (
        "NerdyPros Forward deployed engineering services nerdypros.com →"
    )
    mark = banner.find("svg", class_="np-mark")
    assert mark.attrs["aria-hidden"] == "true"
    css = stylesheet("site.css")
    rules = declarations(css, ".consultancy")
    assert "background: var(--np-charcoal)" in rules
    assert "--np-orange: #ff3300" in rules
    assert "--go-bg: var(--np-orange)" in rules


def test_tabmux_banner(client):
    """Under NerdyPros, one banner to tabmux, dressed as tabmux.sh."""
    doc = parse(page(client, "/"))
    banner = doc.find("a", class_="product")
    assert banner.attrs["href"] == "https://tabmux.sh"
    assert words(banner) == (
        "tabmux A Mac app I built: numbered windows and even splits tabmux.sh →"
    )
    assert banner.find("svg", class_="tm-mark").attrs["aria-hidden"] == "true"
    html = page(client, "/")
    assert html.index('class="consultancy"') < html.index('class="product"')
    css = stylesheet("site.css")
    assert "--go-bg: #c93a12" in declarations(css, ".product")
    section = doc.find("section", id="building")
    assert section.find("h2").text() == "Currently building"
    assert [a.attrs["href"] for a in section.find_all("a")] == [
        "https://nerdypros.com",
        "https://tabmux.sh",
        "https://coregroup.app",
    ]
    coregroup = section.find("a", class_="cg")
    assert words(coregroup) == (
        "CoreGroup A networking app for professionals, built in TypeScript "
        "coregroup.app →"
    )
    mark = coregroup.find("img", class_="cg-mark")
    assert mark.attrs["src"].startswith("/static/brand/coregroup-mark.png")
    assert mark.attrs["alt"] == ""
    # The two buttons are the same element, styled once, at one fixed width.
    assert "width: 168px" in declarations(css, ".banner-go")
    buttons = parse(html).find_all("span", class_="banner-go")
    assert len(buttons) == 3
    assert "transition" in declarations(css, ".banner-go")


def test_four_case_studies(client):
    work = parse(page(client, "/")).find("section", id="work")
    assert work.find("h2").text() == "Selected work"
    studies = work.find_all("article", class_="case")
    assert all("data-key-item" in article.attrs for article in studies)
    # No dates: "since 2024" made the work look old.
    assert [
        (a.attrs["id"], words(a.find("p", class_="where")), a.find("h3").text())
        for a in studies
    ] == [
        (
            "w-conditions",
            "Home Mortgage Specialists",
            "Loan conditions for AI agents, without the borrower",
        ),
        (
            "w-rebuild",
            "Home Mortgage Specialists",
            "Migrating from .NET to Flask/HTMX",
        ),
        (
            "w-tabmux",
            "tabmux.sh",
            "tabmux: numbered windows and even splits for the Mac",
        ),
        (
            "w-migrations",
            "NerdyPros",
            "Moving lenders from one loan system to another",
        ),
    ]
    labels = [[dt.text() for dt in a.find("dl").find_all("dt")] for a in studies]
    assert labels == [["Problem", "Built", "Result", "Stack"]] * 4
    stacks = [a.find("dd", class_="stack").text() for a in studies]
    assert stacks == [
        "Python · MCP · PostgreSQL",
        "Flask · HTMX · PostgreSQL · Cloud Run · Metabase",
        "Swift · Stripe · Sparkle · Cloudflare",
        "Python · SQL · MISMO 3.4 XML · LendingPad",
    ]
    assert "nearly 100% of the data that could be exported and read" in words(
        studies[3]
    )
    # The papers are unpublished on the maths site, so nothing links to them.
    home = page(client, "/")
    for gone in ("HMDA", "mortgage-denials", "harmony-amid-chaos"):
        assert gone not in home


def test_each_case_study_opens_how_it_works(client):
    """A button opens a pop-up (the browser's popover, no script) with three
    steps, the middle one in the accent, and one line underneath."""
    html = page(client, "/")
    assert_csp_safe(html)
    for article in parse(html).find("section", id="work").find_all("article"):
        button = article.find("button", class_="how")
        assert words(button) == "How it works+"
        target = button.attrs["popovertarget"]
        pop = article.find("div", class_="how-pop")
        assert pop.attrs["id"] == target and "popover" in pop.attrs
        assert pop.find("h4").text() == article.find("h3").text()
        close = pop.find("button", class_="how-close")
        assert close.attrs["popovertarget"] == target
        assert close.attrs["popovertargetaction"] == "hide"
        steps = pop.find("ol", class_="flow").find_all("li")
        assert len(steps) == 3
        assert [step.attrs.get("class") for step in steps] == [None, "hot", None]
        assert pop.find("p", class_="flow-note")
    # The old inline drawings are gone from the page.
    assert "<figure" not in html and "diagram" not in html


def test_also_and_research(client):
    doc = parse(page(client, "/"))
    also = doc.find("section", id="also")
    assert also.find("h2").text() == "Also"
    items = also.find_all("li")
    assert all("data-key-item" in li.attrs for li in items)
    assert [
        (li.find("b").text(), li.find("span", class_="stack").text()) for li in items
    ] == [
        ("An API for our partners’ data", "Flask · Cloudflare"),
        ("Who opened which file", "LendingPad · Dropbox · Box"),
        ("Finishing a client’s half-built app", "TypeScript · Stripe"),
    ]
    assert "CoreGroup" in words(items[2])

    # Selected work and Also finish the page; Maths and the CV are in the menu.
    sections = [
        s.attrs["id"] for s in doc.find("main").find_all("section", class_="sec")
    ]
    assert sections == ["building", "work", "also"]


@pytest.mark.parametrize("path", PUBLIC)
def test_navigation(client, path):
    nav = parse(page(client, path)).find("nav", class_="site-nav")
    assert [(a.text(), a.attrs["href"]) for a in nav.find_all("a")] == [
        ("Work", "/#work"),
        ("Maths", MATHS),
        ("CV", "/cv"),
        ("Contact", "/contact"),
    ]


# The other pages


def test_research_page_lists_published_entries_only(client, app):
    with app.app_context():
        db.session.add_all(
            [
                PortfolioEntry(
                    title="Who Gets the Loan?",
                    entry_type="paper",
                    written_date=date(2026, 7, 23),
                    link=f"{MATHS}/projects/mortgage-denials",
                    explorer_url=f"{MATHS}/projects/mortgage-denials/explore",
                    summary="Denial gaps in the 2025 HMDA data.",
                    published=True,
                ),
                PortfolioEntry(
                    title="Euler's Identity",
                    entry_type="proof",
                    written_date=date(2026, 5, 20),
                    link=f"{MATHS}/graduate-proofs/euler-identity",
                    version_control_url="https://github.com/example/proofs",
                    published=True,
                ),
                PortfolioEntry(
                    title="A private draft",
                    entry_type="project",
                    link="https://example.com/draft",
                    published=False,
                ),
            ]
        )
        db.session.commit()
    html = page(client, "/work")
    assert "A private draft" not in html
    doc = parse(html)
    assert doc.find("h1").text() == "Research"
    entries = doc.find("ul", class_="research-list").find_all("li", class_="entry")
    assert all("data-key-item" in li.attrs for li in entries)
    assert [li.find("h3").text() for li in entries] == [
        "Who Gets the Loan?",
        "Euler's Identity",
    ]
    loan, euler = entries
    assert (
        loan.find("h3").find("a").attrs["href"] == f"{MATHS}/projects/mortgage-denials"
    )
    assert words(loan.find("p", class_="m")) == "Paper · 23 July 2026"
    assert loan.find("time").attrs["datetime"] == "2026-07-23"
    assert loan.find("p", class_="summary").text() == (
        "Denial gaps in the 2025 HMDA data."
    )
    assert [a.text() for a in loan.find("p", class_="go").find_all("a")] == [
        "Read the paper",
        "Open explorer",
    ]
    assert euler.find("p", class_="summary") is None
    assert [
        (a.text(), a.attrs["href"]) for a in euler.find("p", class_="go").find_all("a")
    ] == [
        ("Read the proof", f"{MATHS}/graduate-proofs/euler-identity"),
        ("Version control", "https://github.com/example/proofs"),
    ]


def test_research_page_empty_state(client):
    doc = parse(page(client, "/work"))
    assert doc.find("ul", class_="research-list") is None
    assert doc.find("p", class_="empty").text() == (
        "Papers, projects and proofs are coming soon."
    )


def test_studies_is_a_plain_definition_list(client):
    doc = parse(page(client, "/studies"))
    disciplines = doc.find("dl", class_="disciplines")
    names = [dt.text() for dt in disciplines.find_all("dt")]
    assert len(names) == 8
    assert names[0] == "Artificial intelligence"
    assert names[-1] == "Abstract algebra"
    assert len(disciplines.find_all("dd")) == 8
    assert doc.find("main").find("svg") is None
    links = {a.attrs["href"] for a in doc.find("main").find_all("a")}
    assert {f"{MATHS}/notes", f"{MATHS}/graduate-proofs"} <= links


def test_contact_page(client):
    doc = parse(page(client, "/contact"))
    addresses = doc.find("dl", class_="addresses")
    links = {
        dt.text(): dd.find("a").attrs["href"]
        for dt, dd in zip(addresses.find_all("dt"), addresses.find_all("dd"))
    }
    assert links == {
        "Email": "mailto:drew@dsmorgan.com",
        "GitHub": "https://github.com/dsmorgancodes",
        "LinkedIn": "https://www.linkedin.com/in/drew-schaffner-00990b224/",
        "X": "https://x.com/DSMorgan_",
        "Link Hub": "https://links.dsmorgan.com",
    }
    lede = doc.find("header", class_="page-head").find("p", class_="lede")
    assert [bare(a.attrs["href"]) for a in lede.find_all("a")] == ["/cv"]


def test_form_errors_are_tied_to_their_fields(client):
    """The field macro, as the admin uses it (the CV form uses the same macro)."""
    login(client)
    csrf = token(client.get("/admin/entries/new"))
    response = client.post(
        "/admin/entries/new", data=entry_data(csrf, title=" ", link="nope")
    )
    assert response.status_code == 200
    doc = parse(response.get_data(as_text=True))
    title = doc.find("input", id="title")
    assert title.attrs["aria-invalid"] == "true"
    assert title.attrs["aria-describedby"] == "title-error"
    assert has_class(title.parent, "has-error")
    error = doc.find(id="title-error")
    assert error.attrs["role"] == "alert"
    assert error.attrs["class"] == "field-error"
    assert doc.find(id="link-error") is not None
    assert doc.find("select", id="entry_type").parent.attrs["class"] == "select"
    explorer = doc.find("input", id="explorer_url")
    assert explorer.attrs["aria-invalid"] == "false"
    assert "aria-describedby" not in explorer.attrs


@pytest.mark.parametrize("entry", PAGES, ids=lambda entry: entry.endpoint)
def test_titles_and_descriptions_come_from_the_registry(client, entry):
    path = "/" if entry.endpoint == "index" else f"/{entry.endpoint}"
    doc = parse(page(client, path))
    assert doc.find("title").text() == entry.document_title
    assert doc.find("meta", name="description").attrs["content"] == entry.description
    assert doc.find("meta", property="og:title").attrs["content"] == entry.title


def test_registry_positions_the_site(client):
    titles = {entry.endpoint: entry.document_title for entry in PAGES}
    assert titles == {
        "index": "Drew Schaffner",
        "work": "Research | Drew Schaffner",
        "cv": "CV | Drew Schaffner",
        "studies": "Areas of study | Drew Schaffner",
        "contact": "Contact | Drew Schaffner",
    }
    for entry in PAGES:
        if entry.endpoint in ("index", "contact"):
            assert "forward deployed engineer" in entry.description
    cv = next(entry for entry in PAGES if entry.endpoint == "cv")
    assert "PDF" not in cv.description
    assert "sent on request" not in cv.description
    sitemap = client.get("/sitemap.xml").get_data(as_text=True)
    for path in ("/", "/work", "/cv", "/studies", "/contact"):
        assert f"<loc>https://dsmorgan.com{path}</loc>" in sitemap
