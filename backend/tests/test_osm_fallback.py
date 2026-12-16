"""Leads / Local SEO map search: busy or broken Overpass servers are retried, then OpenStreetMap's own search
(Nominatim) is used, and a clear message is given only when every source is down. The network is faked here."""
import httpx

from app.services import local_seo as ls
from app.services.local_seo import osm_competitors as real_osm_competitors  # conftest stubs the module attribute

BROKEN = ('<html><body><p><strong style="color:#FF0000">Error</strong>: runtime error: open64: 2 No such file '
          'or directory /opt/osm/db//osm3s_osm_base Unix_Socket::7 </p></body></html>')
NOMINATIM_ROWS = [{"name": "Cafe Clifton", "lat": "24.81", "lon": "67.03", "osm_type": "node", "osm_id": 1,
                   "category": "amenity", "type": "restaurant", "address": {"road": "Khayaban-e-Ittehad", "city": "Karachi"},
                   "extratags": {"website": "https://cafeclifton.pk", "phone": "+92 21 0000000"}}]


def fake_network(monkeypatch, overpass_ok: bool, nominatim_ok: bool = True):
    calls = {"overpass": 0, "nominatim": 0}

    def post(url, **kw):
        calls["overpass"] += 1
        if "kumi" in url and overpass_ok:
            return httpx.Response(200, json={"elements": [{"type": "node", "id": 7, "lat": 24.86, "lon": 67.0,
                                                           "tags": {"name": "Kolachi", "amenity": "restaurant",
                                                                    "website": "https://kolachi.pk"}}]},
                                  request=httpx.Request("POST", url))
        if "kumi" in url:
            return httpx.Response(200, text=BROKEN, headers={"content-type": "text/html"}, request=httpx.Request("POST", url))
        return httpx.Response(504, text="Gateway Timeout", request=httpx.Request("POST", url))

    def get(url, **kw):
        calls["nominatim"] += 1
        if not nominatim_ok:
            return httpx.Response(503, request=httpx.Request("GET", url))
        return httpx.Response(200, json=NOMINATIM_ROWS, request=httpx.Request("GET", url))

    monkeypatch.setattr(ls.httpx, "post", post)
    monkeypatch.setattr(ls.httpx, "get", get)
    monkeypatch.setattr(ls.time, "sleep", lambda s: None)
    ls._OSM_CACHE.clear()
    return calls


def test_next_overpass_server_answers(monkeypatch):
    calls = fake_network(monkeypatch, overpass_ok=True)
    out = real_osm_competitors("restaurant", 24.86, 67.0, 3)
    assert out["status"] == "ok" and out["places"][0]["name"] == "Kolachi" and "Overpass" in out["source"]
    assert calls["nominatim"] == 0
    real_osm_competitors("restaurant", 24.86, 67.0, 3)  # cached: no second round of requests
    assert calls["overpass"] == 3


def test_all_overpass_down_falls_back_to_nominatim(monkeypatch):
    calls = fake_network(monkeypatch, overpass_ok=False)
    out = real_osm_competitors("restaurant", 24.86, 67.0, 3)
    assert calls["overpass"] == 2 * len(ls.OVERPASS) and calls["nominatim"] == 1
    assert out["status"] == "ok" and "Nominatim" in out["source"]
    place = out["places"][0]
    assert place["name"] == "Cafe Clifton" and place["domain"] == "cafeclifton.pk" and place["phone"]
    assert "Khayaban-e-Ittehad" in place["address"] and place["distance_km"] is not None


def test_every_source_down_gives_a_clear_message(monkeypatch):
    fake_network(monkeypatch, overpass_ok=False, nominatim_ok=False)
    out = real_osm_competitors("restaurant", 24.86, 67.0, 3)
    assert out["status"] == "error" and out["error"].startswith("All public OpenStreetMap servers are busy")
    assert "open64" in out["error"] and out["error"].count("busy (HTTP 504)") <= 3  # each reason once
