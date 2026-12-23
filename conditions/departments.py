"""The scale condition: 18 other departments, 15 rules each. Every rule is written once and comes out as prose, ontology and SQL."""
import random
from datetime import date, timedelta

SEED = 90210
# prefix, department, record (singular, plural), class name, table, kinds (first is normal, last is exempt), what the money is, who approves
DEPTS = [
    ("PR", "Procurement", "supplier agreement", "supplier agreements", "SupplierAgreement", "proc_supplier_agreements", ("services", "software", "utilities"), "yearly value", "head of procurement"),
    ("PE", "People", "employment contract", "employment contracts", "EmploymentContract", "people_contracts", ("permanent", "fixed-term", "intern"), "salary", "people director"),
    ("TR", "Travel", "trip claim", "trip claims", "TripClaim", "travel_claims", ("client visit", "conference", "commuting"), "claimed amount", "travel desk"),
    ("FA", "Facilities", "site visit", "site visits", "SiteVisit", "fac_site_visits", ("repair", "inspection", "tour"), "cost", "facilities manager"),
    ("SE", "Information security", "security event", "security events", "SecurityEvent", "sec_events", ("intrusion", "lost device", "drill"), "estimated loss", "security lead"),
    ("LE", "Legal", "dispute", "disputes", "Dispute", "legal_disputes", ("commercial", "employment", "enquiry"), "amount in dispute", "general counsel"),
    ("MA", "Marketing", "campaign", "campaigns", "Campaign", "mkt_campaigns", ("paid", "partner", "internal"), "budget", "marketing director"),
    ("PA", "Partnerships", "referral deal", "referral deals", "ReferralDeal", "partner_deals", ("reseller", "referral", "goodwill"), "deal value", "partnerships lead"),
    ("RE", "Receivables", "invoice", "invoices", "Invoice", "ar_invoices", ("subscription", "one-off", "internal"), "invoice total", "credit controller"),
    ("PY", "Payroll", "pay adjustment", "pay adjustments", "PayAdjustment", "pay_adjustments", ("overtime", "bonus", "correction"), "gross amount", "payroll manager"),
    ("LD", "Training", "course booking", "course bookings", "CourseBooking", "training_bookings", ("external", "online", "induction"), "course fee", "training manager"),
    ("EQ", "Equipment", "equipment loan", "equipment loans", "EquipmentLoan", "eq_loans", ("laptop", "phone", "spare"), "replacement value", "equipment desk"),
    ("IN", "Insurance", "insurance claim", "insurance claims", "InsuranceClaim", "ins_claims", ("property", "liability", "query"), "claim value", "risk manager"),
    ("RS", "Research", "customer study", "customer studies", "CustomerStudy", "research_studies", ("interview", "survey", "pilot"), "incentive cost", "research lead"),
    ("RC", "Recruitment", "vacancy", "vacancies", "Vacancy", "hiring_vacancies", ("new role", "replacement", "speculative"), "agency fee", "hiring lead"),
    ("EV", "Events", "event booking", "event bookings", "EventBooking", "event_bookings", ("sponsored", "hosted", "social"), "booking cost", "events manager"),
    ("DP", "Data protection", "data request", "data requests", "DataRequest", "dp_requests", ("access", "deletion", "test"), "handling cost", "data protection officer"),
    ("QA", "Quality", "audit finding", "audit findings", "AuditFinding", "qa_findings", ("process", "product", "observation"), "cost to fix", "quality manager"),
]
GRADES = ("S1", "S2", "S3")


