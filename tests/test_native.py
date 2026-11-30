"""Native career discovery against real Chromium and a disposable local site."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from jobpilot.native import NativeDiscoveryError, discover_native


class NativeHandler(BaseHTTPRequestHandler):
    requests = []

    def log_message(self, *args):
        pass

    def respond(self, body, status=200):
        encoded = ("<!doctype html><html><body>" + body + "</body></html>").encode()
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def do_GET(self):
        self.requests.append(self.path)
        parsed = urlparse(self.path)
        mode = parse_qs(parsed.query).get("mode", ["jsonld"])[0]
        if parsed.path == "/careers":
            links = {
                "jsonld": '<a href="/job/jsonld?req=123#apply">Software Intern</a>',
                "hostfilter": ('<a href="/job/fallback">Software Intern</a>'
                               f'<a href="http://localhost:{self.server.server_port}/job/untrusted">Other job</a>'
                               f'<a href="http://127.0.0.1.evil.test:{self.server.server_port}/job/lookalike">Lookalike</a>'
                               '<a href="javascript:alert(1)">Bad link</a>'),
                "pagination": '<a href="/job/fallback">First intern</a><a class="next" href="/page2">Next</a>',
                "empty": '<h1>No current openings</h1><a href="/about">About us</a>',
                "expired": '<a href="/job/fallback">Open</a><a href="/job/expired">Expired</a><a href="/job/closed">Closed</a>',
                "partial": '<a href="/job/fallback">Open</a><a href="/job/unavailable">Broken</a>',
                "login": '<a href="/job/login">Software Intern</a>',
            }
            self.respond(links[mode])
        elif parsed.path == "/page2":
            self.respond('<a href="/job/page2">Second intern</a>')
        elif parsed.path == "/job/jsonld":
            posting = {
                "@graph": [{"@type": "Organization", "name": "Test Employer"}, {
                    "@type": ["Thing", "JobPosting"], "title": "Software Development Intern",
                    "description": "<p>Build <strong>Python</strong> services.</p>",
                    "datePosted": "2026-01-02", "employmentType": "INTERN",
                    "jobLocation": {"@type": "Place", "address": {
                        "addressLocality": "Calgary", "addressRegion": "AB",
                        "addressCountry": {"name": "Canada"}}},
                }]
            }
            self.respond('<h1>Careers</h1><script type="application/ld+json">' + json.dumps(posting) + '</script>')
        elif parsed.path == "/job/expired":
            self.respond('<h1>Expired Software Intern</h1><script type="application/ld+json">' + json.dumps({
                "@type": "JobPosting", "title": "Expired Software Intern", "validThrough": "2000-01-01T00:00:00Z",
                "description": "This position once existed."}) + '</script>')
        elif parsed.path == "/job/closed":
            self.respond('<h1>Software Intern</h1><p>This position has been filled.</p>')
        elif parsed.path == "/job/unavailable":
            self.respond('<h1>Service unavailable</h1>', status=503)
        elif parsed.path == "/job/login":
            self.respond('<h1>Software Intern</h1><form><label>Email<input type="email"></label>'
                         '<label>Password<input type="password"></label><button>Sign in</button></form>')
        elif parsed.path in {"/job/fallback", "/job/page2"}:
            title = "Frontend Intern" if parsed.path.endswith("page2") else "Software Intern"
            self.respond(f'<h1>{title}</h1><div class="location">Toronto, Canada</div>'
                         '<section class="description">Build React user interfaces.</section>')
        else:
            self.respond('<h1>Unexpected location</h1>', status=404)


class NativeDiscoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), NativeHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.origin = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        NativeHandler.requests.clear()

    def discover(self, mode, **overrides):
        source = {"company": "Test Employer", "search_url": f"{self.origin}/careers?mode={mode}",
                  "job_url_pattern": r"/job/", "max_pages": 1, "max_jobs": 10, "wait_ms": 0,
                  "location_selector": ".location", **overrides}
        return discover_native(source, test_mode=True)

    def test_jsonld_jobposting_and_source_dates_are_preserved(self):
        jobs = self.discover("jsonld")
        self.assertEqual(len(jobs), 1)
        job = jobs[0]
        self.assertEqual(job["title"], "Software Development Intern")
        self.assertEqual(job["description"], "Build Python services.")
        self.assertEqual(job["location"], "Calgary, AB, Canada")
        self.assertEqual(job["employment_type"], "INTERN")
        self.assertEqual(job["published_at"], "2026-01-02")
        self.assertEqual(job["published_at_kind"], "datePosted")
        self.assertTrue(job["url"].endswith("/job/jsonld?req=123"))
        self.assertNotIn("#", job["url"])
        self.assertIsNone(job["source_updated_at"])

    def test_only_exact_configured_hosts_are_followed(self):
        jobs = self.discover("hostfilter")
        self.assertEqual([j["title"] for j in jobs], ["Software Intern"])
        self.assertNotIn("/job/untrusted", NativeHandler.requests)
        self.assertNotIn("/job/lookalike", NativeHandler.requests)
        self.assertIsNone(jobs[0]["published_at"])
        self.assertIsNone(jobs[0]["published_at_kind"])

    def test_next_selector_visits_second_results_page(self):
        jobs = self.discover("pagination", max_pages=3, next_selector="a.next")
        self.assertEqual({j["title"] for j in jobs}, {"Software Intern", "Frontend Intern"})
        self.assertIn("/page2", NativeHandler.requests)
        self.assertEqual(len({j["id"] for j in jobs}), 2)

    def test_no_job_links_reports_a_clear_discovery_error(self):
        with self.assertRaisesRegex(NativeDiscoveryError, "no job links extracted"):
            self.discover("empty")

    def test_expired_and_closed_postings_are_not_returned(self):
        jobs = self.discover("expired")
        self.assertEqual([j["title"] for j in jobs], ["Software Intern"])

    def test_partial_http_failure_preserves_jobs_and_exposes_error(self):
        with self.assertRaises(NativeDiscoveryError) as caught:
            self.discover("partial")
        self.assertEqual([j["title"] for j in caught.exception.jobs], ["Software Intern"])
        self.assertEqual(len(caught.exception.errors), 1)
        self.assertIn("unavailable", caught.exception.errors[0])

    def test_login_form_cannot_be_mistaken_for_a_job_posting(self):
        with self.assertRaises(NativeDiscoveryError) as caught:
            self.discover("login")
        self.assertEqual(caught.exception.jobs, [])
        self.assertTrue(any("login" in error.lower() for error in caught.exception.errors))


if __name__ == "__main__":
    unittest.main()
