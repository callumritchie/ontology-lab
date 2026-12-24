"""Everything the screens show about the ontology, read live from the graph and its files."""
import re
from functools import cached_property, lru_cache

import pyoxigraph as ox

from agent.tools import SKOS, OntologyTools
from pipeline.graph import A, G_ONT, ONT, OWL, RDFS, ROOT, Knowledge, mp, short

WORLD = ROOT / "worlds" / "ambiguity"  # the one that holds the teams' own meanings
OUTAGE = "INC-0802-39"
CHAIN, PLANS = "takesDown-from-failed-then-propsUp", "includes-from-buildsOn-then-includes"
TEAMS = dict(company="Customer", account_management="AccountManagementCustomer", finance="FinanceCustomer")


@lru_cache(4)
def graph(off=""):
    return Knowledge(WORLD / "company.sqlite", off=(off,) if off else (), ontology=WORLD / "ontology")


def names(k, query):
    return {r["id"].value: r["name"].value for r in k.rows(query)}


# ---------------------------------------------------------------- one word, several meanings

@lru_cache
def accounts():
    k = graph()
    member = {t: {r["x"].value for r in k.rows(f"SELECT ?x {{ ?a a mp:{c} ; mp:recordId ?x }}")} for t, c in TEAMS.items()}
    rows = k.rows("SELECT ?id ?name ?kind ?life { ?a a mp:Account ; mp:recordId ?id ; rdfs:label ?name ; mp:accountKind ?kind ; mp:lifecycle ?life } ORDER BY ?id")
    return [dict(id=r["id"].value, name=r["name"].value, kind=r["kind"].value, stage=r["life"].value, counts={t: r["id"].value in m for t, m in member.items()}) for r in rows]


# ---------------------------------------------------------------- every term