def specs():
    """One dict per rule: code, title, also, prose, plus a class name with SPARQL and SQL conditions where records can be sorted by it."""
    rnd = random.Random(SEED)
    for pre, dept, one, many, cls, tab, kinds, money, boss in DEPTS:
        big, mid = rnd.choice((2000, 5000, 8000, 12000)), rnd.choice((500, 900, 1500))
        late, major_days, keep, notice = rnd.choice((5, 7, 10, 14)), rnd.choice((20, 30, 45)), rnd.choice((3, 5, 6, 7)), rnd.choice((15, 21, 45, 60))
        g = sorted(rnd.sample((1, 2, 3, 5, 8, 10, 15, 20, 30), 3))
        pct = rnd.choice((3, 5, 8, 12, 15))
        a = "an" if one[0] in "aeiou" else "a"
        cap = lambda s: s[0].upper() + s[1:]
        base = dict(dept=dept, cls=cls, table=tab)
        X = lambda n, title, also, prose, name=None, sparql=None, sql=None: dict(base, code=f"{pre}-{n:02d}", title=title, also=also, prose=prose, name=name, sparql=sparql, sql=sql)
        yield X(1, f"Active {one}", [f"open {one}"], f"{cap(a)} {one} is active when its state is A or G. State C means closed and S means suspended, and neither is active.", f"Active{cls}", "?x mp:recordState ?s . FILTER (?s IN ('A', 'G'))", "state IN ('A', 'G')")
        yield X(2, f"Exempt {one}", [f"excluded {one}"], f"{cap(many)} of the kind \"{kinds[-1]}\" are exempt. Leave them out of every {dept.lower()} count, target and total.", f"Exempt{cls}", f"?x mp:recordKind '{kinds[-1]}' .", f"kind = '{kinds[-1]}'")
        yield X(3, f"Large {one}", [f"high-value {one}"], f"{cap(a)} {one} is large when its {money} is {big:,} or more.", f"Large{cls}", f"?x mp:recordAmount ?a . FILTER (?a >= {big})", f"amount >= {big}")
        yield X(4, f"Grade of {a} {one}", [f"{one} service class"], f"{cap(many)} are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.")
        yield X(5, f"Response target for {a} {one}", [f"{one} first reply target"], f"{dept} replies to {a} {one} within {g[0]} working {'day' if g[0] == 1 else 'days'} for S1, {g[1]} for S2 and {g[2]} for S3.")
        yield X(6, f"Undated {one}", [f"{one} with no due date"], f"If {a} {one} has no due date, whether it is late cannot be determined.", f"Undated{cls}", "?x a mp:%s . FILTER NOT EXISTS { ?x mp:dueOn ?d }" % cls, "due_on IS NULL")
        yield X(7, f"Late {one}", [f"overdue {one}"], f"{cap(a)} {one} is late once more than {late} days have passed since its due date and it is still active. The due date itself is not counted.")
        yield X(8, f"Major {one}", [f"major {dept.lower()} incident"], f"A major {one} is one that is large, graded S1 and not exempt.", f"Major{cls}", f"?x a mp:Large{cls} ; mp:recordGrade 'S1' . FILTER NOT EXISTS {{ ?x mp:recordKind '{kinds[-1]}' }}", f"amount >= {big} AND grade = 'S1' AND kind <> '{kinds[-1]}'")
        yield X(9, f"Approving {a} {one}", [f"{one} approval limit"], f"A line manager may approve {a} {one} with {a if money[0] in 'aeiou' else 'a'} {money} below {mid:,}. Anything from {mid:,} up needs the {boss}.")
        yield X(10, f"Escalating {a} {one}", [f"{one} escalation"], f"If {a} {one} graded S1 is still active {major_days} days after it was opened, it goes to the {boss} that day.")
        yield X(11, f"Notice for ending {a} {one}", [f"{one} notice period"], f"Ending {a} {one} early takes {notice} days' notice in writing. Count from the day after the notice is received.")
        yield X(12, f"Credit on {a} {one}", [f"{one} credit", f"{one} refund"], f"When {dept.lower()} gets something wrong on {a} {one}, the credit is {pct}% of its {money}. It is never added to a customer's service credit.")
        yield X(13, f"Region of {a} {one}", [f"{one} home region"], f"{cap(many)} belong to the region where the work is done, not where the person who opened it sits.")
        yield X(14, f"Keeping records of {many}", [f"{one} retention"], f"Records of {many} are kept for {keep} years after they close, then deleted.")
        yield X(15, f"Closing {a} {one}", [f"{one} end date"], f"{cap(a)} {one} counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.")


def handbook():
    out, rules = {}, list(specs())
    for n, d in enumerate(DEPTS, 10):
        mine = [r for r in rules if r["dept"] == d[1]]
        paras = [f"**{r['title']}** (also: {', '.join(r['also'])}). {r['prose']} *({r['code']})*" for r in mine]
        out[f"{n}-{d[1].lower().replace(' ', '-')}"] = f"# {d[1]}\n\nHow {d[1].lower()} handles {d[3]}.\n\n" + "\n\n".join(paras) + "\n"
    return out


