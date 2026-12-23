"""The harder question set: each one applies several rules across the whole customer base.

Twelve families. The first question in each is for practice, the other three are the locked test, so practice and test share the same shape.
Correct answers come from reference.py. Nothing here touches the ontology.
"""
import calendar
from contextlib import contextmanager
from datetime import date

from evals.reference import TODAY, Unknown, World, collect, dt

w = World()
A, C = w.accounts, w.customers()
D = date
MONTH = list(calendar.month_name)
LAND = {"IE": "Irish", "DE": "German", "GB": "British", "US": "US"}
IDS = "Give the account IDs."
TYPES = {"money": "Money owed or at stake", "uptime": "Uptime and breaches", "time": "Promises over time", "reach": "Who was hit, and what we can't tell"}


def yes(test):
    return sorted(collect(C, test)[0])


@contextmanager
def seen_by(world):
    """Work out the same questions with another team's meanings."""
    global w, C
    before = w, C
    w, C = world, world.customers()
    try:
        yield
    finally:
        w, C = before


def at_least(n, tests):
    """True, False or Unknown, depending on whether the undecided ones could change the result."""
    sure = unsure = 0
    for t in tests:
        try:
            sure += bool(t())
        except Unknown:
            unsure += 1
    if sure < n <= sure + unsure:
        raise Unknown("too many undecided")
    return sure >= n


def day(x):
    return f"{x.day} {MONTH[x.month]} {x.year}"


def span(a, b):
    return f"in {MONTH[a]} 2026" if a == b else f"from {MONTH[a]} to {MONTH[b]} 2026"


def opened(a, b):
    return [n for n, c in w.cases.items() if a <= int(c["opened_at"][5:7]) <= b and c["opened_at"][:4] == "2026"]


def started(a, b):
    return [i for i, r in w.incidents.items() if r["started_at"][:4] == "2026" and a <= int(r["started_at"][5:7]) <= b]


def from_customer(n):
    a = w.case_account(n)
    return a is not None and w.is_customer(a)


@contextmanager
def imagine(service, region, start, hours):
    w.incidents["IMAGINED"] = dict(inc_ref="IMAGINED", service_key=service, regions=region, impact="outage", cause_cd="BUG",
                                   started_at=start, ended_at=f"{start[:11]}{int(start[11:13]) + hours:02d}{start[13:]}")
    try:
        yield
    finally:
        del w.incidents["IMAGINED"]


def pushed_over(service, region, start, hours):
    y, m = int(start[:4]), int(start[5:7])
    before = {a: v for a in C for v in [attempt(lambda: w.breach(a, y, m))]}
    with imagine(service, region, start, hours):
        return sorted(a for a in C if before[a] is False and attempt(lambda: w.breach(a, y, m)))


def attempt(fn):
    try:
        return fn()
    except Unknown:
        return None


def total_credit(m, cur):
    return round(sum(attempt(lambda: w.credit(a, 2026, m)) or 0 for a in C if w.currency.get(a) == cur), 2)


def fees_hit(inc, cur):
    on = dt(w.incidents[inc]["started_at"]).date()
    return round(sum(s["monthly_fee"] for a in w.affected_customers(inc) if w.currency[a] == cur for s in w.own_active(a, on)), 2)


def changed_class(a, x, y):
    return w.service_class(a, x) != w.service_class(a, y)


def deadline_in(a, x, y):
    z = w.notice_deadline(a)
    return z is not None and x <= z <= y


def borrowed(a, on):
    m = w.governing(a, on)
    return m is not None and w.agreements[m]["acct_id"] != a


def late_cases(a, m1, m2):
    return [lambda n=n: w.missed(n) for n in opened(m1, m2) if w.case_account(n) == a]


