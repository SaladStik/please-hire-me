"""
Generic ATS resume generator.

All resume content lives in a JSON data file, so the same script builds a resume
for anyone. The layout is single-column, plain text, standard section names and
fonts, which is what applicant-tracking systems parse most reliably.

Usage
    python resume_generator.py --blank                 # writes a blank resume_data.json to the current folder
    python resume_generator.py path/to/resume_data.json
    python resume_generator.py                         # builds from ./resume_data.json
    python resume_generator.py --interview             # asks the intake questions, saves the answers as JSON, builds the resume
    python resume_generator.py --check path/to/data.json   # only print ATS warnings, don't build

The .docx is saved next to the JSON file it was built from.
Requires: pip install python-docx
"""
import json
import re
import sys
from datetime import datetime
from pathlib import Path

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Inches, Pt, RGBColor

HERE = Path(__file__).resolve().parent

BLANK = {
    "name": "",
    "headline": "",
    "target": {"job_title": "", "keywords": []},
    "contact": [],
    "summary": "",
    "experience": [{"title": "", "organization": "", "location": "", "start": "", "end": "", "bullets": []}],
    "projects": [],
    "education": [{"credential": "", "school": "", "location": "", "start": "", "end": "", "details": []}],
    "certifications": [],
    "skills": [
        {"category": "Software & Tools", "items": ""},
        {"category": "Job-Specific Skills", "items": ""},
        {"category": "Professional Skills", "items": ""},
        {"category": "Languages Spoken", "items": ""},
    ],
    "awards": [],
    "volunteer": [],
    "section_order": ["summary", "experience", "projects", "education", "certifications", "skills", "awards", "volunteer"],
    "section_titles": {},
    "style": {"font": "Calibri", "body_size": 10.5, "margin_top_bottom": 0.5, "margin_sides": 0.75},
}

DEFAULT_SECTION_ORDER = [
    "summary", "experience", "projects", "education",
    "certifications", "skills", "awards", "volunteer",
]
SECTION_TITLES = {
    "summary": "Professional Summary",
    "experience": "Professional Experience",
    "projects": "Projects",
    "education": "Education",
    "certifications": "Certifications",
    "skills": "Skills",
    "awards": "Awards & Honors",
    "volunteer": "Volunteer Experience",
}


# ------------------------------------------------------------------ formatting helpers
class Builder:
    def __init__(self, style):
        self.font = style.get("font", "Calibri")
        self.body = float(style.get("body_size", 10.5))
        self.doc = Document()
        s = self.doc.sections[0]
        s.page_width, s.page_height = Inches(8.5), Inches(11)
        s.top_margin = s.bottom_margin = Inches(float(style.get("margin_top_bottom", 0.5)))
        s.left_margin = s.right_margin = Inches(float(style.get("margin_sides", 0.75)))

    def run(self, para, text, size=None, bold=False, italic=False, color=None):
        r = para.add_run(text)
        name = self.font
        r.font.name = name
        r.font.size = Pt(size or self.body)
        r.bold, r.italic = bold, italic
        if color:
            r.font.color.rgb = RGBColor(*color)
        rpr = r._element.get_or_add_rPr()
        fonts = rpr.find(qn("w:rFonts"))
        if fonts is None:
            fonts = parse_xml('<w:rFonts {} w:ascii="{n}" w:hAnsi="{n}" w:cs="{n}" w:eastAsia="{n}"/>'.format(nsdecls("w"), n=name))
            rpr.insert(0, fonts)
        else:
            for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
                fonts.set(qn(a), name)
        return r

    def para(self, before=0, after=0, line=None, indent=None, align=None):
        p = self.doc.add_paragraph()
        ppr = p._element.get_or_add_pPr()
        sp = parse_xml("<w:spacing {}/>".format(nsdecls("w")))
        sp.set(qn("w:before"), str(before))
        sp.set(qn("w:after"), str(after))
        if line:
            sp.set(qn("w:line"), str(line))
            sp.set(qn("w:lineRule"), "auto")
        ppr.append(sp)
        if indent:
            ppr.append(parse_xml('<w:ind {} w:left="{}" w:hanging="180"/>'.format(nsdecls("w"), indent)))
        if align:
            p.alignment = align
        return p

    def heading(self, text):
        p = self.para(before=85, after=24)
        self.run(p, text.upper(), size=11, bold=True)
        p._element.get_or_add_pPr().append(parse_xml(
            '<w:pBdr {}><w:bottom w:val="single" w:sz="6" w:space="1" w:color="000000"/></w:pBdr>'.format(nsdecls("w"))))

    def entry(self, title, org="", dates="", location=""):
        # ATS-standard two-line entry: the title alone on line 1, then
        # "Organization | Location | Start - End" on line 2. Keeping the title on
        # its own line stops parsers from merging it with the employer name.
        p = self.para(before=38, after=0, line=230)
        self.run(p, title, size=self.body, bold=True)
        meta = " | ".join(x for x in (org, location, dates) if x)
        if meta:
            p2 = self.para(before=0, after=12, line=210)
            self.run(p2, meta, size=self.body - 0.5)

    def bullet(self, text):
        p = self.para(line=220, indent=360)
        self.run(p, "• " + text)

    def labeled(self, label, body, before=4, after=4):
        p = self.para(before=before, after=after, line=220)
        self.run(p, label + ": ", size=self.body - 0.5, bold=True)
        self.run(p, body, size=self.body - 0.5)

    def item(self, bold_part, rest=""):
        p = self.para(before=4, after=2, line=220)
        self.run(p, bold_part, size=self.body - 0.5, bold=True)
        if rest:
            self.run(p, rest, size=self.body - 0.5)


