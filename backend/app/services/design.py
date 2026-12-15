"""Design Suggester: read a reference site's style, then build 2-3 ORIGINAL design concepts as HTML + Tailwind.

* Style extraction is measured from the reference page's HTML and CSS (colours, fonts, sections, CTAs).
* The AI only returns structured choices (palette, fonts, section list, copy); the HTML is rendered here from a
  fixed template with every text escaped, so model output can never inject markup or scripts.
* Originality: the reference's body text is never sent to the model, and a concept whose primary colour is
  within a small distance of the reference's main colour is shifted, so we take inspiration, not a copy.
* Contrast is computed with the WCAG 2.x formula and colours are darkened until text passes 4.5:1.
"""
from __future__ import annotations

import colorsys
import html
import re
from collections import Counter
from urllib.parse import urljoin

from bs4 import BeautifulSoup

HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b")
RGB = re.compile(r"rgba?\(\s*(\d{1,3})\s*,\s*(\d{1,3})\s*,\s*(\d{1,3})")
FONT = re.compile(r"font-family\s*:\s*([^;}{]+)", re.I)
GENERIC_FONTS = {"sans-serif", "serif", "monospace", "inherit", "initial", "system-ui", "-apple-system", "cursive",
                 "blinkmacsystemfont", "segoe ui", "arial", "helvetica", "helvetica neue", "roboto", "var", "ui-sans-serif"}
ICON_FONTS = re.compile(r"awesome|icon|dashicons|glyph|material symbols|eicons|fa-|elementskit|themify|feather", re.I)
SAFE_FONTS = ["Inter", "Poppins", "Montserrat", "Lora", "Playfair Display", "Merriweather", "Nunito", "Work Sans",
              "DM Sans", "Raleway", "Source Sans 3", "Outfit", "Manrope", "Libre Baskerville", "Space Grotesk"]
SECTION_TYPES = ["hero", "features", "services", "about", "testimonials", "gallery", "pricing", "faq", "cta", "contact", "stats"]


# ------------------------------------------------------------------ colours
def norm_hex(c: str) -> str | None:
    c = c.strip().lower()
    m = HEX.fullmatch(c)
    if m:
        h = m.group(1)
        return "#" + ("".join(x * 2 for x in h) if len(h) == 3 else h)
    m = RGB.match(c)
    if m:
        r, g, b = (min(255, int(x)) for x in m.groups())
        return f"#{r:02x}{g:02x}{b:02x}"
    return None


def rgb(h: str) -> tuple[int, int, int]:
    h = h.lstrip("#")
    return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)


def luminance(h: str) -> float:
    def ch(v):
        v /= 255
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = rgb(h)
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast(a: str, b: str) -> float:
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return round((la + 0.05) / (lb + 0.05), 2)


def adjust_lightness(h: str, delta: float) -> str:
    r, g, b = (x / 255 for x in rgb(h))
    hh, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb(hh, max(0, min(1, l + delta)), s)
    return f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"


def ensure_contrast(fg: str, bg: str, target: float = 4.5) -> str:
    """Darken (on light bg) or lighten (on dark bg) fg until it reaches the target ratio."""
    step = -0.04 if luminance(bg) > 0.4 else 0.04
    for _ in range(30):
        if contrast(fg, bg) >= target:
            return fg
        fg = adjust_lightness(fg, step)
    return "#111111" if step < 0 else "#ffffff"


def color_distance(a: str, b: str) -> float:
    return sum((x - y) ** 2 for x, y in zip(rgb(a), rgb(b))) ** 0.5


def _is_neutral(h: str) -> bool:
    r, g, b = rgb(h)
    return max(r, g, b) - min(r, g, b) < 18


