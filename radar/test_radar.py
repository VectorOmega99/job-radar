#!/usr/bin/env python3
"""Offline tests: fake boards in each provider's real response shape, run through fetch.py.
Also writes data/jobs.sample.json (fictional companies) for the dashboard's first load.
Run: python3 radar/test_radar.py
"""
import json
import os
import sys
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch  # noqa: E402

now = datetime.now(timezone.utc)
ms = lambda days: int((now - timedelta(days=days)).timestamp() * 1000)  # noqa: E731
isod = lambda days: (now - timedelta(days=days)).isoformat()  # noqa: E731

FAKE = {
    "https://boards-api.greenhouse.io/v1/boards/acmepay/jobs?content=true": {"jobs": [
        {"id": 1, "title": "Senior Product Manager, UPI Payments", "location": {"name": "Bengaluru, India"}, "absolute_url": "https://example.com/acmepay/1", "first_published": isod(2),
         "content": "&lt;p&gt;Own UPI payments and onboarding for 20M consumers. Experience with KYC, fraud and experimentation (A/B tests).&lt;/p&gt;"},
        {"id": 2, "title": "Product Marketing Manager", "location": {"name": "Bengaluru, India"}, "absolute_url": "https://example.com/acmepay/2", "first_published": isod(1), "content": "Launch campaigns."},
        {"id": 3, "title": "Senior Product Manager, UPI Payments", "location": {"name": "Mumbai, India"}, "absolute_url": "https://example.com/acmepay/3", "first_published": isod(2), "content": "Own UPI payments."},
    ]},
    "https://api.lever.co/v0/postings/northwind?mode=json": [
        {"id": "a1", "text": "Lead Product Manager - Wealth & Mutual Funds", "categories": {"location": "Remote - India", "allLocations": ["Remote - India"]}, "hostedUrl": "https://example.com/northwind/a1",
         "createdAt": ms(5), "descriptionPlain": "Build our investments and mutual fund platform. LLM-powered advice, personalisation and growth.", "lists": [{"text": "You have", "content": "<li>B2C fintech</li>"}], "workplaceType": "remote"},
        {"id": "a2", "text": "Associate Product Manager", "categories": {"location": "Pune"}, "hostedUrl": "https://example.com/northwind/a2", "createdAt": ms(3), "descriptionPlain": "Entry level."},
    ],
    "https://api.ashbyhq.com/posting-api/job-board/lumen?includeCompensation=false": {"jobs": [
        {"id": "x9", "title": "Product Manager, Credit Risk & Collections", "location": "Gurugram", "secondaryLocations": [{"location": "Bengaluru"}], "isRemote": False, "isListed": True,
         "jobUrl": "https://example.com/lumen/x9", "publishedAt": isod(20), "descriptionPlain": "Lending, credit and collections; machine learning risk models; compliance."},
        {"id": "x10", "title": "Group Product Manager, AI Platform", "location": "Singapore", "isRemote": True, "isListed": True, "jobUrl": "https://example.com/lumen/x10", "publishedAt": isod(6),
         "descriptionPlain": "Agentic AI, evals and LLM platform for consumer apps."},
    ]},
}


def fake_get(url):
    if url not in FAKE:
        raise fetch.urllib.error.URLError("404 board not found")
    return FAKE[url]


def main():
    fetch.get_json = fake_get
    fetch.time.sleep = lambda s: None
    root = fetch.ROOT
    cfg = os.path.join("/tmp", "jr-companies.json")
    json.dump({"companies": [{"name": "Acme Pay (fictional)", "ats": "greenhouse", "board": "acmepay"}, {"name": "Northwind Wealth (fictional)", "ats": "lever", "board": "northwind"},
                             {"name": "Lumen Credit (fictional)", "ats": "ashby", "board": "lumen"}, {"name": "Missing Co", "ats": "lever", "board": "nope"}]}, open(cfg, "w"))
    out = os.path.join(root, "data", "jobs.sample.json")
    sys.argv = ["fetch.py", "--companies", cfg, "--out", out]
    fetch.main()
    d = json.load(open(out))
    titles = {j["title"]: j for j in d["jobs"]}
    assert "Product Marketing Manager" not in titles, "excluded titles must be dropped"
    assert "Associate Product Manager" not in titles, "APM must be dropped"
    upi = titles["Senior Product Manager, UPI Payments"]
    assert upi.get("other_locations") == ["Mumbai, India"], "same role in two cities should merge"
    assert upi["score"] >= 80, upi
    assert "Location fits" in upi["why"] and "Senior level" in upi["why"]
    assert titles["Lead Product Manager - Wealth & Mutual Funds"]["score"] > titles["Group Product Manager, AI Platform"]["score"], "India-remote should beat Singapore"
    assert [h for h in d["meta"]["companies"] if h["company"] == "Missing Co"][0]["ok"] is False
    d["meta"]["sample"] = True
    json.dump(d, open(out, "w"), ensure_ascii=False, indent=1)
    print("ok:", ", ".join(f"{j['title']} ({j['score']})" for j in d["jobs"]))


if __name__ == "__main__":
    main()