def dates(item):
    s, e = item.get("start", "").strip(), item.get("end", "").strip()
    if s and e:
        return f"{s} - {e}"
    return s or e


# ------------------------------------------------------------------ sections
def build(data):
    b = Builder(data.get("style", {}))
    p = b.para(align=WD_ALIGN_PARAGRAPH.CENTER)
    b.run(p, data.get("name", "").strip() or "Your Name", size=22, bold=True)
    if data.get("headline"):
        p = b.para(align=WD_ALIGN_PARAGRAPH.CENTER)
        b.run(p, data["headline"], size=11)
    contact = [c for c in data.get("contact", []) if c and c.strip()]
    if contact:
        p = b.para(align=WD_ALIGN_PARAGRAPH.CENTER)
        b.run(p, " | ".join(contact), size=10)

    for key in data.get("section_order") or DEFAULT_SECTION_ORDER:
        content = data.get(key)
        if not content:
            continue
        title = data.get("section_titles", {}).get(key, SECTION_TITLES.get(key, key.title()))
        if key == "summary":
            b.heading(title)
            p = b.para(before=20, after=40, line=260)
            b.run(p, content.strip())
        elif key in ("experience", "volunteer"):
            b.heading(title)
            for job in content:
                b.entry(job.get("title", ""), job.get("organization", ""), dates(job), job.get("location", ""))
                for x in job.get("bullets", []):
                    if x.strip():
                        b.bullet(x.strip())
        elif key == "projects":
            b.heading(title)
            for pr in content:
                name = pr.get("name", "")
                if pr.get("tech"):
                    name += " (" + pr["tech"] + ")"
                b.entry(name, pr.get("link", ""), dates(pr))
                for x in pr.get("bullets", []):
                    if x.strip():
                        b.bullet(x.strip())
        elif key == "education":
            b.heading(title)
            for ed in content:
                b.entry(ed.get("credential", ""), ed.get("school", ""), dates(ed), ed.get("location", ""))
                for x in ed.get("details", []):
                    if x.strip():
                        b.bullet(x.strip())
        elif key in ("certifications", "awards"):
            b.heading(title)
            for c in content:
                rest = ""
                if c.get("issuer"):
                    rest += " - " + c["issuer"]
                if c.get("date"):
                    rest += " (" + c["date"] + ")"
                b.item(c.get("name", ""), rest)
        elif key == "skills":
            b.heading(title)
            for s in content:
                items = s.get("items", "")
                if isinstance(items, list):
                    items = ", ".join(items)
                if items.strip():
                    b.labeled(s.get("category", "Skills"), items)
    # Document properties: some ATS and recruiters' search tools index these.
    cp = b.doc.core_properties
    cp.author = data.get("name", "")
    cp.title = f'{data.get("name", "")} - Resume' + (f' - {data["headline"]}' if data.get("headline") else "")
    cp.subject = data.get("target", {}).get("job_title", "") or data.get("headline", "")
    cp.keywords = ", ".join(data.get("target", {}).get("keywords", []))
    cp.comments = ""
    return b.doc


