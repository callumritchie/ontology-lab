"""A second, separate route to every answer: SPARQL over the inferred graph, then arithmetic written afresh.

If this and reference.py disagree, one of them (or the ontology) is wrong. Shares no code with reference.py.
"""
import calendar
from datetime import date, datetime, timedelta
from functools import lru_cache

from pipeline.graph import Knowledge, short


class CannotTell(Exception):
    pass


D = date.fromisoformat
T = datetime.fromisoformat
NOW = "2026-11-30"


class GraphRoute:
    def __init__(self):
        self.k = Knowledge()

    def col(self, q, var="x"):
        return sorted({r[var].value for r in self.k.rows(q)})

    def acct(self, a):
        return f"<https://marlpit.example/record/account/{a}>"

    def customers(self, extra=""):
        return self.col(f"SELECT ?x {{ ?a a mp:Customer ; mp:recordId ?x . {extra} }}")

    # agreements
    def candidates(self, a, day):
        """(steps up, agreement) for each candidate in force that day."""
        q = f"""SELECT ?m ?holder ?s ?e ?t (COUNT(DISTINCT ?between) AS ?up) {{ {self.acct(a)} mp:coverCandidate ?m . ?holder mp:partyTo ?m . ?m mp:startsOn ?s .
              OPTIONAL {{ ?m mp:endsOn ?e }} OPTIONAL {{ ?m mp:terminatedOn ?t }}
              OPTIONAL {{ {self.acct(a)} mp:ownedBy* ?between . ?between mp:ultimatelyOwnedBy ?holder }} }} GROUP BY ?m ?holder ?s ?e ?t"""
        for r in self.k.rows(q):
            end = self.changed(r["m"], "newEndsOn", day) or (r["e"].value if r["e"] else None)
            if r["s"].value <= day and (not end or day <= end) and (not r["t"] or day < r["t"].value):
                yield int(r["up"].value), r["m"]

    def changed(self, m, prop, day):
        rs = self.k.rows(f"SELECT ?v {{ ?x mp:amends <{m.value}> ; mp:{prop} ?v ; mp:startsOn ?s ; mp:signedOn ?g FILTER(?s <= '{day}'^^xsd:date) }} ORDER BY DESC(?g) LIMIT 1")
        return (short(rs[0]["v"]) if rs else None)

    def term(self, m, prop, day):
        v = self.changed(m, prop, day)
        if v is None:
            rs = self.k.rows(f"SELECT ?v {{ <{m.value}> mp:{prop} ?v }}")
            v = short(rs[0]["v"]) if rs else None
        return v

    def governing(self, a, day=NOW):
        c = sorted(self.candidates(a, day), key=lambda x: x[0])
        if len(c) > 1 and c[0][0] == c[1][0]:
            raise CannotTell
        return c[0][1] if c else None

    def cls(self, a, day=NOW):
        m = self.governing(a, day)
        if m is None:
            return "None"
        v = self.term(m, "serviceClass", day)
        if v is None:
            raise CannotTell
        return v.removeprefix("mp:")

    def promise(self, a, day):
        m = self.governing(a, day)
        if m is None:
            return None
        v = self.term(m, "uptimePct", day)
        if v:
            return float(v)
        r = self.k.rows(f"SELECT ?v {{ mp:{self.cls(a, day)} mp:classUptimePct ?v }}")
        return float(r[0]["v"].value) if r else None

    # entitlement and impact
    ACTIVE = "?sub a mp:UsableSubscription ; mp:startedOn ?st . FILTER(?st <= '{0}'^^xsd:date) FILTER NOT EXISTS {{ ?sub mp:endedOn ?en FILTER(?en < '{0}'^^xsd:date) }}"

    def can_use(self, a, day=NOW):
        if not self.k.rows(f"SELECT ?b {{ {self.acct(a)} mp:billedAs ?b }}"):
            raise CannotTell
        return set(self.col(f"SELECT ?x {{ {self.acct(a)} mp:benefitsFrom ?sub . ?sub mp:forProduct/mp:includes/mp:recordId ?x . {self.ACTIVE.format(day)} }}"))

    def who_can_use(self, f, day=NOW):
        return self.col(f"SELECT ?x {{ ?a a mp:Customer ; mp:recordId ?x ; mp:benefitsFrom ?sub . ?sub mp:forProduct/mp:includes/mp:recordId '{f}' . {self.ACTIVE.format(day)} }}")

    @lru_cache(None)
    def hit(self, inc, extra=""):
        day = self.col(f"SELECT ?x {{ ?i mp:recordId '{inc}' ; mp:startedAt ?x }}")[0][:10]
        return self.col(f"""SELECT DISTINCT ?x {{ ?i mp:recordId '{inc}' ; mp:impairs ?f ; mp:inRegion ?r . ?f a mp:CommittedFeature . ?a a mp:Customer ; mp:recordId ?x ; mp:hasWorkspace ?w ;
            mp:benefitsFrom ?sub . {extra} ?w a mp:LiveWorkspace ; mp:homeRegion ?r . ?sub mp:forProduct/mp:includes ?f . {self.ACTIVE.format(day)} }}""")

    @lru_cache(None)
    def counting(self, month):
        """[(incident, day, {region: minutes that count there})]"""
        out = {}
        for r in self.k.rows(f"""SELECT ?id ?s ?e ?r ?key ?svc ?rate {{ ?i a mp:Incident ; a ?c ; mp:recordId ?id ; mp:startedAt ?s ; mp:failed ?svc ; mp:inRegion ?r . ?r mp:recordId ?key . ?c mp:countsAtRate ?rate .
              FILTER(?rate > 0) FILTER(STRSTARTS(STR(?s), '{month}')) FILTER NOT EXISTS {{ ?i a mp:ExcusedIncident }} OPTIONAL {{ ?i mp:endedAt ?e }} }}"""):
            mins = float("inf")
            if r["e"]:
                s, e = T(r["s"].value), T(r["e"].value)
                mins = (e - s).total_seconds()
                for m in self.k.rows(f"SELECT DISTINCT ?p ?s ?e {{ ?p a mp:ProtectedWindow ; mp:maintains <{r['svc'].value}> ; mp:inRegion <{r['r'].value}> ; mp:startedAt ?s ; mp:endedAt ?e }}"):
                    mins -= max(0, (min(e, T(m["e"].value)) - max(s, T(m["s"].value))).total_seconds())
                mins = mins / 60 * float(r["rate"].value)
            out.setdefault((r["id"].value, r["s"].value[:10]), {})[r["key"].value] = mins
        return [(i, day, by) for (i, day), by in out.items()]

    @lru_cache(None)
    def breaks(self, inc):
        return set(self.col(f"SELECT ?x {{ ?i mp:recordId '{inc}' ; mp:impairs ?f . ?f a mp:CommittedFeature ; mp:recordId ?x }}"))

    @lru_cache(None)
    def homes(self, a):
        """Regions of live workspaces. '?' stands for one with no region."""
        return {short(r["k"]) if r["k"] else "?" for r in self.k.rows(f"SELECT ?k {{ {self.acct(a)} mp:hasWorkspace ?w . ?w a mp:LiveWorkspace OPTIONAL {{ ?w mp:homeRegion/mp:recordId ?k }} }}")}

    @lru_cache(None)
    def minutes(self, a, month):
        """(fewest, most), or None when what the customer can use is unknown."""
        few = most = 0.0
        for inc, day, by in self.counting(month):
            try:
                if not self.can_use(a, day) & self.breaks(inc):
                    continue
            except CannotTell:
                return None
            sure = [m for reg, m in by.items() if reg in self.homes(a)]
            maybe = list(by.values()) if "?" in self.homes(a) else sure
            few += max([m for m in sure if m != float("inf")], default=0)
            most += max(maybe, default=0)
        return few, most

    def uptimes(self, a, month):
        """(worst case, best case)"""
        if (m := self.minutes(a, month)) is None:
            raise CannotTell
        y, n = map(int, month.split("-"))
        return tuple(100 - 100 * x / (calendar.monthrange(y, n)[1] * 24 * 60) for x in reversed(m))

    def uptime(self, a, month):
        worst, best = self.uptimes(a, month)
        if worst != best:
            raise CannotTell
        return best

    @staticmethod
    def settled(options):
        """The answer, if every possible case gives the same one."""
        if len(set(options)) > 1:
            raise CannotTell
        return options[0]

    def breached(self, a, month, extra=0.0):
        gaps, _ = self.shortfalls(a, month)
        return self.settled([g + extra > 1e-9 for g in gaps])

    def shortfalls(self, a, month):
        """Percentage points below the commitment, worst and best case, and the day that decides the terms."""
        y, m = map(int, month.split("-"))
        last = f"{month}-{calendar.monthrange(y, m)[1]}"
        p = self.promise(a, last)
        return ((-1e9, -1e9) if p is None else tuple(p - u for u in self.uptimes(a, month))), last

    def credit(self, a, month):
        gaps, last = self.shortfalls(a, month)
        return self.settled([self.owed(a, g, last) for g in gaps])

    def owed(self, a, gap, last):
        if gap <= 1e-9:
            return 0.0
        pct = next(float(r["p"].value) for r in self.k.rows("SELECT ?lo ?hi ?p { ?b a mp:CreditBand ; mp:shortfallOver ?lo ; mp:creditPct ?p OPTIONAL { ?b mp:shortfallUpTo ?hi } }")
                   if gap > float(r["lo"].value) + 1e-9 and (not r["hi"] or gap <= float(r["hi"].value) + 1e-9))
        cap = float(self.term(self.governing(a, last), "creditCapPct", last) or 20)
        fees = sum(float(r["f"].value) for r in self.k.rows(f"SELECT ?sub ?f {{ {self.acct(a)} mp:holds ?sub . ?sub mp:monthlyFee ?f . {self.ACTIVE.format(last)} }}"))
        return round(fees * min(pct, cap) / 100, 2)

    def short_notice(self, f):
        r = self.k.rows(f"SELECT ?a ?z ?n {{ ?r mp:retires/mp:recordId '{f}' ; mp:announcedOn ?a ; mp:retiresOn ?z OPTIONAL {{ ?r mp:replacedBy/mp:recordId ?n }} }}")[0]
        day, days = r["a"].value, (D(r["z"].value) - D(r["a"].value)).days
        need = {short(x["c"])[3:]: int(x["d"].value) for x in self.k.rows("SELECT ?c ?d { ?n a mp:NoticeRule ; mp:forClass ?c ; mp:minimumDays ?d }")}
        have = set(self.who_can_use(r["n"].value, day)) if r["n"] else set()
        return self.keep(set(self.who_can_use(f, day)) - have, lambda a: days < need.get(self.cls(a, day), need["Basic"]))

    @staticmethod
    def keep(items, test):
        out = []
        for x in sorted(items):
            try:
                if test(x):
                    out.append(x)
            except CannotTell:
                pass
        return out

    def last_notice(self, a):
        m = self.governing(a)
        end = self.changed(m, "newEndsOn", NOW) or self.term(m, "endsOn", NOW)
        return date.fromordinal(D(end).toordinal() - int(self.term(m, "noticeDays", NOW))).isoformat()

    def missed_assured(self, month):
        lim = {int(r["s"].value): int(r["m"].value) for r in self.k.rows("SELECT ?s ?m { ?t mp:forClass mp:Assured ; mp:forSeverity ?s ; mp:withinMinutes ?m }")}
        rows = self.k.rows(f"SELECT ?id ?a ?o ?r ?v {{ ?c a mp:SupportCase ; mp:recordId ?id ; mp:raisedBy ?ac ; mp:openedAt ?o ; mp:confirmedSeverity ?v . ?ac a mp:Customer ; mp:recordId ?a . FILTER(STRSTARTS(STR(?o),'{month}')) FILTER NOT EXISTS {{ ?c a mp:SandboxCase }} OPTIONAL {{ ?c mp:firstReplyAt ?r }} }}")
        late = lambda r: self.cls(r["a"].value, r["o"].value[:10]) == "Assured" and ((T(r["r"].value) if r["r"] else T("2026-11-30T23:59")) - T(r["o"].value)).total_seconds() > 60 * lim[int(r["v"].value)]
        n = 0
        for r in rows:
            try:
                n += late(r)
            except CannotTell:
                pass
        return n

    def answers(self):
        c, k = self.col, self.k
        n = lambda q: int(k.rows(q)[0]["n"].value)
        svc = lambda s, extra: c(f"SELECT ?x {{ ?s mp:recordId '{s}' . {extra} }}")
        in_country = lambda *cc: "?a mp:country ?cc . FILTER(?cc IN (" + ",".join(f"'{x}'" for x in cc) + "))"
        return {
            "L1": lambda: float(c("SELECT ?x { ?s a mp:Subscription ; mp:recordId '700050' ; mp:monthlyFee ?x }")[0]),
            "L2": lambda: c("SELECT ?x { ?s mp:recordId 'AC-1114' ; mp:country ?x }")[0],
            "L3": lambda: n("SELECT (COUNT(*) AS ?n) { ?c a mp:SupportCase ; mp:openedAt ?o FILTER(STRSTARTS(STR(?o),'2026-06')) }"),
            "L4": lambda: c("SELECT ?x { ?i mp:recordId 'INC-0714-36' ; mp:failed/mp:recordId ?x }"),
            "L5": lambda: c("SELECT ?x { ?i mp:recordId 'AGR-3112' ; mp:signedOn ?x }")[0],
            "L6": lambda: n("SELECT (COUNT(*) AS ?n) { ?a a mp:Account ; mp:sector 'Care' }"),
            "L7": lambda: c("SELECT ?x { ?a mp:recordId 'AC-1104' ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:homeRegion/mp:recordId ?x }")[0],
            "L8": lambda: c("SELECT ?x { ?r mp:retires/rdfs:label 'Staff document vault' ; mp:announcedOn ?x }")[0],
            "T1": lambda: len(self.customers("?a mp:country 'DE' .")),
            "T2": lambda: sum(1 for m in k.rows("SELECT DISTINCT ?m ?s ?e ?t { ?m a mp:MasterAgreement ; mp:startsOn ?s OPTIONAL { ?m mp:endsOn ?e } OPTIONAL { ?m mp:terminatedOn ?t } }")
                              if m["s"].value <= "2026-08-15" and (self.changed(m["m"], "newEndsOn", "2026-08-15") or (m["e"].value if m["e"] else "9999")) >= "2026-08-15" and (not m["t"] or m["t"].value > "2026-08-15")),
            "T3": lambda: len(self.customers()),
            "T4": lambda: [r["x"].value for r in k.rows("SELECT ?x ?s ?e { ?i a mp:CriticalOutage ; mp:recordId ?x ; mp:startedAt ?s ; mp:endedAt ?e FILTER(STR(?s) >= '2026-05' && STR(?s) < '2026-11') } ORDER BY ?x") if (T(r["e"].value) - T(r["s"].value)).total_seconds() >= 3600],
            "T5": lambda: n(f"SELECT (COUNT(DISTINCT ?sub) AS ?n) {{ ?sub mp:forProduct/rdfs:label 'Marlpit Plus' . {self.ACTIVE.format(NOW)} }}"),
            "T6": lambda: len(self.customers("?t rdfs:label 'Garnet Group' . FILTER(?a = ?t || EXISTS { ?a mp:ultimatelyOwnedBy ?t })")),
            "T7": lambda: c("SELECT ?x { ?a a mp:WindingDownCustomer ; mp:sector 'Hospitality' ; mp:recordId ?x }"),
            "T8": lambda: len(self.keep(self.customers("?a mp:country 'AU' ."), lambda a: self.cls(a) == "Assured")),
            "R1": lambda: svc("sv-queue", "?s mp:propsUp/mp:recordId ?x ."),
            "R2": lambda: c("SELECT ?x { ?i mp:recordId 'INC-0714-36' ; mp:impairs ?f . ?f a mp:CommittedFeature ; mp:recordId ?x }"),
            "R3": lambda: self.hit("INC-0802-39", in_country("NL", "IE")),
            "R4": lambda: self.hit("INC-0502-22"),
            "R5": lambda: c(f"SELECT DISTINCT ?x {{ ?s mp:recordId 'sv-lake' . {{ ?f mp:requires ?s }} UNION {{ ?s mp:propsUp ?o . ?f mp:requires ?o }} ?f a mp:CommittedFeature . ?a a mp:Customer ; mp:recordId ?x ; mp:benefitsFrom ?sub ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:homeRegion/mp:recordId 'ap' . ?sub mp:forProduct/mp:includes ?f . {self.ACTIVE.format(NOW)} }}"),
            "R6": lambda: [i for i in c("SELECT ?x { ?i a mp:Incident ; mp:recordId ?x ; mp:startedAt ?s FILTER(STR(?s) >= '2026-05' && STR(?s) < '2026-08') }") if "AC-1122" in self.hit(i)],
            "R7": lambda: sorted(self.can_use("AC-1080") & set(c("SELECT ?x { ?s mp:recordId 'sv-queue' . { ?f mp:requires ?s } UNION { ?s mp:propsUp ?o . ?f mp:requires ?o } ?f a mp:CommittedFeature ; mp:recordId ?x }"))),
            "R8": lambda: n("SELECT (COUNT(DISTINCT ?c) AS ?n) { ?i mp:recordId 'INC-0512-24' ; mp:startedAt ?s ; mp:impairs ?f . ?c mp:aboutFeature ?f ; mp:openedAt ?o FILTER(?o >= ?s && ?o - ?s <= 'PT72H'^^xsd:dayTimeDuration) }"),
            "E1": lambda: self.credit("AC-1112", "2026-10"),
            "E2": lambda: self.short_notice("absence-trends"),
            "E3": lambda: round(self.uptime("AC-1048", "2026-10"), 3),
            "E4": lambda: self.credit("AC-1088", "2026-08"),
            "E5": lambda: self.keep(self.customers("?a mp:country 'AU' ."), lambda a: self.breached(a, "2026-08")),
            "E6": lambda: self.last_notice("AC-1051"),
            "E7": lambda: self.short_notice("legacy-feed"),
            "E8": lambda: self.missed_assured("2026-09"),
            "I1": lambda: [self.governing("AC-1013").value.split("/")[-1]],
            "I2": lambda: self.keep(self.customers(), lambda a: (m := self.governing(a)) and m.value.endswith("AGR-3020")),
            "I3": lambda: [self.governing("AC-1043").value.split("/")[-1]],
            "I4": lambda: len(self.keep(self.customers(), lambda a: (m := self.governing(a)) and not k.rows(f"SELECT ?p {{ {self.acct(a)} mp:partyTo <{m.value}> ; ?p <{m.value}> FILTER(?p = mp:partyTo) }}"))),
            "I5": lambda: self.keep(self.customers(), lambda a: (m := self.governing(a)) and m.value.endswith("AGR-3023")),
            "I6": lambda: len(self.who_can_use("group-insights")),
            "I7": lambda: self.cls("AC-1035", "2025-03-15"),
            "I8": lambda: self.keep(self.customers("?a mp:country 'DE' ."), lambda a: self.governing(a) is None),
            "G1": lambda: self.cls("AC-1117"),
            "G2": lambda: round(self.uptime("AC-1007", "2026-04"), 3),
            "G3": lambda: self.cls("AC-1113", "2025-06-01"),
            "G4": lambda: self.credit("AC-1116", "2026-10"),
            "G5": lambda: round(self.uptime("AC-1122", "2026-04"), 3),
            "G6": lambda: round(self.uptime("AC-1085", "2026-04"), 3),
            "G7": lambda: self.last_notice("AC-1135"),
            "G8": lambda: len(self.can_use("AC-1131")),
        }