# ------------------------------------------------------------------ reference analysis (measured)
def extract_style(page_html: str, css_texts: list[str]) -> dict:
    soup = BeautifulSoup(page_html or "", "html.parser")
    inline = " ".join(t.get_text() for t in soup.find_all("style")) + " " + " ".join(
        t.get("style", "") for t in soup.find_all(style=True))
    css = inline + " " + " ".join(css_texts)
    colors = Counter()
    for m in HEX.finditer(css):
        c = norm_hex(m.group(0))
        if c:
            colors[c] += 1
    for m in RGB.finditer(css):
        c = norm_hex(m.group(0))
        if c:
            colors[c] += 1
    brand = [c for c, _ in colors.most_common(40) if not _is_neutral(c)][:6]
    neutrals = [c for c, _ in colors.most_common(40) if _is_neutral(c)][:4]
    fonts = Counter()
    for m in FONT.finditer(css):
        first = m.group(1).split(",")[0].strip().strip("'\"")
        if first and first.lower() not in GENERIC_FONTS and not first.startswith("var(") and not ICON_FONTS.search(first):
            fonts[first] += 1
    for link in soup.find_all("link", href=True):
        for fam in re.findall(r"family=([^&:]+)", link["href"]):
            if not ICON_FONTS.search(fam):
                fonts[fam.replace("+", " ")] += 3
    nav = soup.find("nav")
    sections = []
    for sec in soup.find_all(["section", "header", "footer"])[:30]:
        h = sec.find(["h1", "h2", "h3"])
        cls = " ".join(sec.get("class") or [])
        kind = next((t for t in SECTION_TYPES if t in cls.lower() or (h and t in h.get_text(" ").lower())), sec.name)
        sections.append({"tag": sec.name, "kind": kind, "heading": h.get_text(" ", strip=True)[:80] if h else ""})
    ctas = [a.get_text(" ", strip=True)[:40] for a in soup.find_all(["a", "button"])
            if re.search(r"btn|button|cta", " ".join(a.get("class") or []), re.I) and a.get_text(strip=True)][:8]
    h1 = soup.find("h1")
    return {
        "brand_colors": brand, "neutral_colors": neutrals, "fonts": [f for f, _ in fonts.most_common(4)],
        "nav_items": [a.get_text(" ", strip=True)[:30] for a in (nav.find_all("a") if nav else [])][:10],
        "sections": sections, "section_count": len(sections), "cta_texts": list(dict.fromkeys(ctas)),
        "h1": h1.get_text(" ", strip=True)[:120] if h1 else "", "images": len(soup.find_all("img")),
        "css_files_read": len(css_texts),
    }


def stylesheet_urls(page_html: str, base_url: str, limit: int = 3) -> list[str]:
    soup = BeautifulSoup(page_html or "", "html.parser")
    out = [urljoin(base_url, l["href"]) for l in soup.find_all("link", href=True)
           if "stylesheet" in (l.get("rel") or []) and "fonts.googleapis" not in l["href"]]
    return out[:limit]


# ------------------------------------------------------------------ concepts -> safe HTML
def clean_palette(p: dict, reference_colors: list[str] | str | None) -> tuple[dict, list[str]]:
    notes = []
    pal = {k: norm_hex(str(p.get(k) or "")) for k in ("primary", "secondary", "accent", "background", "text")}
    defaults = {"primary": "#2563eb", "secondary": "#0f172a", "accent": "#f59e0b", "background": "#ffffff", "text": "#1f2937"}
    for k, v in pal.items():
        if not v:
            pal[k] = defaults[k]
            notes.append(f"{k} colour was missing or invalid; a default was used")
    refs = [reference_colors] if isinstance(reference_colors, str) else list(reference_colors or [])[:3]
    for _ in range(6):  # shift the hue until it is clearly different from the reference brand colours
        close = [c for c in refs if color_distance(pal["primary"], c) < 40]
        if not close:
            break
        r, g, b = (x / 255 for x in rgb(pal["primary"]))
        h, l, s = colorsys.rgb_to_hls(r, g, b)
        r, g, b = colorsys.hls_to_rgb((h + 0.08) % 1, l, s)
        pal["primary"] = f"#{round(r * 255):02x}{round(g * 255):02x}{round(b * 255):02x}"
        if not any("too close" in n for n in notes):
            notes.append(f"primary colour was too close to the reference brand colour {close[0]}, so its hue was shifted")
    fixed = ensure_contrast(pal["text"], pal["background"])
    if fixed != pal["text"]:
        notes.append(f"text colour adjusted from {pal['text']} to {fixed} for 4.5:1 contrast")
        pal["text"] = fixed
    dark = ensure_contrast(pal["secondary"], "#ffffff", 4.5)  # hero / CTA bands carry white text on secondary
    if dark != pal["secondary"]:
        notes.append(f"secondary colour darkened from {pal['secondary']} to {dark} so white hero/CTA text reaches 4.5:1")
        pal["secondary"] = dark
    btn = ensure_contrast(pal["primary"], "#ffffff", 4.5)
    if btn != pal["primary"]:
        notes.append(f"primary colour darkened from {pal['primary']} to {btn} so white button text reaches 4.5:1")
        pal["primary"] = btn
    return pal, notes


