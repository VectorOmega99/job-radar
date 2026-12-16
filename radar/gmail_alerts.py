#!/usr/bin/env python3
"""Read the job-alert emails already in YOUR Gmail (LinkedIn, Naukri, Instahyre, iimjobs...) and score them
with the same rules as the job boards. Writes data/local-jobs.json, which you load in the dashboard.

Runs on your own computer with read-only Gmail access. It reads the alert emails sites send you;
it never visits or scrapes LinkedIn or any job site. data/local-jobs.json is git-ignored.

Setup: same as Google's Gmail API quickstart. Put an OAuth "Desktop app" credentials.json in radar/,
then: pip install google-api-python-client google-auth-oauthlib
Usage: python3 radar/gmail_alerts.py --days 3
"""
import argparse
import base64
import html
import json
import os
import re
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fetch  # noqa: E402  (reuses the scoring rules)

SCOPES = ["https://www.googleapis.com/auth/gmail.readonly"]
QUERY = "from:(jobalerts-noreply@linkedin.com OR jobs-noreply@linkedin.com OR naukrialerts@naukri.com OR instahyre OR iimjobs OR hirist OR cutshort) newer_than:{d}d"
LINK = re.compile(r"https?://[^\s\"'<>]*(?:linkedin\.com/(?:comm/)?jobs/view/\d+|naukri\.com/job-listings-[^\s\"'<>?]+|instahyre\.com/job-[^\s\"'<>?]+|iimjobs\.com/j/[^\s\"'<>?]+)")


def text_of(payload):
    out, stack = {}, [payload]
    while stack:
        p = stack.pop(); stack.extend(p.get("parts", []) or [])
        data = (p.get("body") or {}).get("data")
        if data:
            out.setdefault(p.get("mimeType", ""), base64.urlsafe_b64decode(data.encode()).decode("utf-8", "replace"))
    if "text/plain" in out:
        return out["text/plain"]
    h = out.get("text/html", "")
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", h)
    return html.unescape(re.sub(r"<[^>]+>", " ", h))


def jobs_from_alert(body: str, sender: str, when: str):
    """Best effort: each job link, with the three non-empty lines before it as title / company / location."""
    lines = [l.strip() for l in body.splitlines()]
    jobs = []
    for i, line in enumerate(lines):
        m = LINK.search(line)
        if not m:
            continue
        ctx = [l for l in lines[max(0, i - 8):i] if l and not LINK.search(l) and not re.match(r"(?i)^(view job|apply|see all|\d+ (connections?|applicants?)|actively recruiting|promoted)", l)][-3:]
        if len(ctx) < 2:
            continue
        title, company, location = (ctx + ["", "", ""])[:3] if len(ctx) == 3 else (ctx[0], ctx[1], "")
        url = m.group(0).split("?")[0]
        jobs.append({"company": company[:80], "title": title[:120], "location": location[:80], "url": url, "posted": when, "text": "", "source": "Email alert (" + sender + ")", "id": "em-" + url[-40:]})
    return jobs


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(fetch.ROOT, "data", "local-jobs.json"))
    a = ap.parse_args()
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError:
        print("pip install google-api-python-client google-auth-oauthlib"); return 1
    here = os.path.dirname(os.path.abspath(__file__))
    tok, cred = os.path.join(here, "token.json"), os.path.join(here, "credentials.json")
    creds = Credentials.from_authorized_user_file(tok, SCOPES) if os.path.exists(tok) else None
    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not os.path.exists(cred):
                print("Put credentials.json in radar/ first (see the top of this file)."); return 1
            creds = InstalledAppFlow.from_client_secrets_file(cred, SCOPES).run_local_server(port=0)
        open(tok, "w").write(creds.to_json())
    svc = build("gmail", "v1", credentials=creds)
    msgs = svc.users().messages().list(userId="me", q=QUERY.format(d=a.days), maxResults=100).execute().get("messages", [])
    prof = json.load(open(os.path.join(fetch.ROOT, "config", "profile.json")))
    now, out, seen = datetime.now(timezone.utc), [], set()
    for m in msgs:
        full = svc.users().messages().get(userId="me", id=m["id"], format="full").execute()
        hdr = {h["name"].lower(): h["value"] for h in full["payload"].get("headers", [])}
        sender = re.sub(r".*@", "", hdr.get("from", "").strip("<> ")).split(".")[0]
        when = datetime.fromtimestamp(int(full["internalDate"]) / 1000, tz=timezone.utc).isoformat()
        for j in jobs_from_alert(text_of(full["payload"]), sender, when):
            if j["url"] in seen:
                continue
            seen.add(j["url"])
            sc, why = fetch.score(j, prof, now)
            if sc is None:
                continue
            j.update(score=sc, why=why, new=True, first_seen=now.date().isoformat(), snippet="")
            j.pop("text", None); out.append(j)
    json.dump({"meta": {"generated": now.isoformat(timespec="seconds"), "source": "gmail", "total": len(out)}, "jobs": out}, open(a.out, "w"), ensure_ascii=False, indent=1)
    print(f"{len(msgs)} alert emails, {len(out)} matching roles -> {a.out}. Load it with 'Add my email alerts' in the dashboard.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
