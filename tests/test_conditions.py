"""The three conditions: built from one source, equal across formats, with answers two routes agree on."""
import json
import sqlite3
from pathlib import Path

import pytest

from conditions import departments, teams
from conditions.build import EXTRA, WORLDS, build
from agent.tools import knowledge
from evals import team_questions
from evals.portfolio import rows
from evals.team_graph import solver


@pytest.mark.parametrize("name", EXTRA)
def test_the_built_files_match_their_source(name, tmp_path):
    build(name, tmp_path)
    text = lambda root: {str(p.relative_to(root)): p.read_text() for p in root.rglob("*") if p.is_file() and p.suffix != ".sqlite"}
    assert text(tmp_path / name) == text(WORLDS / name)
    for f in ("company.sqlite", "with-views.sqlite"):
        dump = lambda root: list(sqlite3.connect(f"file:{root / name / f}?mode=ro", uri=True).iterdump())
        assert dump(tmp_path) == dump(WORLDS)


def test_the_extra_rules_say_the_same_in_every_format():
    k, con = knowledge("scale"), sqlite3.connect(f"file:{WORLDS / 'scale' / 'with-views.sqlite'}?mode=ro", uri=True)
    book = "\n".join(p.read_text() for p in (WORLDS / "scale" / "handbook").glob("*.md"))
    onto, code = (WORLDS / "scale" / "ontology" / "extra.ttl").read_text(), (WORLDS / "scale" / "views.sql").read_text()
    rules = list(departments.specs())
    assert len(rules) == len({r["code"] for r in rules}) == 270
    for r in rules:
        assert r["prose"] in book and r["prose"].replace('"', '\\"') in onto and r["prose"] in code
        if r["name"]:
            assert {x["x"].value for x in k.rows(f"SELECT ?x {{ ?a a mp:{r['name']} ; mp:recordId ?x }}")} == {x[0] for x in con.execute(f"SELECT ref FROM {departments.snake(r['name'])}")}


def test_team_meanings_say_the_same_in_every_format():
    book = "\n".join(p.read_text() for p in (WORLDS / "ambiguity" / "handbook").glob("*.md"))
    onto, code = (WORLDS / "ambiguity" / "ontology" / "extra.ttl").read_text(), (WORLDS / "ambiguity" / "views.sql").read_text()
    for t in teams.T:
        assert all(t[3] in x and t[0] in x for x in (book, onto, code)), t[0]
    k, con = knowledge("ambiguity"), sqlite3.connect(f"file:{WORLDS / 'ambiguity' / 'with-views.sqlite'}?mode=ro", uri=True)
    for t in teams.T:
        if t[6]:
            if t[5].startswith("link: "):
                assert {(r["x"].value, r["y"].value) for r in k.rows(f"SELECT ?x ?y {{ ?a mp:{t[4]} ?b . ?a mp:recordId ?x . ?b mp:recordId ?y }}")} == set(con.execute(f"SELECT * FROM {t[6]}")), t[0]
                continue
            key = con.execute(f"SELECT * FROM {t[6]}").description[0][0]
            assert {x["x"].value for x in k.rows(f"SELECT ?x {{ ?a a mp:{t[4]} ; mp:recordId ?x }}")} == {str(x[0]) for x in con.execute(f"SELECT {key} FROM {t[6]}")}, t[0]


def test_the_shared_facts_are_untouched_by_the_extra_rules():
    count = lambda w: {c: len(knowledge(w).rows(f"SELECT ?x {{ ?x a mp:{c} }}")) for c in ("Customer", "CriticalOutage", "ProtectedWindow", "UsableSubscription", "SupportCase")}
    assert count("base") == count("scale") == count("ambiguity")


def test_two_routes_agree_on_every_team_answer():
    qs = json.loads(Path("evals/questions-ambiguity.json").read_text())
    assert json.loads(json.dumps(team_questions.build())) == qs
    params, check = {r[0]: r[7] for r in rows()}, solver()
    for q in qs:
        got = check(q["team"], q["family"], params[q["id"]])
        assert got == {k: q["answer"][k] for k in got}, q["id"]
    own = [q for q in qs if q["split"] == "test" and q["team"] != "Customer Promises"]
    assert len(own) == 12 and sum(not q["shared"] for q in own) >= 11 and all(len(q["answer"]["value"]) <= 100 for q in qs if q["kind"] == "ids")