def resume_text(data):
    parts = [data.get("headline", ""), data.get("summary", "")]
    for sec in ("experience", "projects", "volunteer"):
        for j in data.get(sec, []):
            parts += [j.get("title", ""), j.get("name", ""), j.get("tech", "")] + j.get("bullets", [])
    for ed in data.get("education", []):
        parts += [ed.get("credential", "")] + ed.get("details", [])
    for s in data.get("skills", []):
        it = s.get("items", "")
        parts.append(", ".join(it) if isinstance(it, list) else it)
    parts += [c.get("name", "") for c in data.get("certifications", [])]
    return " ".join(parts).lower()


MONTH_YEAR = re.compile(r"^(Jan(uary)?|Feb(ruary)?|Mar(ch)?|Apr(il)?|May|June?|July?|Aug(ust)?|Sep(t(ember)?)?|Oct(ober)?|Nov(ember)?|Dec(ember)?) \d{4}$|^\d{4}$|^Present$|^Expected [A-Z][a-z]+ \d{4}$", re.I)


# ------------------------------------------------------------------ ATS checks
WEAK_STARTS = ("responsible for", "helped", "worked on", "assisted with", "duties included", "in charge of")


def check(data):
    warn = []
    if not data.get("name"):
        warn.append("No name.")
    contact = " ".join(data.get("contact", []))
    if "@" not in contact:
        warn.append("No email address in contact line.")
    if not re.search(r"\d{3}.?\d{3}.?\d{4}", contact):
        warn.append("No phone number in contact line (optional, but most recruiters expect one).")
    summary = data.get("summary", "")
    if summary and len(summary.split()) > 70:
        warn.append(f"Summary is {len(summary.split())} words; aim for 30-60.")
    bullets = [x.strip() for sec in ("experience", "projects", "volunteer") for j in data.get(sec, []) for x in j.get("bullets", []) if x.strip()]
    for x in bullets:
        low = x.lower().strip()
        if low.startswith(WEAK_STARTS):
            warn.append(f'Weak opener, start with a strong verb instead: "{x[:60]}..."')
        if len(x) > 200:
            warn.append(f'Bullet over 200 characters, split or trim: "{x[:60]}..."')
    if bullets and not any(re.search(r"\d", x) for x in bullets):
        warn.append("No numbers in any bullet; add at least a few measurable results (%, $, counts, time saved).")
    # Keyword match against the target posting (the biggest ATS ranking factor)
    target = data.get("target", {})
    kws = [k for k in target.get("keywords", []) if k.strip()]
    if kws:
        text = resume_text(data)
        missing = [k for k in kws if re.search(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", text) is None]
        hit = len(kws) - len(missing)
        warn.append(f"Keyword match: {hit}/{len(kws)} ({round(100 * hit / len(kws))}%) of the posting's keywords appear.")
        if missing:
            warn.append("Missing keywords (add the ones that are true for you, in a bullet or Skills): " + ", ".join(missing))
        for k in kws:
            n = len(re.findall(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])", text))
            if n > 6:
                warn.append(f'"{k}" appears {n} times; that can read as keyword stuffing.')
    else:
        warn.append("No target keywords set. Paste the job posting's key skills into target.keywords for a match report.")
    tt = target.get("job_title", "").strip().lower()
    if tt and tt not in (data.get("headline", "") + " " + data.get("summary", "")).lower():
        warn.append(f'Target title "{target["job_title"]}" is not in your headline or summary; ATS rank exact title matches higher.')
    for sec in ("experience", "projects", "education", "volunteer"):
        for j in data.get(sec, []):
            for f in ("start", "end"):
                v = j.get(f, "").strip()
                if v and not MONTH_YEAR.match(v):
                    warn.append(f'Date "{v}" in {sec} isn\'t "Month YYYY" / "YYYY" / "Present"; ATS may misread it.')
    words = len(resume_text(data).split())
    if words > 900:
        warn.append(f"About {words} words; likely more than 2 pages. Trim older or less relevant bullets.")
    if len(data.get("skills", [])) == 0:
        warn.append("No Skills section; ATS match a lot of keywords from it.")
    seen = set()
    for x in bullets:
        if x in seen:
            warn.append(f'Duplicate bullet: "{x[:60]}..."')
        seen.add(x)
    return warn


# ------------------------------------------------------------------ interview mode
def ask(prompt, default=""):
    v = input(f"{prompt}{' [' + default + ']' if default else ''}: ").strip()
    return v or default


def ask_list(prompt):
    print(prompt + " (one per line, blank line to finish)")
    out = []
    while True:
        v = input("  - ").strip()
        if not v:
            return out
        out.append(v)


def interview():
    print("Resume intake. Press Enter to skip anything that doesn't apply.\n")
    d = json.loads(json.dumps(BLANK))
    d["name"] = ask("1. Full name as it should appear")
    d["headline"] = ask("2. Target job title / headline (e.g. 'Office Administrator', 'Registered Nurse', 'Software Developer')")
    d["target"] = {"job_title": ask("2b. Exact job title from the posting you're applying to"),
                   "keywords": [k.strip() for k in ask("2c. Paste the key skills, tools, licences and phrases from the posting, comma separated").split(",") if k.strip()]}
    d["contact"] = [x for x in (ask("3. Phone"), ask("4. Email"), ask("5. City, Province/State"),
                                ask("6. LinkedIn URL"), ask("7. Portfolio / GitHub URL")) if x]
    d["summary"] = ask("8. Two or three sentences: who you are, your strongest skills, what you want next")
    d["experience"] = []
    while ask("\nAdd a job? (y/n)", "y" if not d["experience"] else "n").lower().startswith("y"):
        d["experience"].append({
            "title": ask("  Job title"), "organization": ask("  Company"), "location": ask("  Location"),
            "start": ask("  Start (e.g. June 2023)"), "end": ask("  End (or Present)"),
            "bullets": ask_list("  What did you do, improve, handle or achieve? Lead with an action verb, include numbers (customers, $, %, time)"),
        })
    d["projects"] = []
    while ask("\nAdd a project (school, volunteer, personal, side business)? (y/n)", "n").lower().startswith("y"):
        d["projects"].append({
            "name": ask("  Project name"), "tech": ask("  Main tools / methods used"), "link": ask("  Link"),
            "start": ask("  Start"), "end": ask("  End"), "bullets": ask_list("  What it does and what you did"),
        })
    d["education"] = []
    while ask("\nAdd education? (y/n)", "y" if not d["education"] else "n").lower().startswith("y"):
        d["education"].append({
            "credential": ask("  Credential (e.g. High School Diploma, Certificate in Accounting, BSc Nursing)"), "school": ask("  School"),
            "location": ask("  Location"), "start": ask("  Start"), "end": ask("  End / expected"),
            "details": ask_list("  Honours, GPA (if 3.5+), relevant coursework"),
        })
    d["certifications"] = [{"name": c, "issuer": "", "date": ""} for c in ask_list("\nCertifications and licences (First Aid, Food Safe, forklift, driver's licence, trade tickets...)")]
    d["skills"] = []
    for cat in ("Software & Tools", "Job-Specific Skills", "Professional Skills", "Languages Spoken"):
        items = ask(f"Skills - {cat} (comma separated)")
        if items:
            d["skills"].append({"category": cat, "items": items})
    d["awards"] = [{"name": a, "issuer": "", "date": ""} for a in ask_list("\nAwards / honours")]
    d["volunteer"] = []
    safe = re.sub(r"[^A-Za-z0-9]+", "_", d["name"] or "resume").strip("_")
    out = Path.cwd() / f"resume_data_{safe}.json"
    out.write_text(json.dumps(d, indent=2), encoding="utf-8")
    print("\nSaved answers to", out)
    return out


# ------------------------------------------------------------------ main
def save(doc, data, data_path):
    safe = re.sub(r"[^A-Za-z0-9]+", "_", data.get("name") or "Resume").strip("_")
    target = data_path.parent / f"Resume_{safe}.docx"
    try:
        doc.save(target)
    except PermissionError:
        target = data_path.parent / f"Resume_{safe}_{datetime.now():%Y%m%d_%H%M%S}.docx"
        doc.save(target)
    return target


def main(argv):
    if "--blank" in argv:
        out = Path.cwd() / "resume_data.json"
        if out.exists():
            sys.exit(f"{out} already exists; not overwriting.")
        out.write_text(json.dumps(BLANK, indent=2), encoding="utf-8")
        print("Blank template written to", out)
        return
    if "--interview" in argv:
        path = interview()
    else:
        args = [a for a in argv if not a.startswith("--")]
        path = Path(args[0]) if args else Path.cwd() / "resume_data.json"
    if not path.exists():
        sys.exit(f"Data file not found: {path}\nRun with --blank to create one, or --interview to answer questions.")
    data = json.loads(path.read_text(encoding="utf-8"))
    warnings = check(data)
    for w in warnings:
        print("ATS tip:", w)
    if "--check" in argv:
        return
    out = save(build(data), data, path.resolve())
    print("Resume saved to:", out)


if __name__ == "__main__":
    main(sys.argv[1:])
