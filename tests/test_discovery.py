import unittest

import httpx

from jobpilot.discovery import DiscoveryError, discover, filter_jobs


class DiscoveryTests(unittest.TestCase):
    def client(self, handler):
        return httpx.Client(transport=httpx.MockTransport(handler))

    def test_updated_greenhouse_job_is_not_reported_as_newly_published(self):
        with self.client(lambda request: httpx.Response(200, json={"jobs": [{
            "id": 12, "title": "Software Engineering Intern", "location": {"name": "Calgary"},
            "absolute_url": "https://boards.greenhouse.io/example/jobs/12",
            "content": "&lt;p&gt;Build software&lt;/p&gt;", "updated_at": "2026-11-29T12:00:00Z",
        }]})) as client:
            jobs = discover([{"provider": "greenhouse", "token": "example", "company": "Example"}], client=client)
        self.assertEqual(jobs[0]["id"], "greenhouse:example:12")
        self.assertIsNone(jobs[0]["published_at"])
        self.assertEqual(jobs[0]["source_updated_at"], "2026-11-29T12:00:00Z")
        self.assertEqual(jobs[0]["description"], "Build software")

    def test_ashby_republication_semantics_and_unlisted_filter(self):
        row = {
            "title": "Software Intern", "location": "Toronto", "employmentType": "Intern",
            "publishedAt": "2026-11-28T00:00:00Z", "descriptionPlain": "Build software",
            "jobUrl": "https://jobs.ashbyhq.com/example/uuid1",
            "applyUrl": "https://jobs.ashbyhq.com/example/uuid1/application",
        }
        with self.client(lambda request: httpx.Response(200, json={"jobs": [row, {**row, "isListed": False}]})) as client:
            jobs = discover([{"provider": "ashby", "token": "example"}], client=client)
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["id"], "ashby:example:uuid1")
        self.assertEqual(jobs[0]["published_at_kind"], "last_published")
        self.assertEqual(jobs[0]["employment_type"], "Intern")

    def test_partial_http_failure_is_visible_and_preserves_other_jobs(self):
        def respond(request):
            if "greenhouse" in request.url.host:
                return httpx.Response(503, text="maintenance")
            return httpx.Response(200, json=[{
                "id": "abc", "text": "Software Intern", "categories": {"location": "Calgary"},
                "hostedUrl": "https://jobs.lever.co/example/abc", "descriptionPlain": "Build",
            }])
        with self.client(respond) as client, self.assertRaises(DiscoveryError) as caught:
            discover([{"provider": "greenhouse", "token": "down"}, {"provider": "lever", "token": "example"}], client=client)
        self.assertIn("greenhouse:down", str(caught.exception))
        self.assertIn("503", str(caught.exception))
        self.assertEqual(len(caught.exception.jobs), 1)

    def test_lever_pagination_and_duplicate_boards(self):
        calls = []
        def respond(request):
            skip = int(request.url.params["skip"])
            calls.append(skip)
            count = 100 if skip == 0 else 1
            return httpx.Response(200, json=[{
                "id": str(skip + index), "text": "Software Intern",
                "categories": {"location": "Toronto"},
                "applyUrl": f"https://jobs.lever.co/example/{skip + index}/apply",
            } for index in range(count)])
        with self.client(respond) as client:
            jobs = discover([{"provider": "lever", "token": "example"}] * 2, client=client)
        self.assertEqual(calls, [0, 100, 0, 100])
        self.assertEqual(len(jobs), 101)

    def test_explicit_location_is_required_and_country_codes_use_boundaries(self):
        jobs = [
            {"id": "canada", "title": "Software Intern", "location": "Calgary, Canada"},
            {"id": "austin", "title": "Software Intern", "location": "Austin"},
            {"id": "us", "title": "Software Intern", "location": "New York, US"},
            {"id": "unknown", "title": "Software Intern", "location": ""},
        ]
        self.assertEqual(filter_jobs(jobs, {}), [])
        self.assertEqual([j["id"] for j in filter_jobs(jobs, {"location_terms": ["US"]})], ["us"])
        self.assertEqual([j["id"] for j in filter_jobs(jobs, {"allow_any_location": True})], ["canada", "austin", "us"])
        self.assertEqual(filter_jobs(jobs, {"allow_any_location": "false"}), [])

    def test_required_employment_type_rejects_unknown_types(self):
        jobs = [
            {"id": "intern", "title": "Software Intern", "location": "Canada", "employment_type": "Intern"},
            {"id": "senior", "title": "Senior Software Engineer", "location": "Canada", "employment_type": "FullTime"},
            {"id": "marketing", "title": "Marketing Intern", "location": "Canada", "employment_type": "Intern"},
            {"id": "fulltime", "title": "Software Engineer", "location": "Canada", "employment_type": "Full-time"},
            {"id": "unknown_type", "title": "Software Intern", "location": "Canada"},
        ]
        selected = filter_jobs(jobs, {"location_terms": ["Canada"], "employment_types": ["Intern"]})
        self.assertEqual([job["id"] for job in selected], ["intern"])

    def test_term_guard_does_not_mistake_graduation_year_for_internship_start(self):
        jobs = [
            {"id": "fall", "title": "Software Intern - Fall 2027", "location": "Canada"},
            {"id": "summer", "title": "Software Intern - Summer 2027", "location": "Canada", "description": "Graduating in summer 2028."},
            {"id": "grad_year", "title": "Software Intern", "location": "Canada", "description": "You must graduate in fall 2027 or summer 2028."},
            {"id": "next_year", "title": "Software Intern - Summer 2028", "location": "Canada"},
            {"id": "explicit_start", "title": "Software Intern", "location": "Canada", "description": "The internship starts in fall 2027."},
            {"id": "conflicting", "title": "Software Intern - Fall 2027", "location": "Canada", "description": "Join our summer 2027 internship cohort."},
            {"id": "unknown", "title": "Software Intern", "location": "Canada"},
        ]
        policy = {
            "allow_any_location": True,
            # Title term or an explicit start statement, never a bare year.
            "required_text_regex": r"\A[^\n]*\b(?:fall 2027|summer 2028)\b|\binternship starts in (?:fall 2027|summer 2028)\b",
            "exclude_text_regex": r"\b(?:winter|spring|summer) 2027\b",
        }
        self.assertEqual([job["id"] for job in filter_jobs(jobs, policy)], ["fall", "next_year", "explicit_start"])

    def test_required_text_list_requires_every_pattern(self):
        jobs = [
            {"id": "one", "title": "Software Intern - Fall 2027", "location": "Canada", "description": "Python team"},
            {"id": "two", "title": "Software Intern - Fall 2027", "location": "Canada", "description": "Java team"},
        ]
        selected = filter_jobs(jobs, {"allow_any_location": True, "required_text_regex": [r"Fall 2027", r"Python"]})
        self.assertEqual([job["id"] for job in selected], ["one"])


if __name__ == "__main__":
    unittest.main()
