# Resume Intake Questions

Works for any job: office, retail, trades, healthcare, hospitality, tech, anything.
Answer these, then turn the answers into `resume_data.json` (run `python scripts/resume_generator.py --blank` or copy `assets/resume_data.blank.json`),
or run `python scripts/resume_generator.py --interview` to answer them in the terminal and have the file built for you.
The field each answer fills is shown in `code`. Skip anything that doesn't apply.

---

## 1. The target job (do this first, everything else is tailored to it)

1. What exact job title are you applying for? Copy it from the posting. -> `target.job_title`, and usually `headline`
2. Paste the posting's requirements and "nice to have" sections. Which skills, tools, licences and phrases show up? -> `target.keywords`
   - Copy them exactly as written ("Microsoft Excel", "WHMIS", "point of sale", "patient care", "Class 1 licence").
   - 10-25 keywords is plenty. Only keep ones that are true for you.
3. Is this one specific posting, or a type of job you're applying to broadly?
4. What do you know about the employer (industry, size, values) that you want to speak to?

## 2. Contact details -> `name`, `contact`

5. Your name exactly as you want it to appear (a preferred first name is fine).
6. Phone number.
7. A professional-looking email (firstname.lastname@... works best).
8. City and province/state. No street address needed.
9. LinkedIn URL, if you have one.
10. Portfolio, website or online work samples, if relevant (designers, writers, trades with photo galleries, developers).

## 3. Summary -> `headline`, `summary`

11. In a few words, how would you describe yourself professionally? ("Customer Service Supervisor", "Licensed Electrician", "Bookkeeper")
12. Roughly how many years of relevant experience do you have? Count related volunteer work and school placements too.
13. What are the 2-3 things you're genuinely best at? (Think about what coworkers or managers come to you for.)
14. What's the result you're most proud of? Try to put a number on it.
15. What do you want to do more of in your next job?

> Write 2-3 sentences, 30-60 words. Include the target job title and 3-5 of the top keywords naturally.

## 4. Work experience -> `experience[]` (most recent first, one block per job)

For each job:

16. Job title, employer, city, start month/year, end month/year (or "Present").
17. In a sentence, what was the job? Who did you serve, and what were you responsible for?
18. What were the main tasks you did every day or every week?
19. What did you **improve or make easier**? (faster service, fewer mistakes, less waste, better reviews, more sales, cleaner process) By how much?
20. What problems did you **solve or handle well**? (an upset customer, a broken process, an emergency, a busy rush)
21. How big was it? (customers or patients per day, sales per shift, $ handled, team size, number of locations, jobs completed)
22. Did you **train, supervise or lead** anyone, open/close, handle cash, keys, scheduling or inventory?
23. What equipment, software or tools did you use? (POS systems, Excel, booking software, forklifts, medical charting, power tools, social media...)
24. Any recognition: promotions, raises, employee of the month, being trusted with more responsibility, good reviews?

> Turn each answer into a bullet: **action verb + what you did + how/with what + result or number.**
> Weak: "Responsible for the cash register."
> Strong: "Processed 150+ transactions per shift with a 100% balanced till over 18 months."
> Weak: "Helped customers."
> Strong: "Resolved customer complaints on the floor, raising the store's Google rating from 3.9 to 4.5 in a year."
> Action verbs: managed, trained, served, organized, scheduled, resolved, improved, reduced, increased, built, led, coordinated, prepared, maintained, installed, inspected, assisted, delivered.
> Aim for 3-6 bullets for recent or relevant jobs, 1-3 for older ones.

## 5. Projects -> `projects[]` (optional)

Useful for students, career changers, freelancers and anyone with side work.

25. Name of the project, event, side business or school project, and a link if there is one.
26. What was it, and who was it for?
27. What tools, skills or methods did you use?
28. What did *you* personally do? (on a group project, be specific)
29. Any results: money raised, people reached, sales made, a grade or award?

## 6. Education -> `education[]`

30. Credential and field (e.g. "High School Diploma", "Certificate, Office Administration", "Bachelor of Nursing"), school, city, start and end/expected date.
31. GPA or average, only if it's strong (3.5/4.0 or 85%+).
32. Honours, scholarships, dean's list.
33. Courses, placements, practicums or apprenticeships related to the job.

> With a few years of work experience, education usually goes after it. Students and new grads can move it up using `section_order`.

## 7. Certifications and licences -> `certifications[]`

34. Certificates, licences, tickets or courses, with who issued them and month/year. Examples: First Aid/CPR, Food Safe, WHMIS, Smart Serve/ProServe, Class 5 or Class 1 driver's licence, forklift, Red Seal, security licence, software certifications. In-progress ones: "Expected Month YYYY".

## 8. Skills -> `skills[]`

35. Software and tools you can use on the job (e.g. Microsoft Office, Excel, Google Workspace, QuickBooks, POS systems, Square, booking systems, medical records software, power tools, specialized equipment).
36. Job-specific skills from the posting (e.g. "inventory management", "patient care", "bookkeeping", "food preparation", "blueprint reading", "social media scheduling").
37. Professional skills the posting mentions, in its exact words (e.g. "customer service", "time management", "teamwork", "conflict resolution").
38. Languages you speak, and how well.

> Use the posting's exact wording. If you use an abbreviation, spell it out once: "Point of Sale (POS)".

## 9. Awards, volunteering, extras -> `awards[]`, `volunteer[]`

39. Awards, recognition, competitions.
40. Volunteer roles (same format as jobs), especially ones showing leadership or skills the job needs.
41. Anything else an employer should know? (available weekends, can lift 50 lbs, own vehicle, willing to relocate, security clearance)

## 10. Final checks

42. Is every date in "Month YYYY" format?
43. Is it 1 page (under ~5 years of experience) or at most 2?
44. Run `python scripts/resume_generator.py --check resume_data.json` and fix the ATS tips it prints.
