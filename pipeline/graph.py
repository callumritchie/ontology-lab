"""Turns the source tables into a graph, then derives new facts from the ontology's own axioms and rules.

Three named graphs are kept apart: the ontology, facts stated in source systems, and facts we inferred.
Each inferred fact remembers which axiom produced it.
"""
import re
import sqlite3
from dataclasses import dataclass
from pathlib import Path

import pyoxigraph as ox
import yaml

ROOT = Path(__file__).parent.parent
ONT = "https://marlpit.example/ontology#"
REC = "https://marlpit.example/record/"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"
RDFS = "http://www.w3.org/2000/01/rdf-schema#"
XSD = "http://www.w3.org/2001/XMLSchema#"
OWL = "http://www.w3.org/2002/07/owl#"
SH = "http://www.w3.org/ns/shacl#"
G_ONT, G_STATED, G_INFERRED = (ox.NamedNode(f"https://marlpit.example/graph/{n}") for n in ("ontology", "stated", "inferred"))
A, LABEL = ox.NamedNode(RDF + "type"), ox.NamedNode(RDFS + "label")
PREFIXES = (f"PREFIX mp: <{ONT}> PREFIX rdf: <{RDF}> PREFIX rdfs: <{RDFS}> PREFIX xsd: <{XSD}> PREFIX owl: <{OWL}> PREFIX sh: <{SH}> "
            "PREFIX skos: <http://www.w3.org/2004/02/skos/core#>\n")


def mp(name):
    return ox.NamedNode(ONT + name)


def rec(path):
    return ox.NamedNode(REC + str(path).replace(" ", "_"))


def short(term):
    """A readable form: mp:Customer, account/AC-1001, or the plain value."""
    if isinstance(term, ox.NamedNode):
        v = term.value
        for base, pre in ((ONT, "mp:"), (REC, ""), (RDF, "rdf:"), (RDFS, "rdfs:"), (XSD, "xsd:"), (OWL, "owl:"), (SH, "sh:")):
            if v.startswith(base):
                return pre + v[len(base):]
        return v
    return term.value


# ---------------------------------------------------------------- loading

def _literal(value, kind):
    if kind == "dateTime" and len(value) == 16:
        value += ":00"
    return ox.Literal(str(value), datatype=ox.NamedNode(XSD + kind)) if kind else ox.Literal(str(value))


