import re
from datetime import date

import pytest
from sqlalchemy.exc import SQLAlchemyError

from app.extension import db
from app.models import PortfolioEntry
from tests.markup import parse


def token(response):
    return re.search(
        r'name="csrf_token"[^>]*value="([^"]+)"', response.get_data(as_text=True)
    ).group(1)


def login(client):
    csrf = token(client.get("/admin/login"))
    response = client.post(
        "/admin/login",
        data={
            "csrf_token": csrf,
            "username": "admin",
            "password": "test-only-password",
        },
    )
    assert response.status_code == 302


def entry_data(csrf, **overrides):
    data = {
        "csrf_token": csrf,
        "title": "A paper",
        "entry_type": "paper",
        "written_date": "2025-04-12",
        "link": "https://example.com/paper",
        "version_control_url": "",
        "explorer_url": "",
    }
    data.update(overrides)
    return data


@pytest.mark.parametrize("entry_type", ["paper", "project", "proof"])
def test_catalog_lifecycle(client, app, entry_type):
    login(client)
    csrf = token(client.get("/admin/entries/new"))
    assert (
        client.post(
            "/admin/entries/new", data=entry_data(csrf, entry_type=entry_type)
        ).status_code
        == 302
    )
    assert b"A paper" not in client.get("/work").data
    assert b"Draft" in client.get("/admin").data
    with app.app_context():
        entry = db.session.execute(db.select(PortfolioEntry)).scalar_one()
        entry_id = entry.id
        assert entry.written_date == date(2025, 4, 12)
        assert entry.version_control_url is None
        assert entry.explorer_url is None
        assert entry.entry_type == entry_type

    path = f"/admin/entries/{entry_id}/edit"
    csrf = token(client.get(path))
    assert (
        client.post(
            path,
            data=entry_data(
                csrf,
                entry_type=entry_type,
                published="y",
                version_control_url="https://github.com/example/paper",
                explorer_url="  https://example.com/explorer  ",
                summary="  A short abstract.  ",
            ),
        ).status_code
        == 302
    )
    work = client.get("/work").data
    assert b"A paper" in work
    assert b'href="https://github.com/example/paper">Version control</a>' in work
    assert b'href="https://example.com/explorer">Open explorer</a>' in work
    assert (
        f'href="https://example.com/paper">Read the {entry_type}</a>'.encode() in work
    )
    assert (
        f'<span class="kind">{entry_type.capitalize()}</span> · '
        '<time datetime="2025-04-12">12 April 2025</time>'
    ).encode() in work
    assert b"Open explorer" in client.get("/admin").data
    assert b'value="https://example.com/explorer"' in client.get(path).data
    assert b'<p class="summary">A short abstract.</p>' in work

    csrf = token(client.get(path))
    assert (
        client.post(
            path,
            data=entry_data(
                csrf, entry_type=entry_type, title="Updated paper", written_date=""
            ),
        ).status_code
        == 302
    )
    assert b"Updated paper" in client.get("/admin").data
    assert b"Updated paper" not in client.get("/work").data
    with app.app_context():
        assert db.session.get(PortfolioEntry, entry_id).explorer_url is None

    path = f"/admin/entries/{entry_id}/delete"
    page = client.get(path)
    assert b"Delete entry?" in page.data
    with app.app_context():
        assert db.session.get(PortfolioEntry, entry_id) is not None
    assert client.post(path, data={"csrf_token": token(page)}).status_code == 302
    assert b"No entries yet" in client.get("/admin").data


@pytest.mark.parametrize(
    "path",
    [
        "/admin",
        "/admin/entries/new",
        "/admin/entries/1/edit",
        "/admin/entries/1/delete",
    ],
)
def test_requires_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert "/admin/login" in response.headers["Location"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"title": " "},
        {"title": "x" * 201},
        {"entry_type": "other"},
        {"written_date": "not-a-date"},
        {"link": "javascript:alert(1)"},
        {"link": "ftp://example.com/paper"},
        {"version_control_url": "javascript:alert(1)"},
        {"explorer_url": "javascript:alert(1)"},
        {"explorer_url": "ftp://example.com/explorer"},
        {"explorer_url": "not-a-url"},
    ],
)
def test_invalid_entries_are_not_saved(client, app, overrides):
    login(client)
    csrf = token(client.get("/admin/entries/new"))
    response = client.post("/admin/entries/new", data=entry_data(csrf, **overrides))
    assert response.status_code == 200
    assert b'role="alert"' in response.data
    with app.app_context():
        assert db.session.execute(db.select(PortfolioEntry)).first() is None


def test_csrf_and_logout(client, app):
    login(client)
    assert client.post("/admin/entries/new", data=entry_data("")).status_code == 400
    assert client.post("/admin/logout").status_code == 400
    assert client.get("/admin/logout").status_code == 405
    csrf = token(client.get("/admin"))
    assert client.post("/admin/logout", data={"csrf_token": csrf}).status_code == 302
    assert client.get("/admin").status_code == 302


def test_missing_entries(client):
    login(client)
    assert client.get("/admin/entries/999/edit").status_code == 404
    assert client.get("/admin/entries/999/delete").status_code == 404