class Terms:
    """The ontology's vocabulary: what each term means, what it links to, and the lines of the file that say so."""

    def __init__(self):
        self.k = graph()
        self.o = OntologyTools(self.k, world="ambiguity")

    @cached_property
    def lines(self):
        """term -> the statements about it, exactly as written"""
        out = {}
        for f in ("core.ttl", "extra.ttl", "rules.ttl"):
            text = re.sub(r" \. (?=mp:\w+ a )", " .\n", (WORLD / "ontology" / f).read_text())  # some short statements share a line
            for m in re.finditer(r"^mp:(\w+) .*?\.[ \t]*$(?=\n(?:mp:|\n|#|\Z)|\Z)", text, re.M | re.S):
                block = dict(file=f, text=m[0])
                out.setdefault(m[1], []).append(block)
                if made := re.search(r'CONSTRUCT \{ \S+ (?:a mp:(\w+)|mp:(\w+) \S+) \}', m[0]):  # a rule belongs with the term it fills in
                    out.setdefault(made[1] or made[2], []).append(block)
        return out

    def _kind(self, n):
        kinds = {short(x) for x in self.o._ont(n, A.value)}
        return "type" if "owl:Class" in kinds else "link" if "owl:ObjectProperty" in kinds else "attribute" if "owl:DatatypeProperty" in kinds else "value"

    def _name(self, n):
        return self.o.terms[n][0]

    @cached_property
    def index(self):
        """Every type, link and attribute, plus the named values some of them take."""
        out = []
        for n, called in self.o.terms.items():
            if not n.value.startswith(ONT) or short(self.o._ont(n, A.value)[0]) == "owl:AnnotationProperty":
                continue
            area = self.o._ont(n, ONT + "area")
            out.append(dict(id=short(n)[3:], name=called[0], also=called[1:], kind=self._kind(n), area=area[0].value if area else "Other"))
        return sorted(out, key=lambda t: t["name"].lower())

    def _subjects(self, p, o):
        return [q.subject for q in self.k.store.quads_for_pattern(None, ox.NamedNode(p), o, G_ONT) if q.subject in self.o.terms]

    def one(self, name):
        if not re.fullmatch(r"[\w-]+", name):
            return None
        n = mp(name)
        if n not in self.o.terms:
            return None
        kind, before, after = self._kind(n), [], []
        link = lambda x, via: dict(id=short(x)[3:], name=self._name(x), via=via)
        if kind == "type":
            up = [x for x in self.o._ont(n, RDFS + "subClassOf") if x in self.o.terms]
            family = {n: 0}  # a type also has every link of the types above it
            todo = list(up)
            while todo:
                if (x := todo.pop()) not in family:
                    family[x] = len(family)
                    todo += [y for y in self.o._ont(x, RDFS + "subClassOf") if y in self.o.terms]
            for c in family:
                for p in self._subjects(RDFS + "domain", c):
                    after += [link(x, self._name(p)) for x in self.o._ont(p, RDFS + "range") if x in self.o.terms]
                for p in self._subjects(RDFS + "range", c):
                    before += [link(x, self._name(p)) for x in self.o._ont(p, RDFS + "domain") if x in self.o.terms] or [link(p, "points to")]
            after += [link(x, "is a kind of") for x in up]
            before += [link(x, "is a kind of") for x in self._subjects(RDFS + "subClassOf", n)] + [link(x, "is a") for x in self._subjects(A.value, n)]
        elif kind in ("link", "attribute"):
            before += [link(x, "links from") for x in self.o._ont(n, RDFS + "domain") if x in self.o.terms]
            after += [link(x, "links to") for x in self.o._ont(n, RDFS + "range") if x in self.o.terms]
            before += [link(x, "implies") for x in self._subjects(RDFS + "subPropertyOf", n)]
            after += [link(x, "implies") for x in self.o._ont(n, RDFS + "subPropertyOf") if x in self.o.terms]
        else:
            after += [link(x, "is a") for x in self.o._ont(n, A.value) if x in self.o.terms]
        after += [link(x, "uses") for x in self.o._ont(n, ONT + "uses") if x in self.o.terms]
        before += [link(x, "uses") for x in self._subjects(ONT + "uses", n)]
        before, after = ([x for i, x in enumerate(side) if x not in side[:i]] for side in (before, after))
        seen = {(x["id"], x["via"]) for x in before + after}
        feeds = {a for a, bs in self.o.leads_to.items() if short(n) in bs}
        for ids, side, via in ((feeds, before, "helps decide"), (self.o.leads_to.get(short(n), ()), after, "helps decide")):
            for i in sorted(ids):
                x = mp(i[3:])
                if x in self.o.terms and not any(i[3:] == s for s, _ in seen):
                    side.append(link(x, via))
        rank = lambda x: ("(" in x["via"] or "(" in x["name"], x["via"] == "points to")  # the company's own meanings first, one team's after
        before, after = sorted(before, key=rank), sorted(after, key=rank)
        text = [x.value for p in (SKOS + "definition", RDFS + "comment") for x in self.o._ont(n, p)]
        attributes = [self._name(p) for p in self._subjects(RDFS + "domain", n) if self._kind(p) == "attribute"] if kind == "type" else []
        return dict(id=name, name=self._name(n), also=self.o.terms[n][1:], kind=kind, meaning=" ".join(text), before=before, after=after, attributes=sorted(attributes), lines=self.lines.get(name, []))

    @cached_property
    def size(self):
        """Types, and links plus attributes, declared in the files."""
        count = lambda *cs: len({q.subject for c in cs for q in self.k.store.quads_for_pattern(None, A, ox.NamedNode(OWL + c), G_ONT) if q.subject in self.o.terms})
        return dict(types=count("Class"), links=count("ObjectProperty", "DatatypeProperty"))


@lru_cache
def terms():
    return Terms()


# ---------------------------------------------------------------- one recorded fact and what follows

IN = f"?i mp:recordId '{OUTAGE}'"


@lru_cache(4)
def outage(off=""):
    """What one failure leads to, worked out afresh with a rule switched off if asked."""
    k = graph(off)
    day = k.rows(f"SELECT ?d {{ {IN} ; mp:startedAt ?d }}")[0]["d"].value[:10]
    hit = k.rows(f"""SELECT DISTINCT ?id ?name ?plan ?planname ?feature {{ {IN} ; mp:impairs ?f ; mp:inRegion ?r . ?f a mp:CommittedFeature ; mp:recordId ?feature . ?a a mp:Customer ; mp:recordId ?id ; rdfs:label ?name ;
        mp:hasWorkspace ?w ; mp:benefitsFrom ?sub . ?w a mp:LiveWorkspace ; mp:homeRegion ?r . ?sub a mp:UsableSubscription ; mp:startedOn ?st ; mp:forProduct ?p . ?p mp:recordId ?plan ; rdfs:label ?planname ; mp:includes ?f .
        FILTER(?st <= '{day}'^^xsd:date) FILTER NOT EXISTS {{ ?sub mp:endedOn ?en FILTER(?en < '{day}'^^xsd:date) }} }}""")
    return dict(off=off, services=names(k, f"SELECT ?id ?name {{ {IN} ; mp:takesDown ?s . ?s mp:recordId ?id ; rdfs:label ?name }}"),
                failed=names(k, f"SELECT ?id ?name {{ {IN} ; mp:failed ?s . ?s mp:recordId ?id ; rdfs:label ?name }}"),
                features=names(k, f"SELECT ?id ?name {{ {IN} ; mp:impairs ?f . ?f a mp:CommittedFeature ; mp:recordId ?id ; rdfs:label ?name }}"),
                customers=sorted({(r["id"].value, r["name"].value) for r in hit}, key=lambda c: c[1]))


