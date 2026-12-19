import unittest
from collections import Counter
from datetime import datetime, timezone
from unittest.mock import Mock, patch

import linkedin_job_report as report


class JobLimitTests(unittest.TestCase):
    def collect_with(self, provider):
        def parse(key, now, role):
            return provider(role, key)

        session = Mock()
        def get(url, params, timeout):
            response = Mock()
            response.text = params["start"]
            return response
        session.get.side_effect = get
        with patch.object(report.requests, "Session", return_value=session), \
             patch.object(report, "parse_cards", side_effect=parse), \
             patch.object(report.time, "sleep"):
            return report.collect(datetime.now(timezone.utc))

    def test_up_to_twenty_per_role(self):
        def provider(role, start):
            urls = {f"{role}-{i}" for i in range(start, start + 10)}
            return [{"url": url, "role": role} for url in sorted(urls)], urls
        jobs, warnings = self.collect_with(provider)
        self.assertEqual(len(jobs), 100)
        self.assertEqual(Counter(job["role"] for job in jobs),
                         {role: 20 for role in report.ROLES})
        self.assertFalse(warnings)

    def test_filtered_page_does_not_stop_search(self):
        def provider(role, start):
            if start == 0:
                return [], {role + "-irrelevant"}
            if start == 10:
                url = role + "-fresh"
                return [{"url": url, "role": role}], {url}
            return [], set()
        jobs, warnings = self.collect_with(provider)
        self.assertEqual(len(jobs), 5)
        self.assertFalse(warnings)

    def test_zero_results_is_valid(self):
        jobs, warnings = self.collect_with(lambda role, start: ([], set()))
        self.assertEqual(jobs, [])
        self.assertFalse(warnings)

    def test_duplicates_across_roles(self):
        def provider(role, start):
            if start == 0:
                return [{"url": "same-job", "role": role}], {"same-job"}
            return [], set()
        jobs, _ = self.collect_with(provider)
        self.assertEqual(len(jobs), 1)


if __name__ == "__main__":
    unittest.main()
