# please hire me 🙏

**ATS-optimized resumes for literally anyone.** Developer, cashier, line cook, nurse, electrician, parent going back to work. Hand it a job posting and some answers, and get back a clean `.docx` that applicant tracking systems actually parse, plus a report telling you exactly what's missing.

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
| **Keyword match %** against the posting, plus the exact missing keywords | The #1 thing ATS rank on |
| Target job title in your headline or summary | Exact title matches rank higher |
| Weak openers ("Responsible for", "Helped") | Recruiters skim for action and results |
| Bullets with no numbers | Numbers are what make experience believable |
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
