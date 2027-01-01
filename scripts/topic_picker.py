"""
Picks a topic that has NOT been published on this site yet.

Why this exists: the old logic was TOPICS[day_of_year % len(TOPICS)]. Once every
topic in the fixed list had been written, sites either skipped silently every day
(green tick, no article) or re-published the same title again and again
(duplicate content). This picker:

  1. uses today's rotation topic if it is still unpublished,
  2. otherwise the first unpublished topic left in the list,
  3. otherwise asks Claude for a brand-new title that does not overlap anything
     already on the site.

If step 3 fails the script exits with an error, so the GitHub run turns red and
someone notices, instead of "succeeding" while publishing nothing.
"""
import json
import os
import re
import sys
from datetime import datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
MODEL = "claude-haiku-4-5-20251001"

# 17 Dec 2026: comparison, fee and coaching-review articles are written by hand from each provider's
# own page (category "Comparative"). The daily writer must not choose them, because it invents fees.
BLOCKED_TOPIC = re.compile(
    r"\bcoaching\b|\bvs\.? (?:allen|aakash|pw|physics wallah|unacademy|vedantu|byju|padhle)"
    r"|aim720|yodd?ha|vijay batch|\bpadhle\b|\ballen\b|\baakash\b|unacademy|vedantu|physics wallah|\bbyju"
    # 22 Dec 2026: neetgov wrote wrong facts on these two (ranks are not made from percentiles; PwD seats are not supernumerary)
    r"|stalling|tactics|supernumerary|marks? (?:to|vs\.?) rank|rank (?:predict|calculat|conversion)|score calculator|safe score|expected cut-?off"
    # 28 Dec 2026: every daily cutoff article so far had made-up marks; the sourced page is neet-2026-expected-cutoff.html on neetsuccess.com
    r"|expected marks|\bcut-?offs?\b"
    r"|\bbatch(?:es)? (?:fee|for|details)|best (?:online )?(?:batch|course|platform|app|institute|test series)", re.I)


# 17 Dec 2026: checked against the official NEET UG 2026 syllabus (NMC notice, 22 Dec 2025):
# https://cdnbbsr.s3waas.gov.in/s37bc1ec1d9c3426357e69acd5bf320061/uploads/2026/01/202601081066816297.pdf
# These old NCERT chapters are not in it, and the sites had posted about 20 articles on them.
# Update this list when the NEET UG 2027 syllabus comes out.
NOT_IN_SYLLABUS = re.compile(
    r"apoptosis|programmed cell death|animal behavio|ethology|imprinting|classical conditioning|operant conditioning"
    r"|surface chemistry|adsorption|colloid|solid state|crystal (?:system|lattice|defect)|unit cell|states of matter|gaseous state"
    r"|\bs[- ]block|alkali(?:ne)? (?:earth )?metal|polymers?\b|everyday life|metallurg|isolation of elements|environmental chem"
    r"|digestion|digestive|stomach|intestin|gastric|peristalsis|alimentary|mineral nutrition|nitrogen (?:cycle|fixation)|transport in plants|transpiration|water potential|translocation in plants"
    r"|asexual|vegetative propagation|reproduction in organisms|animal husbandry|poultry|fisher(?:y|ies)|apiculture|bee-?keeping|plant breeding"
    r"|tissue culture|single cell protein|food production|environmental issues|pollution|greenhouse effect|ozone (?:layer|depletion)|thermoregulation"
    r"|photomorphogen|phytochrome|photoperiod|vernali[sz]|etiolat|\bdental\b|oral health|\bteeth\b|\btooth\b"
    r"|doppler|transistor|radioactiv|compton|davisson|nuclear decay|(?:alpha|beta|gamma)[- ]decay|decay (?:law|constant)|nucle(?:ar|i)\b.*(?:decay|half-life)|cyclotron|potentiometer|communication systems?|heat engine|carnot|refrigerator"
    # 24 Dec 2026: succession is not in the official syllabus or the current NCERT chapter
    r"|\bsuccession\b"
    # 25 Dec 2026: organic sulfur compounds are not a unit in the official syllabus
    r"|nitrogen and sul(?:f|ph)ur|sul(?:f|ph)ur compounds|\bthiols?\b|thioether", re.I)


