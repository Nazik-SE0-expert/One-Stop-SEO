"""M2: site-level analysis (cannibalisation, near-duplicates, stuffing, link suggestions, AI crawlers)."""
from types import SimpleNamespace

from app.services import site_analysis as sa

BASE = "https://example.com"
FILLER = ("Our team explains each step clearly with examples from real projects, honest prices and the questions "
          "customers usually ask before they decide. ")


def page(path, title, h1, text, links=(), chash=None):
    return SimpleNamespace(url=f"{BASE}{path}", title=title, h1=[h1], text=text, text_sample=text[:1500],
                           internal_links=[f"{BASE}{x}" for x in links], content_hash=chash or path)


def issues_of(issues, kind):
    return [i for i in issues if i["issue_type"] == kind]


def test_cannibalization_needs_topic_body_and_intent():
    body = ("Teeth whitening in Lahore removes stains from coffee and tea. Our dentists use safe whitening gel, "
            "explain the whitening price and aftercare, and compare in-clinic whitening with home whitening kits. ")
    pages = [
        page("/", "Smile Dental | Home", "Smile Dental", FILLER * 20, links=["/teeth-whitening", "/whitening-lahore", "/braces"]),
        page("/teeth-whitening", "Teeth Whitening Price in Lahore | Smile", "Teeth Whitening Price in Lahore", body * 12),
        page("/whitening-lahore", "Teeth Whitening Lahore Price | Smile", "Teeth whitening price Lahore",
             body * 10 + FILLER * 3),
        # Same keyword mentioned, but a different topic and intent: must NOT be flagged.
        page("/braces", "How do braces work? A guide | Smile", "How braces work",
             ("Braces move teeth slowly with gentle pressure. This guide explains brackets, wires, aligners and "
              "how long treatment takes. Unlike teeth whitening, braces change position, not colour. ") * 12),
    ]
    issues, insights = sa.analyse(pages, "", BASE + "/", llms_txt=True)
    groups = insights["cannibalization"]
    assert len(groups) == 1
    assert set(groups[0]["urls"]) == {f"{BASE}/teeth-whitening", f"{BASE}/whitening-lahore"}
    assert groups[0]["intent"] == "transactional"
    assert groups[0]["evidence"][0]["body_similarity"] >= sa.CANNIBAL_BODY_MIN
    assert "redirect" in groups[0]["recommendation"] or "differentiate" in groups[0]["recommendation"]
    flagged = {i["url"] for i in issues_of(issues, "keyword_cannibalization")}
    assert f"{BASE}/braces" not in flagged and len(flagged) == 2


def test_near_duplicate_city_pages():
    tmpl = ("Emergency plumber in {c}. We fix leaking pipes, blocked drains and broken water heaters across {c}, "
            "24 hours a day. Call our licensed team for a fixed quote before work starts. " * 15)
    pages = [page("/plumber-lahore", "Plumber Lahore", "Plumber in Lahore", tmpl.format(c="Lahore")),
             page("/plumber-karachi", "Plumber Karachi", "Plumber in Karachi", tmpl.format(c="Karachi"))]
    issues, insights = sa.analyse(pages, "", BASE, llms_txt=None)
    assert insights["near_duplicates"] and insights["near_duplicates"][0]["similarity"] >= sa.NEAR_DUP_MIN
    assert len(issues_of(issues, "near_duplicate_content")) == 2
    assert not issues_of(issues, "keyword_cannibalization")  # reported once, as near-duplicates


def test_keyword_stuffing_flagged_but_natural_text_is_not():
    stuffed = "Cheap shoes online. " * 25 + FILLER * 7
    assert sa.stuffing(stuffed, "Cheap shoes")["phrase"] in ("cheap shoes online", "cheap shoes", "shoe", "cheap")
    natural = (
        "Choosing a family dentist starts with location and opening hours. Many parents prefer a clinic close to "
        "school so check-ups fit around lessons. Ask whether the practice sees children, how emergencies are "
        "handled at weekends and which insurance plans are accepted. A good receptionist explains costs before "
        "treatment and sends reminders by text. During the first visit the dentist examines gums, takes x-rays "
        "when needed and agrees a cleaning schedule. Adults with sensitive teeth can request numbing gel, while "
        "nervous patients often benefit from shorter appointments. Keep records of previous fillings, crowns or "
        "braces, because they help the new clinic plan care. Finally, read recent reviews, compare waiting times "
        "and visit the surgery once to see whether it is clean, calm and accessible for wheelchairs and prams. "
        "Regular six-monthly visits catch decay early, which keeps treatment simple and affordable for everyone.")
    assert sa.stuffing(natural, "Choosing a family dentist") is None
    assert sa.stuffing("short text " * 10, "x") is None  # too short to judge


