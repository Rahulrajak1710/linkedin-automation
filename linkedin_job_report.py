"""Collect public LinkedIn job cards and build a Word report. No login or applications."""
import csv
import json
import re
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlencode, urlsplit

import requests
from bs4 import BeautifulSoup
from docx import Document
from docx.shared import Inches, Pt, RGBColor
from zoneinfo import ZoneInfo

INDIA_TZ = ZoneInfo("Asia/Kolkata")
GUEST_SEARCH = "https://www.linkedin.com/jobs-guest/jobs/api/seeMoreJobPostings/search"
PUBLIC_SEARCH = "https://www.linkedin.com/jobs/search/"
ROLES = ["DevOps Engineer", "Site Reliability Engineer", "Cloud Engineer", "Platform Engineer", "CloudOps Engineer"]
ROLE_PATTERNS = {
    "DevOps Engineer": r"\bdev[\s-]*ops\b",
    "Site Reliability Engineer": r"\b(?:site reliability|sre)\b",
    "Cloud Engineer": r"\bcloud (?:infrastructure |systems? )?engineer\b",
    "Platform Engineer": r"\bplatform (?:infrastructure |systems? )?engineer\b",
    "CloudOps Engineer": r"\bcloud[\s-]*ops\b|\bcloud operations\b",
}
MAX_PER_ROLE = 20
MAX_PAGES_PER_ROLE = 6
PAGE_SIZE = 10
EXCLUDED_TITLES = ["intern", "fresher", "director", "principal", "staff engineer", "senior manager", "engineering manager"]
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; PersonalJobDigest/1.0)", "Accept-Language": "en-US,en;q=0.9"}


def search_url(role):
    return PUBLIC_SEARCH + "?" + urlencode({
        "keywords": role, "location": "India", "f_TPR": "r86400", "sortBy": "DD"
    })


def txt(node):
    return node.get_text(" ", strip=True) if node else ""


def clean_job_url(href):
    if href.startswith("/"):
        href = "https://www.linkedin.com" + href
    if urlsplit(href).hostname not in ("linkedin.com", "www.linkedin.com"):
        return ""
    match = re.search(r"/jobs/view/(?:[^/]*-)?(\d{7,})/?$", urlsplit(href).path)
    return "https://www.linkedin.com/jobs/view/" + match.group(1) + "/" if match else ""


def posted_info(card, now):
    node = card.select_one("time")
    if not node:
        return "Not shown", "unconfirmed"
    label = txt(node) or node.get("datetime", "") or "Not shown"
    value = (node.get("datetime") or "").strip()
    if value:
        try:
            moment = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if moment.tzinfo:
                elapsed = now - moment.astimezone(timezone.utc)
                return label, ("confirmed" if timedelta(seconds=-60) <= elapsed <= timedelta(hours=24) else "old")
        except ValueError:
            pass
    lowered = label.lower()
    if any(s in lowered for s in ("day ago", "days ago", "week ago", "weeks ago", "month ago")):
        return label, "old"
    if any(s in lowered for s in ("just now", "minute ago", "minutes ago", "hour ago", "hours ago", "today")):
        match = re.search(r"(\d+)\s*hours?", lowered)
        if match and int(match.group(1)) >= 24:
            return label, "old"
        return label, "relative"
    # Date-only values cannot prove exact 24-hour freshness.
    return label, "filter only"


def parse_cards(markup, now, role):
    soup = BeautifulSoup(markup, "html.parser")
    jobs, raw_urls = [], set()
    for card in soup.select("li, div.base-card"):
        anchor = card.select_one("a.base-card__full-link, a[href*='/jobs/view/']")
        url = clean_job_url(anchor.get("href", "")) if anchor else ""
        title = txt(card.select_one("h3.base-search-card__title, h3"))
        company = txt(card.select_one("h4.base-search-card__subtitle, h4"))
        location = txt(card.select_one(".job-search-card__location"))
        if not url or url in raw_urls:
            continue
        raw_urls.add(url)
        if not (title and company):
            continue
        t = title.lower()
        c = re.sub(r"\s+", "", company.lower())
        if not re.search(ROLE_PATTERNS[role], t):
            continue
        if any(term in t for term in EXCLUDED_TITLES):
            continue
        if "incred" in c:
            continue
        posted, confidence = posted_info(card, now)
        if confidence not in ("confirmed", "relative"):
            continue
        jobs.append({
            "role": role, "title": title, "company": company, "location": location or "India",
            "posted": posted, "posted_confidence": confidence, "url": url,
            "experience": "Not verified (read full posting)", "salary": "Not provided"
        })
    return jobs, raw_urls