def test_failed_write_is_reported(client, app, monkeypatch):
    login(client)
    csrf = token(client.get("/admin/entries/new"))

    def fail_commit():
        raise SQLAlchemyError("simulated database failure")

    monkeypatch.setattr(db.session, "commit", fail_commit)
    response = client.post("/admin/entries/new", data=entry_data(csrf))
    assert response.status_code == 503
    assert b"could not save your change" in response.data
    with app.app_context():
        assert db.session.execute(db.select(PortfolioEntry)).first() is None


PUBLIC_PAGES = ["/", "/work", "/cv", "/contact", "/studies"]


def test_index_links_and_assets(client):
    response = client.get("/")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    for path in ("/#work", "https://maths.dsmorgan.com", "/cv", "/contact"):
        assert f'href="{path}"' in html
    assert 'href="#main"' in html
    assert 'class="site-nav" aria-label="Main navigation"' in html
    assert 'rel="canonical" href="https://dsmorgan.com/"' in html
    assert 'rel="icon" href="/static/favicon.svg?v=' in html
    assert "/admin" not in html
    for sheet in ("tokens", "kit", "site"):
        assert f"/static/css/{sheet}.css" in html
        assert client.get(f"/static/css/{sheet}.css").status_code == 200
    assert client.get("/static/favicon.svg").status_code == 200
    assert client.get("/favicon.ico").status_code == 301
    css = client.get("/static/css/site.css").get_data(as_text=True)
    assert "cursor: url(" not in css
    # No web fonts and no animation: the system typeface, and pages simply load.
    # Only the Currently building banners move (see test_design).
    for gone in ("@font-face", "@view-transition"):
        assert gone not in css
    for font_file in ("eb-garamond-latin", "eb-garamond-italic-latin"):
        assert client.get(f"/static/fonts/{font_file}.woff2").status_code == 404


@pytest.mark.parametrize(
    "path, current",
    [
        ("/", '<a class="who" href="/" aria-current="page">'),
        ("/cv", '<a href="/cv" aria-current="page">CV</a>'),
        ("/contact", '<a href="/contact" aria-current="page">Contact</a>'),
    ],
)
def test_pages_have_current_navigation(client, path, current):
    html = client.get(path).get_data(as_text=True)
    assert current in html
    assert html.count('aria-current="page"') == 1
    assert '<meta property="og:title"' in html
    assert 'class="folio"' not in html
    assert 'class="page-turn"' not in html


def test_page_content(client):
    assert b"Topology" in client.get("/studies").data
    assert b"Papers, projects and proofs are coming soon." in client.get("/work").data
    assert b'href="mailto:drew@dsmorgan.com"' in client.get("/contact").data
    cv = client.get("/cv").get_data(as_text=True)
    assert "Northwest Missouri State University" in cv
    assert 'id="request"' in cv
    assert "challenges.cloudflare.com" not in cv


def test_missing_page_404(client):
    response = client.get("/no-such-volume")
    assert response.status_code == 404
    assert b'<h1 id="page-heading">Page not found</h1>' in response.data
    assert b"<title>Page not found | Drew Schaffner</title>" in response.data
    assert b'name="robots" content="noindex"' in response.data


def test_public_catalog_order_and_escaping(client, app):
    with app.app_context():
        db.session.add_all(
            [
                PortfolioEntry(
                    title="Earlier work",
                    entry_type="paper",
                    link="https://example.com/a",
                    written_date=date(2020, 1, 1),
                    published=True,
                ),
                PortfolioEntry(
                    title="<script>Latest work</script>",
                    entry_type="project",
                    link="https://example.com/b",
                    written_date=date(2025, 1, 1),
                    published=True,
                ),
                PortfolioEntry(
                    title="Undated work",
                    entry_type="paper",
                    link="https://example.com/c",
                    published=True,
                ),
                PortfolioEntry(
                    title="Hidden draft",
                    entry_type="paper",
                    link="https://example.com/d",
                    published=False,
                ),
                PortfolioEntry(
                    title="A linked proof",
                    entry_type="proof",
                    link="https://maths.dsmorgan.com/graduate-proofs",
                    published=True,
                ),
            ]
        )
        db.session.commit()
    html = client.get("/work").get_data(as_text=True)
    assert (
        html.index("Latest work")
        < html.index("Earlier work")
        < html.index("Undated work")
    )
    assert "&lt;script&gt;Latest work&lt;/script&gt;" in html
    assert "<script>Latest work</script>" not in html
    assert "Hidden draft" not in html
    assert 'datetime="2025-01-01"' in html
    # Each entry's first line gives its type, then its date when there is one.
    # Undated entries come last, newest first.
    entries = parse(html).find("ul", class_="research-list").find_all("li")
    margins = [li.find("p", class_="m") for li in entries]
    assert [m.find("span", class_="kind").text() for m in margins] == [
        "Project",
        "Paper",
        "Proof",
        "Paper",
    ]
    assert [m.find("time").text() if m.find("time") else None for m in margins] == [
        "1 January 2025",
        "1 January 2020",
        None,
        None,
    ]
    assert all("data-key-item" in li.attrs for li in entries)
