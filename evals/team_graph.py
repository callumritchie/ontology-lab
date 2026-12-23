"""The second route for the ambiguity condition: the same team questions through that condition's own ontology."""
import calendar
from datetime import date, timedelta
from functools import lru_cache

from evals.graph_answers import CannotTell, Portfolio, T, short
from pipeline.graph import ROOT, Knowledge


class Shared(Portfolio):
    PEOPLE = "mp:Customer"

    def __init__(self, k):
        self.k = k
        self.everyone = self.customers()

    def customers(self, extra=""):
        return self.col(f"SELECT ?x {{ ?a a {self.PEOPLE} ; mp:recordId ?x . {extra} }}")


class Finance(Shared):
    PEOPLE = "mp:FinanceCustomer"

    def owed(self, a, gap, last):
        full = super().owed(a, gap, last)
        if not full:
            return 0.0
        q = "SELECT ?sub ?f {{ {} mp:holds ?sub . {} ?sub mp:monthlyFee ?f . {} }}"
        fees = [sum(float(r["f"].value) for r in self.k.rows(q.format(self.acct(a), only, self.ACTIVE.format(last)))) for only in ("", "?sub a mp:FinanceActiveSubscription .")]
        v = round(full * fees[1] / fees[0], 2)
        return v if v >= 50 else 0.0


class SupportOperations(Shared):
    @lru_cache(None)
    def hit(self, inc, extra=""):
        return self.col(f"SELECT DISTINCT ?x {{ ?i mp:recordId '{inc}' ; mp:inRegion ?r . ?w a mp:LiveWorkspace ; mp:homeRegion ?r . ?a mp:hasWorkspace ?w ; a mp:Customer ; mp:recordId ?x }}")

    def major(self, n, x, y):
        big = [r["x"].value for r in self.k.rows("SELECT ?x ?s ?e { ?i a mp:SupportMajorCandidate ; mp:recordId ?x ; mp:startedAt ?s ; mp:endedAt ?e }")
               if self.ym(x) <= r["s"].value[:7] <= self.ym(y) and T(r["e"].value) - T(r["s"].value) >= timedelta(minutes=30)]
        return [a for a in self.everyone if sum(a in self.hit(i) for i in big) >= n]

    SEVERITY = "reportedSeverity"


class Product(Shared):
    @lru_cache(None)
    def counting(self, month):
        out = {}
        for r in self.k.rows(f"SELECT ?id ?s ?e ?key {{ ?i mp:recordId ?id ; mp:impact ?x ; mp:startedAt ?s ; mp:inRegion/mp:recordId ?key . FILTER(?x != 'cosmetic') FILTER(STRSTARTS(STR(?s), '{month}')) OPTIONAL {{ ?i mp:endedAt ?e }} }}"):
            out.setdefault((r["id"].value, r["s"].value[:10]), {})[r["key"].value] = (T(r["e"].value) - T(r["s"].value)).total_seconds() / 60 if r["e"] else float("inf")
        return [(i, day, by) for (i, day), by in out.items()]

    @lru_cache(None)
    def breaks(self, inc):
        return set(self.col(f"SELECT ?x {{ ?i mp:recordId '{inc}' ; mp:impairs/mp:recordId ?x }}"))

    @lru_cache(None)
    def homes(self, a):
        return {short(r["k"]) if r["k"] else "?" for r in self.k.rows(f"SELECT ?k {{ {self.acct(a)} mp:hasWorkspace ?w OPTIONAL {{ ?w mp:homeRegion/mp:recordId ?k }} }}")}

    def shortfalls(self, a, month):
        return tuple(99.5 - u for u in self.uptimes(a, month)), None

    def whatif(self, svc, region, start, hours):
        month, day = start[:7], start[:10]
        struck = self.col(f"""SELECT DISTINCT ?x {{ ?s mp:recordId '{svc}' . {{ ?f mp:requires ?s }} UNION {{ ?s mp:propsUp ?o . ?f mp:requires ?o }} ?a a mp:Customer ; mp:recordId ?x ;
            mp:benefitsFrom ?sub ; mp:hasWorkspace/mp:homeRegion/mp:recordId '{region}' . ?sub mp:forProduct/mp:includes ?f . {self.ACTIVE.format(day)} }}""")
        extra = 100 * hours / (24 * calendar.monthrange(int(month[:4]), int(month[5:]))[1])
        return self.keep(struck, lambda a: not self.breached(a, month) and self.breached(a, month, extra))


class AccountManagement(Shared):
    PEOPLE = "mp:AccountManagementCustomer"

    def last_notice(self, a):
        return (date.fromisoformat(super().last_notice(a)) - timedelta(days=14)).isoformat()

    def short_notice(self, f):
        r = self.k.rows(f"SELECT ?a ?z ?n {{ ?r mp:retires/mp:recordId '{f}' ; mp:announcedOn ?a ; mp:retiresOn ?z OPTIONAL {{ ?r mp:replacedBy/mp:recordId ?n }} }}")[0]
        a, z = (date.fromisoformat(r[v].value) for v in "az")
        if (z - a).days >= 120:
            return []
        return set(self.who_can_use(f, a.isoformat())) - (set(self.who_can_use(r["n"].value, a.isoformat())) if r["n"] else set())


def solver():
    k = Knowledge(ROOT / "worlds" / "ambiguity" / "company.sqlite", ontology=ROOT / "worlds" / "ambiguity" / "ontology")
    routes = {"Customer Promises": Shared(k), "Finance": Finance(k), "Support Operations": SupportOperations(k), "Product": Product(k), "Account Management": AccountManagement(k)}

    def answer(team, family, params):
        g = routes[team]
        fn = {"credit": g.credit0, "class": g.changed_class}.get(family) or getattr(g, family)
        try:
            return {"determinable": True, "value": fn(*params)}
        except CannotTell:
            return {"determinable": False, "value": None}
    return answer