def stated_facts(db=ROOT / "data" / "marlpit.sqlite", mapping=ROOT / "ontology" / "mapping.yaml"):
    """Yields (subject, property, object, where it came from)."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    for m in yaml.safe_load(Path(mapping).read_text()):
        for row in con.execute(f"SELECT * FROM {m['table']}"):
            if any(row[k] != v for k, v in m.get("when", {}).items()):
                continue
            s = rec(re.sub(r"\{(\w+)\}", lambda x: str(row[x[1]]), m["id"]))
            if "class" in m:
                yield s, A, mp(m["class"]), m["table"]
            if m.get("label") and row[m["label"]]:
                yield s, LABEL, ox.Literal(row[m["label"]]), f"{m['table']}.{m['label']}"
            if m.get("record_id"):
                yield s, mp("recordId"), ox.Literal(str(row[m["record_id"]])), f"{m['table']}.{m['record_id']}"
            for col, f in m.get("fields", {}).items():
                v, src = row[col], f"{m['table']}.{col}"
                if v is None:
                    continue
                f = {"property": f} if isinstance(f, str) else f
                for part in (str(v).split(f["split"]) if "split" in f else [v]):
                    p = mp(f["property"])
                    if "to" in f:
                        yield s, p, rec(f["to"].format(part)), src
                    elif "from" in f:
                        yield rec(f["from"].format(part)), p, s, src
                    elif "codes" in f:
                        yield s, p, mp(f["codes"][part]), src
                    else:
                        yield s, p, _literal(part, f.get("type")), src
    for r in ("uk", "eu", "us", "ap"):
        yield rec(f"region/{r}"), A, mp("Region"), "constant"
        yield rec(f"region/{r}"), LABEL, ox.Literal(r), "constant"
        yield rec(f"region/{r}"), mp("recordId"), ox.Literal(r), "constant"
    con.close()


# ---------------------------------------------------------------- inference

@dataclass(frozen=True)
class Rule:
    id: str         # stable name, used to switch the rule off
    kind: str       # what sort of axiom it is
    says: str       # plain English
    where: str      # SPARQL pattern
    s: str
    p: str
    o: str


def _n(t):
    return f"<{t.value}>"


class Compiler:
    """Reads axioms from the ontology and writes one SPARQL pattern for each."""

    def __init__(self, store):
        self.st = store
        self.count = 0

    def q(self, text):
        return list(self.st.query(PREFIXES + text, default_graph=[G_ONT]))

    def items(self, node):
        return [r["x"] for r in self._walk(node)]

    def _walk(self, node):
        while node != ox.NamedNode(RDF + "nil"):
            one = lambda p: next(self.st.quads_for_pattern(node, ox.NamedNode(RDF + p), None, G_ONT)).object
            yield {"x": one("first")}
            node = one("rest")

    def one(self, s, p):
        return next((q.object for q in self.st.quads_for_pattern(s, ox.NamedNode(p), None, G_ONT)), None)

    def patterns(self, var, expr):
        """Alternative SPARQL patterns that make ?var a member of a class expression."""
        if isinstance(expr, ox.NamedNode):
            return [f"{var} a {_n(expr)} ."]
        if prop := self.one(expr, OWL + "onProperty"):
            if (v := self.one(expr, OWL + "hasValue")) is not None:
                return [f"{var} {_n(prop)} {v} ."]
            some = self.one(expr, OWL + "someValuesFrom")
            self.count += 1
            return [f"{var} {_n(prop)} ?v{self.count} . ?v{self.count} a {_n(some)} ."]
        if lst := self.one(expr, OWL + "unionOf"):
            return [p for m in self.items(lst) for p in self.patterns(var, m)]
        if lst := self.one(expr, OWL + "intersectionOf"):
            out = [""]
            for m in self.items(lst):
                out = [a + " " + b for a in out for b in self.patterns(var, m)]
            return out
        raise ValueError(f"unsupported class expression {expr}")

    def rules(self):
        ty = f"<{A.value}>"
        L = lambda n: short(n).removeprefix("mp:")
        for r in self.q("SELECT ?a ?b { ?a rdfs:subClassOf ?b }"):
            yield Rule(f"{L(r['a'])}-is-a-{L(r['b'])}", "subclass", f"Every {L(r['a'])} is a {L(r['b'])}", f"?s a {_n(r['a'])} .", "?s", ty, _n(r["b"]))
        for r in self.q("SELECT ?a ?b { ?a owl:equivalentClass ?b }"):
            for i, pat in enumerate(self.patterns("?s", r["b"])):
                yield Rule(f"define-{L(r['a'])}" + (f"-{i + 1}" if i else ""), "definition", f"What makes something a {L(r['a'])}", pat, "?s", ty, _n(r["a"]))
        for r in self.q("SELECT ?a ?b { ?a rdfs:subPropertyOf ?b }"):
            yield Rule(f"{L(r['a'])}-implies-{L(r['b'])}", "sub-property", f"{L(r['a'])} implies {L(r['b'])}", f"?s {_n(r['a'])} ?o .", "?s", _n(r["b"]), "?o")
        for r in self.q("SELECT ?a ?b { ?a owl:inverseOf ?b }"):
            for x, y in ((r["a"], r["b"]), (r["b"], r["a"])):
                yield Rule(f"{L(x)}-reverses-{L(y)}", "inverse", f"{L(x)} is {L(y)} read backwards", f"?o {_n(y)} ?s .", "?s", _n(x), "?o")
        for r in self.q("SELECT ?a { ?a a owl:TransitiveProperty }"):
            yield Rule(f"{L(r['a'])}-chains", "transitive", f"{L(r['a'])} carries on along the chain", f"?s {_n(r['a'])} ?m . ?m {_n(r['a'])} ?o .", "?s", _n(r["a"]), "?o")
        for r in self.q("SELECT ?a ?l { ?a owl:propertyChainAxiom ?l }"):
            ps = self.items(r["l"])
            hops = ["?s"] + [f"?h{i}" for i in range(1, len(ps))] + ["?o"]
            yield Rule(f"{L(r['a'])}-from-{'-then-'.join(L(p) for p in ps)}", "chain", f"{' then '.join(L(p) for p in ps)} gives {L(r['a'])}",
                       " ".join(f"{hops[i]} {_n(p)} {hops[i + 1]} ." for i, p in enumerate(ps)), "?s", _n(r["a"]), "?o")
        for side, var in (("domain", "?s"), ("range", "?o")):
            for r in self.q(f"SELECT ?a ?b {{ ?a rdfs:{side} ?b FILTER(STRSTARTS(STR(?b), '{ONT}')) }}"):
                yield Rule(f"{L(r['a'])}-{side}-{L(r['b'])}", side, f"The {'subject' if side == 'domain' else 'object'} of {L(r['a'])} is a {L(r['b'])}",
                           f"?s {_n(r['a'])} ?o .", var, ty, _n(r["b"]))
        for r in self.q("SELECT ?shape ?label ?c { ?shape sh:rule/sh:construct ?c ; rdfs:label ?label }"):
            text = r["c"].value.replace("$this", "?this")
            head, body = re.match(r"CONSTRUCT \{(.*?)\} WHERE \{(.*)\}\s*$", text, re.S).groups()
            s, p, o = head.split()
            yield Rule(L(r["shape"]), "rule", r["label"].value, body, s, "rdf:type" if p == "a" else p, o)


class Knowledge:
    def __init__(self, db=ROOT / "data" / "marlpit.sqlite", off=(), ontology=ROOT / "ontology"):
        self.store, self.db = ox.Store(), db
        self.source, self.why = {}, {}
        for f in sorted(p.name for p in Path(ontology).glob("*.ttl")):
            self.store.bulk_load(path=str(Path(ontology) / f), format=ox.RdfFormat.TURTLE, to_graph=G_ONT)
        quads = []
        for s, p, o, src in stated_facts(db, Path(ontology) / "mapping.yaml"):
            self.source.setdefault((s, p, o), src)
            quads.append(ox.Quad(s, p, o, G_STATED))
        self.store.extend(quads)
        self.rules = {}
        for r in Compiler(self.store).rules():
            assert r.id not in self.rules, r.id
            self.rules[r.id] = r
        self.off = set(off)
        assert self.off <= set(self.rules), self.off - set(self.rules)
        self.infer()

    def infer(self):
        """Apply every rule again and again until nothing new appears."""
        known = set(self.source)
        self.rounds = 0
        while True:
            fresh = {}
            for r in self.rules.values():
                if r.id in self.off:
                    continue
                q = f"{PREFIXES}CONSTRUCT {{ {r.s} {r.p} {r.o} }} WHERE {{ {r.where} }}"
                for t in self.store.query(q, default_graph=[G_STATED, G_INFERRED]):
                    k = (t.subject, t.predicate, t.object)
                    if k not in known and k not in fresh and not isinstance(t.subject, ox.Literal) and t.subject != t.object:
                        fresh[k] = r.id
            if not fresh:
                return
            self.rounds += 1
            known |= set(fresh)
            self.why.update(fresh)
            self.store.extend(ox.Quad(*k, G_INFERRED) for k in fresh)

    def query(self, text, facts_only=False, base=None):
        graphs = [G_STATED, G_INFERRED] + ([] if facts_only else [G_ONT])
        return self.store.query((f"BASE <{base}> " if base else "") + PREFIXES + text, default_graph=graphs)

    def rows(self, text):
        return [{v.value: r[v] for v in res.variables} for res in [self.query(text)] for r in res]