def ontology():
    out = ['@prefix mp: <https://marlpit.example/ontology#> .', '@prefix owl: <http://www.w3.org/2002/07/owl#> .', '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .',
           '@prefix skos: <http://www.w3.org/2004/02/skos/core#> .', '@prefix sh: <http://www.w3.org/ns/shacl#> .', '@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .', '']
    for p, label in (("recordKind", "record kind"), ("recordState", "record state"), ("recordGrade", "record grade"), ("recordAmount", "record amount"), ("recordRegion", "record region")):
        out.append(f'mp:{p} a owl:DatatypeProperty ; mp:area "Departments" ; rdfs:label "{label}" ; rdfs:comment "Used on other departments\' records, not on customers or agreements." .')
    for p, label in (("openedOn", "opened on"), ("dueOn", "due on"), ("closedOn", "closed on")):
        out.append(f'mp:{p} a owl:DatatypeProperty ; mp:area "Departments" ; rdfs:label "{label}" ; rdfs:range xsd:date .')
    q = lambda s: s.replace('"', '\\"')
    for d in DEPTS:
        out.append(f'mp:{d[4]} a owl:Class ; mp:area "{d[1]}" ; rdfs:label "{d[2][0].upper() + d[2][1:]}" ; skos:definition "A record kept by {d[1].lower()}." .')
    for r in specs():
        also = " , ".join(f'"{x}"' for x in r["also"])
        if r["name"]:
            out.append(f'mp:{r["name"]} a owl:Class ; mp:area "{r["dept"]}" ; rdfs:subClassOf mp:{r["cls"]} ; rdfs:label "{r["title"]}" ; skos:altLabel {also} ; mp:policy "{r["code"]}" ; skos:definition "{q(r["prose"])}" .')
            out.append(f'mp:Derive{r["name"]} a sh:NodeShape ; mp:policy "{r["code"]}" ; rdfs:label "{r["title"]}" ; sh:rule [ a sh:SPARQLRule ; sh:prefixes mp:prefixes ; sh:construct "CONSTRUCT {{ ?x a mp:{r["name"]} }} WHERE {{ ?x a mp:{r["cls"]} . {r["sparql"]} }}" ] .')
        else:
            out.append(f'mp:{r["cls"]}Rule{r["code"][-2:]} a mp:Procedure ; mp:area "{r["dept"]}" ; rdfs:label "{r["title"]}" ; skos:altLabel {also} ; mp:policy "{r["code"]}" ; mp:uses mp:{r["cls"]} ; rdfs:comment "{q(r["prose"])}" .')
    return "\n".join(out) + "\n"


def snake(name):
    return "".join("_" + c.lower() if c.isupper() else c for c in name).lstrip("_")


def views():
    out = []
    for r in specs():
        head = f"-- also: {', '.join(r['also'])}\n-- policy: {r['code']}\n-- about: {r['prose']}"
        if r["name"]:
            out.append(f"-- name: {snake(r['name'])}\n{head}\nCREATE VIEW {snake(r['name'])} AS SELECT * FROM {r['table']} WHERE {r['sql']};")
        else:
            out.append(f"-- guide: {r['title']}\n{head.replace('-- about', '-- uses: ' + r['table'] + chr(10) + '-- about')}")
    return "\n\n".join(out) + "\n"


COLS = "ref TEXT PRIMARY KEY, kind TEXT, state TEXT, grade TEXT, amount REAL, region TEXT, opened_on TEXT, due_on TEXT, closed_on TEXT"


def schema():
    return "".join(f"CREATE TABLE {d[5]} ({COLS});\n" for d in DEPTS)


def fill(con):
    rnd = random.Random(SEED + 1)
    for d in DEPTS:
        for n in range(40):
            opened = date(2025, 10, 1) + timedelta(days=rnd.randrange(420))
            state = rnd.choices("AGCS", (5, 1, 4, 1))[0]
            con.execute(f"INSERT INTO {d[5]} VALUES (?,?,?,?,?,?,?,?,?)", (f"{d[0]}-{2000 + n}", rnd.choices(d[6], (6, 4, 2))[0], state, rnd.choices(GRADES, (2, 4, 4))[0], round(rnd.uniform(80, 16000), 2), rnd.choice(("uk", "eu", "us", "ap")),
                        opened.isoformat(), None if rnd.random() < .06 else (opened + timedelta(days=rnd.randrange(10, 90))).isoformat(), (min(opened + timedelta(days=rnd.randrange(3, 80)), date(2026, 11, 30))).isoformat() if state == "C" else None))


def mapping():
    f = ("fields: {kind: recordKind, state: recordState, grade: recordGrade, amount: {property: recordAmount, type: decimal}, region: recordRegion, opened_on: {property: openedOn, type: date}, "
         "due_on: {property: dueOn, type: date}, closed_on: {property: closedOn, type: date}}")
    return "".join(f'- {{table: {d[5]}, id: "{snake(d[4])}/{{ref}}", class: {d[4]}, record_id: ref, {f}}}\n' for d in DEPTS)
