import copy
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from docx import Document

from jobpilot.resume import prepare_resume, _default_selection, _validate_selection
from scripts.resume_generator import build, check, resume_text


def master_resume():
    return {
        "name": "Test Applicant", "contact": ["applicant@example.test"],
        "headline": "Software development student",
        "summary": "Builds web applications and tools.",
        "experience": [{"title": "Student Assistant", "organization": "Test School",
                        "start": "September 2024", "end": "May 2025", "location": "Test City",
                        "bullets": ["Organized books in the library", "Built a Python API for the library catalog"]}],
        "projects": [
            {"name": "Poster", "tech": "Inkscape", "start": "2024", "end": "2024", "bullets": ["Designed a poster"]},
            {"name": "Catalog", "tech": "Python, PostgreSQL", "start": "2025", "end": "2025",
             "bullets": ["Wrote a Python API backed by PostgreSQL", "Documented catalog installation"]},
        ],
        "education": [{"credential": "BSc Computer Science", "school": "Test School", "end": "Expected May 2027"}],
        "skills": [{"category": "Languages", "items": "Python, SQL"}],
        "volunteer": [],
        "target": {"job_title": "Old Target", "keywords": ["Python", "Kubernetes"]},
    }


def target_job(**overrides):
    return {"id": "job-1", "source": "test", "company": "Test Co", "title": "Software Intern",
            "description": "Build Python API services with PostgreSQL", "location": "Remote",
            "url": "https://example.test/jobs/1", **overrides}


class ResumeTests(unittest.TestCase):
    def test_coverage_uses_rendered_sections(self):
        master = master_resume()
        master["headline"] = ""
        master["summary"] = ""
        master["section_order"] = ["education"]
        master["target"]["keywords"] = ["Python"]
        rendered = "\n".join(p.text for p in build(master).paragraphs).lower()
        self.assertEqual(resume_text(master), rendered)
        self.assertNotIn("python", rendered)
        self.assertTrue(any("0/1 (0%)" in message for message in check(master)))

    def test_visible_keyword_count_is_not_inflated_by_duplicate_targets(self):
        master = master_resume()
        master["target"]["keywords"] = ["Python", "python", " Kubernetes "]
        self.assertTrue(any("1/2 (50%)" in message for message in check(master)))

    def test_target_keywords_are_not_hidden_in_metadata(self):
        document = build(master_resume())
        self.assertEqual(document.core_properties.keywords, "")
        self.assertNotIn("Old Target", document.core_properties.subject)

    def test_no_pressure_to_invent_metrics(self):
        messages = check(master_resume())
        self.assertFalse(any("No numbers" in message for message in messages))

    def test_preparation_preserves_claims_and_input(self):
        master = master_resume()
        before = copy.deepcopy(master)
        with tempfile.TemporaryDirectory() as directory:
            path = prepare_resume(master, target_job(), Path(directory))
            generated = json.loads(path.with_suffix(".json").read_text())
            self.assertEqual(master, before)
            for key in ("name", "contact", "headline", "summary", "education", "skills"):
                self.assertEqual(generated[key], master[key])
            original = master["experience"][0]
            actual = generated["experience"][0]
            for key in ("title", "organization", "location", "start", "end"):
                self.assertEqual(actual[key], original[key])
            self.assertEqual(actual["bullets"][0], original["bullets"][1])
            self.assertTrue(set(actual["bullets"]).issubset(original["bullets"]))
            self.assertEqual(generated["projects"][0]["name"], "Catalog")
            for project in generated["projects"]:
                source = next(p for p in master["projects"] if p["name"] == project["name"])
                self.assertTrue(set(project["bullets"]).issubset(source["bullets"]))
                self.assertEqual(project["start"], source["start"])
            self.assertEqual(Document(path).core_properties.keywords, "")

    def test_job_artifacts_do_not_overwrite_each_other(self):
        master = master_resume()
        with tempfile.TemporaryDirectory() as directory:
            first = prepare_resume(master, target_job(), Path(directory))
            before = first.read_bytes()
            second = prepare_resume(master, target_job(id="job-2"), Path(directory))
            self.assertNotEqual(first.parent, second.parent)
            self.assertEqual(first.read_bytes(), before)
            self.assertEqual(prepare_resume(master, target_job(), Path(directory)), first)
            self.assertEqual(first.read_bytes(), before)
            master["summary"] = "Updated verified summary."
            updated = prepare_resume(master, target_job(), Path(directory))
            self.assertNotEqual(first, updated)
            self.assertTrue(first.exists())

    def test_identity_and_empty_profile_fail_before_any_files_written(self):
        for mutation in ({"name": ""}, {"name": "Your Name"}, {"contact": []}, {"contact": ["not an email"]},
                         {"experience": [], "projects": [], "education": [], "skills": []}):
            with self.subTest(mutation=mutation), tempfile.TemporaryDirectory() as directory:
                master = {**master_resume(), **mutation}
                with self.assertRaises(ValueError):
                    prepare_resume(master, target_job(), Path(directory))
                self.assertEqual(list(Path(directory).iterdir()), [])

    def test_model_cannot_return_new_claims_or_bad_indices(self):
        master = master_resume()
        valid = _default_selection(master, target_job())
        invalid = [
            {**valid, "summary": "Invented achievement"},
            {**valid, "experience": [[True]]},
            {**valid, "experience": [[999]]},
            {**valid, "experience": [[0, 0]]},
            {**valid, "experience": [["Built Kubernetes infrastructure"]]},
            {**valid, "projects": [{"index": 0, "bullets": [0], "name": "Invented name"}]},
        ]
        for selection in invalid:
            with self.subTest(selection=selection), self.assertRaises(ValueError):
                _validate_selection(selection, master)

    def test_optional_model_must_obey_index_only_contract(self):
        invalid = {**_default_selection(master_resume(), target_job()), "headline": "Senior Engineer"}
        response = SimpleNamespace(content=[SimpleNamespace(type="text", text=json.dumps(invalid))])
        client = SimpleNamespace(messages=SimpleNamespace(create=lambda **kwargs: response))
        with tempfile.TemporaryDirectory() as directory, patch.dict("sys.modules", {"anthropic": SimpleNamespace(Anthropic=lambda: client)}):
            with self.assertRaises(ValueError):
                prepare_resume(master_resume(), target_job(), Path(directory), model="test-model")
            self.assertEqual(list(Path(directory).iterdir()), [])

    def test_hiding_all_substantive_sections_fails(self):
        master = master_resume()
        master["section_order"] = ["summary"]
        with tempfile.TemporaryDirectory() as directory, self.assertRaises(ValueError):
            prepare_resume(master, target_job(), Path(directory))


if __name__ == "__main__":
    unittest.main()
