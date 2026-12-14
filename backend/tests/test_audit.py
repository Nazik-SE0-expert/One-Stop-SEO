"""TC-04: crawl a website with known issues; measure audit precision and recall (report 6.5)."""
from app.services.audit_rules import ISSUE_TYPES, run_audit
from app.services.crawler import Crawler

HTML_PAGES = ("index.html", "about.html", "services.html", "contact.html")

# Every (page, issue_type) deliberately seeded in conftest.SEEDED_SITE.
SEEDED = {
    ("about.html", "missing_title"), ("about.html", "missing_meta_description"), ("about.html", "missing_h1"),
    ("about.html", "images_missing_alt"), ("about.html", "broken_image"), ("about.html", "images_missing_dimensions"),
    ("services.html", "duplicate_title"), ("contact.html", "duplicate_title"),
    ("services.html", "duplicate_meta_description"), ("contact.html", "duplicate_meta_description"),
    ("services.html", "multiple_h1"), ("services.html", "heading_skip"), ("services.html", "generic_anchor_text"),
    ("services.html", "render_blocking_scripts"), ("services.html", "inputs_missing_label"),
    ("contact.html", "thin_content"), ("contact.html", "missing_lang"), ("contact.html", "missing_viewport"),
    ("contact.html", "noindex"),
    ("index.html", "broken_internal_link"), ("missing-page.html", "http_error"),
}
# True on every test page by construction: no charset declared (the test server sends none) and no Open Graph tags.
EVERY_PAGE = {(p, t) for p in HTML_PAGES for t in ("missing_charset", "missing_og_tags")}
EXPECTED = SEEDED | EVERY_PAGE
# Site-level issues expected because the local test server has no HTTPS, robots.txt, sitemap, favicon,
# compression or structured data.
SITE_LEVEL = {"not_https", "missing_robots_txt", "missing_sitemap", "missing_favicon", "no_compression",
              "no_structured_data"}


def test_audit_precision_and_recall(seeded_site):
    crawler = Crawler(max_pages=20, delay=0)
    try:
        result = crawler.crawl(seeded_site)
    finally:
        crawler.close()
    assert len(result.pages) == 5  # index, about, services, contact + the linked missing page (404)

    issues = run_audit(result)
    found = {(i["url"].rsplit("/", 1)[-1], i["issue_type"]) for i in issues if i["issue_type"] not in SITE_LEVEL}
    found_site = {i["issue_type"] for i in issues if i["issue_type"] in SITE_LEVEL}

    true_pos = found & EXPECTED
    precision = len(true_pos) / len(found)
    recall = len(true_pos) / len(EXPECTED)
    print(f"\nAudit checks={len(ISSUE_TYPES)} precision={precision:.2f} recall={recall:.2f} "
          f"false_pos={sorted(found - EXPECTED)} missed={sorted(EXPECTED - found)}")
    assert found_site == SITE_LEVEL
    assert recall == 1.0
    assert precision == 1.0


def test_page_level_parsing_of_new_signals():
    from app.services.crawler import parse_html
    html = """<html lang="en"><head><meta charset="utf-8"><title>T</title>
    <meta name="viewport" content="width=device-width, maximum-scale=1">
    <meta property="og:title" content="x"><link rel="icon" href="/f.ico">
    <script type="application/ld+json">{"@type": "LocalBusiness", "sameAs": ["https://x.com/a"]}</script>
    <script type="application/ld+json">{broken</script></head>
    <body><h1>A</h1><h2></h2><h2>Do you deliver?</h2><img src="a.png" alt="" width="1" height="1">
    <a href="/x"></a><a href="/y" rel="nofollow">Read more</a><font>old</font></body></html>"""
    d = parse_html("https://site.com/", html, "site.com")
    assert d["jsonld_types"] == ["LocalBusiness"] and d["jsonld_invalid"] == 1 and d["jsonld_same_as"] == 1
    assert d["images_missing_alt"] == 0  # alt="" is valid for decorative images
    assert d["empty_anchors"] == 1 and d["generic_anchors"] == ["Read more"] and d["nofollow_internal"] == 1
    assert d["empty_headings"] == 1 and d["question_headings"] == 1
    assert d["deprecated_tags"] == ["font"] and d["has_icon_link"] and d["charset"] == "utf-8"
