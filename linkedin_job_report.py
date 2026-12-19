"""Collect public LinkedIn job cards and build a Word report. No login or applications."""
import csv
import json
import os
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
ROLE_KEYWORDS = ["devops", "site reliability", "sre", "cloud engineer", "platform engineer", "cloudops"]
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
    match = re.search(r"/jobs/view/[^?]*?(\d{7,})", href)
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


def parse_cards(markup, now):
    soup = BeautifulSoup(markup, "html.parser")
    jobs = []
    for card in soup.select("li, div.base-card"):
        anchor = card.select_one("a.base-card__full-link, a[href*='/jobs/view/']")
        url = clean_job_url(anchor.get("href", "")) if anchor else ""
        title = txt(card.select_one("h3.base-search-card__title, h3"))
        company = txt(card.select_one("h4.base-search-card__subtitle, h4"))
        location = txt(card.select_one(".job-search-card__location"))
        if not (url and title and company):
            continue
        t = title.lower()
        c = re.sub(r"\s+", "", company.lower())
        if not any(term in t for term in ROLE_KEYWORDS):
            continue
        if any(term in t for term in EXCLUDED_TITLES):
            continue
        if "incred" in c:
            continue
        posted, confidence = posted_info(card, now)
        if confidence in ("old", "unconfirmed"):
            continue
        jobs.append({
            "title": title, "company": company, "location": location or "India",
            "posted": posted, "posted_confidence": confidence, "url": url,
            "experience": "Not verified (read full posting)", "salary": "Not provided"
        })
    return jobs


def collect(now):
    results, seen, warnings = [], set(), []
    session = requests.Session()
    session.headers.update(HEADERS)
    for role in ROLES:
        for page in range(2):
            params = {
                "keywords": role, "location": "India",
                "f_TPR": "r86400", "sortBy": "DD", "start": page * 10
            }
            try:
                response = session.get(GUEST_SEARCH, params=params, timeout=20)
                response.raise_for_status()
                jobs = parse_cards(response.text, now)
                print(f"{role}, page {page + 1}: {len(jobs)} matching cards", flush=True)
                for job in jobs:
                    if job["url"] not in seen:
                        seen.add(job["url"])
                        results.append(job)
                if not jobs:
                    break
            except requests.RequestException as exc:
                code = getattr(getattr(exc, "response", None), "status_code", "unavailable")
                warnings.append(f"{role}: LinkedIn public search unavailable (HTTP {code}).")
                break
            time.sleep(1)
    return results, warnings


def make_report(jobs, warnings, now):
    out = Path("reports")
    out.mkdir(exist_ok=True)
    today = now.astimezone(INDIA_TZ).strftime("%Y-%m-%d")
    base = out / ("linkedin_jobs_" + today)
    (out / (base.name + ".json")).write_text(
        json.dumps({"generated_utc": now.isoformat(), "jobs": jobs, "warnings": warnings},
                   ensure_ascii=False, indent=2), encoding="utf-8"
    )
    with (out / (base.name + ".csv")).open("w", newline="", encoding="utf-8-sig") as stream:
        columns = ["title", "company", "location", "posted", "posted_confidence", "experience", "salary", "url"]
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
        "LinkedIn's last-24h public search filter is used. Exact posting times are sometimes unavailable. "
        "Experience requirements and salaries must be checked on the full posting; none are guessed."
    )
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
            doc.add_paragraph(f"Location: {job['location']} | Posted: {job['posted']} ({job['posted_confidence']})")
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
