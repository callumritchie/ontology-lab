"""The tools each setup can use. All read-only except submit_answer, which ends the run."""
import math
import multiprocessing
import re
import sqlite3
import threading
from collections import Counter
from functools import cached_property

import pyoxigraph as ox

from pipeline.graph import A, G_INFERRED, G_ONT, G_STATED, LABEL, ONT, OWL, RDFS, REC, ROOT, Knowledge, mp, short

MAX_ROWS = 200
WORLDS = ROOT / "worlds"
SKOS = "http://www.w3.org/2004/02/skos/core#"


def table(cols, rows, more):
    out = [" | ".join(cols)] + [" | ".join("" if v is None else str(v) for v in r) for r in rows]
    if not rows:
        return "No rows."
    return "\n".join(out) + (f"\n(only the first {MAX_ROWS} rows are shown)" if more else f"\n({len(rows)} rows)")


def run_sql(query, db=ROOT / "data" / "marlpit.sqlite"):
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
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
    def __init__(self, folder=ROOT / "data" / "handbook"):
        self.pages = {p.stem: p.read_text() for p in sorted(folder.glob("*.md"))}
        self.parts = []
        for name, text in self.pages.items():
            for x in (x.strip() for x in re.split(r"\n\n+", text)):
                if not x or x.startswith("# "):
                    continue
                if x[0] in "-|":  # a list or table belongs with the paragraph that introduces it
                    self.parts[-1] = (name, self.parts[-1][1] + "\n\n" + x)
                else:
                    self.parts.append((name, x))
        title = lambda page: self.pages[page].splitlines()[0].strip("# ")
        # words in the page title or in bold count three times, as names do in the other two searches
        self.words = [Counter(self._words(x) + 2 * self._words(" ".join(re.findall(r"\*\*(.+?)\*\*", x))) + 3 * self._words(title(p))) for p, x in self.parts]
        self.df = Counter(w for c in self.words for w in c)
        self.avg = sum(sum(c.values()) for c in self.words) / len(self.words)

    @staticmethod
    def _words(t):
        return [re.sub(r"(ies)$", "y", w) if w.endswith("ies") else w.rstrip("s") for w in re.findall(r"[a-z0-9_\-]+", t.lower())]

    def search(self, query, n=5):
        q, scored = set(self._words(query)), []
        for (page, text), c in zip(self.parts, self.words):
            size = sum(c.values())
            s = sum(math.log(1 + (len(self.parts) - self.df[w] + .5) / (self.df[w] + .5)) * c[w] * 2.2 / (c[w] + 1.2 * (.5 + .5 * size / self.avg)) for w in q if w in c)
            if s:
                scored.append((s, page, text))
        scored.sort(key=lambda x: -x[0])
        return "\n\n".join(f"[page {p}]\n{t}" for _, p, t in scored[:n]) or "Nothing found. Try other words."

    def read(self, page):
        key = page.removesuffix(".md")
        return self.pages.get(key) or f"No such page. Pages: {', '.join(self.pages)}"


# ---------------------------------------------------------------- ontology

def show(term):
    """Records as <account/AC-1001>, which works when pasted back into a query. Everything else in its short form."""
    return f"<{short(term)}>" if isinstance(term, ox.NamedNode) and term.value.startswith(REC) else short(term)


def run_query(k, sparql):
    res = k.query(sparql, base=REC)
    if isinstance(res, ox.QueryBoolean):
        return str(bool(res)).lower()
    if isinstance(res, ox.QueryTriples):
        raise ValueError("Use SELECT or ASK.")
    cols, rows = [v.value for v in res.variables], []
    for r in res:
        if len(rows) == MAX_ROWS:
            return table(cols, rows, True)
        rows.append([None if v is None else show(v) for v in r])
    return table(cols, rows, False)


def knowledge(world):
    return Knowledge(WORLDS / world / "company.sqlite", ontology=WORLDS / world / "ontology")


def _serve(pipe, world):
    k = knowledge(world)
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

    def __init__(self, world="base"):
        self.lock, self.proc, self.world = threading.Lock(), None, world

    def ask(self, sparql):
        with self.lock:
            if not (self.proc and self.proc.is_alive()):
                ctx = multiprocessing.get_context("spawn")
                self.pipe, far = ctx.Pipe()
                self.proc = ctx.Process(target=_serve, args=(far, self.world), daemon=True)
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


