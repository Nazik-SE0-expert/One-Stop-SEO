"""Export an article draft as Markdown, HTML or DOCX, and build social sharing tags.

The conversion is deliberately small (headings, paragraphs, lists, tables, bold/italic, links); the drafts
are written in that subset of Markdown by our own writer.
"""
import html
import io
import re

LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")[:80] or "article"


def to_markdown(d: dict) -> str:
    parts = [f"# {d.get('h1') or d.get('title_tag', '')}"]
    if d.get("direct_answer"):
        parts.append(d["direct_answer"])
    parts.append(d.get("body_markdown") or "")
    faq = [f for f in d.get("faq") or [] if isinstance(f, dict) and f.get("q")]
    if faq and "frequently asked" not in (d.get("body_markdown") or "").lower():
        parts.append("## Frequently asked questions")
        parts += [f"### {f['q']}\n\n{f.get('a', '')}" for f in faq]
    return "\n\n".join(p.strip() for p in parts if p and p.strip()) + "\n"


def _inline(text: str) -> str:
    t = html.escape(text, quote=False)
    t = LINK.sub(lambda m: f'<a href="{html.escape(m.group(2))}">{m.group(1)}</a>', t)
    t = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", t)
    return re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", t)


def blocks(md: str) -> list[tuple[str, object]]:
    """Parse our Markdown subset into (kind, data) blocks: h1-h4, p, ul, ol, table."""
    out: list[tuple[str, object]] = []
    for raw in re.split(r"\n\s*\n", md.strip()):
        lines = [ln for ln in raw.strip().splitlines() if ln.strip()]
        if not lines:
            continue
        m = re.match(r"^(#{1,4})\s+(.*)", lines[0])
        if m:
            out.append((f"h{len(m.group(1))}", m.group(2).strip()))
            if lines[1:]:
                out += blocks("\n".join(lines[1:]))
        elif all(re.match(r"^\s*[-*]\s+", ln) for ln in lines):
            out.append(("ul", [re.sub(r"^\s*[-*]\s+", "", ln) for ln in lines]))
        elif all(re.match(r"^\s*\d+[.)]\s+", ln) for ln in lines):
            out.append(("ol", [re.sub(r"^\s*\d+[.)]\s+", "", ln) for ln in lines]))
        elif lines[0].startswith("|") and len(lines) >= 2:
            rows = [[c.strip() for c in ln.strip().strip("|").split("|")] for ln in lines
                    if not re.match(r"^\s*\|?\s*:?-{2,}", ln)]
            out.append(("table", rows))
        else:
            out.append(("p", " ".join(ln.strip() for ln in lines)))
    return out


