---
name: please-hire-me
description: Build plain-layout resumes from a job posting and verified personal facts, with literal keyword coverage checks. Use whenever someone wants to write, rebuild, update, tailor or fix a resume or CV, make one for a friend or family member, turn their work history into strong bullet points, match a job posting's keywords, or asks why they aren't getting interviews, even if they never say "ATS".
---

# Please Hire Me

Turns a job posting plus a person's verified answers into a plain-layout Word resume using `scripts/resume_generator.py`. Literal keyword coverage is a writing aid, not an ATS ranking, interview prediction, or truth check.

The person might be a developer or someone who has never written a resume: a cashier, cook, nurse, tradesperson, or parent returning to work. Pitch your language at their level. Never make them feel their experience is "not enough". Most people undersell everyday work that is genuinely valuable.

## Workflow

### 1. Start from the target job
Everything gets tailored to it, so get it first. Ask for the posting (link, paste or screenshot). If there isn't one yet, ask for the job title they want and use typical postings for that title.

From the posting, pull out:
- `target.job_title`: the exact title for tracking the intended application. A headline or summary must accurately describe the person; do not turn the desired title into a claim that they have held it.
- `target.keywords`: 10-25 skills, tools, licences and phrases, copied exactly as written ("Microsoft Excel", "point of sale", "WHMIS", "patient care", "Class 1 licence").

### 2. Gather their information
Pick whichever way fits:
- **The person is chatting with you:** ask in small batches of 3-6 questions (basics, then one job at a time, then school and extras). A wall of 40 questions makes people give up.
- **They're making it for someone else, or want to send questions:** give them the text-ready list in "Questions to text someone" below.
- **They already pasted an old resume, LinkedIn or notes:** extract what you can, then only ask about the gaps, especially numbers and results.

The full question bank (each question mapped to its field) is in "Intake question bank" below.

**Gather concrete detail.** Ask what they built, changed, handled, or learned. Include numbers only when the person can support them. Their clearly labeled estimates are acceptable, but a useful technical bullet does not require a metric. Never manufacture numbers to satisfy a checker.

**Never invent anything.** Don't add skills, numbers, employers, certifications or keywords the person didn't give you. If a posting keyword is missing, ask whether it's true for them. A resume that falls apart in the interview helps no one.

### 3. Write the bullets well
Describe **what they did + how / with what + an outcome when known.** A concrete implementation detail is useful even without a measured result.

| Weak | Strong |
|---|---|
| Responsible for the cash register | Processed 150+ transactions per shift with a balanced till for 18 months |
| Helped customers | Resolved escalated customer complaints, helping raise the store's Google rating from 3.9 to 4.5 |
| Did the schedule | Built the weekly schedule for 22 staff in Excel, cutting last-minute shift gaps by about 70% |
| Worked on the help desk | Resolved about 35 tickets per week across 12 sites in ServiceNow |

- Start with a strong verb (managed, trained, served, organized, resolved, improved, reduced, increased, built, led, coordinated, prepared, maintained, installed). Avoid "responsible for" and "helped".
- 3-6 bullets for recent or relevant jobs, 1-3 for older ones. Most relevant first.
- Work the posting's keywords in naturally, using the posting's own words, where they're true.
- **Non-technical people:** translate everyday work into what employers hire for. Opening/closing means trusted with keys, cash and security. Training new hires means coaching and onboarding. Calming upset customers means conflict resolution. Juggling tables means multitasking under pressure. Volunteering, side hustles and caregiving count, and can go in Projects or Volunteer.
- Summary: optional, concise, and grounded in verified experience. Do not invent years of experience, proficiency levels, results, or a past job title to match the target role.

### 4. Build it
1. Use `scripts/resume_generator.py` from this skill's folder. The script is the single maintained implementation; if it is missing, report the missing dependency.
2. Install `python-docx` in the project's virtual environment if needed.
3. Write the data to `resume_data.json` (schema below). `python resume_generator.py --blank` writes an empty template to start from.
4. Run `python resume_generator.py --check resume_data.json`, then assess relevant writing advice. Add missing keywords only when supported by their facts. A score never authorizes new claims.
5. Run `python resume_generator.py resume_data.json`. It writes `Resume_<Name>.docx` next to the JSON.
6. Give them the .docx. If reporting a percentage, call it literal keyword coverage and explain that it is not an ATS score. State missing facts and the most useful writing improvements. Offer to tailor a version for each new posting, which is a quick change of `target`, the summary and bullet order.

### 5. When they apply
- Submit the .docx unless the posting asks for PDF (export from Word: File > Save As > PDF).
- Tailor per posting: update `target`, re-run `--check`, and reorder or reword bullets.
- Keep it to 1 page under ~5 years of experience, 2 pages max otherwise.

## Why the layout looks the way it does (don't "improve" it away)
The layout keeps content in an ordinary reading order. Parsing varies between systems; the generator deliberately uses:
- One column, plain paragraphs. No tables, text boxes, columns, images, icons, headers or footers, to keep the document structure simple.
- Contact details in the body, not the page header.
- Standard section names (Professional Experience, Education, Skills...) to identify sections clearly.
- Each entry as the title on its own line, then `Organization | Location | Month YYYY - Month YYYY`, to distinguish the fields clearly.
- A standard font (Calibri) and real text bullets, with the person's name in document properties. Never embed unsupported job keywords in metadata.

If someone wants a fancy two-column design, explain the tradeoff: it may look nicer to a human but can get mangled by the ATS before a human ever sees it.

