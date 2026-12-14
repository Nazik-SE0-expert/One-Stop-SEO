"""Renders generated pages as static, responsive HTML with SEO metadata."""
import html
import io
import json
import zipfile

from ..models import GeneratedPage, Project

CSS = """
*{box-sizing:border-box}body{margin:0;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif;
color:#1f2937;line-height:1.65;background:#fff}a{color:#1d4ed8}
header{background:#0f172a;color:#fff}header .wrap{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;
justify-content:space-between;padding:1rem}header a{color:#e2e8f0;text-decoration:none;margin-right:1rem}
header a.brand{font-weight:700;font-size:1.15rem;color:#fff}.wrap{max-width:1000px;margin:0 auto;padding:0 1rem}
.hero{background:#eff6ff;padding:3rem 0}.hero h1{font-size:clamp(1.8rem,4vw,2.6rem);margin:0 0 .5rem}
section{padding:1.5rem 0}h2{font-size:1.45rem;margin:.2rem 0 .6rem}.faq details{border:1px solid #e5e7eb;
border-radius:8px;padding:.8rem 1rem;margin:.5rem 0}.faq summary{font-weight:600;cursor:pointer}
footer{background:#f1f5f9;margin-top:2rem;padding:1.5rem 0;font-size:.9rem;color:#475569}
"""


def page_filename(page: GeneratedPage) -> str:
    return "index.html" if page.slug in ("", "/", "home", "index") else f"{page.slug.strip('/')}.html"


def _schema(project: Project, page: GeneratedPage, base_url: str) -> list[dict]:
    """Structured data using only facts the user supplied."""
    out = []
    if page_filename(page) == "index.html" and project.business_name:
        org = {"@context": "https://schema.org", "@type": "Organization", "name": project.business_name}
        if base_url:
            org["url"] = base_url
        if project.description:
            org["description"] = project.description[:300]
        out.append(org)
    if page.faqs:
        out.append({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
            {"@type": "Question", "name": f.get("question", ""),
             "acceptedAnswer": {"@type": "Answer", "text": f.get("answer", "")}} for f in page.faqs]})
    return out


def render_page(project: Project, page: GeneratedPage, pages: list[GeneratedPage], base_url: str = "") -> str:
    e = html.escape
    nav = "".join(f'<a href="{page_filename(p)}">{e(p.nav_label or p.h1 or p.slug)}</a>'
                  for p in sorted(pages, key=lambda x: x.position))
    canonical = f'<link rel="canonical" href="{e(base_url.rstrip("/") + "/" + page_filename(page))}">' if base_url else ""
    sections = "".join(
        f"<section><h2>{e(s.get('heading', ''))}</h2>"
        + "".join(f"<p>{e(par)}</p>" for par in str(s.get("body", "")).split("\n") if par.strip())
        + "</section>" for s in page.sections)
    faqs = ""
    if page.faqs:
        faqs = '<section class="faq"><h2>Frequently asked questions</h2>' + "".join(
            f"<details><summary>{e(f.get('question', ''))}</summary><p>{e(f.get('answer', ''))}</p></details>"
            for f in page.faqs) + "</section>"
    schema = "".join(f'<script type="application/ld+json">{json.dumps(s, ensure_ascii=False)}</script>'
                     for s in _schema(project, page, base_url))
    brand = e(project.business_name or project.project_name)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(page.title)}</title>
<meta name="description" content="{e(page.meta_description)}">
{canonical}
<style>{CSS}</style>
{schema}
</head>
<body>
<header><div class="wrap"><a class="brand" href="index.html">{brand}</a><nav>{nav}</nav></div></header>
<main>
<div class="hero"><div class="wrap"><h1>{e(page.h1)}</h1></div></div>
<div class="wrap">{sections}{faqs}</div>
</main>
<footer><div class="wrap">&copy; {brand}</div></footer>
</body>
</html>"""


def export_zip(project: Project, pages: list[GeneratedPage], base_url: str = "") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in pages:
            z.writestr(page_filename(p), render_page(project, p, pages, base_url))
        if base_url:
            urls = "".join(f"<url><loc>{html.escape(base_url.rstrip('/') + '/' + page_filename(p))}</loc></url>"
                           for p in pages)
            z.writestr("sitemap.xml", '<?xml version="1.0" encoding="UTF-8"?>\n'
                       f'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>')
            z.writestr("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {base_url.rstrip('/')}/sitemap.xml\n")
        else:
            z.writestr("robots.txt", "User-agent: *\nAllow: /\n")
    return buf.getvalue()
