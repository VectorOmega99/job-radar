#!/usr/bin/env python3
"""Job Radar: pull open roles from public company job boards, score them against your profile,
and write data/jobs.json for the dashboard.

Sources are the public job-board APIs that Greenhouse, Lever and Ashby publish for exactly this
purpose (no sign-in, no scraping). LinkedIn is never touched.

Usage:
    python3 radar/fetch.py                       # uses config/companies.json and config/profile.json
    python3 radar/fetch.py --out data/jobs.json --keep-days 45
Needs only the Python standard library. A GitHub Action runs it every morning (see .github/workflows).
"""
import argparse
import html
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = {"User-Agent": "job-radar/1.0 (+https://github.com/VectorOmega99/job-radar)"}


def get_json(url: str):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=40) as r:
        return json.loads(r.read().decode("utf-8"))


def strip(s: str) -> str:
    s = html.unescape(s or "")
    s = re.sub(r"(?is)<(script|style).*?</\1>", " ", s)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).strip()


def iso(v):
    if v is None or v == "":
        return None
    if isinstance(v, (int, float)):
        return datetime.fromtimestamp(v / 1000 if v > 1e11 else v, tz=timezone.utc).isoformat()
    try:
        return datetime.fromisoformat(str(v).replace("Z", "+00:00")).astimezone(timezone.utc).isoformat()
    except ValueError:
        return None


# ---------- connectors: each returns a list of normalised jobs ----------
def greenhouse(board: str, company: str):
    d = get_json(f"https://boards-api.greenhouse.io/v1/boards/{board}/jobs?content=true")
    return [{"company": company, "title": j.get("title", "").strip(), "location": (j.get("location") or {}).get("name", ""),
             "url": j.get("absolute_url", ""), "posted": iso(j.get("first_published") or j.get("updated_at")),
             "text": strip(j.get("content", ""))[:6000], "source": "Greenhouse", "id": f"gh-{board}-{j.get('id')}"} for j in d.get("jobs", [])]


def lever(board: str, company: str):
    d = get_json(f"https://api.lever.co/v0/postings/{board}?mode=json")
    out = []
    for j in d:
        cat = j.get("categories") or {}
        lists = " ".join(strip(x.get("content", "")) for x in j.get("lists", []) or [])
        loc = ", ".join(cat.get("allLocations") or []) or cat.get("location", "")
        if j.get("workplaceType") == "remote" and "remote" not in loc.lower():
            loc = (loc + " (Remote)").strip()
        out.append({"company": company, "title": (j.get("text") or "").strip(), "location": loc, "url": j.get("hostedUrl", ""),
                    "posted": iso(j.get("createdAt")), "text": (j.get("descriptionPlain", "") + " " + lists)[:6000], "source": "Lever", "id": f"lv-{board}-{j.get('id')}"})
    return out


def ashby(board: str, company: str):
    d = get_json(f"https://api.ashbyhq.com/posting-api/job-board/{board}?includeCompensation=false")
    out = []
    for j in d.get("jobs", []):
        if j.get("isListed") is False:
            continue
        locs = [j.get("location") or ""] + [(x or {}).get("location", "") for x in j.get("secondaryLocations") or []]
        loc = ", ".join(x for x in locs if x) + (" (Remote)" if j.get("isRemote") else "")
        out.append({"company": company, "title": (j.get("title") or "").strip(), "location": loc, "url": j.get("jobUrl", ""),
                    "posted": iso(j.get("publishedAt")), "text": (j.get("descriptionPlain") or "")[:6000], "source": "Ashby", "id": f"ab-{board}-{j.get('id')}"})
    return out


CONNECTORS = {"greenhouse": greenhouse, "lever": lever, "ashby": ashby}


# ---------- scoring ----------
def has(text: str, term: str) -> bool:
    return re.search(r"(?<![a-z0-9])" + re.escape(term.lower()) + r"(?![a-z0-9])", text) is not None


