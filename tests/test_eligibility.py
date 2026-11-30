import copy
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from jobpilot.eligibility import assess


JOB = {"title": "Software Development Internship - Fall 2027", "location": "Calgary, Canada",
       "description": "Fall 2027 internship for students enrolled in a BSc program. Graduation in 2029 is accepted."}
PROFILE = {"availability": {"term": "Fall 2027 onward", "earliest_start": None,
                           "note": "Current role through September 2027; exact availability unconfirmed"},
           "preferences": {"nationality_statement": "I am Canadian", "confirmed_target_term": "Fall 2027 onward",
                           "location": "Open to relocation worldwide; currently Calgary, Alberta, Canada"},
           "answers": []}
MASTER = {"education": [{"credential": "BSc Computer Science", "end": "Expected April 2029"}],
          "experience": [{"title": "Software Development Intern", "end": "September 2027"}]}


def result(decision="eligible", **overrides):
    return {"decision": decision, "reasons": ["The stated term and BSc enrollment requirements match the applicant facts."],
            "evidence": [{"source": "job", "quote": "Software Development Internship - Fall 2027"},
                         {"source": "job", "quote": "students enrolled in a BSc program"},
                         {"source": "profile", "quote": "Fall 2027 onward"},
                         {"source": "profile", "quote": "BSc Computer Science"},
                         {"source": "profile", "quote": "Expected April 2029"}], **overrides}


class EligibilityTests(unittest.TestCase):
    def run_model(self, output, job=None, profile=None, master=None):
        calls = []

        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(output))])

        client = SimpleNamespace(messages=SimpleNamespace(create=create))
        with patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=lambda: client)}):
            assessed = assess(job or JOB, profile or PROFILE, master or MASTER, "test-eligibility-model")
        return assessed, calls

    def test_eligible_requires_grounded_evidence_and_one_bounded_no_tools_call(self):
        before = copy.deepcopy((JOB, PROFILE, MASTER))
        assessed, calls = self.run_model(result())
        self.assertEqual(assessed["decision"], "eligible")
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["max_tokens"], 1500)
        self.assertNotIn("tools", calls[0])
        self.assertEqual(calls[0]["output_config"]["format"]["type"], "json_schema")
        self.assertEqual((JOB, PROFILE, MASTER), before)

    def test_phd_requirement_ineligible_reason_and_evidence_are_retained(self):
        job = {**JOB, "description": "Fall 2027 internship. Applicants must be enrolled in a PhD program."}
        output = result("ineligible", reasons=["The role requires PhD enrollment; the applicant is pursuing a BSc."],
                        evidence=[{"source": "job", "quote": "must be enrolled in a PhD program"},
                                  {"source": "profile", "quote": "BSc Computer Science"}])
        assessed, calls = self.run_model(output, job=job)
        self.assertEqual(assessed, output)
        self.assertEqual(len(calls), 1)

    def test_fabricated_or_misattributed_evidence_fails_closed(self):
        for evidence in ([{"source": "job", "quote": "Sponsorship guaranteed for everyone"}],
                         [{"source": "job", "quote": "Expected April 2029"}],
                         [{"source": "profile", "quote": "BSc Computer Science", "action": "submit"}],
                         [{"source": "job", "quote": "Software Development Internship - Fall 2027"}]):
            with self.subTest(evidence=evidence):
                assessed, _ = self.run_model(result(evidence=evidence))
                self.assertEqual(assessed["decision"], "needs_review")

    def test_invalid_decisions_and_extra_actions_fail_closed(self):
        for output in (result(decision="apply_now"), result(action="submit"), result(reasons=[]),
                       {"decision": "eligible"}, ["eligible"]):
            with self.subTest(output=output):
                assessed, _ = self.run_model(output)
                self.assertEqual(assessed["decision"], "needs_review")

    def test_before_available_term_is_ineligible_without_model_call(self):
        job = {**JOB, "title": "Software Internship Summer 2027", "description": "Build software."}
        assessed, calls = self.run_model(result(), job=job)
        self.assertEqual(assessed["decision"], "ineligible")
        self.assertEqual(calls, [])
        self.assertIn("precedes", assessed["reasons"][0])

    def test_multi_term_and_graduation_dates_cannot_establish_a_start(self):
        for job in ({**JOB, "title": "Software Internship Summer/Fall 2027", "description": "Choose a term later."},
                    {**JOB, "title": "Software Internship", "description": "Students graduating in Fall 2027 may apply."},
                    {**JOB, "title": "Software Internship for Fall 2027 Graduates", "description": "Build applications."},
                    {**JOB, "title": "Software Internship - GradYear Fall 2027", "description": "Build applications."}):
            with self.subTest(job=job):
                assessed, calls = self.run_model(result(), job=job)
                self.assertEqual(assessed["decision"], "needs_review")
                self.assertEqual(calls, [])

    def test_nationality_cannot_supply_unconfirmed_foreign_authorization(self):
        job = {**JOB, "location": "New York, US", "description": "Fall 2027 internship. Must be authorized to work in the US. No sponsorship."}
        assessed, calls = self.run_model(result(), job=job)
        self.assertEqual(assessed["decision"], "needs_review")
        self.assertEqual(calls, [])
        self.assertIn("authorization", assessed["reasons"][0])

    def test_exact_start_date_requires_confirmed_applicant_date(self):
        job = {**JOB, "description": "Fall 2027 internship starts September 1, 2027."}
        assessed, calls = self.run_model(result(), job=job)
        self.assertEqual(assessed["decision"], "needs_review")
        self.assertEqual(calls, [])

    def test_no_model_or_provider_error_blocks_autoapplication(self):
        self.assertEqual(assess(JOB, PROFILE, MASTER, "")["decision"], "needs_review")

        def fail():
            raise RuntimeError("Provider unavailable")

        with patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=fail)}):
            assessed = assess(JOB, PROFILE, MASTER, "test-model")
        self.assertEqual(assessed["decision"], "needs_review")


if __name__ == "__main__":
    unittest.main()