SERVICE = lambda s: w.services[s]["name"]
FAMILIES = [  # family, type, answer kind, wording, answer, then the practice parameters followed by three test ones
    ("credit", "money", "number", lambda m, cur: f"What do we owe in service credits in total for {MONTH[m]} 2026 to the customers we bill in {cur}?", total_credit,
     [(1, "EUR"), (6, "GBP"), (8, "EUR"), (10, "AUD")]),
    ("nocredit", "money", "ids", lambda m: f"For which customers did we breach our uptime commitment in {MONTH[m]} 2026 but owe no service credit? {IDS}",
     lambda m: yes(lambda a: w.breach(a, 2026, m) and w.credit(a, 2026, m) == 0), [(5,), (1,), (7,), (8,)]),
    ("fees", "money", "number", lambda i, cur: f"Among the customers affected by incident {i}, take those we bill in {cur}. What do their own subscriptions that were active on the day it started add up to in monthly fees?", fees_hit, "FEES"),
    ("breach", "uptime", "ids", lambda m, s: f"For which customers in the {s} sector did we breach our uptime commitment in {MONTH[m]} 2026? {IDS}",
     lambda m, s: yes(lambda a: A[a]["sector"] == s and w.breach(a, 2026, m)), [(6, "Logistics"), (1, "Hospitality"), (8, "Logistics"), (10, "Hospitality")]),
    ("whatif", "uptime", "ids", lambda s, r, t, h: f"Suppose the {SERVICE(s)} service had also had an outage in the {r} region from {t[11:16]} to {int(t[11:13]) + h}:{t[14:16]} on {day(dt(t).date())}, caused by a defect in our software and outside any maintenance window. "
     f"Which customers would that have pushed into breach for the month who weren't in breach already? {IDS}", pushed_over, "WHATIF"),
    ("below", "uptime", "number", lambda m, p: f"How many customers had uptime below {p}% in {MONTH[m]} 2026?",
     lambda m, p: len(yes(lambda a: w.below(a, 2026, m, p))), [(5, 99.5), (6, 99.5), (8, 99), (10, 99)]),
    ("class", "time", "ids", lambda x, y: f"Which customers had a different service class on {day(x)} than on {day(y)}? Treat having no governing agreement as a class of its own. {IDS}",
     lambda x, y: yes(lambda a: changed_class(a, x, y)), [(D(2026, 1, 1), D(2026, 6, 1)), (D(2025, 6, 1), D(2026, 1, 1)), (D(2026, 3, 1), D(2026, 11, 30)), (D(2025, 1, 1), D(2025, 9, 1))]),
    ("deadline", "time", "ids", lambda x, y: f"For which customers does the last day to give notice on the agreement that governs them today fall between {day(x)} and {day(y)}, both included? {IDS}",
     lambda x, y: yes(lambda a: deadline_in(a, x, y)), [(D(2026, 12, 1), D(2027, 1, 31)), (D(2027, 2, 1), D(2027, 4, 30)), (D(2027, 5, 1), D(2027, 7, 31)), (D(2027, 8, 1), D(2027, 12, 31))]),
    ("retire", "time", "ids", lambda n, c: f"Which {LAND[c]} customers were given short notice of {'at least one feature retirement' if n == 1 else 'two or more feature retirements'}? {IDS}",
     lambda n, c: yes(lambda a: A[a]["country"] == c and at_least(n, [lambda f=f: w.short_notice(a, f) for f in w.retirements])), [(1, "IE"), (1, "DE"), (2, "GB"), (2, "US")]),
    ("major", "reach", "ids", lambda n, a, b: f"Which customers were affected by {n} or more of the major incidents that started {span(a, b)}? {IDS}",
     lambda n, a, b: yes(lambda x: at_least(n, [lambda i=i: w.is_major(i) and w.affected(x, i) for i in started(a, b)])), "MAJOR"),
    ("replies", "reach", "ids", lambda n, a, b: f"Which customers had {n} or more support cases, opened {span(a, b)}, that missed their first reply target? {IDS}",
     lambda n, a, b: yes(lambda x: at_least(n, late_cases(x, a, b))), [(2, 1, 4), (2, 3, 7), (2, 6, 10), (3, 1, 11)]),
    ("unknown", "reach", "ids", lambda m: f"For which customers can we not determine {MONTH[m]} 2026 uptime? {IDS}",
     lambda m: sorted(collect(C, lambda a: w.uptime(a, 2026, m) < 0)[1]), [(5,), (3,), (4,), (7,)]),
]
PARAMS = {
    "FEES": [("INC-0802-39", "EUR"), ("INC-0512-24", "GBP"), ("INC-0714-36", "EUR"), ("INC-0502-22", "USD")],
    "WHATIF": [("sv-queue", "eu", "2026-02-18T09:00:00", 6), ("sv-lake", "uk", "2026-09-16T10:00:00", 8), ("sv-queue", "us", "2026-07-08T08:00:00", 5), ("sv-rota", "eu", "2026-05-20T09:00:00", 4)],
    "MAJOR": [(2, 5, 5), (3, 6, 6), (1, 7, 9), (5, 5, 7)],
}


def rows():
    """(id, type, split, kind, question, how to work out the answer)"""
    for fam, typ, kind, say, solve, params in FAMILIES:
        for n, p in enumerate(PARAMS[params] if isinstance(params, str) else params):
            yield f"{fam}{n}", typ, "test" if n else "dev", kind, say(*p), (lambda solve=solve, p=p: solve(*p)), fam, p


if __name__ == "__main__":
    for i, t, s, k, q, f, *_ in rows():
        v = f()
        print(f"{i:10} {s:4} {len(v) if isinstance(v, list) else v!s:8} {q[:150]}  {v[:5] if isinstance(v, list) else ''}")
