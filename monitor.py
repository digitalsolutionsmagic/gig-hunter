#!/usr/bin/env python3
"""Scan Reddit RSS feeds for matching gigs; open a GitHub issue and log them in leads.md."""
import html, json, os, re, sys, time, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone

# One combined feed = one request, to stay under Reddit's rate limit
FEEDS = ["forhire+slavelabour+Web3Jobs"]
TAG = re.compile(r"^\s*\[\s*(hiring|task)\s*\]", re.I)
KEYWORDS = re.compile(r"\b(automat\w*|scripts?|scripting|python|data|csv|excel|scrap(?:e|er|ers|ing)|ai|bots?|notion)\b", re.I)
ATOM = "{http://www.w3.org/2005/Atom}"
UA = "linux:dsm-gig-hunter:1.0 (personal RSS reader)"
LEADS = "leads.md"


def fetch(sub):
    url = f"https://www.reddit.com/r/{sub}/new/.rss?limit=100"
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=30) as r:
                return ET.fromstring(r.read())
        except Exception as e:
            print(f"r/{sub} attempt {attempt + 1}: {e}")
            if attempt < 2:
                time.sleep(60 * (attempt + 1))
    return None


def clean(text):
    text = " ".join(text.split()).replace("@", "(at)")
    return re.sub(r"([\[\]<>`*_|#])", r"\\\1", text)


def parse(root, seen):
    found = []
    for e in root.findall(f"{ATOM}entry"):
        title = e.findtext(f"{ATOM}title", "")
        link_el = e.find(f"{ATOM}link")
        link = link_el.get("href", "") if link_el is not None else ""
        body = html.unescape(re.sub(r"<[^>]+>", " ", e.findtext(f"{ATOM}content", "")))
        body = re.sub(r"https?://\S+", " ", body)
        if not link.startswith("https://www.reddit.com/r/") or link in seen or not TAG.match(title):
            continue
        hits = sorted({m.lower() for m in KEYWORDS.findall(f"{title} {body}")})
        if hits:
            date = (e.findtext(f"{ATOM}published") or e.findtext(f"{ATOM}updated") or "")[:10]
            found.append((date, link.split("/")[4], clean(title), link, ", ".join(hits)))
            seen.add(link)
    return found


def open_issue(leads):
    repo, token = os.environ.get("GITHUB_REPOSITORY"), os.environ.get("GITHUB_TOKEN")
    if not (repo and token):
        return
    now = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    lines = [f"- [{t}]({u}) — r/{s}, {d} ({k})" for d, s, t, u, k in leads]
    body = f"@{repo.split('/')[0]}\n\n" + "\n".join(lines) + "\n\nSafety: never pay a fee to get a job or share wallet keys."
    data = json.dumps({"title": f"{len(leads)} new lead(s) - {now}", "body": body[:60000]}).encode()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/issues", data=data,
        headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json", "User-Agent": UA})
    urllib.request.urlopen(req, timeout=30).close()


def main():
    old = open(LEADS, encoding="utf-8").read() if os.path.exists(LEADS) else "# Leads\n"
    seen = set(re.findall(r"\((https://www\.reddit\.com/[^)\s]+)\)", old))
    leads, ok = [], 0
    for sub in FEEDS:
        root = fetch(sub)
        if root is not None:
            ok += 1
            found = parse(root, seen)
            print(f"r/{sub}: {len(root.findall(ATOM + 'entry'))} posts, {len(found)} new matches")
            leads += found
    if leads:
        open_issue(leads)
        with open(LEADS, "w", encoding="utf-8") as f:
            f.write(old + "".join(f"\n- {d} | r/{s} | [{t}]({u}) | {k}" for d, s, t, u, k in leads) + "\n")
    print(f"feeds ok: {ok}/{len(FEEDS)}, new leads: {len(leads)}")
    if ok == 0:
        sys.exit("All feeds failed (Reddit may be blocking this runner).")


if __name__ == "__main__":
    main()
