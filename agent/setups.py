"""Five setups that differ only in how the agent can learn the business rules."""
from functools import lru_cache

from agent.tools import CODE, ONTO, SQL, SUBMIT, WORLDS, CodeTools, Handbook, OntologyTools, book_for, run_sql

NAMES = {"A": "Database only", "B": "Handbook", "C": "Ontology as text", "D": "Ontology as tools", "E": "Database code"}
BASE = """You are an analyst at Marlpit, a company that sells shift-planning software to other businesses. Answer the question using the company's records.

- The records are a snapshot taken at the end of 30 November 2026. Treat that as now.
- Work the answer out from the records and the company's own rules. Don't guess.
- If the records or rules don't allow an answer, submit cannot_be_determined.
- If the question asks for a list, a count or a total and some items can't be determined, answer with the rest and put those IDs in left_out.
- Finish by calling submit_answer.

The company database (SQLite):

"""


def ontology_text(world):
    folder = WORLDS / world / "ontology"
    return "\n\n".join(f"=== ontology/{f} ===\n{(folder / f).read_text()}" for f in ("core.ttl", "rules.ttl", "extra.ttl", "mapping.yaml") if (folder / f).exists())


@lru_cache
def system(setup, world="base"):
    text = BASE + (WORLDS / world / "schema.sql").read_text()
    if setup == "C":
        text += ("\n\nThe company ontology defines how the business works and the policies it follows. The mapping file shows which table and column each "
                 "concept comes from. You can read it here, but only the database can be queried.\n\n" + ontology_text(world))
    return text


@lru_cache
def tools(setup, world="base"):
    return [SQL] + {"A": [], "B": book_for(world), "C": [], "D": ONTO, "E": CODE}[setup] + [SUBMIT]


@lru_cache
def knowledge_for(setup, world):
    """Loaded once and shared by every run, because nothing in it can be changed."""
    if setup == "D":
        o = OntologyTools(world=world)
        o.problems, o.index
        return o
    return Handbook(WORLDS / world / "handbook") if setup == "B" else CodeTools(world) if setup == "E" else None


class Toolbox:
    """Runs tool calls. One per run, over shared read-only data."""

    def __init__(self, setup, world="base"):
        self.allowed, k = {t["name"] for t in tools(setup, world)}, knowledge_for(setup, world)
        db = WORLDS / world / ("with-views.sqlite" if setup == "E" else "company.sqlite")
        self.calls = {"run_sql": lambda a: run_sql(a["query"], db), "search_handbook": lambda a: k.search(a["query"]), "read_handbook_page": lambda a: k.read(a["page"]),
                      "look_up_concept": lambda a: k.look_up(a["term"]), "query_graph": lambda a: k.query(a["sparql"]), "check_records": lambda a: k.check_records(a["ids"]),
                      "look_up_view": lambda a: k.look_up(a["term"])}

    def run(self, name, args):
        """Returns (text, failed)."""
        if name not in self.allowed:
            return f"No tool called {name}.", True
        try:
            return self.calls[name](args), False
        except Exception as e:  # the model sees the error and can correct its query
            return f"{type(e).__name__}: {e}", True
