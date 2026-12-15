"""Create a demo project from a REAL website through the public API (no invented data).

    python scripts/create_demo.py --url https://example-business.com --keyword "desert safari dubai" \
        --country "United Arab Emirates" --email demo@example.com

The password is read from DEMO_PASSWORD or asked for; it is never stored in this script. The backend must be
running. The script registers the account (or logs in if it exists), creates the project, then runs the website
audit and the AI-search readiness check and waits for them. Everything shown afterwards in the dashboard comes
from that crawl and those checks. Workflows that need an API key you have not set show as "not configured".
"""
import argparse
import getpass
import os
import sys
import time

import httpx

WORKFLOWS = [("site_audit", {"max_pages": 25}), ("geo_analysis", {"runs": 1})]


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--api", default="http://127.0.0.1:8000")
    ap.add_argument("--url", required=True, help="a public website you are allowed to audit")
    ap.add_argument("--keyword", required=True)
    ap.add_argument("--country", default="")
    ap.add_argument("--business", default="")
    ap.add_argument("--niche", default="")
    ap.add_argument("--email", required=True)
    ap.add_argument("--name", default="Demo user")
    ap.add_argument("--timeout", type=int, default=900, help="seconds to wait for the workflows")
    a = ap.parse_args()
    password = os.environ.get("DEMO_PASSWORD") or getpass.getpass("Password for the demo account: ")

    with httpx.Client(base_url=a.api, timeout=60) as c:
        r = c.post("/api/auth/register", json={"name": a.name, "email": a.email, "password": password})
        if r.status_code == 409:
            r = c.post("/api/auth/login", data={"username": a.email, "password": password})
            if r.status_code == 401:
                print(f"{a.email} already exists and the password does not match. Use another --email.")
                return 2
        r.raise_for_status()
        c.headers["Authorization"] = f"Bearer {r.json()['access_token']}"

        host = httpx.URL(a.url).host
        p = c.post("/api/projects", json={
            "project_name": f"Demo: {host}", "business_name": a.business or host, "niche": a.niche,
            "target_country": a.country, "main_keyword": a.keyword, "website_url": a.url}).raise_for_status().json()
        pid = p["id"]
        print(f"Project {pid} created for {a.url}")

        ids = {}
        for wf, inputs in WORKFLOWS:
            t = c.post(f"/api/projects/{pid}/workflows", json={"workflow": wf, "inputs": inputs}).raise_for_status().json()
            ids[t["id"]] = wf
            print(f"  started {wf} (task {t['id']})")

        deadline = time.time() + a.timeout
        while time.time() < deadline:
            tasks = {t["id"]: t for t in c.get(f"/api/projects/{pid}/tasks").raise_for_status().json()}
            left = [i for i in ids if tasks.get(i, {}).get("status") in ("queued", "running")]
            if not left:
                break
            time.sleep(5)
        for i, wf in ids.items():
            t = tasks.get(i, {})
            print(f"  {wf}: {t.get('status')}" + (f" - {t['error']}" if t.get("error") else ""))
        print(f"Open http://localhost:3000 and log in as {a.email} to see project {pid}.")
        return 0 if all(tasks.get(i, {}).get("status") in ("completed", "awaiting_approval") for i in ids) else 1


if __name__ == "__main__":
    sys.exit(main())