# Each NEET site has its own angle, so the 7 sites stop writing the same chapter on the
# same day (on 29 Nov 2026 five of them all wrote about photosynthesis).
SITE_FOCUS = {
    "neetaspirant.com": "first-attempt NEET aspirants in Class 11-12: clear concept explainers of NCERT chapters, with examples and common doubts",
    "neetdropper.com": "NEET droppers and repeaters: one-year plans, how to fix weak chapters, revision and mock-test strategy for a second attempt",
    "neet2027.org": "the NEET 2027 batch: month-by-month plans, syllabus coverage, chapter priority and timetables for students writing NEET in 2027",
    "neet2028.org": "students writing NEET in 2028 (now in Class 11): building strong basics early, Class 11 chapters, habits and long-term planning",
    "neetsuccess.com": "scoring strategy: time management in the exam, avoiding silly mistakes, how toppers-style revision works, mock test analysis, last-month plans",
    "neetexam.org": "facts about the NEET exam itself: pattern, marking scheme, chapter weightage, previous-year question trends and high-yield question practice",
    "neetgov.com": "getting a government medical college seat: counselling rounds, quotas, fees, bonds and college choices",
}
OTHER_SITES = [d for d in SITE_FOCUS]


def other_sites_recent_titles(domain, per_site=12):
    """Recent titles on our other NEET sites (public articles.json). Never fails the run."""
    import urllib.request
    out = []
    for d in OTHER_SITES:
        if d == domain:
            continue
        try:
            with urllib.request.urlopen(f"https://{d}/articles.json", timeout=8) as r:
                items = json.loads(r.read().decode("utf-8", "ignore"))
            items = sorted(items, key=lambda a: str(a.get("date", "")), reverse=True)
            out += [a["title"] for a in items[:per_site] if a.get("title")]
        except Exception:
            pass
    return out


