"""Four setups that differ only in how the agent can learn the business rules."""
from functools import lru_cache

from agent.tools import BOOK, ONTO, SQL, SUBMIT, Handbook, OntologyTools, run_sql
from pipeline.graph import ROOT

NAMES = {"A": "Database only", "B": "Handbook", "C": "Ontology as text", "D": "Ontology as tools"}
BASE = """You are an analyst at Marlpit, a company that sells shift-planning software to other businesses. Answer the question using the company's records.

- The records are a snapshot taken at the end of 30 November 2026. Treat that as now.
- Work the answer out from the records and the company's own rules. Don't guess.
- If the records or rules don't allow an answer, submit cannot_be_determined.
- If the question asks for a list, a count or a total and some items can't be determined, answer with the rest and put those IDs in left_out.
- Finish by calling submit_answer.

The company database (SQLite):

"""


def ontology_text():
    return "\n\n".join(f"=== ontology/{f} ===\n{(ROOT / 'ontology' / f).read_text()}" for f in ("core.ttl", "rules.ttl", "mapping.yaml"))


@lru_cache
def system(setup):
    text = BASE + (ROOT / "data" / "schema.sql").read_text()
    if setup == "C":
        text += ("\n\nThe company ontology defines how the business works and the policies it follows. The mapping file shows which table and column each "
                 "concept comes from. You can read it here, but only the database can be queried.\n\n" + ontology_text())
    return text


def tools(setup):
    return [SQL] + {"A": [], "B": BOOK, "C": [], "D": ONTO}[setup] + [SUBMIT]


class Toolbox:
    """Runs tool calls. One per run, over shared read-only data."""
    _book = _onto = None

    def __init__(self, setup):
        self.allowed = {t["name"] for t in tools(setup)}
        cls = type(self)
        if setup == "B" and not cls._book:
            cls._book = Handbook()
        if setup == "D" and not cls._onto:
            cls._onto = OntologyTools()
            cls._onto.problems, cls._onto.terms

    def run(self, name, args):
        """Returns (text, failed)."""
        if name not in self.allowed:
            return f"No tool called {name}.", True
        try:
            return {"run_sql": lambda: run_sql(args["query"]), "search_handbook": lambda: self._book.search(args["query"]),
                    "read_handbook_page": lambda: self._book.read(args["page"]), "look_up_concept": lambda: self._onto.look_up(args["term"]),
                    "query_graph": lambda: self._onto.query(args["sparql"]), "check_records": lambda: self._onto.check_records(args["ids"])}[name](), False
        except Exception as e:  # the model sees the error and can correct its query
            return f"{type(e).__name__}: {e}", True
