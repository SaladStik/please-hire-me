# please hire me 🙏

Build simple Word resumes from verified facts, or run a personal job application worker. The worker reads employer career sites, checks eligibility with Claude, selects relevant existing resume content, and fills and submits supported application forms in Chromium.

## Personal application worker

`python -m jobpilot run` is a real submission command. Once configured, it does not ask for approval for each application. `preview` stops before form submission. `watch` repeats while the process remains running; it is not a hosted service or an installed background scheduler.

### Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m playwright install chromium
mkdir -p .jobpilot
cp -n assets/application_profile.blank.json .jobpilot/profile.json
cp -n assets/resume_data.blank.json .jobpilot/master_resume.json
cp -n assets/jobpilot.example.json jobpilot.local.json
```

Fill the private profile with your factual application answers, and the master resume with your real experience. Copy desired source objects from `assets/boards.example.json` into the configuration's `boards` array and from `assets/native-sources.example.json` into `sources`. Set your role, location and internship-term filters. Set `eligibility_model` to a Claude model available to your account and provide `ANTHROPIC_API_KEY` in your environment. Optional `resume_model` and `browser.navigation_model` select Claude models for resume selection and ambiguous navigation. Credentials, private profiles, state and generated applications are gitignored.

```bash
python -m jobpilot check
python -m jobpilot discover
python -m jobpilot preview
python -m jobpilot run
python -m jobpilot status
python -m jobpilot watch --interval-minutes 120
```

The CLI expects `jobpilot.local.json` in the current directory; use `--config /path/to/config.json` before the command to override it. Paths inside the config resolve relative to that file. `run --job-id ID` restricts a run to one discovered job.

### Career sources

| Source | How listings are read |
| --- | --- |
| Google, Meta, Apple | Their actual rendered career search and job pages |
| Netflix | Canonical job URLs published by its career app, followed in Chromium |
| Amazon | Public JSON behind Amazon's own careers search, including pagination |
| Greenhouse, Lever, Ashby employers | Public, company-specific job feeds |

Native connectors have bounded page/job limits, documented in each source object. They are not an exhaustive internet search. Selectors and career systems change; source failures are reported instead of counted as zero available jobs. Model scores never substitute for live source data. Original posting dates, repost/update dates, and first discovery time are separate fields. Discovery refreshes before a batch so previously observed closed roles are not selected from history alone.

On November 29, 2026, read-only checks retrieved Amazon's full bounded search and at least one real listing each from Google, Meta, Apple and Netflix. Those checks verify discovery access, not candidate eligibility or successful submission to those employers.

### Automatic decisions and applications

Claude's eligibility check compares the posting with saved availability, education, experience and application facts. It returns eligible, ineligible or needs review, with source quotations checked against the supplied text. It can still make semantic mistakes; this is a conservative filter, not proof of eligibility. Foreign work authorization, exact availability, and mandatory requirements are not inferred from nationality or willingness to relocate.

Tailoring selects and orders existing bullets and projects. Claude returns source indices; generated wording and new claims cannot enter the resume. Names, dates, employers, education and skill claims remain unchanged. This preserves factual wording but does not check whether the original master is truthful. The renderer writes a separate JSON/DOCX version per job and content hash.

The browser fills exact saved answer labels, selects matching options, uploads the resume, follows supported application controls and clicks Submit. Optional consent is not invented. Unknown required questions, account logins, CAPTCHAs, unsupported controls, PDF-only uploads and ambiguous pages are queued as blocked. It does not solve CAPTCHAs or bypass logins. An optional `browser.storage_state` file can supply a session previously saved from a login you performed yourself.

Successful submissions require newly visible confirmation text on the application page or a trusted frame. Receipts include the job URL, exact resume, action trace and screenshots. A click without clear confirmation is uncertain, never automatically retried. SQLite claims prevent duplicate attempts and enforce the daily attempt cap in the configured timezone. The cap includes eligibility checks that lead to blocked outcomes. Interrupted attempts stay reserved. Blocked/failed records currently require deliberate state review before requeueing; automatic retries are intentionally absent.

`preview` can still send data to websites that autosave typed answers or uploads; it specifically prevents the worker's final form submission. Keep previews to intended employers. Native sites requiring accounts or custom application controls may need further adapters. This first version has not been validated by sending applications to Google, Meta, Amazon, Apple or Netflix.

### Verification

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

Tests exercise actual Chromium against a disposable local employer site, including multipart uploads, multi-step forms, final POST, preview behavior, missing answers, uncertain confirmation, prompt-injection text and duplicate prevention. Native discovery tests cover real browser extraction, pagination, login/error pages and source dates. They never send applications to employers.

## Resume generator

Works three ways:
- **As a Claude skill.** Drop this folder in as a skill and just say "make me a resume" (or "make my mom a resume"). Claude asks the questions, writes the bullets, runs the checks and hands you the file.
- **As a CLI.** `python scripts/resume_generator.py --interview` asks you everything in the terminal and builds it.
- **As a template.** Fill in a JSON file, run one command.

---

## Quick start

```bash
pip install python-docx