# Chapter words used to make sure a new title is not on the same chapter as a sister
# site's recent post (the prompt alone was not always followed, e.g. 30 Nov 2026).
CHAPTER_WORDS = [
    # 26 Dec 2026: words the check missed (bonding without "chemical", respiratory quotient, crosses, selection)
    "bonding", "respiratory quotient", "genotype", "phenotype", "punnett", "monohybrid", "dihybrid", "mutation", "speciation", "natural selection",
    "photosynthe", "respiration", "genetic", "mendel", "inheritance", "evolution", "reproduct",
    "gametogenesis", "cell cycle", "cell division", "biomolecule", "enzyme", "plant growth",
    "ecolog", "ecosystem", "biodiversity", "digestion", "breathing", "circulation", "excretion",
    "locomotion", "neural", "hormone", "hormonal", "endocrine", "biotechnolog", "human health", "microbe",
    "morpholog", "anatomy", "kingdom", "taxonom", "thermodynamic", "kinematic", "rotational",
    "circular motion", "gravitation", "oscillation", "waves", "electrostatic", "current electricity",
    "magnetism", "electromagnetic", "optics", "photoelectric", "photon", "atoms", "nuclei",
    "semiconductor", "fluid", "laws of motion", "work energy", "equilibrium", "electrochemi",
    "chemical kinetics", "solutions", "hydrocarbon", "aldehyde", "amine", "coordination",
    "p-block", "s-block", "d-block", "periodic", "chemical bonding", "mole concept", "redox",
    "haloalkane", "alcohol", "polymer", "molecular basis",
    "immun", "tissue", "tropism", "mineral nutrition", "transport in plants", "body fluid",
    "cell structure", "isomer", "states of matter", "ionic equilibrium", "units and measurement",
    "vector", "thermal", "dual nature", "alternating current", "induction", "capacitor",
    "carbohydrate", "lipid", "amino acid", "protein", "nucleic acid", "muscle", "skeletal",
    "animal husbandry", "pigment", "homeostasis", "thermoregulation", "prokaryot", "organelle",
    "cell membrane", "coordination compound",
    "thermochem", "enthalpy", "hess", "bone", "joint", "skeleton", "nervous", "neuron", "synap",
    "glycolysis", "krebs", "heart", "circulatory",
    # 22 Dec 2026: neet2028 wrote photomorphogenesis twice, neet2027 wrote d-block and f-block on two days running
    "germination", "dormancy", "auxin", "gibberellin", "carboxylic", "transition element", "f-block", "lanthan", "haloarene", "ethers",
    # 24 Dec 2026: neetaspirant wrote DNA structure on two days running; neet2027 + neetdropper both wrote Hydrocarbons
    "nucleotide", "dna", "double helix", "replication", "transcription", "aromatic", "benzene", "alkene", "alkyne", "structural organi",
    # 25 Dec 2026: neet2027 + neetaspirant both wrote nitrogen compounds on the same morning
    "nitrogen", "nitrile", "amide", "diazonium", "meiosis", "mitosis", "germ cell", "chromosome reduction", "acid-base", "buffer",
    "vaccin", "antibod", "equations of motion", "projectile",
    # 27 Dec 2026: ethers (neet2027) and phenols (neet2028) went out on the same morning
    "phenol", "stereo", "chiral", "enantiomer", "puberty", "adolescen", "menstrua", "dielectric", "epitheli",
    # 30 Dec 2026: words that let repeats through (concentration cells on 28 + 30 Dec at neetsuccess)
    "concentration cell", "nernst", "emf", "galvanic", "alkyl halide", "nucleophilic substitution", "stoichiometr", "limiting reagent", "ligand", "solubility", "ksp", "equilibria",
    "excret", "kidney", "osmoregul", "doppler", "beats", "organ pipe", "quantum number", "atomic structure", "bohr", "colligative", "elasticity", "viscosity", "surface tension",
    "heat transfer", "kinetic theory", "population", "energy flow", "taxonomy", "protist", "fungi", "algae", "phyla", "animal kingdom", "plant kingdom", "contracepti", "reproductive health",
    "resonance", "inductive effect", "salt analysis", "titration", "purification", "interference", "diffraction", "lenses", "mirrors", "logic gate", "diode", "harmonic", "friction", "simple harmonic",
    "ketone", "carbonyl", "cyanohydrin", "cytoplasm", "cell inclusion", "lysosom", "golgi", "transition metal", "oxidation state", "escape velocity", "gravitational",
    "muscular", "sliding filament", "ventilation", "gas exchange", "hydrolysis", "reaction mechanism",
    "merit list", "tie-break",
]
# Different words for the same chapter (15 Dec 2026: neetaspirant "Prokaryotic vs Eukaryotic
# Cells" and neetexam "Cell Structure: Organelles" went out on the same morning).
SAME_CHAPTER = {"bonding": "chemical bonding", "respiratory quotient": "respiration", "genotype": "genetic", "phenotype": "genetic", "punnett": "genetic",
                "monohybrid": "genetic", "dihybrid": "genetic", "mendel": "genetic", "inheritance": "genetic", "speciation": "evolution", "natural selection": "evolution",
                "prokaryot": "cell structure", "organelle": "cell structure", "cell membrane": "cell structure",
                "endocrine": "hormone", "hormonal": "hormone",
                # 16 Dec 2026: neet2028 + neetsuccess both posted Thermochemistry; bones/muscles repeated within 2 days
                "thermochem": "thermodynamic", "enthalpy": "thermodynamic", "hess": "thermodynamic",
                "bone": "locomotion", "joint": "locomotion", "skeleton": "locomotion", "skeletal": "locomotion",
                "muscle": "locomotion", "nervous": "neural", "neuron": "neural", "synap": "neural",
                "glycolysis": "respiration", "krebs": "respiration", "heart": "circulation", "body fluid": "circulation",
                "circulatory": "circulation",
                "tropism": "plant growth", "germination": "plant growth", "dormancy": "plant growth", "auxin": "plant growth",
                "gibberellin": "plant growth", "carboxylic": "aldehyde", "transition element": "d-block", "f-block": "d-block",
                "lanthan": "d-block", "haloarene": "haloalkane", "ethers": "alcohol",
                "nucleotide": "biomolecule", "nucleic acid": "biomolecule", "dna": "molecular basis", "double helix": "molecular basis",
                "replication": "molecular basis", "transcription": "molecular basis", "aromatic": "hydrocarbon", "benzene": "hydrocarbon",
                "alkene": "hydrocarbon", "alkyne": "hydrocarbon", "structural organi": "tissue",
                "nitrogen": "amine", "nitrile": "amine", "amide": "amine", "diazonium": "amine", "meiosis": "cell cycle",
                "mitosis": "cell cycle", "cell division": "cell cycle", "germ cell": "cell cycle", "chromosome reduction": "cell cycle",
                "acid-base": "ionic equilibrium", "buffer": "ionic equilibrium", "vaccin": "immun", "antibod": "immun",
                "equations of motion": "kinematic", "projectile": "kinematic",
                "phenol": "alcohol", "stereo": "isomer", "chiral": "isomer", "enantiomer": "isomer", "puberty": "reproduct",
                "adolescen": "reproduct", "menstrua": "reproduct", "gametogenesis": "reproduct", "dielectric": "capacitor", "epitheli": "tissue",
                "concentration cell": "electrochemi", "nernst": "electrochemi", "emf": "electrochemi", "galvanic": "electrochemi",
                "alkyl halide": "haloalkane", "nucleophilic substitution": "haloalkane", "stoichiometr": "mole concept", "limiting reagent": "mole concept",
                "ligand": "coordination", "coordination compound": "coordination", "solubility": "ionic equilibrium", "ksp": "ionic equilibrium", "equilibria": "ionic equilibrium",
                "excret": "excretion", "kidney": "excretion", "osmoregul": "excretion", "doppler": "waves", "beats": "waves", "organ pipe": "waves",
                "bohr": "atoms", "viscosity": "fluid", "surface tension": "fluid", "heat transfer": "thermal", "energy flow": "ecosystem", "taxonomy": "taxonom",
                "protist": "kingdom", "fungi": "kingdom", "algae": "kingdom", "phyla": "kingdom", "animal kingdom": "kingdom", "plant kingdom": "kingdom",
                "contracepti": "reproduct", "reproductive health": "reproduct", "interference": "optics", "diffraction": "optics", "lenses": "optics", "mirrors": "optics",
                "logic gate": "semiconductor", "diode": "semiconductor", "harmonic": "oscillation", "simple harmonic": "oscillation", "friction": "laws of motion",
                "photoelectric": "dual nature", "photon": "dual nature",
                # 1 Jan 2027: neetdropper wrote ketones 3 days after aldehydes; neetaspirant wrote organelles a day after neetdropper
                "ketone": "aldehyde", "carbonyl": "aldehyde", "cyanohydrin": "aldehyde", "cytoplasm": "cell structure", "cell inclusion": "cell structure",
                "lysosom": "cell structure", "golgi": "cell structure", "transition metal": "d-block", "oxidation state": "d-block", "escape velocity": "gravitation",
                "gravitational": "gravitation", "muscular": "locomotion", "sliding filament": "locomotion", "ventilation": "breathing", "gas exchange": "breathing",
                "hydrolysis": "ionic equilibrium", "reaction mechanism": "organic chemistry basics"}


