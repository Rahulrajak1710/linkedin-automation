# LinkedIn past-24-hours job report

This feature is **separate** from the existing LinkedIn networking script. It does not log in, send invitations, apply for jobs, or send emails.

**When:** Approximately 9 AM IST daily, or manually from **Actions → LinkedIn 24h Job Report → Run workflow**. GitHub scheduled jobs may start later when busy.

**What:** Searches public LinkedIn job cards for India: DevOps Engineer, Site Reliability Engineer, Cloud Engineer, Platform Engineer and CloudOps Engineer. Requests LinkedIn's last-24-hours filter and newest-first sorting; excludes InCred, fresher/intern and obvious manager/staff positions; removes duplicate URLs across roles. Each of the five roles is capped at 20 unique jobs (100 total). Searches up to six pages per role and keeps going past non-matching pages; stops on empty/repeated pages or source access restrictions. Fewer jobs, including zero, are valid results. The Word report includes a per-role count table and CSV/JSON list each job's role.

**Get your document:** After a completed run, open its **Summary → Artifacts → linkedin-jobs-24h** and download the ZIP. It includes a **Word .docx** report, a CSV list and a JSON file.

**Limitations:** This is a best-effort public search, not LinkedIn's official job-data API. It may return incomplete results or be blocked on GitHub-hosted runners. A zero-job report doesn't prove no jobs exist. The report includes LinkedIn 24-hour filtered search links as a fallback. Precise posting time is not always public; listings without a fresh timestamp or recent relative label are excluded. Relative times are marked. Experience requirements (2–3 years) and salaries are not always visible in public cards, so they are **not verified** and the full posting must be checked.

**Test:** `python -m unittest test_linkedin_job_report.py` (after installing the workflow dependencies).

**Security:** The new workflow uses a GitHub-hosted runner. Your laptop can be off. No LinkedIn login or GitHub Secrets are needed. Existing networking workflows remain untouched.
