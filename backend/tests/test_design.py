"""Design Suggester: style extraction, WCAG contrast, originality shift and escaped rendering (no network)."""
import json

from app.services import design as d
from .test_agents_ai import fake_llm  # noqa: F401  (fixture)

REF = """<html><head><link rel="stylesheet" href="/s.css">
<link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@700" rel="stylesheet">
<style>.hero{background:#c2410c;color:#fff} body{font-family:'Lato',sans-serif;color:#333333}</style></head>
<body><nav><a>Home</a><a>Tours</a><a>Contact</a></nav><section class="hero"><h1>Desert tours</h1>
<a class="btn btn-primary">Book now</a></section><section class="faq"><h2>Questions</h2></section><img src="a.jpg"></body></html>"""


def test_extract_style_measures_colours_fonts_layout():
    s = d.extract_style(REF, [".x{color:#C2410C} .y{background:rgb(194, 65, 12)} .z{border-color:#eee}",
                              ".i{font-family:'Font Awesome 5 Free'} .j{font-family:dashicons}"])
    assert s["brand_colors"][0] == "#c2410c" and "#eeeeee" in s["neutral_colors"]
    assert s["fonts"] == ["Playfair Display", "Lato"]  # icon fonts are not design fonts
    assert s["nav_items"] == ["Home", "Tours", "Contact"] and s["cta_texts"] == ["Book now"]
    assert [x["kind"] for x in s["sections"]] == ["hero", "faq"] and s["images"] == 1
    assert d.stylesheet_urls(REF, "https://ref.com/") == ["https://ref.com/s.css"]


def test_contrast_formula_and_fixes():
    assert d.contrast("#000000", "#ffffff") == 21.0 and d.contrast("#777777", "#ffffff") < 4.5
    fixed = d.ensure_contrast("#999999", "#ffffff")
    assert d.contrast(fixed, "#ffffff") >= 4.5
    pal, notes = d.clean_palette({"primary": "#c2410d", "secondary": "#111", "accent": "zzz", "background": "#fff",
                                  "text": "#aaaaaa"}, ["#d8bf9e", "#c2410c"])
    assert d.color_distance(pal["primary"], "#c2410c") >= 20 and any("too close" in n for n in notes)
    assert pal["accent"] == "#f59e0b" and d.contrast(pal["text"], pal["background"]) >= 4.5
    assert d.contrast("#ffffff", pal["primary"]) >= 4.5
    light, n2 = d.clean_palette({"secondary": "#f4a261"}, None)
    assert d.contrast("#ffffff", light["secondary"]) >= 4.5 and any("secondary colour darkened" in n for n in n2)


def test_render_escapes_model_output():
    pal, _ = d.clean_palette({}, None)
    out = d.render_concept({"name": "X", "heading_font": "Comic Sans", "nav": ["<script>alert(1)</script>"],
                            "sections": [{"type": "hero", "heading": "<img src=x onerror=alert(1)>", "text": "Hi", "cta": "Go"},
                                         {"type": "evil\"><script>", "heading": "F", "items": [{"title": "a", "text": "b"}]}]},
                           pal, "Shop & Co")
    assert "<script>alert" not in out and "onerror=alert" not in out.replace("&lt;img src=x onerror=alert(1)&gt;", "")
    assert "&lt;img src=x onerror=alert(1)&gt;" in out and "Shop &amp; Co" in out
    assert "family=Inter" in out  # unknown fonts fall back to a safe list
    assert out.count("<script") == 1  # only the Tailwind CDN script


def test_design_agent_builds_concepts(fake_llm, monkeypatch):  # noqa: F811
    from app.agents.base import AgentContext
    from app.agents.design_suggest import DesignSuggesterAgent
    from app.db import SessionLocal
    from app.models import AgentResult, Project, Task
    from .test_agents_ai import _project
    monkeypatch.setattr(DesignSuggesterAgent, "_reference", staticmethod(lambda url: d.extract_style(REF, [])))
    concept = {"name": "Dune Calm", "idea": "Quiet luxury", "why_it_fits": "Premium tours",
               "palette": {"primary": "#0e7490", "secondary": "#0f172a", "accent": "#fbbf24", "background": "#ffffff", "text": "#1f2937"},
               "heading_font": "Lora", "body_font": "Inter", "nav": ["Tours", "About"], "header_cta": "Book",
               "sections": [{"type": "hero", "heading": "Cakes made for you", "text": "Fresh daily", "cta": "Order"}]}
    fake_llm.append(json.dumps({"concepts": [concept, {**concept, "name": "Second"}, {**concept, "name": "Third"}]}))
    pid = _project()
    db = SessionLocal()
    project = db.get(Project, pid)
    project.website_url = "https://ref.example.com"
    wf = Task(project_id=pid, task_type="design_suggestions", status="running")
    db.add(wf)
    db.commit()
    out = DesignSuggesterAgent().run(AgentContext(db=db, project=project, workflow_task=wf, step_task=wf, inputs={"count": 2}))
    assert out == {"concepts": 2, "reference_read": True}
    r = db.query(AgentResult).filter_by(project_id=pid, result_type="design_suggestions").one()
    c = r.output["concepts"][0]
    assert r.data_label == "ai" and c["fonts"] == {"heading": "Lora", "body": "Inter"}
    assert c["style_guide"]["contrast"][0]["ratio"] >= 4.5 and "Cakes made for you" in c["html"]
    assert r.output["reference_style"]["brand_colors"][0] == "#c2410c"
    db.close()