def score(job: dict, prof: dict, now: datetime):
    """Return (score 0-100, reasons) or (None, reason) when the title is out of scope."""
    t, loc, body = job["title"].lower(), job["location"].lower(), (job["title"] + " " + job["text"]).lower()
    if not any(has(t, w) for w in prof["title_include"]) or any(has(t, w) for w in prof["title_exclude"]):
        return None, "title out of scope"
    why, s = [], 0
    s += 35; why.append("Product role")
    if any(has(t, w.strip()) for w in prof["seniority_bonus"]):
        s += 15; why.append("Senior level")
    if any(w in loc for w in prof["locations_ok"]):
        s += 15; why.append("Location fits")
    elif any(w in loc for w in prof.get("locations_elsewhere", [])):
        s -= 25; why.append("Based outside your locations")
    elif any(w in loc for w in prof["locations_maybe"]) or not loc:
        s += 7; why.append("Remote or unclear location")
    hits = sorted(((w, kw) for kw, w in prof["keywords"].items() if has(body, kw)), reverse=True)
    kw_pts = min(30, sum(w for w, _ in hits) * 1.5)
    s += kw_pts
    if job.get("posted"):
        age = (now - datetime.fromisoformat(job["posted"])).days
        if age <= 7:
            s += 5; why.append("Posted this week")
        job["age_days"] = age
    return round(max(0, min(100, s))), why + ([f"Mentions {', '.join(k for _, k in hits[:5])}"] if hits else [])


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--companies", default=os.path.join(ROOT, "config", "companies.json"))
    ap.add_argument("--profile", default=os.path.join(ROOT, "config", "profile.json"))
    ap.add_argument("--out", default=os.path.join(ROOT, "data", "jobs.json"))
    ap.add_argument("--keep-days", type=int, default=60, help="drop postings older than this")
    a = ap.parse_args()
    companies = json.load(open(a.companies))["companies"]
    prof = json.load(open(a.profile))
    now = datetime.now(timezone.utc)

    prev = {}
    if os.path.exists(a.out):
        try:
            old = json.load(open(a.out))
            if not old.get("meta", {}).get("sample"):
                prev = {j["id"]: j.get("first_seen") for j in old.get("jobs", [])}
        except (ValueError, KeyError):
            prev = {}

    jobs, health = [], []
    for c in companies:
        fn = CONNECTORS.get(c["ats"])
        try:
            if not fn:
                raise ValueError(f"unknown ats {c['ats']}")
            found = fn(c["board"], c["name"])
            kept = 0
            for j in found:
                sc, why = score(j, prof, now)
                if sc is None or sc < prof.get("min_score_to_show", 0):
                    continue
                if j.get("age_days") is not None and j["age_days"] > a.keep_days:
                    continue
                j["score"], j["why"] = sc, why
                j["first_seen"] = prev.get(j["id"]) or now.date().isoformat()
                j["new"] = j["id"] not in prev
                j["snippet"] = j.pop("text")[:400]
                jobs.append(j); kept += 1
            health.append({"company": c["name"], "ats": c["ats"], "ok": True, "postings": len(found), "matched": kept})
        except (urllib.error.URLError, ValueError, TimeoutError, json.JSONDecodeError) as e:
            health.append({"company": c["name"], "ats": c["ats"], "ok": False, "error": str(e)[:160]})
        time.sleep(0.5)

    # de-duplicate the same role posted in several cities by the same company
    seen, unique = {}, []
    for j in sorted(jobs, key=lambda x: -x["score"]):
        k = (j["company"].lower(), re.sub(r"[^a-z ]", "", j["title"].lower()).strip())
        if k in seen:
            seen[k]["other_locations"] = sorted(set(seen[k].get("other_locations", []) + [j["location"]]))
            continue
        seen[k] = j; unique.append(j)

    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    meta = {"generated": now.isoformat(timespec="seconds"), "companies": health, "total": len(unique), "new": sum(1 for j in unique if j["new"])}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "jobs": unique}, f, ensure_ascii=False, indent=1)
    ok = sum(1 for h in health if h["ok"])
    print(f"{ok}/{len(health)} boards read, {len(unique)} matching roles ({meta['new']} new) -> {a.out}")
    for h in health:
        print(" ", h["company"], "ok" if h["ok"] else "FAILED", h.get("postings", ""), h.get("matched", h.get("error", "")))
    return 0


if __name__ == "__main__":
    sys.exit(main())