# 30 Dec 2026: neetaspirant ran out of tries because Claude kept proposing taken chapters. Give it the free ones.
SYLLABUS_CHAPTERS = [
    "Units and Measurement", "Kinematics: Motion in a Plane", "Laws of Motion and Friction", "Work Energy and Power", "Rotational Motion", "Gravitation",
    "Mechanical Properties of Solids: Elasticity", "Fluid Mechanics: Viscosity and Surface Tension", "Thermal Properties and Heat Transfer", "Thermodynamics",
    "Kinetic Theory of Gases", "Oscillations: Simple Harmonic Motion", "Waves: Standing Waves and Beats", "Electrostatics", "Capacitors", "Current Electricity", "Magnetism and Moving Charges",
    "Electromagnetic Induction", "Alternating Current", "Electromagnetic Waves", "Ray Optics and Optical Instruments", "Wave Optics: Interference and Diffraction",
    "Photoelectric Effect and Dual Nature", "Atoms: Bohr Model", "Nuclei: Mass Defect and Binding Energy", "Semiconductor Diodes and Logic Gates",
    "Mole Concept", "Atomic Structure and Quantum Numbers", "Chemical Bonding", "Thermochemistry", "Solutions and Colligative Properties", "Chemical Equilibrium", "Ionic Equilibrium",
    "Redox Reactions", "Electrochemistry", "Chemical Kinetics", "Periodic Table Trends", "p-Block Elements", "d-Block and f-Block Elements", "Coordination Compounds",
    "Purification and Analysis of Organic Compounds", "Organic Chemistry Basics: Inductive Effect and Resonance", "Isomerism", "Hydrocarbons", "Haloalkanes and Haloarenes", "Alcohols, Phenols and Ethers",
    "Aldehydes, Ketones and Carboxylic Acids", "Amines", "Practical Chemistry: Salt Analysis and Titration",
    "Diversity in the Living World: Taxonomy", "Biological Classification: Kingdoms Monera, Protista, Fungi", "Plant Kingdom: Algae to Angiosperms", "Animal Kingdom: Phyla and Features",
    "Morphology of Flowering Plants", "Anatomy of Flowering Plants", "Structural Organisation in Animals: Frog", "Cell Structure", "Biomolecules and Enzymes", "Cell Cycle and Cell Division",
    "Photosynthesis", "Respiration in Plants", "Plant Growth and Development", "Breathing and Exchange of Gases", "Body Fluids and Circulation", "Excretory Products",
    "Locomotion and Movement", "Neural Control", "Chemical Coordination: Hormones", "Sexual Reproduction in Flowering Plants", "Human Reproduction", "Reproductive Health",
    "Principles of Inheritance", "Molecular Basis of Inheritance", "Evolution", "Human Health and Disease", "Microbes in Human Welfare",
    "Biotechnology: Principles and Processes", "Biotechnology Applications", "Organisms and Populations", "Ecosystem: Energy Flow", "Biodiversity and Conservation",
]