@lru_cache(4)
def reasons(off=""):
    """For each affected customer, the clearest true path from the failure to them. Each step says whether it was recorded or worked out, and by which rule.
    With a rule switched off, anyone still found is explained by a path that doesn't need it."""
    k, base = graph(), outage()
    needs = {(r["f"].value, r["s"].value) for r in k.rows(f"SELECT ?f ?s {{ {IN} ; mp:takesDown ?v . ?x mp:requires ?v ; mp:recordId ?f . ?v mp:recordId ?s }}")}
    adds = {(r["p"].value, r["f"].value) for r in k.rows("SELECT ?p ?f { ?x mp:adds ?y ; mp:recordId ?p . ?y mp:recordId ?f }")}
    title = lambda t: t.removeprefix("Marlpit ")
    product = {i: title(n) for i, n in names(k, "SELECT ?id ?name { ?p a mp:Product ; mp:recordId ?id ; rdfs:label ?name }").items()}
    under = {r["a"].value: r["b"].value for r in k.rows("SELECT ?a ?b { ?x mp:buildsOn ?y ; mp:recordId ?a . ?y mp:recordId ?b }")}
    addon = {r["x"].value for r in k.rows("SELECT ?x { ?p a mp:AddOn ; mp:recordId ?x }")}
    root = next(iter(base["failed"]))
    ways = {}
    for r in k.rows(f"""SELECT DISTINCT ?id ?plan ?feature ?payer ?payername {{ {IN} ; mp:impairs ?f ; mp:inRegion ?r ; mp:startedAt ?at . ?f a mp:CommittedFeature ; mp:recordId ?feature . ?a a mp:Customer ; mp:recordId ?id ;
        mp:hasWorkspace ?w ; mp:benefitsFrom ?sub . ?w a mp:LiveWorkspace ; mp:homeRegion ?r . ?sub a mp:UsableSubscription ; mp:startedOn ?st ; mp:forProduct ?p . ?p mp:recordId ?plan ; mp:includes ?f .
        ?h mp:holds ?sub ; mp:recordId ?payer ; rdfs:label ?payername . FILTER(?st <= xsd:date(?at)) FILTER NOT EXISTS {{ ?sub mp:endedOn ?en FILTER(?en < xsd:date(?at)) }} }}"""):
        ways.setdefault(r["id"].value, []).append({v: r[v].value for v in ("plan", "feature", "payer", "payername")})
    out = {}
    for i, name in base["customers"]:
        broken = lambda w: off == CHAIN and (w["feature"], root) not in needs or off == PLANS and (w["plan"], w["feature"]) not in adds
        w = min(ways[i], key=lambda w: (broken(w), (w["feature"], root) not in needs, w["payer"] != i, (w["plan"], w["feature"]) not in adds, w["feature"], w["plan"]))
        f, direct = base["features"][w["feature"]], (w["feature"], root) in needs
        steps = [dict(text=f"The {base['failed'][root].lower()} failed on 2 August, in the EU region.", made=False, rule="")]
        via = root if direct else next(s for s in base["services"] if s != root and (w["feature"], s) in needs)
        if not direct:
            steps.append(dict(text=f"The {base['services'][via].lower()} depends on it, so that went down too.", made=True, rule=CHAIN))
        steps.append(dict(text=f"{f} needs the {base['services'][via].lower()}, so it stopped working.", made=True, rule=""))
        plan, own = product[w["plan"]], (w["plan"], w["feature"]) in adds
        called = plan if w["plan"] in addon else f"{plan} plan"
        if own:
            steps.append(dict(text=f"The {called} includes {f[0].lower() + f[1:]}.", made=False, rule=""))
        else:
            below = under[w["plan"]]
            while (below, w["feature"]) not in adds:
                below = under[below]
            steps.append(dict(text=f"The {called} builds on {product[below]}, so it includes {f[0].lower() + f[1:]}.", made=True, rule=PLANS))
        steps.append(dict(text=f"{name} pays for it directly.", made=False, rule="") if w["payer"] == i else dict(text=f"{w['payername']} pays for it, and it covers every company in the group.", made=True, rule=""))
        steps.append(dict(text=f"{name} has a live workspace in the EU.", made=False, rule=""))
        out[i] = steps
    return out