def words(text):
    """Lower-case words, with names such as liveCustomer and live_customers split up."""
    return Handbook._words(re.sub(r"(?<=[a-z])(?=[A-Z])", " ", text).replace("_", " "))


def rank(index, names, term):
    """Best matches first. Both the ontology and the database code are searched with this.
    index: {item: word counts}, names: {item: what it may be called}. An exact name always comes first."""
    t = term.strip().removeprefix("mp:")
    df = Counter(w for c in index.values() for w in c)
    avg, hits = sum(sum(c.values()) for c in index.values()) / len(index), []
    for item, c in index.items():
        size = sum(c.values())
        s = sum(math.log(1 + (len(index) - df[w] + .5) / (df[w] + .5)) * c[w] * 2.2 / (c[w] + 1.2 * (.5 + .5 * size / avg)) for w in set(words(t)) if w in c)
        if s:
            hits.append((-s - (50 if t.lower() in [n.lower() for n in names[item]] else 0), str(item), item))
    return [i for _, _, i in sorted(hits, key=lambda h: h[:2])]


def weigh(names, text):
    """Each word in a name counts three times as much as one in the definition."""
    c = Counter(w for n in names for w in set(words(n)) for _ in range(3))
    c.update(words(text))
    return c


class OntologyTools:
    def __init__(self, k=None, world="base"):
        self.k, self.world, self.mine = k or knowledge(world), world, threading.local()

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
        return {n: weigh(names + [short(n)[3:]], " ".join(x.value for p in (SKOS + "definition", RDFS + "comment") for x in self._ont(n, p))) for n, names in self.terms.items()}

    def find(self, term):
        return rank(self.index, {n: names + [short(n)[3:]] for n, names in self.terms.items()}, term)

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
                lines.append(f"Example: {show(ex.subject)} {name} {show(ex.object)}")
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
        if not hasattr(self.mine, "worker"):  # one process per runner thread, so no run waits for another
            self.mine.worker = QueryWorker(self.world)
        return self.mine.worker.ask(sparql)

    def check_records(self, ids):
        if not ids:
            return "\n".join(sorted({f"{p['record'].split('/')[-1]}: {p['rule']}. {p['message']}" for p in self.problems}))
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
            bad = {(near[p["record"]], p["rule"], p["message"] + (f" Record: {p['value']}." if p["rule"] == "OneMasterAtATime" else "")) for p in self.problems if p["record"] in near}
            out += [f"{n}: {r}. {m}" for n, r, m in sorted(bad)] or [f"{i}: no problems found"]
        return "\n".join(out)


# ---------------------------------------------------------------- database code

class CodeTools:
    """The rules as documented SQL views, with the same kind of search the ontology has."""

    def __init__(self, world="base"):
        self.db, self.items = WORLDS / world / "with-views.sqlite", {}
        con = sqlite3.connect(f"file:{self.db}?mode=ro", uri=True)
        for block in re.split(r"\n(?=-- (?:name|guide): )", (WORLDS / world / "views.sql").read_text()):
            notes = dict(re.findall(r"^-- (\w+): (.*)$", block, re.M))
            kind = "name" if "name" in notes else "guide"
            code = "\n".join(l for l in block.splitlines() if not l.startswith("--"))
            self.items[notes[kind]] = dict(notes, kind=kind, code=code, also=[x.strip() for x in notes.get("also", "").split(",") if x.strip()],
                                           columns=[r[1] for r in con.execute(f"PRAGMA table_info({notes[kind]})")] if kind == "name" else [])
        con.close()
        views = {n for n, i in self.items.items() if i["kind"] == "name"}
        for n, i in self.items.items():
            i["made_from"] = sorted(v for v in views if v != n and re.search(rf"\b{v}\b", i["code"]))
        self.names = {n: [n, n.replace("_", " ")] + i["also"] for n, i in self.items.items()}
        self.index = {n: weigh([n] + i["also"], i["about"]) for n, i in self.items.items()}

    def _coded(self, names):
        return ", ".join(f"{n} ({self.items[n]['policy']})" for n in sorted(names))

    def card(self, n):
        i = self.items[n]
        lines = [f"## {'View ' if i['kind'] == 'name' else 'Guide: '}{n}"]
        if i["also"]:
            lines.append("Also called: " + ", ".join(i["also"]))
        lines += [i["about"], "Policy: " + i["policy"]]
        if i["columns"]:
            lines.append("Columns: " + ", ".join(i["columns"]))
        if later := [v for v, x in self.items.items() if n in x["made_from"]]:
            lines.append("Leads to: " + self._coded(later))
        if i["made_from"]:
            lines.append("Worked out from: " + self._coded(i["made_from"]))
        if i.get("uses"):
            lines.append("Uses: " + i["uses"])
        if by := [g for g, x in self.items.items() if n in [u.strip() for u in x.get("uses", "").split(",")]]:
            lines.append("Used by guides: " + ", ".join(by))
        return "\n".join(lines)

    def look_up(self, term):
        hits = rank(self.index, self.names, term)
        if not hits:
            return "Nothing matches. Try other words."
        rest = hits[5:14]
        return "\n\n".join(map(self.card, hits[:5])) + (f"\n\nOther matches: {', '.join(rest)}" if rest else "")