def style_guide(pal: dict, fonts: dict) -> dict:
    return {
        "palette": [{"name": k, "hex": v} for k, v in pal.items()],
        "contrast": [
            {"pair": "Body text on background", "ratio": contrast(pal["text"], pal["background"])},
            {"pair": "White text on primary button", "ratio": contrast("#ffffff", pal["primary"])},
            {"pair": "White text on secondary (hero, CTA)", "ratio": contrast("#ffffff", pal["secondary"])},
            {"pair": "Accent on background", "ratio": contrast(pal["accent"], pal["background"])},
        ],
        "typography": {"heading_font": fonts["heading"], "body_font": fonts["body"],
                       "scale": {"h1": "3rem / 1.1", "h2": "2rem / 1.2", "h3": "1.25rem / 1.3", "body": "1rem / 1.6",
                                 "small": "0.875rem / 1.5"}},
        "spacing": "4px base grid; sections py-16 (64px), cards p-6 (24px), max content width 72rem",
        "components": ["Primary button: primary background, white text, rounded-lg, px-6 py-3",
                       "Secondary button: 2px primary border, primary text", "Cards: white, rounded-xl, subtle shadow"],
        "contrast_rule": "WCAG 2.x AA: 4.5:1 for body text, 3:1 for large text and UI parts.",
    }


def _font(name: str) -> str:
    return name if name in SAFE_FONTS else "Inter"