def free_chapters(taken):
    """Official-syllabus chapters that no NEET site covered in its latest posts."""
    return [c for c in SYLLABUS_CHAPTERS if not (_chapters(c) & taken)]


def _chapters(title):
    t = str(title).lower()
    return {SAME_CHAPTER.get(w, w) for w in CHAPTER_WORDS if w in t}


def _norm(text):
    return re.sub(r"[^a-z0-9]+", "", str(text).lower())


def slugify(text, max_len=70):
    s = re.sub(r"[^a-z0-9]+", "-", str(text).lower()).strip("-")
    return s[:max_len].strip("-")


def _title_of(t):
    return t["title"] if isinstance(t, dict) else str(t)


def published_titles():
    """Every title already on the site (articles.json + page <title>s as backup)."""
    titles = []
    try:
        with open(os.path.join(ROOT, "articles.json"), encoding="utf-8") as f:
            for a in json.load(f):
                if a.get("title"):
                    titles.append(a["title"])
    except Exception:
        pass
    for folder in (ROOT, os.path.join(ROOT, "articles")):
        if not os.path.isdir(folder):
            continue
        for name in os.listdir(folder):
            if not name.endswith(".html"):
                continue
            try:
                with open(os.path.join(folder, name), encoding="utf-8", errors="ignore") as f:
                    m = re.search(r"<title>(.*?)</title>", f.read(20000), re.S | re.I)
                if m:
                    titles.append(re.split(r"\s+\|\s+", m.group(1).strip())[0])
            except Exception:
                pass
    return titles


