"""Open-source tools: Scrapy crawl engine, Playwright rendering of JavaScript pages, all-MiniLM-L6-v2 embeddings."""
import tempfile
import threading
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path

import pytest

from app.config import settings
from app.services import js_render, minilm
from app.services.crawler import Crawler

from .conftest import QuietHandler


def _urls(result):
    return sorted(p.url for p in result.pages if p.status_code == 200)


def test_scrapy_engine_finds_the_same_pages_and_measures_them_the_same(seeded_site, monkeypatch):
    pytest.importorskip("scrapy")
    builtin = Crawler(check_links=False).crawl(seeded_site)
    monkeypatch.setattr(settings, "crawler_engine", "scrapy")
    scrapy_res = Crawler(check_links=False).crawl(seeded_site)
    assert _urls(scrapy_res) == _urls(builtin) and len(_urls(builtin)) >= 3
    a = {p.url: p for p in builtin.pages}
    for p in scrapy_res.pages:
        if p.url in a and p.status_code == 200:
            assert (p.title, p.h1, p.word_count, p.images_missing_alt) == \
                (a[p.url].title, a[p.url].h1, a[p.url].word_count, a[p.url].images_missing_alt)
    assert scrapy_res.stop_reason == "" and scrapy_res.crawl_complete


SPA = """<!DOCTYPE html><html lang="en"><head><title>App</title><script src="data:text/javascript,"></script></head>
<body><div id="root"></div><script>
document.getElementById('root').innerHTML = '<h1>Rendered heading</h1><p>' + 'useful words here '.repeat(40) + '</p>';
</script></body></html>"""


@pytest.fixture
def spa_site():
    root = Path(tempfile.mkdtemp())
    (root / "index.html").write_text(SPA, encoding="utf-8")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=str(root)))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_address[1]}/index.html"
    server.shutdown()


def test_javascript_pages_are_measured_after_rendering(spa_site, monkeypatch):
    monkeypatch.setattr(settings, "crawl_render_js", True)
    if not js_render.available():
        pytest.skip("Playwright or Chrome not available")
    res = Crawler(check_links=False).crawl(spa_site)
    home = res.pages[0]
    assert home.rendered_js and home.raw_word_count is not None and home.raw_word_count < 60
    assert home.h1 == ["Rendered heading"] and home.word_count >= 100


def test_plain_html_pages_are_not_rendered(seeded_site, monkeypatch):
    monkeypatch.setattr(settings, "crawl_render_js", True)
    res = Crawler(check_links=False).crawl(seeded_site)
    assert not any(p.rendered_js for p in res.pages)


@pytest.mark.skipif(not (minilm.MODEL_DIR / "model.safetensors").exists(), reason="model files not downloaded")
def test_minilm_embeddings_rank_meaning_not_spelling():
    m = minilm.load()
    v = m.encode(["dentist near me", "dental clinic close to me", "dentistry exam questions", "weather tomorrow"])
    sim = v @ v.T
    assert abs(float((v[0] ** 2).sum()) - 1) < 1e-4  # unit vectors
    assert sim[0, 1] > sim[0, 2] > sim[0, 3]
