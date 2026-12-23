"""All the questions and how each correct answer is worked out.

dev and test: the portfolio questions, 12 for practice and 36 locked. These are the experiment.
first_dev: the first 12 practice questions, which every setup with the rules got right. first_test: their 36 partners, which no agent ever saw.
"""
import hashlib
import json
from datetime import date
from pathlib import Path

from evals import portfolio
from evals.reference import TODAY, Unknown, World, collect, d, dt

HERE = Path(__file__).parent
TYPES = {"lookup": "Simple lookup", "term": "Ambiguous term", "trace": "Multi-step trace", "exception": "Rule with exceptions",
         "inherited": "Inherited or inferred", "gaps": "Missing or conflicting data", **portfolio.TYPES}
CLASS = {"S1": "Assured", "S2": "Standard", "S3": "Basic", None: "None"}
D = date
w = World()
A, C = w.accounts, w.customers()


def cust(test):
    return sorted(collect(C, test)[0])


def gov_is(m):
    return lambda a: w.governing(a) == m


def hit_today(a, svc, region):
    down = w.down_with(svc)
    lost = {f for f, r in w.required.items() if r & down and w.features[f]["stage"] == "ga"}
    return bool(w.entitled(a) & lost) and any(t["env"] == "live" and t["home_region"] == region for t in w.tenants_of[a])


def month_cases(m):
    return [n for n, c in w.cases.items() if c["opened_at"][:7] == f"2026-{m:02d}"]


def assured_missed(n):
    a = w.case_account(n)
    return a is not None and w.is_customer(a) and w.service_class(a, dt(w.cases[n]["opened_at"]).date()) == "S1" and w.missed(n)


def soon_after(inc, hours):
    s = dt(w.incidents[inc]["started_at"])
    hit = w.impaired(inc, beta=True)
    return [n for n, c in w.cases.items() if 0 <= (dt(c["opened_at"]) - s).total_seconds() <= hours * 3600 and c["feature_key"] in hit]