def render_concept(c: dict, pal: dict, business: str) -> str:
    e = lambda s: html.escape(str(s or ""), quote=True)  # noqa: E731
    hf, bf = _font(c.get("heading_font", "")), _font(c.get("body_font", ""))
    fams = "&".join(f"family={f.replace(' ', '+')}:wght@400;600;700" for f in dict.fromkeys([hf, bf]))
    parts = []
    nav = "".join(f'<a href="#" class="hover:opacity-70">{e(n)}</a>' for n in (c.get("nav") or [])[:6])
    parts.append(f'<header class="sticky top-0 z-10 bg-[{pal["background"]}]/95 backdrop-blur border-b border-black/5">'
                 f'<div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4"><span class="font-heading text-xl font-bold">'
                 f'{e(business)}</span><nav class="hidden gap-6 text-sm md:flex">{nav}</nav>'
                 f'<a href="#contact" class="rounded-lg bg-[{pal["primary"]}] px-4 py-2 text-sm font-semibold text-white">'
                 f'{e(c.get("header_cta") or "Contact us")}</a></div></header>')
    for s in (c.get("sections") or [])[:9]:
        t = s.get("type") if s.get("type") in SECTION_TYPES else "features"
        h, txt, cta = e(s.get("heading")), e(s.get("text")), e(s.get("cta"))
        items = [i for i in (s.get("items") or [])[:6] if isinstance(i, dict)]
        cards = "".join(f'<div class="rounded-xl bg-white p-6 shadow-sm ring-1 ring-black/5"><h3 class="font-heading text-lg font-semibold">'
                        f'{e(i.get("title"))}</h3><p class="mt-2 text-sm opacity-80">{e(i.get("text"))}</p></div>' for i in items)
        btn = (f'<a href="#contact" class="mt-8 inline-block rounded-lg bg-[{pal["primary"]}] px-6 py-3 font-semibold text-white">{cta}</a>'
               if cta else "")
        if t == "hero":
            parts.append(f'<section class="bg-gradient-to-br from-[{pal["secondary"]}] to-[{pal["primary"]}] text-white">'
                         f'<div class="mx-auto max-w-6xl px-6 py-24"><h1 class="font-heading max-w-3xl text-4xl font-bold md:text-6xl">{h}</h1>'
                         f'<p class="mt-6 max-w-2xl text-lg opacity-90">{txt}</p>'
                         + (f'<a href="#contact" class="mt-8 inline-block rounded-lg bg-white px-6 py-3 font-semibold text-[{pal["secondary"]}]">{cta}</a>' if cta else "")
                         + '</div></section>')
        elif t in ("cta", "contact"):
            parts.append(f'<section id="{t}" class="bg-[{pal["secondary"]}] text-white"><div class="mx-auto max-w-4xl px-6 py-16 text-center">'
                         f'<h2 class="font-heading text-3xl font-bold">{h}</h2><p class="mt-4 opacity-90">{txt}</p>'
                         + (f'<a href="#" class="mt-8 inline-block rounded-lg bg-[{pal["accent"]}] px-6 py-3 font-semibold text-[{pal["secondary"]}]">{cta}</a>' if cta else "")
                         + '</div></section>')
        elif t == "faq":
            qa = "".join(f'<details class="rounded-lg bg-white p-4 ring-1 ring-black/5"><summary class="cursor-pointer font-semibold">'
                         f'{e(i.get("title"))}</summary><p class="mt-2 text-sm opacity-80">{e(i.get("text"))}</p></details>' for i in items)
            parts.append(f'<section class="mx-auto max-w-3xl px-6 py-16"><h2 class="font-heading text-3xl font-bold">{h}</h2>'
                         f'<div class="mt-8 space-y-3">{qa}</div></section>')
        elif t == "stats":
            st = "".join(f'<div><div class="font-heading text-4xl font-bold text-[{pal["primary"]}]">{e(i.get("title"))}</div>'
                         f'<div class="mt-1 text-sm opacity-70">{e(i.get("text"))}</div></div>' for i in items)
            parts.append(f'<section class="mx-auto max-w-6xl px-6 py-16 text-center"><h2 class="font-heading text-3xl font-bold">{h}</h2>'
                         f'<div class="mt-10 grid gap-8 sm:grid-cols-3">{st}</div></section>')
        else:
            parts.append(f'<section class="mx-auto max-w-6xl px-6 py-16"><div class="max-w-2xl"><p class="text-sm font-semibold uppercase '
                         f'tracking-wider text-[{pal["primary"]}]">{e(t)}</p><h2 class="font-heading mt-2 text-3xl font-bold">{h}</h2>'
                         f'<p class="mt-4 opacity-80">{txt}</p></div>'
                         + (f'<div class="mt-10 grid gap-6 md:grid-cols-3">{cards}</div>' if cards else "") + btn + '</section>')
    parts.append(f'<footer class="border-t border-black/5"><div class="mx-auto max-w-6xl px-6 py-8 text-sm opacity-70">'
                 f'&copy; {e(business)}</div></footer>')
    return ("<!DOCTYPE html>\n<html lang=\"en\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">"
            f"<title>{e(business)} - {e(c.get('name'))}</title>"
            f'<link rel="preconnect" href="https://fonts.googleapis.com"><link href="https://fonts.googleapis.com/css2?{fams}&display=swap" rel="stylesheet">'
            '<script src="https://cdn.tailwindcss.com"></script>'
            f"<style>body{{font-family:'{bf}',sans-serif;background:{pal['background']};color:{pal['text']}}}"
            f".font-heading{{font-family:'{hf}',sans-serif}}</style></head><body>\n" + "\n".join(parts) + "\n</body></html>")
