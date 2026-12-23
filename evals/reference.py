"""The business rules in plain Python over SQLite. This is the source of correct answers.

It must never import anything from ontology/ or pipeline/: its whole value is being an independent route to the answer.
"""
import calendar
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

DB = Path(__file__).parent.parent / "data" / "marlpit.sqlite"
TODAY = date(2026, 11, 30)
NOW = datetime(2026, 11, 30, 23, 59)
CLASS_UPTIME = {"S1": 99.9, "S2": 99.5, "S3": None}
TARGET_MIN = {"S1": {1: 30, 2: 120, 3: 480, 4: 1440}, "S2": {1: 120, 2: 480, 3: 1440, 4: 2880}}
NOTICE = {"S1": 180, "S2": 90, "S3": 30, None: 30}


class Unknown(Exception):
    """The records don't allow an answer."""


def d(s):
    return date.fromisoformat(s) if s else None


def dt(s):
    return datetime.fromisoformat(s) if s else None


class World:
    def __init__(self, db=DB):
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        con.row_factory = sqlite3.Row
        q = lambda t: [dict(r) for r in con.execute(f"SELECT * FROM {t}")]
        self.accounts = {r["acct_id"]: r for r in q("crm_accounts")}
        self.agreements = {r["agr_id"]: r for r in q("crm_agreements")}
        self.terms = defaultdict(dict)
        for r in q("crm_agreement_terms"):
            self.terms[r["agr_id"]][r["term_key"]] = r["term_value"]
        self.children = defaultdict(list)
        for a in self.accounts.values():
            if a["parent_acct_id"]:
                self.children[a["parent_acct_id"]].append(a["acct_id"])
        self.cust_of, self.acct_of, self.currency = {}, {}, {}
        for r in q("bill_customers"):
            self.acct_of[r["cust_no"]] = r["crm_ref"]
            if r["crm_ref"]:
                self.cust_of[r["crm_ref"]] = r["cust_no"]
                self.currency[r["crm_ref"]] = r["currency"]
        self.skus = {r["sku"]: r for r in q("bill_skus")}
        self.subs = defaultdict(list)
        for r in q("bill_subscriptions"):
            self.subs[r["cust_no"]].append(r)
        self.tenants = {r["tenant_key"]: r for r in q("prod_tenants")}
        self.tenants_of = defaultdict(list)
        for t in self.tenants.values():
            self.tenants_of[self.acct_of.get(t["bill_cust_no"])].append(t)
        self.features = {r["feature_key"]: r for r in q("prod_features")}
        self.sku_features = defaultdict(set)
        for r in q("prod_sku_features"):
            self.sku_features[r["sku"]].add(r["feature_key"])
        self.services = {r["service_key"]: r for r in q("prod_services")}
        self.needed_by = defaultdict(set)
        for r in q("prod_service_deps"):
            if r["mode"] == "hard":
                self.needed_by[r["needs_key"]].add(r["service_key"])
        self.required = defaultdict(set)
        for r in q("prod_feature_services"):
            if r["role"] == "required":
                self.required[r["feature_key"]].add(r["service_key"])
        self.retirements = {r["feature_key"]: r for r in q("prod_retirements")}
        self.incidents = {r["inc_ref"]: r for r in q("sup_incidents")}
        self.maintenance = q("sup_maintenance")
        self.cases = {r["case_no"]: r for r in q("sup_cases")}
        con.close()

    # customers and groups
    def is_customer(self, a):
        r = self.accounts[a]
        return r["kind"] == "customer" and r["lifecycle_cd"] in "LW"

    def customers(self):
        return [a for a in self.accounts if self.counts(a)]

    # the next few are the points where another team's meaning can differ: see team_reference.py
    def counts(self, a):
        return self.is_customer(a)

    def fee_subs(self, a, on):
        return self.own_active(a, on)

    def payable(self, amount):
        return amount

    def severity(self, case):
        return case["sev_confirmed"]

    def chain(self, a):
        """The account, then each owner above it."""
        while a:
            yield a
            a = self.accounts[a]["parent_acct_id"]

    def group(self, a):
        top = list(self.chain(a))[-1]
        out, todo = [], [top]
        while todo:
            x = todo.pop()
            out.append(x)
            todo += self.children[x]
        return out

    # agreements
    def term(self, m, key, on):
        """A master agreement's term on a date, after amendments."""
        hits = [(g["signed_on"], self.terms[g["agr_id"]][key]) for g in self.agreements.values()
                if g["kind"] == "amendment" and g["under_agr_id"] == m and d(g["starts_on"]) <= on and key in self.terms[g["agr_id"]]]
        return max(hits)[1] if hits else self.terms[m].get(key)

    def end_date(self, m, on):
        return d(self.term(m, "ends_on", on)) or d(self.agreements[m]["ends_on"])

    def in_force(self, m, on):
        g = self.agreements[m]
        end, stop = self.end_date(m, on), d(g["terminated_on"])
        return d(g["starts_on"]) <= on and (end is None or on <= end) and (stop is None or on < stop)

    def own_masters(self, a, on):
        return [m for m, g in self.agreements.items() if g["acct_id"] == a and g["kind"] == "master" and self.in_force(m, on)]

    def governing(self, a, on=TODAY):
        for i, x in enumerate(self.chain(a)):
            ms = self.own_masters(x, on)
            if i:
                ms = [m for m in ms if self.term(m, "group_cover", on) == "Y"]
            if len(ms) > 1:
                raise Unknown(f"{x} has {len(ms)} master agreements in force on {on}")
            if ms:
                return ms[0]
        return None

    def service_class(self, a, on=TODAY):
        m = self.governing(a, on)
        if m is None:
            return None
        c = self.term(m, "service_class", on)
        if c is None:
            raise Unknown(f"{m} has no service class")
        return c

    def commitment(self, a, on=TODAY):
        m = self.governing(a, on)
        if m is None:
            return None
        own = self.term(m, "uptime_pct", on)
        return float(own) if own else CLASS_UPTIME[self.service_class(a, on)]

    # entitlement
    def bundle(self, sku):
        out = set()
        while sku:
            out |= self.sku_features[sku]
            sku = self.skus[sku]["builds_on"]
        return out

    @staticmethod
    def active(s, on):
        return s["state"] != "S" and d(s["start_date"]) <= on and (s["end_date"] is None or on <= d(s["end_date"]))

    def own_active(self, a, on):
        if a not in self.cust_of:
            if any(v is None for v in self.acct_of.values()) and self.is_customer(a):
                raise Unknown(f"{a} has no linked billing record")
            return []
        return [s for s in self.subs[self.cust_of[a]] if self.active(s, on)]

    def entitled(self, a, on=TODAY):
        out = set()
        for i, x in enumerate(self.chain(a)):
            for s in self.own_active(x, on):
                if i == 0 or self.skus[s["sku"]]["scope_cd"] == "G":
                    out |= self.bundle(s["sku"])
        return out

    # impact
    def down_with(self, svc):
        out, todo = set(), [svc]
        while todo:
            x = todo.pop()
            if x not in out:
                out.add(x)
                todo += self.needed_by[x]
        return out

    def impaired(self, inc, beta=False):
        down = self.down_with(self.incidents[inc]["service_key"])
        return {f for f, req in self.required.items() if req & down and (beta or self.features[f]["stage"] != "beta")}

    def affected(self, a, inc):
        r = self.incidents[inc]
        if not self.entitled(a, dt(r["started_at"]).date()) & self.impaired(inc):
            return False
        live = [t for t in self.tenants_of[a] if t["env"] == "live"]
        if any(t["home_region"] in r["regions"].split(",") for t in live if t["home_region"]):
            return True
        if any(t["home_region"] is None for t in live):
            raise Unknown(f"{a} has a workspace with no region")
        return False

    def affected_customers(self, inc):
        out = set()
        for a in self.customers():
            try:
                if self.affected(a, inc):
                    out.add(a)
            except Unknown:
                pass
        return out

    def length(self, inc):
        r = self.incidents[inc]
        if not r["ended_at"]:
            raise Unknown(f"{inc} has no end time")
        return (dt(r["ended_at"]) - dt(r["started_at"])).total_seconds() / 60

    def is_major(self, inc):
        r = self.incidents[inc]
        if r["impact"] != "outage" or not any(self.services[s]["tier"] == 1 for s in self.down_with(r["service_key"])):
            return False
        return self.length(inc) >= 60

    def countable(self, a, inc):
        """(least, most) minutes that could count. They differ only when a record is missing."""
        r = self.incidents[inc]
        if r["impact"] == "cosmetic" or r["cause_cd"] in ("CUS", "EXT") or not self.entitled(a, dt(r["started_at"]).date()) & self.impaired(inc):
            return 0.0, 0.0
        homes = {t["home_region"] for t in self.tenants_of[a] if t["env"] == "live"}
        hit = set(r["regions"].split(","))
        if not homes & (hit | {None}):
            return 0.0, 0.0
        if not r["ended_at"]:
            return 0.0, float("inf")
        s, e = dt(r["started_at"]), dt(r["ended_at"])

        def left(reg):
            spared = 0.0
            for w in self.maintenance:
                ws, we = dt(w["starts_at"]), dt(w["ends_at"])
                if w["service_key"] == r["service_key"] and w["region"] == reg and (ws.date() - d(w["notified_on"])).days >= 5:
                    spared += max(0.0, (min(e, we) - max(s, ws)).total_seconds() / 60)
            return ((e - s).total_seconds() / 60 - spared) * (0.5 if r["impact"] == "degraded" else 1.0)

        least = max([left(x) for x in homes & hit], default=0.0)
        return least, max(left(x) for x in hit) if None in homes else least

    # uptime and credits
    def uptime_range(self, a, y, m):
        """(lowest, highest) uptime the records allow."""
        total = calendar.monthrange(y, m)[1] * 1440
        both = [self.countable(a, i) for i, r in self.incidents.items() if r["started_at"][:7] == f"{y}-{m:02d}"]
        return 100 * (1 - sum(b[1] for b in both) / total), 100 * (1 - sum(b[0] for b in both) / total)

    def uptime(self, a, y, m):
        low, high = self.uptime_range(a, y, m)
        if low != high:
            raise Unknown(f"{a} has an incident whose length or reach isn't recorded")
        return low

    def below(self, a, y, m, line):
        """Certain when even the best case is below the line, or even the worst case isn't."""
        low, high = self.uptime_range(a, y, m)
        if low < line <= high:
            raise Unknown(f"{a} could be either side of {line}")
        return high < line

    def breach(self, a, y, m):
        c = self.commitment(a, date(y, m, calendar.monthrange(y, m)[1]))
        return c is not None and self.below(a, y, m, c - 1e-9)

    def credit(self, a, y, m):
        last = date(y, m, calendar.monthrange(y, m)[1])
        c = self.commitment(a, last)
        if c is None:
            return 0.0

        def owed(up):
            short = c - up
            if short <= 1e-9:
                return 0.0
            pct = 5 if short <= 0.25 + 1e-9 else 10 if short <= 1 + 1e-9 else 25
            cap = float(self.term(self.governing(a, last), "credit_cap_pct", last) or 20)
            return self.payable(round(sum(s["monthly_fee"] for s in self.fee_subs(a, last)) * min(pct, cap) / 100, 2))

        worst, best = (owed(up) for up in self.uptime_range(a, y, m))
        if worst != best:
            raise Unknown(f"{a} could be owed {best} or {worst}")
        return worst

    # support
    def case_account(self, no):
        return self.acct_of.get(self.tenants[self.cases[no]["tenant_key"]]["bill_cust_no"])

    def case_target(self, no):
        c = self.cases[no]
        if self.tenants[c["tenant_key"]]["env"] != "live":
            return None
        a = self.case_account(no)
        if a is None:
            raise Unknown(f"case {no} can't be tied to an account")
        cls = self.service_class(a, dt(c["opened_at"]).date())
        return TARGET_MIN.get(cls, {}).get(self.severity(c))

    def missed(self, no):
        t = self.case_target(no)
        if t is None:
            return False
        c = self.cases[no]
        return (dt(c["first_reply_at"]) or NOW) > dt(c["opened_at"]) + timedelta(minutes=t)

    # retirement and renewal
    def short_notice(self, a, f):
        r = self.retirements[f]
        on = d(r["announced_on"])
        have = self.entitled(a, on)
        if f not in have or (r["replaced_by"] and r["replaced_by"] in have):
            return False
        return (d(r["retires_on"]) - on).days < NOTICE[self.service_class(a, on)]

    def notice_deadline(self, a, on=TODAY):
        m = self.governing(a, on)
        end = self.end_date(m, on) if m else None
        return end - timedelta(days=int(self.term(m, "notice_days", on))) if end else None


def collect(items, test):
    """Everything that passes, plus everything that can't be determined."""
    yes, unsure = [], []
    for x in items:
        try:
            if test(x):
                yes.append(x)
        except Unknown:
            unsure.append(x)
    return yes, unsure