# ---------------------------------------------------------------- definitions sent to the model

def spec(name, description, **props):
    return dict(name=name, description=description, input_schema=dict(type="object", properties=props, required=list(props), additionalProperties=False))


STR = lambda d: dict(type="string", description=d)
OPT = lambda t, d: dict(anyOf=[dict(type=t), dict(type="null")], description=d)
SQL = spec("run_sql", f"Run one read-only SQLite query on the company database. Returns up to {MAX_ROWS} rows.", query=STR("A single SELECT statement"))
SUBMIT = dict(spec(
    "submit_answer", "Submit the final answer. This ends the task, so call it once, on its own, when you are sure.",
    status=dict(type="string", enum=["answered", "cannot_be_determined"], description="cannot_be_determined when the records or rules don't allow an answer"),
    ids=dict(type="array", items=dict(type="string"), description="For questions that ask for IDs, keys or references. Otherwise empty. If the question itself asks which ones can't be determined, they go here, not in left_out."),
    number=OPT("number", "For counts, amounts and percentages. Otherwise null."),
    date=OPT("string", "For dates, as YYYY-MM-DD. Otherwise null."),
    text=OPT("string", "For questions that ask for a code or a named choice. Otherwise null."),
    left_out=dict(type="array", items=dict(type="string"), description="IDs left out of the answer because they can't be determined. Usually empty."),
    explanation=STR("Two or three sentences on how you got the answer and which rules mattered.")), strict=True)
BOOK = [spec("search_handbook", "Search the company handbook, which explains how the business works and the policies it follows. Returns the five best passages.", query=STR("What to look for")),
        spec("read_handbook_page", "Read one whole handbook page.", page=STR("The page name"))]
CODE = [spec("look_up_view", "Look up a business term, database view or guide in the company's documented database code, which defines how the business works and the policies it follows. Understands synonyms. Returns the five best matches with definitions, columns, how each view connects to others, and which guides use it. Query the views with run_sql, like any table. The view record_problems lists records that are missing something or contradict each other.", term=STR("A word or phrase, or an exact view name such as customers"))]


def book_for(world):
    pages = [p.stem for p in sorted((WORLDS / world / "handbook").glob("*.md"))]
    return [BOOK[0], spec("read_handbook_page", "Read one whole handbook page.", page=dict(type="string", enum=pages))]

ONTO = [spec("look_up_concept", "Look up a business term, property or procedure in the company ontology, which defines how the business works and the policies it follows. Understands synonyms. Returns the five best matches with definitions, how the concept connects to others, and which procedures use it.", term=STR("A word or phrase, or an exact name such as mp:Customer")),
        spec("query_graph", f"Run a SPARQL SELECT or ASK over the company knowledge graph: all company records plus the facts the ontology infers from them. Prefixes mp:, rdf:, rdfs:, xsd: and skos: are already declared. Records are written like <account/AC-1001>, and carry mp:recordId and usually rdfs:label. Returns up to {MAX_ROWS} rows.", sparql=STR("The query")),
        spec("check_records", "Check records against the ontology's rules. Reports anything missing or contradictory in them, or directly attached to them. With an empty list it reports every faulty record in the company.", ids=dict(type="array", items=dict(type="string"), description="Record IDs such as AC-1001 or INC-0108-01, or an empty list for everything"))]