## Data file schema (`resume_data.json`)
```json
{
  "name": "Maria Santos",
  "headline": "Office Administrator",
  "target": {"job_title": "Office Administrator", "keywords": ["data entry", "Microsoft Excel", "scheduling"]},
  "contact": ["587-555-0147", "maria.santos@email.com", "Calgary, AB", "linkedin.com/in/..."],
  "summary": "2-3 sentences...",
  "experience": [{"title": "", "organization": "", "location": "", "start": "May 2022", "end": "Present", "bullets": ["..."]}],
  "projects":   [{"name": "", "tech": "tools used (optional)", "link": "", "start": "", "end": "", "bullets": ["..."]}],
  "education":  [{"credential": "Diploma, Business Administration", "school": "", "location": "", "start": "", "end": "June 2025", "details": ["Honours", "Relevant coursework: ..."]}],
  "certifications": [{"name": "First Aid & CPR", "issuer": "Canadian Red Cross", "date": "2024"}],
  "skills": [{"category": "Software & Tools", "items": "Microsoft Excel, Outlook, QuickBooks"}],
  "awards":     [{"name": "", "issuer": "", "date": ""}],
  "volunteer":  [{"title": "", "organization": "", "location": "", "start": "", "end": "", "bullets": ["..."]}],
  "section_order": ["summary", "experience", "projects", "education", "certifications", "skills", "awards", "volunteer"],
  "section_titles": {"projects": "Volunteer & Community Projects"},
  "style": {"font": "Calibri", "body_size": 10.5, "margin_top_bottom": 0.5, "margin_sides": 0.75}
}
```
- Empty or missing sections are skipped automatically.
- Dates: "Month YYYY", "YYYY", "Present", or "Expected Month YYYY".
- Students or new grads: move `education` before `experience` in `section_order`.
- Skill categories are free text. Pick ones that fit the field ("Clinical Skills", "Tools & Equipment", "Languages", "Software & Tools").

## Questions to text someone
Copy this as-is when the user wants to send questions to another person:

```
Hey! I'm putting together your resume. Can you answer these when you get a chance? Short answers are totally fine, and skip anything that doesn't apply.

1. What job are you applying for? If you have the job posting, send me the link or a screenshot.
2. Your full name, phone number, email, and what city you live in.
3. Do you have a LinkedIn or any website/portfolio you'd want on it?
4. In a few words, how would you describe what you do? (like "customer service supervisor" or "licensed electrician")
5. What are you best at? What do coworkers or your boss usually come to you for?
6. What's something at work you're really proud of?

For each job you've had (most recent first):
7. Job title, company name, city, and the month/year you started and ended (or "still there").
8. What did you do day to day?
9. Did you make anything better, faster, or easier there? What changed?
10. Any numbers you can give me? (how many customers, sales, people you trained, money you handled, how much you improved something)
11. Did you train anyone, lead a team, open/close, or handle cash, scheduling, or inventory?
12. What tools, software, or equipment did you use? (Excel, cash register/POS, booking systems, power tools, vehicles, anything)
13. Ever get promoted, a raise, an award, or great feedback there?

After jobs:
14. Your schooling: school name, what you took, and when you finished (or when you will).
15. Any certificates or licences? (First Aid, Food Safe, WHMIS, ProServe, driver's licence, forklift, trade tickets, courses)
16. Any volunteering, side projects, or side business?
17. Any awards or recognition?
18. What languages do you speak?
19. Anything else an employer should know? (available weekends, have your own car, can relocate, etc.)
20. What kind of job do you want next, and what do you want to do more of?

Thanks! I'll turn this into your resume.
```

## Intake question bank
Use these to fill gaps. Field names are in brackets.

**Target** - exact job title from the posting [target.job_title]; the posting's requirements and nice-to-haves [target.keywords]; one specific posting or a type of role; what they know about the employer.

**Contact** [name, contact] - name as it should appear; phone; professional email; city and province/state (no street address); LinkedIn; portfolio or work samples if relevant.

**Summary** [headline, summary] - how they'd describe themselves professionally; years of relevant experience (including volunteer work and placements); the 2-3 things they're best at; the result they're proudest of; what they want to do next.

**Each job** [experience] - title, employer, city, start and end month/year; what the job was and who they served; daily and weekly tasks; what they improved and by how much; problems they solved or handled well; scale (customers, sales, $, team size, sites, jobs); training, supervising, opening/closing, cash, scheduling, inventory; tools, software and equipment; promotions, awards, raises, praise.

**Projects** [projects] (optional) - school, volunteer, personal or side-business projects: what it was, who it was for, tools used, what *they* did, results (money raised, people reached, sales, grade, award), and a link.

**Education** [education] - credential and field, school, city, dates (or expected); GPA only if strong; honours or scholarships; relevant courses, placements, practicums, apprenticeships.

**Certifications and licences** [certifications] - with issuer and date. First Aid/CPR, Food Safe, WHMIS, Smart Serve/ProServe, driver's licence class, forklift, Red Seal, security licence, software certs. Mark in-progress ones "Expected Month YYYY".

**Skills** [skills] - software and tools; job-specific skills from the posting; professional skills in the posting's exact words; languages spoken and level. Spell out abbreviations once: "Point of Sale (POS)".

**Extras** [awards, volunteer] - awards and recognition; volunteer roles (same format as jobs); anything else an employer should know (availability, own vehicle, can lift 50 lbs, willing to relocate, clearance).

## Automatic tailoring

`jobpilot.resume.prepare_resume(master, job, output_dir, model=None)` creates a per-job JSON and DOCX pair. The master must contain the applicant's reviewed facts and contact email. It never loads example profiles. Its default ranking and optional Claude ranking select and reorder original bullets and projects by source indices; they cannot rewrite text, add skills, or alter employers and dates. The optional model requires an explicit model ID and an API key.

Review the master once for unsupported claims before enabling unattended applications. The index-only contract preserves its facts but cannot determine whether those facts are true. Keep the exact generated artifact with the application's submission record.