class Portfolio(GraphRoute):
    """The harder questions, one method per family."""
    SEVERITY = "confirmedSeverity"

    def __init__(self):
        super().__init__()
        self.everyone = self.customers()

    def ym(self, m):
        return f"2026-{m:02d}"

    def billed_in(self, cur):
        return self.customers(f"?a mp:billedAs/mp:currency '{cur}' .")

    def broke_promise(self, a, m):
        return self.breached(a, self.ym(m))

    def money(self, a, day):
        return sum(float(r["f"].value) for r in self.k.rows(f"SELECT ?sub ?f {{ {self.acct(a)} mp:holds ?sub . ?sub mp:monthlyFee ?f . {self.ACTIVE.format(day)} }}"))

    def credit0(self, m, cur):
        out = 0
        for a in self.billed_in(cur):
            try:
                out += self.credit(a, self.ym(m))
            except CannotTell:
                pass
        return round(out, 2)

    def nocredit(self, m):
        return self.keep(self.everyone, lambda a: self.broke_promise(a, m) and not self.credit(a, self.ym(m)))

    def fees(self, inc, cur):
        day = self.col(f"SELECT ?x {{ ?i mp:recordId '{inc}' ; mp:startedAt ?x }}")[0][:10]
        return round(sum(self.money(a, day) for a in set(self.hit(inc)) & set(self.billed_in(cur))), 2)

    def breach(self, m, sector):
        return self.keep(self.customers(f"?a mp:sector '{sector}' ."), lambda a: self.broke_promise(a, m))

    def whatif(self, svc, region, start, hours):
        month, day = start[:7], start[:10]
        struck = self.col(f"""SELECT DISTINCT ?x {{ ?s mp:recordId '{svc}' . {{ ?f mp:requires ?s }} UNION {{ ?s mp:propsUp ?o . ?f mp:requires ?o }} ?f a mp:CommittedFeature . ?a a mp:Customer ; mp:recordId ?x ;
            mp:benefitsFrom ?sub ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:homeRegion/mp:recordId '{region}' . ?sub mp:forProduct/mp:includes ?f . {self.ACTIVE.format(day)} }}""")
        extra = 100 * hours / (24 * calendar.monthrange(int(month[:4]), int(month[5:]))[1])
        return self.keep(struck, lambda a: not self.breached(a, month) and self.breached(a, month, extra))

    def below(self, m, p):
        return len(self.keep(self.everyone, lambda a: self.settled([u < p for u in self.uptimes(a, self.ym(m))])))

    def changed_class(self, x, y):
        return self.keep(self.everyone, lambda a: self.cls(a, x.isoformat()) != self.cls(a, y.isoformat()))

    def deadline(self, x, y):
        def inside(a):
            m = self.governing(a)
            return m is not None and (self.changed(m, "newEndsOn", NOW) or self.term(m, "endsOn", NOW)) and x.isoformat() <= self.last_notice(a) <= y.isoformat()
        return self.keep(self.everyone, inside)

    def retire(self, n, country):
        short_of = [set(self.short_notice(f)) for f in self.col("SELECT ?x { ?r mp:retires/mp:recordId ?x }")]
        return [a for a in self.customers(f"?a mp:country '{country}' .") if sum(a in s for s in short_of) >= n]

    def major(self, n, x, y):
        rows = self.k.rows("SELECT ?x ?s ?e { ?i a mp:CriticalOutage ; mp:recordId ?x ; mp:startedAt ?s ; mp:endedAt ?e }")
        big = [r["x"].value for r in rows if self.ym(x) <= r["s"].value[:7] <= self.ym(y) and T(r["e"].value) - T(r["s"].value) >= timedelta(hours=1)]
        return [a for a in self.everyone if sum(a in self.hit(i) for i in big) >= n]

    def replies(self, n, x, y):
        lim = {(short(r["c"])[3:], r["s"].value): int(r["m"].value) for r in self.k.rows("SELECT ?c ?s ?m { ?t mp:forClass ?c ; mp:forSeverity ?s ; mp:withinMinutes ?m }")}
        count = dict.fromkeys(self.everyone, 0)
        for r in self.k.rows("SELECT ?a ?o ?r ?v { ?c a mp:SupportCase ; mp:raisedBy ?ac ; mp:openedAt ?o ; mp:" + self.SEVERITY + " ?v . ?ac a mp:Customer ; mp:recordId ?a . FILTER NOT EXISTS { ?c a mp:SandboxCase } OPTIONAL { ?c mp:firstReplyAt ?r } }"):
            if not self.ym(x) <= r["o"].value[:7] <= self.ym(y):
                continue
            try:
                allowed = lim.get((self.cls(r["a"].value, r["o"].value[:10]), r["v"].value))
            except CannotTell:
                continue
            waited = (T(r["r"].value) if r["r"] else T("2026-11-30T23:59")) - T(r["o"].value)
            count[r["a"].value] += allowed is not None and waited > timedelta(minutes=allowed)
        return [a for a in self.everyone if count[a] >= n]

    def unknown(self, m):
        return [a for a in self.everyone if (t := self.minutes(a, self.ym(m))) is None or t[0] != t[1]]

    def answers(self):
        from evals.portfolio import rows  # question parameters only
        method = {"credit": self.credit0, "class": self.changed_class}
        return super().answers() | {i: (lambda f=method.get(fam) or getattr(self, fam), p=p: f(*p)) for i, _, _, _, _, _, fam, p in rows()}


def compare(questions):
    g = Portfolio().answers()
    bad = []
    for q in questions:
        try:
            got = {"determinable": True, "value": g[q["id"]]()}
        except CannotTell:
            got = {"determinable": False, "value": None}
        want = {k: q["answer"][k] for k in got}
        if got != want:
            bad.append((q["id"], want, got))
    return bad


if __name__ == "__main__":
    import json
    from pathlib import Path
    qs = json.loads((Path(__file__).parent / "questions.json").read_text())
    bad = compare(qs)
    print(f"{len(qs) - len(bad)} of {len(qs)} agree")
    for b in bad:
        print(b)