# answer questions in the terminal, get a resume
python scripts/resume_generator.py --interview

# or: start from a blank template, fill it in, build
python scripts/resume_generator.py --blank
python scripts/resume_generator.py resume_data.json

# just the ATS report
python scripts/resume_generator.py --check resume_data.json
```

The resume is saved as `Resume_<Name>.docx` next to your JSON file.

## Making a resume for someone else?

Text them [`references/questions_to_text.txt`](references/questions_to_text.txt). It's 20 friendly, plain-English questions, and their replies cover everything you need. Then paste their answers to Claude (with the skill) or fill in the JSON yourself.

## What "ATS-optimized" actually means here

Most big employers run resumes through software before a human sees them. That software flattens your resume to plain text and guesses which part is your job title, employer and dates. Fancy templates break it. So the generator:

- uses **one column, plain paragraphs**, with no tables, text boxes, columns, icons, images, headers or footers
- puts **contact info in the body**, where parsers look
- uses **standard section names** (Professional Experience, Education, Skills...)
- writes each job as **Title** on one line, then `Employer | Location | Month YYYY - Month YYYY`, so every field lands in the right box
- uses a **standard font** and real text bullets, and stores your name, target title and keywords in the file's properties

The `--check` report then tells you:

| Check | Why it matters |
|---|---|
| **Literal keyword coverage** against the supplied terms, plus missing words | A writing aid, not an ATS score or hiring prediction |
| Target job title in your headline or summary | Helps a reader understand the intended role when accurate |
| Weak openers ("Responsible for", "Helped") | Recruiters skim for action and results |
| Bullets with no numbers | Prompts for available evidence; never a reason to invent measurements |
| Non-standard dates | ATS misread "03/21" or "now" |
| Too long, overly long bullets, duplicates, keyword stuffing | Readability, and not looking like a bot |
| Missing email or phone | Surprisingly common |

## Examples

| Example | Who | Result |
|---|---|---|
| [`examples/jordan-patel-it-support`](examples/jordan-patel-it-support) | IT support tech applying for an IT Support Analyst job | 15/15 keywords |
| [`examples/maria-santos-retail-to-office-admin`](examples/maria-santos-retail-to-office-admin) | Retail supervisor moving into office administration, completely non-technical | 15/15 keywords |

Each folder has `answers.md` (what the person said), `resume_data.json` (the resume written from it) and the generated `.docx`. Both people are fictional.

## What's in here

```
SKILL.md                      instructions Claude follows when used as a skill
scripts/resume_generator.py   the generator (python-docx), with --interview, --blank and --check
references/questions_to_text.txt   20 casual questions to text someone
references/intake_questions.md     the full 44-question bank, each mapped to a field, with bullet-writing tips
assets/resume_data.blank.json      blank template
examples/                     two worked examples
```

## The one rule

Never put anything on a resume that isn't true. The skill and the checker push hard for keywords and numbers, but only ones that are real. A resume that falls apart in the interview helps nobody.