def collect(now):
    results, seen, warnings = [], set(), []
    session = requests.Session()
    session.headers.update(HEADERS)
    blocked = False
    for role in ROLES:
        if blocked:
            warnings.append(f"{role}: Search skipped because LinkedIn restricted access.")
            continue
        count, page_urls = 0, set()
        for page in range(MAX_PAGES_PER_ROLE):
            params = {
                "keywords": role, "location": "India",
                "f_TPR": "r86400", "sortBy": "DD", "start": page * PAGE_SIZE
            }
            try:
                response = session.get(GUEST_SEARCH, params=params, timeout=20)
                response.raise_for_status()
                jobs, raw_urls = parse_cards(response.text, now, role)
                print(f"{role}, page {page + 1}: {len(raw_urls)} public cards, {len(jobs)} matching fresh cards", flush=True)
                for job in jobs:
                    if job["url"] not in seen:
                        seen.add(job["url"])
                        results.append(job)
                        count += 1
                        if count == MAX_PER_ROLE:
                            break
                if count == MAX_PER_ROLE or not (raw_urls - page_urls):
                    break
                page_urls.update(raw_urls)
            except requests.RequestException as exc:
                code = getattr(getattr(exc, "response", None), "status_code", "unavailable")
                warnings.append(f"{role}: LinkedIn public search unavailable (HTTP {code}).")
                if code in (401, 403, 429, 999):
                    blocked = True
                break
            time.sleep(1)
        else:
            warnings.append(f"{role}: Reached the {MAX_PAGES_PER_ROLE}-page search limit; more jobs may exist.")
        print(f"{role}: {count}/{MAX_PER_ROLE} unique jobs collected", flush=True)
    session.close()
    return results, warnings


def make_report(jobs, warnings, now):
    out = Path("reports")
    out.mkdir(exist_ok=True)
    today = now.astimezone(INDIA_TZ).strftime("%Y-%m-%d")
    base = out / ("linkedin_jobs_" + today)
    counts = {role: sum(job["role"] == role for job in jobs) for role in ROLES}
    (out / (base.name + ".json")).write_text(
        json.dumps({"generated_utc": now.isoformat(), "jobs": jobs, "counts_by_role": counts, "maximum_per_role": MAX_PER_ROLE, "warnings": warnings},
                   ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / (base.name + ".csv")).open("w", newline="", encoding="utf-8-sig") as stream:
        columns = ["role", "title", "company", "location", "posted", "posted_confidence", "experience", "salary", "url"]
        writer = csv.DictWriter(stream, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(jobs)
    doc = Document()
    section = doc.sections[0]
    section.top_margin = section.bottom_margin = Inches(.7)
    section.left_margin = section.right_margin = Inches(.8)
    doc.styles["Normal"].font.name = "Aptos"
    doc.styles["Normal"].font.size = Pt(10)
    doc.styles["Title"].font.color.rgb = RGBColor(23, 61, 108)
    doc.add_heading("LinkedIn Jobs | Past 24 Hours", 0)
    doc.add_paragraph(f"Generated: {now.astimezone(INDIA_TZ):%d %b %Y, %I:%M %p} IST | India | {len(jobs)} jobs")
    doc.add_paragraph("DevOps, SRE, Cloud, CloudOps and Platform Engineering. InCred excluded. Duplicates removed.")
    doc.add_paragraph(
        "LinkedIn\'s last-24h public search filter is used. Only fresh relative or timestamped listings are included. "
        "Experience requirements and salaries must be checked on the full posting; none are guessed."
    )
    doc.add_heading("Results by role", level=2)
    summary = doc.add_table(rows=1, cols=3)
    summary.style = "Light Shading Accent 1"
    for cell, title in zip(summary.rows[0].cells, ("Job role", "Found", "Maximum")):
        cell.text = title
    for role, count in counts.items():
        for cell, value in zip(summary.add_row().cells, (role, str(count), str(MAX_PER_ROLE))):
            cell.text = value
    for cell, value in zip(summary.add_row().cells, ("Total", str(len(jobs)), str(MAX_PER_ROLE * len(ROLES)))):
        cell.text = value
    doc.add_paragraph("Each role is capped at 20 unique jobs. Public search may be incomplete or restricted; fewer results do not prove no more openings exist.")
    if warnings:
        doc.add_heading("Source access warnings", level=2)
        for warning in warnings:
            doc.add_paragraph(warning, style="List Bullet")
    if not jobs:
        doc.add_heading("No matching public listings collected", level=2)
        doc.add_paragraph("LinkedIn may restrict automated public search. Zero results do not mean zero jobs. Try the search links below.")
    else:
        doc.add_heading("Job listings", level=2)
        for idx, job in enumerate(jobs, 1):
            doc.add_heading(f"{idx}. {job['title']} — {job['company']}", level=3)
            doc.add_paragraph(f"Role: {job['role']} | Location: {job['location']} | Posted: {job['posted']} ({job['posted_confidence']})")
            doc.add_paragraph(f"Experience: {job['experience']} | Salary: {job['salary']}")
            doc.add_paragraph("Apply / view: " + job["url"])
    doc.add_heading("Open LinkedIn searches (24 hours)", level=2)
    for role in ROLES:
        doc.add_paragraph(f"{role}: {search_url(role)}")
    doc.save(str(base) + ".docx")
    print(f"Report created: {len(jobs)} jobs; {len(warnings)} source warnings", flush=True)


if __name__ == "__main__":
    current = datetime.now(timezone.utc)
    matches, issues = collect(current)
    make_report(matches, issues, current)