def to_html(d: dict, standalone: bool = True) -> str:
    body = []
    for kind, data in blocks(to_markdown(d)):
        if kind.startswith("h"):
            body.append(f"<{kind}>{_inline(data)}</{kind}>")
        elif kind in ("ul", "ol"):
            body.append(f"<{kind}>" + "".join(f"<li>{_inline(x)}</li>" for x in data) + f"</{kind}>")
        elif kind == "table":
            head, *rest = data
            body.append("<table><thead><tr>" + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>"
                        + "".join("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in r) + "</tr>" for r in rest)
                        + "</tbody></table>")
        else:
            body.append(f"<p>{_inline(data)}</p>")
    article = "\n".join(body)
    if d.get("schema_jsonld"):
        article += f'\n<script type="application/ld+json">\n{d["schema_jsonld"]}\n</script>'
    if not standalone:
        return article
    title = html.escape(d.get("title_tag") or d.get("h1") or "")
    return (f'<!DOCTYPE html>\n<html lang="en">\n<head>\n<meta charset="utf-8">\n<title>{title}</title>\n'
            f'<meta name="description" content="{html.escape(d.get("meta_description") or "")}">\n'
            f'<meta name="viewport" content="width=device-width, initial-scale=1">\n{social_tags(d)}\n</head>\n'
            f"<body>\n<article>\n{article}\n</article>\n</body>\n</html>\n")


def social_tags(d: dict, url: str = "", image: str = "") -> str:
    """Open Graph + Twitter Card tags from the draft's own title and description."""
    t = html.escape(d.get("title_tag") or d.get("h1") or "")
    desc = html.escape(d.get("meta_description") or "")
    tags = [f'<meta property="og:type" content="article">', f'<meta property="og:title" content="{t}">',
            f'<meta property="og:description" content="{desc}">',
            '<meta name="twitter:card" content="summary_large_image">', f'<meta name="twitter:title" content="{t}">',
            f'<meta name="twitter:description" content="{desc}">']
    if url:
        tags.insert(1, f'<meta property="og:url" content="{html.escape(url)}">')
    tags += ([f'<meta property="og:image" content="{html.escape(image)}">',
              f'<meta name="twitter:image" content="{html.escape(image)}">'] if image else
             ["<!-- add og:image and twitter:image (1200x630 px) when you have a featured image -->"])
    return "\n".join(tags)


def to_docx(d: dict) -> bytes:
    from docx import Document
    doc = Document()
    doc.core_properties.title = d.get("title_tag") or d.get("h1") or ""
    doc.core_properties.subject = d.get("meta_description") or ""

    def runs(par, text: str):
        pos = 0
        for m in re.finditer(r"\*\*(.+?)\*\*|\[([^\]]+)\]\((https?://[^)\s]+)\)", text):
            par.add_run(text[pos:m.start()])
            if m.group(1):
                par.add_run(m.group(1)).bold = True
            else:
                r = par.add_run(f"{m.group(2)} ({m.group(3)})")
                r.underline = True
            pos = m.end()
        par.add_run(text[pos:])

    for kind, data in blocks(to_markdown(d)):
        if kind.startswith("h"):
            doc.add_heading(data, level=int(kind[1]) - 1 if kind != "h1" else 0)
        elif kind in ("ul", "ol"):
            for item in data:
                runs(doc.add_paragraph(style="List Bullet" if kind == "ul" else "List Number"), item)
        elif kind == "table":
            cols = max(len(r) for r in data)
            table = doc.add_table(rows=len(data), cols=cols)
            table.style = "Table Grid"
            for r, row in enumerate(data):
                for c, cell in enumerate(row):
                    table.cell(r, c).text = re.sub(r"\*\*|\*", "", cell)
        else:
            runs(doc.add_paragraph(), data)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


SOCIAL_SCHEMA = ('{"facebook_post": "", "x_thread": ["tweet 1 (max 270 chars)", "..."], "linkedin_post": "", '
                 '"youtube": {"title": "max 70 chars", "description": "", "tags": [""], "script_outline": [""], '
                 '"shorts_ideas": [""]}}')
SOCIAL_TASK = (
    "Adapt the article below for social platforms. Do not copy paragraphs; rewrite for each platform:\n"
    "- facebook_post: 60-120 words, friendly, one question to start comments, a clear call to action, 1-3 hashtags.\n"
    "- x_thread: 4-7 posts, each under 270 characters, first post is a hook, last post links back (write {URL}).\n"
    "- linkedin_post: 120-220 words, professional, short paragraphs, one insight, ends with a question.\n"
    "- youtube: title under 70 characters; description 120-200 words with the main keyword in the first sentence "
    "and {URL}; 8-15 tags; script_outline of 6-10 beats (hook, sections, CTA); 3 Shorts ideas.\n"
    "Use ONLY facts that are in the article. Never invent statistics, prices, names or quotes. Keep any "
    "[FACT NEEDED] markers as they are.")


def to_pdf(d: dict) -> bytes:
    """The article as a simple, readable PDF (headings, paragraphs, lists, tables)."""
    import os

    from fpdf import FPDF
    from fpdf.fonts import FontFace

    from .report import FONT_CANDIDATES, _latin
    pdf = FPDF(format="A4")
    pdf.set_auto_page_break(True, margin=15)
    font, clean = "helvetica", _latin
    path = next((p for p in FONT_CANDIDATES if os.path.exists(p)), None)
    if path:
        pdf.add_font("Body", "", path)
        font, clean = "Body", str
    pdf.add_page()
    strip = lambda t: re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r"\1 (\2)", re.sub(r"\*\*?(.+?)\*\*?", r"\1", str(t)))
    sizes = {"h1": 20, "h2": 15, "h3": 12.5, "h4": 11}
    for kind, data in blocks(to_markdown(d)):
        if kind in sizes:
            pdf.ln(2)
            pdf.set_font(font, size=sizes[kind])
            pdf.multi_cell(0, sizes[kind] * 0.5, clean(strip(data)), new_x="LMARGIN", new_y="NEXT")
        elif kind == "p":
            pdf.set_font(font, size=10.5)
            pdf.multi_cell(0, 5.5, clean(strip(data)), new_x="LMARGIN", new_y="NEXT")
        elif kind in ("ul", "ol"):
            pdf.set_font(font, size=10.5)
            for n, item in enumerate(data, 1):
                pdf.multi_cell(0, 5.5, clean(f"{'-' if kind == 'ul' else str(n) + '.'} {strip(item)}"), new_x="LMARGIN", new_y="NEXT")
        elif kind == "table" and data:
            pdf.set_font(font, size=9)
            width = max(len(r) for r in data)
            with pdf.table(headings_style=FontFace(fill_color=(241, 245, 249)), line_height=5, text_align="LEFT") as t:
                for r in data:
                    row = t.row()
                    for c in (r + [""] * width)[:width]:
                        row.cell(clean(strip(c))[:300])
        pdf.ln(1.5)
    return bytes(pdf.output())
