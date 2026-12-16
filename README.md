# Job Radar

**Product-manager roles from company job boards, fetched every morning, scored against what you're looking for, best matches first.**

[Open the live dashboard](https://vectoromega99.github.io/job-radar/) · refreshed daily by a GitHub Action.

Job sites bury the roles you want under hundreds you don't. Most good companies publish every opening on their own careers board (Greenhouse, Lever or Ashby), each with a public API for exactly this. Job Radar reads those boards, throws out what isn't a fit, scores the rest, and tells you what's new since you last looked.

## How it works

```mermaid
flowchart LR
    A[config/companies.json<br/>boards to watch] --> B[radar/fetch.py<br/>Greenhouse · Lever · Ashby APIs]
    B --> C[Filter titles<br/>PM, not APM / marketing / design]
    C --> D[Score 0-100<br/>config/profile.json]
    D --> E[Merge same role<br/>across cities]
    E --> F[data/jobs.json]
    F --> G[Dashboard]
    H[radar/gmail_alerts.py<br/>your LinkedIn / Naukri alert emails] -.local only.-> G
```

| Part | Points | Rule |
| --- | --- | --- |
| Product role | 35 | Title says product manager / owner / lead, and isn't APM, intern, marketing, design or analyst |
| Seniority | 15 | Senior, lead, principal, staff, group, head or director |
| Location | 15 | Bengaluru or India (7 for remote or unclear) |
| Domain words | up to 30 | Weighted keywords (payments, UPI, lending, broking, KYC, fraud, AI/LLM, growth…) in the title and description |
| Freshness | 5 | Posted in the last 7 days |

Every rule and weight is in [`config/profile.json`](config/profile.json); change it for your own search.

## The dashboard

- Roles ranked by score, with the reasons ("Senior level", "Location fits", "Mentions upi, payments, kyc").
- "New since my last visit", search, company and minimum-score filters.
- Save roles and track the stage (applied, referral asked, interviewing, offer); hide ones you've ruled out. Stored in your browser.
- Board health: which boards were read and how many roles each produced.
- CSV export.

## Run it yourself

```bash
python3 radar/fetch.py          # standard library only; writes data/jobs.json
python3 radar/test_radar.py     # offline tests against fake boards in each provider's format
python3 -m http.server          # then open http://localhost:8000
```

To add your email alerts (LinkedIn, Naukri, Instahyre, iimjobs): `python3 radar/gmail_alerts.py` with read-only Gmail access (setup at the top of the script), then "Add my email alerts" in the dashboard. That file stays on your computer.

## What it never does

No scraping, no sign-ins, no LinkedIn access, no auto-apply. It reads public job-board APIs and your own inbox, and links every role to the company's own careers page.

## Product decisions

1. **Go to the source.** Company boards are complete, current and structured; aggregators are none of those.
2. **Filter hard, then score.** A wrong-title role at 70 is still noise, so title rules gate everything.
3. **Explain every score.** You trust a ranking you can read.
4. **"New since last visit" is the main view,** because the job is a daily habit, not a search.
5. **Config, not code.** Anyone can retarget it by editing two JSON files.

## What I'd build next

- Learn the weights from the roles you save and hide.
- A short daily email digest from the same data.
- Salary bands where boards publish them (Ashby often does).

Built by [Supratim Pal](https://vectoromega99.github.io) with Claude. MIT licence.
