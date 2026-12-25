"""The words and figures on the four pages (ui/src/story.json), checked against the records. No network, no cost."""
import json

import pytest

import evals.team_graph as tg
from evals.graph_answers import Portfolio
from evals.reference import Unknown
from evals.team_reference import WORLDS
from pipeline.graph import ROOT
from server import facts, runs

DB = ROOT / "worlds" / "ambiguity" / "company.sqlite"
PROBLEM, _, PAYOFF, VERDICT = json.loads((ROOT / "ui" / "src" / "story.json").read_text())
SEARCH = "INC-0225-10"  # the outage on page 1


@pytest.fixture(scope="module")
def worlds():
    return [WORLDS[t](DB) for t in ("Customer Promises", "Support Operations", "Product")]


def shown(i):
    return [a["n"] for a in PROBLEM["asks"][i]["answers"]]


def hit(w, incident):
    """Customers certainly affected, and accounts nobody can place."""
    yes, unsure = set(), set()
    for a in w.accounts:
        try:
            if w.is_customer(a) and w.affected(a, incident):
                yes.add(a)
        except Unknown:
            unsure.add(a)
    return yes, unsure


def test_page_1_customers():
    assert shown(0) == [sum(a["counts"][t] for a in facts.accounts()) for t in ("company", "account_management", "finance")]


def test_page_1_outage(worlds):
    shared, support, product = worlds
    k = facts.graph()
    sure = set()
    for a in filter(product.is_customer, product.accounts):
        try:
            if product.countable(a, SEARCH)[0] > 0:
                sure.add(a)
        except Unknown:
            pass
    a, b = hit(shared, SEARCH)[0], hit(support, SEARCH)[0]
    assert shown(1) == [len(a), len(b), len(sure)]
    assert set(tg.Shared(k).hit(SEARCH)) == a and set(tg.SupportOperations(k).hit(SEARCH)) == b
    day = shared.incidents[SEARCH]["started_at"][:10]
    assert sure == {r["x"].value for r in k.rows(f"""SELECT DISTINCT ?x {{ ?i mp:recordId '{SEARCH}' ; mp:impairs ?f ; mp:inRegion ?r . ?a a mp:Customer ; mp:recordId ?x ; mp:hasWorkspace ?w ; mp:benefitsFrom ?sub .
        ?w mp:homeRegion ?r . ?sub mp:forProduct/mp:includes ?f . {Portfolio.ACTIVE.format(day)} }}""")}


def test_page_1_major_incidents(worlds):
    lasted = "?i mp:startedAt ?b ; mp:endedAt ?e FILTER ((?e - ?b) >= 'PT60M'^^<http://www.w3.org/2001/XMLSchema#dayTimeDuration>)"
    for n, w, rule in zip(shown(2), worlds, ("?i a mp:CriticalOutage . " + lasted, "?i a mp:SupportMajorIncident")):
        major = set()
        for i in w.incidents:
            try:
                if w.is_major(i):
                    major.add(i)
            except Unknown:
                pass
        assert n == len(major) and major == {r["x"].value for r in facts.graph().rows(f"SELECT ?x {{ ?i mp:recordId ?x . {rule} }}")}


def test_page_3_totals(worlds):
    for incident, w in zip(("INC-0402-17", "INC-0714-36", "INC-0802-39"), PAYOFF["words"]):
        yes, unsure = hit(worlds[0], incident)
        assert (w["n"], w["undecided"]) == (len(yes), len(unsure)) and set(tg.Shared(facts.graph()).hit(incident)) == yes
        assert w["who"] in {worlds[0].accounts[a]["name"] for a in yes}


def test_page_4_scores():
    tests = {t["id"]: t["setups"] for t in runs.scores()["tests"]}
    for name, w in zip(("main-base", "main-scale", "main-ambiguity"), VERDICT["words"]):
        assert [(r["right"], r["cost"]) for r in w["rows"]] == [(f"{int(tests[name][s]['score'] * 100 + .5)}%", f"{tests[name][s]['usd'] * 100:.1f}¢") for s in "BED"]
    assert all(r["right"] == "?" for r in VERDICT["words"][3]["rows"])