def test_link_suggestions_have_anchor_reason_priority():
    a = ("Solar panel installation for homes: inverter sizing, battery storage, net metering and roof survey. " * 10)
    b = ("Solar battery storage explained: lithium batteries, inverter pairing, net metering savings at home. " * 10)
    pages = [page("/", "Sunny Solar", "Sunny Solar", FILLER * 10, links=["/solar-installation"]),
             page("/solar-installation", "Solar Panel Installation | Sunny", "Solar Panel Installation", a),
             page("/solar-batteries", "Solar Battery Storage | Sunny", "Solar Battery Storage", b)]
    issues, insights = sa.analyse(pages, "", BASE + "/", llms_txt=True)
    s = next(x for x in insights["link_suggestions"]
             if x["source"].endswith("/solar-installation") and x["target"].endswith("/solar-batteries"))
    assert s["anchor"] == "Solar Battery Storage" and s["priority"] == "high"
    assert "inbound internal link" in s["reason"] and "text similarity" in s["reason"]
    assert f"{BASE}/solar-batteries" in {i["url"] for i in issues_of(issues, "weak_internal_links")}
    assert insights["link_graph"]["edges"]


def test_ai_crawler_rules_and_llms_txt():
    robots = "User-agent: GPTBot\nDisallow: /\n\nUser-agent: PerplexityBot\nDisallow: /\n\nUser-agent: *\nAllow: /\n"
    issues, insights = sa.analyse([], robots, BASE + "/", llms_txt=False)
    bots = {b["bot"]: b["allowed"] for b in insights["ai_crawlers"]}
    assert bots["GPTBot"] is False and bots["PerplexityBot"] is False and bots["OAI-SearchBot"] is True
    kinds = {i["issue_type"]: i["detail"] for i in issues}
    assert "PerplexityBot" in kinds["ai_search_crawler_blocked"]
    assert "GPTBot" in kinds["ai_training_crawler_blocked"]
    assert "missing_llms_txt" in kinds
    # No robots.txt = everything allowed, no AI issues.
    issues, _ = sa.analyse([], "", BASE + "/", llms_txt=None)
    assert not issues


def test_audit_endpoint_returns_guide_analysis_and_csv(client, seeded_site):
    import time
    from .conftest import register
    h = register(client, "m2-audit@example.com")
    pid = client.post("/api/projects", headers=h, json={"project_name": "M2", "website_url": seeded_site}).json()["id"]
    task = client.post(f"/api/projects/{pid}/workflows", headers=h, json={"workflow": "site_audit"}).json()
    for _ in range(200):
        t = next(t for t in client.get(f"/api/projects/{pid}/tasks", headers=h).json() if t["id"] == task["id"])
        if t["status"] in ("completed", "failed"):
            break
        time.sleep(0.3)
    assert t["status"] == "completed", t
    audit = client.get(f"/api/projects/{pid}/audit", headers=h).json()
    assert all(c["why"] and c["fix"] for c in audit["checks"].values())
    assert audit["analysis"]["pages_analysed"] >= 3 and "ai_crawlers" in audit["analysis"]
    csv_r = client.get(f"/api/projects/{pid}/audit/export.csv", headers=h)
    assert csv_r.status_code == 200 and csv_r.text.startswith("url,issue,severity")
    assert "missing_title" not in csv_r.text and "Page has no <title>" in csv_r.text or "title" in csv_r.text.lower()


def test_city_pages_that_mention_each_other_are_not_cannibalising():
    def body(city, other):
        return (f"Desert safari in {city} with dune bashing, camel rides and a BBQ dinner. Hotel pickup anywhere in "
                f"{city}; our {city} team knows the best dunes. Guests also combine it with a trip to {other}. ") * 10
    pages = [page("/safari-sharjah", "Desert Safari Sharjah | X", "Desert Safari Sharjah", body("Sharjah", "Ajman")),
             page("/safari-ajman", "Desert Safari Ajman | X", "Desert Safari Ajman", body("Ajman", "Sharjah"))]
    _, insights = sa.analyse(pages, "", BASE + "/", llms_txt=None)
    assert insights["cannibalization"] == []
