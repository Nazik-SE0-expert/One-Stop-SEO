import os
import sys
import tempfile
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

_tmp = tempfile.mkdtemp()
# TEST_DATABASE_URL runs the whole suite on another database (e.g. a PostgreSQL test database: it is emptied first).
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
if os.environ.get("TEST_DATABASE_URL"):
    from sqlalchemy import MetaData, create_engine
    _e = create_engine(os.environ["TEST_DATABASE_URL"])
    _m = MetaData()
    _m.reflect(_e)
    _m.drop_all(_e)
    _e.dispose()
os.environ["LLM_PROVIDER"] = "none"
os.environ["DATAFORSEO_LOGIN"] = ""
os.environ["CRAWL_DELAY_SECONDS"] = "0"
os.environ["SMTP_HOST"] = ""
os.environ["MONITOR_SCHEDULER_ENABLED"] = "false"
os.environ["RESUME_INTERRUPTED_JOBS"] = "false"  # tests resume explicitly
os.environ["ALLOW_PRIVATE_CRAWL"] = "true"  # the test site runs on localhost
os.environ["CRAWL_RENDER_JS"] = "false"  # tests that need a browser switch it on themselves
os.environ["KEYWORD_EMBEDDINGS"] = "false"  # deterministic lexical clustering; no model download in tests
os.environ["CEO_DATABASE_URL"] = f"sqlite:///{_tmp}/ceo_test.db"  # the AI CEO's own database, separate from the platform
os.environ["CEO_WORKER_EMBEDDED"] = "false"  # tests run CEO jobs explicitly
os.environ["CEO_AI_REVIEW"] = "false"
os.environ["CEO_PLATFORM_READ_URL"] = ""  # read the test platform database, never a URL from the developer's .env
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

GOOD_BODY = " ".join(["Useful content about plumbing services and repairs."] * 40)

# A small test website with KNOWN, deliberately seeded issues (report Section 6.3).
SEEDED_SITE = {
    "index.html": f"""<!DOCTYPE html><html lang="en"><head><meta name="viewport" content="width=device-width">
<title>Lahore Plumbing Services | Home</title>
<meta name="description" content="Reliable plumbing services in Lahore for homes and businesses, including repairs and installations.">
<link rel="canonical" href="/index.html"></head><body><h1>Plumbing in Lahore</h1><p>{GOOD_BODY}</p>
<a href="about.html">About</a> <a href="services.html">Services</a> <a href="missing-page.html">Old link</a>
<a href="contact.html">Contact</a></body></html>""",
    # Seeded: missing title, missing meta description, missing H1, image without alt.
    "about.html": f"""<!DOCTYPE html><html lang="en"><head><meta name="viewport" content="width=device-width">
<link rel="canonical" href="/about.html"></head><body><p>{GOOD_BODY}</p><img src="team.jpg">
<a href="index.html">Home</a></body></html>""",
    # Seeded: duplicate title + duplicate description with contact.html, multiple H1, skipped heading level
    # (H1 -> H3), vague anchor text, render-blocking script, form field without a label.
    "services.html": f"""<!DOCTYPE html><html lang="en"><head><meta name="viewport" content="width=device-width">
<title>Our Plumbing Services Page</title>
<meta name="description" content="Same description used on two pages to test duplicate detection in the audit module here.">
<script src="app.js"></script>
<link rel="canonical" href="/services.html"></head><body><h1>Services</h1><h1>Repairs</h1><h3>Pipes</h3><p>{GOOD_BODY}</p>
<form><input type="text" name="q"></form>
<a href="index.html">Home</a> <a href="index.html">click here</a></body></html>""",
    # Seeded: thin content, no lang, no viewport, noindex.
    "contact.html": """<!DOCTYPE html><html><head><title>Our Plumbing Services Page</title>
<meta name="robots" content="noindex">
<meta name="description" content="Same description used on two pages to test duplicate detection in the audit module here.">
<link rel="canonical" href="/contact.html"></head><body><h1>Contact us</h1><p>Call us.</p>
<a href="index.html">Home</a></body></html>""",
}


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture(scope="session")
def seeded_site():
    root = Path(tempfile.mkdtemp())
    for name, html in SEEDED_SITE.items():
        (root / name).write_text(html, encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    t = threading.Thread(target=server.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()


@pytest.fixture(scope="session")
def client():
    return TestClient(app)


def register(client, email):
    r = client.post("/api/auth/register", json={"name": "Test", "email": email, "password": "password123"})
    assert r.status_code == 201, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.fixture(autouse=True)
def _no_live_autocomplete(monkeypatch):
    """Tests never call Google's public suggest endpoint; tests that need suggestions patch it themselves."""
    from app.services import local_keywords
    monkeypatch.setattr(local_keywords, "autocomplete", lambda q, country, language: [])


@pytest.fixture(autouse=True)
def _no_live_free_serp(monkeypatch):
    """Tests never call DuckDuckGo."""
    from app.services import research_sources as rs
    monkeypatch.setattr(rs, "real_free_serp", rs.free_serp, raising=False)  # for tests that fake the HTTP reply
    monkeypatch.setattr(rs, "free_serp", lambda q, country, exclude_domain="", limit=10: rs.record(
        "free_serp", "DuckDuckGo", status="no_data", data={"organic": []}))


@pytest.fixture(autouse=True)
def _no_live_trends(monkeypatch):
    """Tests never call Google Trends."""
    from app.services import keyword_free
    monkeypatch.setattr(keyword_free, "trends", lambda kws, cc="", timeframe="": {"status": "no_data", "series": {}})


@pytest.fixture(autouse=True)
def _no_live_osm(monkeypatch):
    """Tests never call OpenStreetMap (Overpass / Nominatim)."""
    from app.services import local_seo, rank_grid
    monkeypatch.setattr(local_seo, "osm_competitors", lambda *a, **k: {"status": "no_data", "places": [], "source": "test"})
    monkeypatch.setattr(rank_grid, "geocode", lambda q: [])
    from app.services import local_sources as ls  # Local SEO audit sources: no map, Lighthouse, Geoapify or Google calls
    monkeypatch.setattr(ls, "geocode_detailed", lambda q, country="": [])
    monkeypatch.setattr(ls, "suggest_areas", lambda *a, **k: {"status": "unavailable", "areas": [], "why": "test"})
    monkeypatch.setattr(ls, "lighthouse_run", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("Lighthouse is off in tests")))
    monkeypatch.setattr(ls, "geoapify_places", lambda *a, **k: {"status": "not_configured", "places": []})
    monkeypatch.setattr(ls, "google_places", lambda *a, **k: {"status": "not_configured", "places": []})


@pytest.fixture(autouse=True)
def _no_live_wikidata(monkeypatch):
    from app.services import content_editor
    monkeypatch.setattr(content_editor, "wikidata_link", lambda names, language="en", timeout=8.0: {})
