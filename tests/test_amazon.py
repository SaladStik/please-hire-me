import json
import unittest

import httpx

from jobpilot.amazon import discover_amazon
from jobpilot.discovery import DiscoveryError


def posting(job_id="123"):
    return {
        "id": "internal-uuid", "id_icims": job_id,
        "title": "Software Development Engineer Intern - Summer 2027",
        "job_path": f"/en/jobs/{job_id}/software-development-engineer-intern",
        "url_next_step": f"https://account.amazon.jobs/jobs/{job_id}/apply",
        "description": "<p>Fall 2027 may also be available.</p>",
        "basic_qualifications": "Python<br/>Data structures",
        "preferred_qualifications": "Previous internship",
        "posted_date": "September 17, 2026", "updated_time": "8 days",
        "normalized_location": "Seattle, WA, USA", "country_code": "USA",
        "locations": [json.dumps({"normalizedLocation": "Seattle, WA, USA", "type": "ONSITE"}), json.dumps({"normalizedLocation": "New York, NY, USA", "type": "ONSITE"})],
        "job_schedule_type": "full-time",
    }


class AmazonTests(unittest.TestCase):
    def client(self, respond):
        return httpx.Client(transport=httpx.MockTransport(respond))

    def test_normalizes_source_dates_urls_and_all_locations(self):
        with self.client(lambda _: httpx.Response(200, json={"error": None, "hits": 1, "jobs": [posting()]})) as client:
            result = discover_amazon({}, client=client)
        job = result[0]
        self.assertEqual(job["id"], "amazon:123")
        self.assertEqual(job["published_at"], "2026-09-17")
        self.assertEqual(job["published_at_precision"], "day")
        self.assertIsNone(job["source_updated_at"])
        self.assertEqual(job["source_updated_relative"], "8 days")
        self.assertIn("Fall 2027", job["description"])
        self.assertIn("Python", job["description"])
        self.assertIn("Previous internship", job["description"])
        self.assertEqual(job["location"], "Seattle, WA, USA; New York, NY, USA")
        self.assertEqual(job["apply_url"], "https://account.amazon.jobs/jobs/123/apply")
        self.assertEqual(job["employment_type"], "Intern")
        self.assertFalse(job["discovery_limited"])

    def test_pagination_uses_offsets_and_honors_max_jobs(self):
        calls = []
        def respond(request):
            offset, size = int(request.url.params["offset"]), int(request.url.params["result_limit"])
            calls.append((offset, size))
            return httpx.Response(200, json={"hits": 100, "jobs": [posting(str(index + 1)) for index in range(offset, offset + size)]})
        with self.client(respond) as client:
            result = discover_amazon({"page_size": 2, "max_pages": 3, "max_jobs": 5}, client=client)
        self.assertEqual(calls, [(0, 2), (2, 2), (4, 1)])
        self.assertEqual(len(result), 5)
        self.assertTrue(all(job["discovery_limited"] for job in result))

    def test_page_limit_marks_incomplete_coverage(self):
        with self.client(lambda _: httpx.Response(200, json={"hits": 20, "jobs": [posting()]})) as client:
            result = discover_amazon({"max_pages": 1, "page_size": 1}, client=client)
        self.assertEqual(len(result), 1)
        self.assertTrue(result[0]["discovery_limited"])

    def test_http_failure_preserves_successful_first_page(self):
        def respond(request):
            if request.url.params["offset"] == "0":
                return httpx.Response(200, json={"hits": 2, "jobs": [posting()]})
            return httpx.Response(429, text="Rate limited")
        with self.client(respond) as client, self.assertRaises(DiscoveryError) as caught:
            discover_amazon({"page_size": 1}, client=client)
        self.assertEqual(len(caught.exception.jobs), 1)
        self.assertIn("429", str(caught.exception))

    def test_repeated_pages_raise_instead_of_claiming_complete(self):
        with self.client(lambda _: httpx.Response(200, json={"hits": 3, "jobs": [posting()]})) as client, self.assertRaises(DiscoveryError) as caught:
            discover_amazon({"page_size": 1}, client=client)
        self.assertIn("repeated a page", str(caught.exception))
        self.assertEqual(len(caught.exception.jobs), 1)

    def test_unknown_posted_date_is_not_inferred_from_discovery_time(self):
        row = posting()
        row["posted_date"] = "Recently"
        with self.client(lambda _: httpx.Response(200, json={"hits": 1, "jobs": [row]})) as client:
            result = discover_amazon({}, client=client)
        self.assertIsNone(result[0]["published_at"])
        self.assertEqual(result[0]["source_published_text"], "Recently")

    def test_observed_legacy_amazon_account_host_is_preserved(self):
        row = posting()
        row["url_next_step"] = "https://account.amazon.com/jobs/123/apply"
        with self.client(lambda _: httpx.Response(200, json={"hits": 1, "jobs": [row]})) as client:
            result = discover_amazon({}, client=client)
        self.assertEqual(result[0]["apply_url"], "https://account.amazon.com/jobs/123/apply")

    def test_unexpected_host_and_api_error_are_visible(self):
        row = posting()
        row["job_path"] = "https://example.com/en/jobs/123/other"
        for payload in ({"hits": 1, "jobs": [row]}, {"error": "Query unavailable", "jobs": []}):
            with self.client(lambda _, value=payload: httpx.Response(200, json=value)) as client, self.assertRaises(DiscoveryError):
                discover_amazon({}, client=client)

    def test_invalid_bounds_fail_before_network(self):
        for config in ({"max_pages": 0}, {"max_pages": True}, {"max_jobs": 1001}, {"page_size": -1}):
            with self.assertRaises(ValueError):
                discover_amazon(config)


if __name__ == "__main__":
    unittest.main()