def _is_used(topic, used_norm):
    if _norm(_title_of(topic)) in used_norm:
        return True
    if isinstance(topic, dict) and topic.get("slug"):
        if os.path.exists(os.path.join(ROOT, f"{topic['slug']}.html")):
            return True
    return False


def own_recent_titles(n=20):
    """This site's newest titles (articles.json is newest first)."""
    try:
        with open(os.path.join(ROOT, "articles.json"), encoding="utf-8") as f:
            return [a["title"] for a in json.load(f)[:n] if a.get("title")]
    except Exception:
        return []


def _new_topic_from_claude(topics, published, site_name, domain):
    import anthropic

    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    sample = [_title_of(t) for t in topics[:15]]
    subjects = sorted({t.get("subject") for t in topics if isinstance(t, dict) and t.get("subject")})
    recent = published[-200:]
    focus = SITE_FOCUS.get(domain.replace("www.", ""))
    focus_text = f"This site's focus is {focus}. The new title must clearly fit this focus.\n\n" if focus else ""
    others = other_sites_recent_titles(domain.replace("www.", "")) if focus else []
    others_text = ("Our sister sites recently covered these. Do NOT pick the same chapter or topic as any of them:\n"
                   + json.dumps(others, ensure_ascii=False, indent=1) + "\n\n") if others else ""
    prompt = f"""You plan articles for the website {domain} ({site_name}).
Typical topics on this site:
{json.dumps(sample, ensure_ascii=False, indent=1)}

Titles ALREADY published (do not repeat or closely overlap any of them):
{json.dumps(recent, ensure_ascii=False, indent=1)}

{focus_text}{others_text}Suggest ONE new article title for the same audience that a student would really search
on Google. It must cover a different angle, chapter, question or problem from all of the
published titles. Keep it specific and under 90 characters.
Never suggest a title about coaching institutes, their courses or fees, brands, or comparisons between them.
NEET UG is only multiple-choice (180 questions, 4 marks each, 720 total): never suggest titles about long-answer or 'X-mark' questions.
Only use chapters in the current NEET UG syllabus (NCERT Class 11-12). Animal behaviour / ethology and apoptosis are NOT chapters in it. These old chapters are NOT in it either: solid state, states of matter, surface chemistry and colloids, s-block, hydrogen, metallurgy, polymers, chemistry in everyday life, environmental chemistry, digestion, mineral nutrition, transport in plants, reproduction in organisms, food production and animal husbandry, environmental issues, communication systems, transistors, Doppler effect, radioactivity.
{"Pick its subject from: " + ", ".join(subjects) if subjects else ""}

Reply with JSON only: {{"title": "...", "subject": "..."}}"""

    # 27 Dec 2026: neetaspirant failed after 5 rejected ideas. Tell Claude the taken chapters first, allow
    # more tries, and keep a repeat-chapter title in reserve so a day is never lost.
    taken = sorted(set().union(set(), *[_chapters(o) for o in others + own_recent_titles()]))
    free = free_chapters(set(taken))
    if free and "neetgov" not in domain:  # neetgov writes about admissions, not chapters
        prompt += "\n\nChapters that are free today. The title must be about one of these: " + "; ".join(free) + "."
    if taken:
        prompt += "\n\nThese chapters were covered in the last days and will be rejected: " + ", ".join(taken) + ". Pick another chapter."
    reserve = last = None
    for attempt in range(9):
        msg = client.messages.create(
            model=MODEL, max_tokens=200,
            messages=[{"role": "user", "content": prompt}],
        )
        text = msg.content[0].text
        start = text.find("{")
        if start < 0:
            continue
        try:  # read only the first JSON object; the model sometimes adds a second one or notes after it
            data, _ = json.JSONDecoder().raw_decode(text[start:])
        except ValueError:
            continue
        if not isinstance(data, dict):
            continue
        title = data.get("title", "").strip()
        if not title or _norm(title) in {_norm(p) for p in published}:
            continue
        if re.search(r"\b\d+\s*-?\s*marks?\b", title, re.I) or re.search(r"long[- ]answer|short[- ]answer", title, re.I):
            print(f"Rejected '{title}': NEET has only MCQs (no X-mark or long-answer questions).")
            prompt += f"\n\nDo not use '{title}': NEET has only 4-mark MCQs, never 'X-mark' or long-answer questions."
            continue
        if NOT_IN_SYLLABUS.search(title):
            print(f"Rejected '{title}': not a chapter in the NEET UG syllabus.")
            prompt += f"\n\nDo not use '{title}': it is not a chapter in the current NEET UG syllabus. Pick an NCERT chapter."
            continue
        if BLOCKED_TOPIC.search(title):
            print(f"Rejected '{title}': comparison and coaching articles are written by hand.")
            prompt += f"\n\nDo not use '{title}': no titles about coaching institutes, their courses or fees, brands, or comparisons between them."
            continue
        subject = data.get("subject") or (subjects[0] if subjects else "Strategy")
        clash = _chapters(title) & set().union(*[_chapters(o) for o in others]) if others else set()
        if clash:
            if not (_chapters(title) & set().union(set(), *[_chapters(o) for o in own_recent_titles()])):
                reserve = reserve or (title, subject)  # a sister-site repeat is the smaller evil, so it may be used last
            print(f"Rejected '{title}': sister site covered {', '.join(sorted(clash))} recently.")
            prompt += f"\n\nDo not use '{title}': that chapter ({', '.join(sorted(clash))}) was just covered on a sister site. Pick a different chapter."
            continue
        own = _chapters(title) & set().union(set(), *[_chapters(o) for o in own_recent_titles()])
        if own:  # this site wrote the same chapter in its last 20 posts
            last = last or (title, subject)
            print(f"Rejected '{title}': this site covered {', '.join(sorted(own))} recently.")
            prompt += f"\n\nDo not use '{title}': this site already wrote about {', '.join(sorted(own))} recently. Pick a different chapter."
            continue
        return title, subject
    reserve = reserve or last
    if reserve:
        print(f"Using reserve title '{reserve[0]}' (its chapter was covered recently).")
        return reserve
    raise RuntimeError("Could not get a fresh topic from Claude")


