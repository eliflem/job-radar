"""One-off: part-time jobs around Frankfurt / Bad Homburg / Oberursel, last ~7 working days.
Collects raw listings (JobSpy, Arbeitsagentur Teilzeit, a few Frankfurt startup ATS feeds) into
oneoff/results.json; Claude reviews them for language, startup fit and certification requirements."""
import base64, json, re, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import scrape as S

OUT = Path(__file__).parent / "results.json"
HOURS = 216
TITLE_X = re.compile(r"werkstudent|working student|intern\b|internship|praktik|ausbildung|azubi|trainee|duales? stud|abschlussarbeit|thesis", re.I)
res, errs = {}, []

def add(src, company, title, url, location="", posted="", desc="", jt=""):
    if not title or TITLE_X.search(title):
        return
    k = url or f"{company}|{title}"
    if k in res:
        return
    res[k] = dict(source=src, company=(company or "").strip(), title=title.strip(), url=url, location=location or "",
                  posted=str(posted or "")[:10], job_type=jt or "", description=S.clean_text(desc or "")[:5000])

# --- JobSpy
from jobspy import scrape_jobs
terms = ["part time", "part-time", "teilzeit english", "english speaking", "turkish", "türkisch", "startup",
         "assistant", "operations", "customer support", "customer success", "marketing", "sales", "office manager",
         "community manager", "project manager", "product", "content", "recruiter", "data analyst", "social media",
         "event", "bookkeeping", "admin", "barista", "retail", "host"]
locs = ["Frankfurt am Main, Germany", "Bad Homburg vor der Höhe, Germany", "Oberursel, Germany"]
for loc in locs:
    for t in terms:
        kw = dict(site_name=["indeed", "linkedin"], search_term=t, location=loc, distance=15, results_wanted=60,
                  hours_old=HOURS, country_indeed="germany", job_type="parttime", verbose=0)
        try:
            df = scrape_jobs(**kw)
        except Exception as e:
            errs.append(f"jobspy {loc}/{t}: {e}"[:200]); time.sleep(10); continue
        for r in df.to_dict("records"):
            add(r.get("site"), r.get("company"), r.get("title"), r.get("job_url") or r.get("job_url_direct"),
                r.get("location"), r.get("date_posted"), r.get("description") or "", str(r.get("job_type") or ""))
        time.sleep(3)
    print(loc, len(res), flush=True)
# untyped searches that mention part time in the query
for t in ["part time english", "part-time english speaking", "part time startup", "teilzeit startup english", "20 hours per week", "minijob english"]:
    try:
        df = scrape_jobs(site_name=["indeed", "linkedin", "google"], search_term=t, location="Frankfurt am Main, Germany",
                         google_search_term=f"{t} jobs near Frankfurt am Main since last week", distance=15,
                         results_wanted=60, hours_old=HOURS, country_indeed="germany", verbose=0)
        for r in df.to_dict("records"):
            add(r.get("site"), r.get("company"), r.get("title"), r.get("job_url") or r.get("job_url_direct"),
                r.get("location"), r.get("date_posted"), r.get("description") or "", str(r.get("job_type") or ""))
    except Exception as e:
        errs.append(f"jobspy untyped {t}: {e}"[:200])
    time.sleep(3)
print("jobspy", len(res), flush=True)

# --- LinkedIn descriptions
n = 0
for v in res.values():
    if v["source"] == "linkedin" and not v["description"]:
        m = re.search(r"(\d{6,})", v["url"] or "")
        if m:
            v["description"] = S.clean_text(S.linkedin_description(m.group(1)))[:5000]; n += 1; time.sleep(1.2)
print("linkedin desc", n, flush=True)

# --- Arbeitsagentur, Teilzeit
ba = {}
for wo in ["Frankfurt am Main", "Bad Homburg vor der Höhe", "Oberursel (Taunus)"]:
    for was in ["English", "Englisch", "Türkisch", "Turkish", "Startup", "Start-up", "englischsprachig"]:
        for page in range(1, 4):
            p = {"angebotsart": 1, "veroeffentlichtseit": 9, "size": 100, "page": page, "wo": wo, "umkreis": 15,
                 "arbeitszeit": "tz", "was": was}
            try:
                r = S.get(f"{S.BA_BASE}/pc/v6/jobs", params=p, headers=S.BA_HEADERS); r.raise_for_status()
                offs = r.json().get("stellenangebote") or []
            except Exception as e:
                errs.append(f"ba {wo}/{was}: {e}"[:200]); break
            for o in offs:
                ba[o["refnr"]] = o
            if len(offs) < 100:
                break
for refnr, o in ba.items():
    title = o.get("titel") or o.get("beruf") or ""
    if TITLE_X.search(title):
        continue
    desc = ""
    try:
        enc = base64.b64encode(refnr.encode()).decode()
        r = S.get(f"{S.BA_BASE}/pc/v4/jobdetails/{enc}", headers=S.BA_HEADERS)
        if r.ok:
            desc = r.json().get("stellenangebotsBeschreibung", "")
    except Exception:
        pass
    add("arbeitsagentur", o.get("arbeitgeber"), title, f"https://www.arbeitsagentur.de/jobsuche/jobdetail/{refnr}",
        (o.get("arbeitsort") or {}).get("ort", ""), o.get("aktuelleVeroeffentlichungsdatum"), desc, "Teilzeit")
    time.sleep(0.4)
print("ba", len(ba), len(res), flush=True)

# --- Frankfurt-area startup career feeds (part-time postings only)
startups = {"Clark": ["clark", "clarkgermany"], "Cashlink": ["cashlink"], "Fintech Community Frankfurt": ["tech-quartier", "techquartier"],
            "Kinexon": ["kinexon"], "Ryd": ["ryd"], "Linus Digital Finance": ["linus", "linus-digital-finance"],
            "Fincite": ["fincite"], "Traide": ["traide"], "Ebury": ["ebury"], "Upvest": ["upvest"],
            "Bitpanda": ["bitpanda"], "Monkee": ["monkee"], "Tradity": ["tradity"], "Evan": ["evan"],
            "Vivid Money": ["vivid"], "Smartbroker": ["smartbroker"], "Mainova Ventures": ["mainova"],
            "AIOS": ["aios"], "Instaffo": ["instaffo"], "Heyflow": ["heyflow"], "Statworx": ["statworx"],
            "Fynn": ["fynn"], "Unchained": ["unchained"], "Nuri": ["nuri"], "Conda": ["conda"]}
PT = re.compile(r"part[- ]?time|teilzeit|minijob|\b(1[0-9]|2[0-9]|30)\s*(hours|h|std|stunden)\b", re.I)
FFM = re.compile(r"frankfurt|bad homburg|oberursel|eschborn|offenbach|hessen|remote|germany|deutschland", re.I)
for name, slugs in startups.items():
    for sl in slugs:
        hit = None
        for a, fn in S.ATS.items():
            try:
                hit = fn(sl)
            except Exception:
                hit = None
            if hit:
                break
        if hit:
            for p in hit:
                txt = f"{p.get('title','')} {p.get('description','')}"
                if PT.search(txt) and FFM.search(p.get("location") or "remote"):
                    add(f"career:{a}", name, p.get("title"), p.get("url"), p.get("location"), p.get("posted"), p.get("description"), "part-time?")
            break
print("total", len(res), flush=True)
OUT.write_text(json.dumps({"errors": errs, "jobs": list(res.values())}, ensure_ascii=False, indent=1))
