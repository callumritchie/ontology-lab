"""The tools each setup can use. All read-only except submit_answer, which ends the run."""
import math
import multiprocessing
import re
import sqlite3
import threading
from collections import Counter
from functools import cached_property

import pyoxigraph as ox

from pipeline.graph import A, G_INFERRED, G_ONT, G_STATED, LABEL, ONT, OWL, RDFS, ROOT, Knowledge, mp, rec, short

MAX_ROWS = 200
SKOS = "http://www.w3.org/2004/02/skos/core#"


def table(cols, rows, more):
    out = [" | ".join(cols)] + [" | ".join("" if v is None else str(v) for v in r) for r in rows]
    if not rows:
        return "No rows."
    return "\n".join(out) + (f"\n(only the first {MAX_ROWS} rows are shown)" if more else f"\n({len(rows)} rows)")


def run_sql(query):
    con = sqlite3.connect(f"file:{ROOT / 'data' / 'marlpit.sqlite'}?mode=ro", uri=True)
    timer = threading.Timer(10, con.interrupt)
    timer.start()
    try:
        cur = con.execute(query)
        rows = cur.fetchmany(MAX_ROWS + 1)
        return table([c[0] for c in cur.description or []], rows[:MAX_ROWS], len(rows) > MAX_ROWS)
    finally:
        timer.cancel()
        con.close()


# ---------------------------------------------------------------- handbook

class Handbook:
    def __init__(self):
        self.pages = {p.stem: p.read_text() for p in sorted((ROOT / "data" / "handbook").glob("*.md"))}
        self.parts = []
        for name, text in self.pages.items():
            for x in (x.strip() for x in re.split(r"\n\n+", text)):
                if not x or x.startswith("# "):
                    continue
                if x[0] in "-|":  # a list or table belongs with the paragraph that introduces it
                    self.parts[-1] = (name, self.parts[-1][1] + "\n\n" + x)
                else:
                    self.parts.append((name, x))
        self.words = [Counter(self._words(x)) for _, x in self.parts]
        self.df = Counter(w for c in self.words for w in c)
        self.avg = sum(sum(c.values()) for c in self.words) / len(self.words)

    @staticmethod
    def _words(t):
        return [re.sub(r"(ies)$", "y", w) if w.endswith("ies") else w.rstrip("s") for w in re.findall(r"[a-z0-9_\-]+", t.lower())]

    def search(self, query, n=5):
        q, scored = set(self._words(query)), []
        for (page, text), c in zip(self.parts, self.words):
            size = sum(c.values())
            s = sum(math.log(1 + (len(self.parts) - self.df[w] + .5) / (self.df[w] + .5)) * c[w] * 2.2 / (c[w] + 1.2 * (.25 + .75 * size / self.avg)) for w in q if w in c)
            if s:
                scored.append((s, page, text))
        scored.sort(key=lambda x: -x[0])
        return "\n\n".join(f"[page {p}]\n{t}" for _, p, t in scored[:n]) or "Nothing found. Try other words."

    def read(self, page):
        key = page.removesuffix(".md")
        return self.pages.get(key) or f"No such page. Pages: {', '.join(self.pages)}"


# ---------------------------------------------------------------- ontology

def run_query(k, sparql):
    res = k.query(sparql)
    if isinstance(res, ox.QueryBoolean):
        return str(bool(res)).lower()
    if isinstance(res, ox.QueryTriples):
        raise ValueError("Use SELECT or ASK.")
    cols, rows = [v.value for v in res.variables], []
    for r in res:
        if len(rows) == MAX_ROWS:
            return table(cols, rows, True)
        rows.append([None if v is None else short(v) for v in r])
    return table(cols, rows, False)


def _serve(pipe):
    k = Knowledge()
    pipe.send("ready")
    while True:
        try:
            pipe.send((True, run_query(k, pipe.recv())))
        except EOFError:
            return
        except Exception as e:
            pipe.send((False, f"{type(e).__name__}: {e}"))