def pick_topic(topics, site_name, domain):
    """Return an unpublished topic in the same shape as the TOPICS list items."""
    topics = [t for t in topics if not BLOCKED_TOPIC.search(_title_of(t)) and not NOT_IN_SYLLABUS.search(_title_of(t))] or topics
    published = published_titles()
    used = {_norm(t) for t in published}

    day = datetime.now().timetuple().tm_yday
    rotation = topics[day % len(topics)]
    if not _is_used(rotation, used):
        return rotation
    for t in topics:
        if not _is_used(t, used):
            return t

    print("All listed topics are already published - asking Claude for a new one.")
    try:
        title, subject = _new_topic_from_claude(topics, published, site_name, domain)
    except Exception as e:
        print(f"ERROR: could not pick a new topic: {e}")
        sys.exit(1)
    print(f"New topic: {title}")
    if isinstance(topics[0], dict):
        prefix = ""
        first_slug = topics[0].get("slug", "")
        m = re.match(r"^(cbse\d+-)", first_slug)
        if m:
            prefix = m.group(1)
        slug = prefix + slugify(title)
        if os.path.exists(os.path.join(ROOT, f"{slug}.html")):
            slug = f"{slug}-{datetime.now().strftime('%Y%m%d')}"
        return {"slug": slug, "title": title, "subject": subject}
    return title