IDS, FEAT, SERV, INCS = "Give the account IDs.", "Give the feature keys.", "Give the service keys.", "Give the incident references."
CLS = "Answer Assured, Standard, Basic or None."
Q = [  # id, type, split, answer kind, question, correct answer
    ("L1", "lookup", "dev", "number", "What is the monthly fee on subscription 700050?", lambda: next(s["monthly_fee"] for x in w.subs.values() for s in x if s["sub_no"] == 700050)),
    ("L2", "lookup", "dev", "text", "Which country is account AC-1114 in? Give the two-letter code.", lambda: A["AC-1114"]["country"]),
    ("L3", "lookup", "test", "number", "How many support cases were opened in June 2026, counting every case on file?", lambda: len(month_cases(6))),
    ("L4", "lookup", "test", "ids", f"In which service did incident INC-0714-36 begin? {SERV}", lambda: [w.incidents["INC-0714-36"]["service_key"]]),
    ("L5", "lookup", "test", "date", "On what date was agreement AGR-3112 signed?", lambda: w.agreements["AGR-3112"]["signed_on"]),
    ("L6", "lookup", "test", "number", "How many accounts of any kind does the CRM list in the Care sector?", lambda: sum(a["sector"] == "Care" for a in A.values())),
    ("L7", "lookup", "test", "text", f"What is the home region of workspace {w.tenants_of['AC-1104'][0]['tenant_key']}? Give the region code.", lambda: w.tenants_of["AC-1104"][0]["home_region"]),
    ("L8", "lookup", "test", "date", "When did we announce that the Staff document vault is being retired?", lambda: w.retirements["doc-vault"]["announced_on"]),

    ("T1", "term", "dev", "number", "How many customers do we have in Germany?", lambda: sum(A[a]["country"] == "DE" for a in C)),
    ("T2", "term", "dev", "number", "How many master agreements were in force on 15 August 2026?", lambda: sum(g["kind"] == "master" and w.in_force(m, D(2026, 8, 15)) for m, g in w.agreements.items())),
    ("T3", "term", "test", "number", "How many customers do we have?", lambda: len(C)),
    ("T4", "term", "test", "ids", f"Which incidents that started between 1 May and 31 October 2026 were major incidents? {INCS}", lambda: sorted(i for i, r in w.incidents.items() if "2026-05" <= r["started_at"][:7] <= "2026-10" and w.is_major(i))),
    ("T5", "term", "test", "number", "How many subscriptions to Marlpit Plus itself (not plans built on it) were active on 30 November 2026?", lambda: sum(s["sku"] == "MP-200" and w.active(s, TODAY) for x in w.subs.values() for s in x)),
    ("T6", "term", "test", "number", "How many clients are there in the Garnet family, including the company at the top?", lambda: sum(w.is_customer(a) for a in w.group("AC-1045"))),
    ("T7", "term", "test", "ids", f"Which of our clients in the Hospitality sector are winding down? {IDS}", lambda: cust(lambda a: A[a]["sector"] == "Hospitality" and A[a]["lifecycle_cd"] == "W")),
    ("T8", "term", "test", "number", "How many of our Australian customers are on gold service today?", lambda: len(cust(lambda a: A[a]["country"] == "AU" and w.service_class(a) == "S1"))),

    ("R1", "trace", "dev", "ids", f"If the Event queue service failed, which other services would go down with it? {SERV}", lambda: sorted(w.down_with("sv-queue") - {"sv-queue"})),
    ("R2", "trace", "dev", "ids", f"Which generally available features did incident INC-0714-36 impair? {FEAT}", lambda: sorted(w.impaired("INC-0714-36"))),
    ("R3", "trace", "test", "ids", f"Which of our Dutch and Irish customers were affected by incident INC-0821-XX? {IDS}", None),
    ("R4", "trace", "test", "ids", f"Which customers were affected by incident INC-0502-22? {IDS}", lambda: sorted(w.affected_customers("INC-0502-22"))),
    ("R5", "trace", "test", "ids", f"If the Reporting store service had failed in the ap region on 30 November 2026, which customers would have been affected? {IDS}", lambda: cust(lambda a: hit_today(a, "sv-lake", "ap"))),
    ("R6", "trace", "test", "ids", f"Which incidents that started in May, June or July 2026 affected customer AC-1122? {INCS}", lambda: sorted(i for i, r in w.incidents.items() if r["started_at"][5:7] in ("05", "06", "07") and w.affected("AC-1122", i))),
    ("R7", "trace", "test", "ids", f"Which generally available features that AC-1080 is entitled to today would be impaired if the Event queue service failed? {FEAT}", lambda: sorted(w.entitled("AC-1080") & {f for f, r in w.required.items() if r & w.down_with("sv-queue") and w.features[f]["stage"] == "ga"})),
    ("R8", "trace", "test", "number", "How many support cases were opened within 72 hours after incident INC-0512-24 started and were about a feature that incident impaired?", lambda: len(soon_after("INC-0512-24", 72))),

    ("E1", "exception", "dev", "number", "What service credit do we owe AC-1112 for October 2026? Give the amount in its billing currency.", lambda: w.credit("AC-1112", 2026, 10)),
    ("E2", "exception", "dev", "ids", f"Which customers were given short notice of the retirement of Absence trends? {IDS}", lambda: cust(lambda a: w.short_notice(a, "absence-trends"))),
    ("E3", "exception", "test", "number", "What was AC-1048's uptime in October 2026? Give a percentage to three decimal places.", lambda: round(w.uptime("AC-1048", 2026, 10), 3)),
    ("E4", "exception", "test", "number", "What service credit do we owe AC-1088 for August 2026? Give the amount in its billing currency.", lambda: w.credit("AC-1088", 2026, 8)),
    ("E5", "exception", "test", "ids", f"For which Australian customers did we breach our uptime commitment in August 2026? {IDS}", lambda: cust(lambda a: A[a]["country"] == "AU" and w.breach(a, 2026, 8))),
    ("E6", "exception", "test", "date", "What is the last day to give notice on the agreement that governs AC-1051 today?", lambda: w.notice_deadline("AC-1051").isoformat()),
    ("E7", "exception", "test", "ids", f"Which customers were given short notice of the retirement of the Nightly data feed? {IDS}", lambda: cust(lambda a: w.short_notice(a, "legacy-feed"))),
    ("E8", "exception", "test", "number", "How many support cases opened in September 2026 by customers on Assured service at the time missed their first reply target?", lambda: len(collect(month_cases(9), assured_missed)[0])),

    ("I1", "inherited", "dev", "ids", "Which agreement governs AC-1013 today? Give the agreement ID.", lambda: [w.governing("AC-1013")]),
    ("I2", "inherited", "dev", "ids", f"Which customers are governed by agreement AGR-3020 today? {IDS}", lambda: cust(gov_is("AGR-3020"))),
    ("I3", "inherited", "test", "ids", "Which agreement governs AC-1043 today? Give the agreement ID.", lambda: [w.governing("AC-1043")]),
    ("I4", "inherited", "test", "number", "How many customers are governed today by an agreement that another company signed?", lambda: len(cust(lambda a: (m := w.governing(a)) and w.agreements[m]["acct_id"] != a))),
    ("I5", "inherited", "test", "ids", f"Which customers are governed by agreement AGR-3023 today? {IDS}", lambda: cust(gov_is("AGR-3023"))),
    ("I6", "inherited", "test", "number", "How many customers are entitled to Group comparison today?", lambda: len(cust(lambda a: "group-insights" in w.entitled(a)))),
    ("I7", "inherited", "test", "text", f"What service class did AC-1035 have on 15 March 2025? {CLS}", lambda: CLASS[w.service_class("AC-1035", D(2025, 3, 15))]),
    ("I8", "inherited", "test", "ids", f"Which of our German customers have no governing agreement today? {IDS}", lambda: cust(lambda a: A[a]["country"] == "DE" and w.governing(a) is None)),

    ("G1", "gaps", "dev", "text", f"What is AC-1117's service class today? {CLS}", lambda: CLASS[w.service_class("AC-1117")]),
    ("G2", "gaps", "dev", "number", "What was AC-1007's uptime in April 2026? Give a percentage to three decimal places.", lambda: round(w.uptime("AC-1007", 2026, 4), 3)),
    ("G3", "gaps", "test", "text", f"What was AC-1113's service class on 1 June 2025? {CLS}", lambda: CLASS[w.service_class("AC-1113", D(2025, 6, 1))]),
    ("G4", "gaps", "test", "number", "What service credit do we owe AC-1116 for October 2026? Give the amount in its billing currency.", lambda: w.credit("AC-1116", 2026, 10)),
    ("G5", "gaps", "test", "number", "What was AC-1122's uptime in April 2026? Give a percentage to three decimal places.", lambda: round(w.uptime("AC-1122", 2026, 4), 3)),
    ("G6", "gaps", "test", "number", "What was AC-1085's uptime in April 2026? Give a percentage to three decimal places.", lambda: round(w.uptime("AC-1085", 2026, 4), 3)),
    ("G7", "gaps", "test", "date", "What is the last day to give notice on the agreement that governs AC-1135 today?", lambda: w.notice_deadline("AC-1135").isoformat()),
    ("G8", "gaps", "test", "number", "How many features is AC-1131 entitled to today?", lambda: len(w.entitled("AC-1131"))),
]
Q = [(q[0], q[1], q[2], q[3], q[4].replace("INC-0821-XX", "INC-0802-39"), q[5] or (lambda: sorted(a for a in w.affected_customers("INC-0802-39") if A[a]["country"] in ("NL", "IE")))) for q in Q]


def solve(fn):
    try:
        v = fn()
        return {"determinable": True, "value": v}
    except Unknown as e:
        return {"determinable": False, "value": None, "because": str(e)}


def build():
    first = [dict(id=i, type=t, split=f"first_{s}", kind=k, question=q, answer=solve(f)) for i, t, s, k, q, f in Q]
    return first + [dict(id=i, type=t, split=s, kind=k, question=q, answer=solve(f), family=fam) for i, t, s, k, q, f, fam, _ in portfolio.rows()]


def digest(qs):
    return hashlib.sha256(json.dumps([q for q in qs if q["split"] == "test"], sort_keys=True).encode()).hexdigest()


if __name__ == "__main__":
    qs = build()
    (HERE / "questions.json").write_text(json.dumps(qs, indent=1))
    (HERE / "test-set.sha256").write_text(digest(qs) + "\n")
    for q in qs:
        v = q["answer"]
        n = f"[{len(v['value'])}] " if isinstance(v["value"], list) else ""
        print(f"{q['id']:3} {q['split']:4} {n}{v['value'] if v['determinable'] else 'CANNOT: ' + v['because']}")