class QueryWorker:
    """Runs graph queries in a separate process, so a runaway query can be stopped without hanging everything else."""
    LIMIT = 15

    def __init__(self):
        self.lock, self.proc = threading.Lock(), None

    def ask(self, sparql):
        with self.lock:
            if not (self.proc and self.proc.is_alive()):
                ctx = multiprocessing.get_context("spawn")
                self.pipe, far = ctx.Pipe()
                self.proc = ctx.Process(target=_serve, args=(far,), daemon=True)
                self.proc.start()
                far.close()
                self.pipe.recv()
            self.pipe.send(sparql)
            if not self.pipe.poll(self.LIMIT):
                self.proc.kill()
                self.proc.join()
                raise TimeoutError(f"The query took longer than {self.LIMIT} seconds. Make it more specific.")
            ok, text = self.pipe.recv()
        if not ok:
            raise ValueError(text)
        return text


_worker = QueryWorker()


class OntologyTools:
    def __init__(self, k=None):
        self.k = k or Knowledge()

    def _ont(self, s, p):
        return [q.object for q in self.k.store.quads_for_pattern(s, ox.NamedNode(p), None, G_ONT)]

    @cached_property
    def terms(self):
        out = {}
        for q in self.k.store.quads_for_pattern(None, LABEL, None, G_ONT):
            if isinstance(q.subject, ox.NamedNode) and self._ont(q.subject, A.value) and short(self._ont(q.subject, A.value)[0]) != "sh:NodeShape":
                names = [q.object.value] + [x.value for x in self._ont(q.subject, SKOS + "altLabel")]
                out[q.subject] = names
        return out

    @cached_property
    def leads_to(self):
        """term -> terms the ontology derives from it, read from the axioms themselves."""
        out = {}
        for r in self.k.rules.values():
            if r.kind in ("domain", "range"):
                continue
            made = r.o if r.p in (f"<{A.value}>", "rdf:type") else r.p
            made = "mp:" + re.split(r"[#:]", made.strip("<>"))[-1]
            for used in set(re.findall(r"(?:ontology#|mp:)(\w+)", r.where)):
                if "mp:" + used != made:
                    out.setdefault("mp:" + used, set()).add(made)
        return out

    def _coded(self, names):
        pol = lambda n: ", ".join(sorted(x.value for x in self._ont(mp(n[3:]), ONT + "policy")))
        return ", ".join(f"{n} ({pol(n)})" if pol(n) else n for n in sorted(names))

    @cached_property
    def problems(self):
        from pipeline.validate import check
        return check(self.k)

    @cached_property
    def index(self):
        """Each concept's words. Its names count three times as much as its definition."""
        split = lambda t: Handbook._words(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t))
        out = {}
        for node, names in self.terms.items():
            c = Counter(w for n in names + [short(node)[3:]] for w in set(split(n)) for _ in range(3))
            c.update(w for p in (SKOS + "definition", RDFS + "comment") for x in self._ont(node, p) for w in split(x.value))
            out[node] = c
        return out

    def find(self, term):
        t = term.strip().removeprefix("mp:")
        words = set(Handbook._words(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", t)))
        df = Counter(w for c in self.index.values() for w in c)
        avg = sum(sum(c.values()) for c in self.index.values()) / len(self.index)
        hits = []
        for node, c in self.index.items():
            size, names = sum(c.values()), [n.lower() for n in self.terms[node]] + [short(node)[3:].lower()]
            s = sum(math.log(1 + (len(self.index) - df[w] + .5) / (df[w] + .5)) * c[w] * 2.2 / (c[w] + 1.2 * (.5 + .5 * size / avg)) for w in words if w in c)
            if s:
                hits.append((-s - (50 if t.lower() in names else 0), short(node), node))
        return [n for _, _, n in sorted(hits, key=lambda h: h[:2])]

    def card(self, n):
        st = self.k.store
        name = short(n)
        lines = [f"## {name}: {self.terms[n][0]}"]
        if also := self.terms[n][1:]:
            lines.append("Also called: " + ", ".join(also))
        for p in (SKOS + "definition", RDFS + "comment"):
            lines += [x.value for x in self._ont(n, p)]
        kinds = {short(x) for x in self._ont(n, A.value)}
        if pol := self._ont(n, ONT + "policy"):
            lines.append("Policy: " + ", ".join(sorted(x.value for x in pol)))
        g = lambda p, o: sorted({short(q.subject) for q in st.quads_for_pattern(None, ox.NamedNode(p), o, G_ONT) if isinstance(q.subject, ox.NamedNode)})
        if "owl:Class" in kinds:
            if up := [short(x) for x in self._ont(n, RDFS + "subClassOf")]:
                lines.append("Is a kind of: " + ", ".join(up))
            if down := g(RDFS + "subClassOf", n):
                lines.append("Kinds of it: " + ", ".join(down))
            lines.append("Properties from it: " + (", ".join(g(RDFS + "domain", n)) or "none declared"))
            if r := g(RDFS + "range", n):
                lines.append("Properties pointing to it: " + self._coded(r))
            c = sum(1 for gr in (G_STATED, G_INFERRED) for _ in st.quads_for_pattern(None, A, n, gr))
            lines.append(f"Records: {c}")
            if inst := [q.subject for q in st.quads_for_pattern(None, A, n, G_ONT)]:
                for i in inst:
                    facts = "; ".join(f"{short(q.predicate)} {short(q.object)}" for q in st.quads_for_pattern(i, None, None, G_ONT) if q.predicate != A and q.predicate.value.startswith(ONT) and short(q.predicate) not in ("mp:policy", "mp:uses"))
                    lines.append(f"  {short(i)}" + (f": {facts}" if facts else ""))
        elif kinds & {"owl:ObjectProperty", "owl:DatatypeProperty"}:
            d, r = ([short(x) for x in self._ont(n, RDFS + p)] for p in ("domain", "range"))
            lines.append(f"Links: {', '.join(d) or 'any'} -> {', '.join(r) or 'value'}")
            if "owl:TransitiveProperty" in kinds:
                lines.append("Already followed to any depth, so don't chain it yourself.")
            if inv := [short(x) for x in self._ont(n, OWL + "inverseOf")] + g(OWL + "inverseOf", n):
                lines.append("Reverse: " + ", ".join(inv))
            ex = next((q for gr in (G_STATED, G_INFERRED) for q in st.quads_for_pattern(None, n, None, gr)), None)
            if ex:
                lines.append(f"Example: {short(ex.subject)} {name} {short(ex.object)}")
        else:
            lines += [f"{short(q.predicate)}: {short(q.object)}" for q in st.quads_for_pattern(n, None, None, G_ONT)
                      if q.predicate.value.startswith(ONT) and short(q.predicate) not in ("mp:policy", "mp:uses")]
            if refs := g(ONT + "forClass", n):
                for i in refs:
                    lines.append(f"  {i}: " + "; ".join(sorted(f"{short(q.predicate)} {short(q.object)}" for q in st.quads_for_pattern(mp(i[3:]), None, None, G_ONT) if q.predicate.value.startswith(ONT) and short(q.predicate) != "mp:forClass")))
        if name in self.leads_to:
            lines.append("Leads to: " + self._coded(self.leads_to[name]))
        if made_from := {a for a, bs in self.leads_to.items() if name in bs}:
            lines.append("Worked out from: " + self._coded(made_from))
        if used := self._ont(n, ONT + "uses"):
            lines.append("Uses: " + ", ".join(sorted(short(x) for x in used)))
        if by := g(ONT + "uses", n):
            lines.append("Used by procedures: " + ", ".join(by))
        return "\n".join(lines)

    def look_up(self, term):
        hits = self.find(term)
        if not hits:
            return "No concept matches. Areas: " + ", ".join(sorted({q.object.value for q in self.k.store.quads_for_pattern(None, mp("area"), None, G_ONT)}))
        rest = hits[5:14]
        return "\n\n".join(self.card(h) for h in hits[:5]) + (f"\n\nOther matches: {', '.join(short(r) for r in rest)}" if rest else "")

    def query(self, sparql):
        return _worker.ask(sparql)

    def check_records(self, ids):
        out = []
        for i in ids:
            subj = {q.subject for q in self.k.store.quads_for_pattern(None, mp("recordId"), None, G_STATED) if q.object.value == i}
            if not subj:
                out.append(f"{i}: no such record")
                continue
            near = {short(s): i for s in subj}
            for s in subj:  # and what hangs directly off it
                for gr in (G_STATED, G_INFERRED):
                    for q in self.k.store.quads_for_pattern(s, None, None, gr):
                        if isinstance(q.object, ox.NamedNode) and q.predicate.value in (ONT + "partyTo", ONT + "coverCandidate", ONT + "hasWorkspace", ONT + "holds", ONT + "ownedBy", ONT + "amends"):
                            near.setdefault(short(q.object), f"{short(q.object)} ({short(q.predicate)})")
            bad = {(near[p["record"]], p["rule"], p["message"]) for p in self.problems if p["record"] in near}
            out += [f"{n}: {r}. {m}" for n, r, m in sorted(bad)] or [f"{i}: no problems found"]
        return "\n".join(out)


# ---------------------------------------------------------------- definitions sent to the model

def spec(name, description, **props):
    return dict(name=name, description=description, input_schema=dict(type="object", properties=props, required=list(props), additionalProperties=False))


STR = lambda d: dict(type="string", description=d)
OPT = lambda t, d: dict(anyOf=[dict(type=t), dict(type="null")], description=d)
SQL = spec("run_sql", f"Run one read-only SQLite query on the company database. Returns up to {MAX_ROWS} rows.", query=STR("A single SELECT statement"))
SUBMIT = dict(spec(
    "submit_answer", "Submit the final answer. This ends the task, so call it once, on its own, when you are sure.",
    status=dict(type="string", enum=["answered", "cannot_be_determined"], description="cannot_be_determined when the records or rules don't allow an answer"),
    ids=dict(type="array", items=dict(type="string"), description="For questions that ask for IDs, keys or references. Otherwise empty."),
    number=OPT("number", "For counts, amounts and percentages. Otherwise null."),
    date=OPT("string", "For dates, as YYYY-MM-DD. Otherwise null."),
    text=OPT("string", "For questions that ask for a code or a named choice. Otherwise null."),
    left_out=dict(type="array", items=dict(type="string"), description="IDs left out of the answer because they can't be determined. Usually empty."),
    explanation=STR("Two or three sentences on how you got the answer and which rules mattered.")), strict=True)
BOOK = [spec("search_handbook", "Search the company handbook, which explains how the business works and the policies it follows. Returns the five best passages.", query=STR("What to look for")),
        spec("read_handbook_page", "Read one whole handbook page.", page=dict(type="string", enum=[p.stem for p in sorted((ROOT / "data" / "handbook").glob("*.md"))]))]
ONTO = [spec("look_up_concept", "Look up a business term, property or procedure in the company ontology, which defines how the business works and the policies it follows. Understands synonyms. Returns the five best matches with definitions, how the concept connects to others, and which procedures use it.", term=STR("A word or phrase, or an exact name such as mp:Customer")),
        spec("query_graph", f"Run a SPARQL SELECT or ASK over the company knowledge graph: all company records plus the facts the ontology infers from them. Prefixes mp:, rdf:, rdfs:, xsd: and skos: are already declared. Records carry mp:recordId and usually rdfs:label. Returns up to {MAX_ROWS} rows.", sparql=STR("The query")),
        spec("check_records", "Check records against the ontology's rules. Reports anything missing or contradictory in them, or directly attached to them, that would stop a question being answered.", ids=dict(type="array", items=dict(type="string"), description="Record IDs such as AC-1001 or INC-0108-01"))]
