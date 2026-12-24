"""What the app shows, checked against the independent Python answers and the saved results. No network, no cost."""
import json
import time
from pathlib import Path

import pytest

from agent.pricing import Ledger
from agent.tools import WORLDS
from evals import team_reference
from evals.reference import World
from evals.run import RUNS, results
from server import facts, runs
from server.ask import Busy, Desk

DB = WORLDS / "ambiguity" / "company.sqlite"


def test_each_teams_customers_match_the_reference():
    for team, world in (("company", World), ("account_management", team_reference.AccountManagement), ("finance", team_reference.Finance)):
        assert {a["id"] for a in facts.accounts() if a["counts"][team]} == set(world(DB).customers())
    assert len(facts.accounts()) == 154


def test_the_outage_matches_the_reference():
    w, o = World(DB), facts.outage()
    assert {i for i, _ in o["customers"]} == w.affected_customers(facts.OUTAGE)
    assert set(o["features"]) == w.impaired(facts.OUTAGE) and set(o["services"]) == w.down_with("sv-files")


def test_switching_a_rule_off_loses_the_right_customers():
    """The reference is broken in the same way, by hand, and must lose the same people."""
    no_chain, no_plans = World(DB), World(DB)
    no_chain.needed_by.clear()
    for s in no_plans.skus.values():
        s["builds_on"] = None
    for off, w, n in ((facts.CHAIN, no_chain, 34), (facts.PLANS, no_plans, 27), ("", World(DB), 38)):
        got = {i for i, _ in facts.outage(off)["customers"]}
        assert got == w.affected_customers(facts.OUTAGE) and len(got) == n


def test_every_reason_is_true_and_breaks_when_its_rule_goes():
    w, on = World(DB), facts.outage()
    names = {i: n for i, n in on["customers"]}
    for off in (facts.CHAIN, facts.PLANS):
        lost = names.keys() - {i for i, _ in facts.outage(off)["customers"]}
        assert lost and all(any(s["rule"] == off for s in facts.reasons(off)[i]) for i in lost)
        kept = names.keys() - lost
        assert not [i for i in kept if any(s["rule"] == off for s in facts.reasons(off)[i])]  # anyone still found is explained without the missing rule
    for i, steps in facts.reasons().items():
        pays = steps[-2]["text"].split(" pays for it")[0]
        payer = next(a for a, r in w.accounts.items() if r["name"] == pays)
        assert payer in list(w.chain(i)) and w.own_active(payer, __import__("datetime").date(2026, 8, 2))


def test_every_term_opens_with_its_lines_and_links_that_exist():
    t = facts.terms()
    ids = {x["id"] for x in t.index}
    assert t.size == dict(types=62, links=85) and {"Customer", "FinanceCustomer", "Assured"} <= ids
    text = "".join((facts.WORLD / "ontology" / f).read_text() for f in ("core.ttl", "extra.ttl", "rules.ttl"))
    for i in ids:
        one = t.one(i)
        assert one["lines"], i
        assert all(b["text"] in text for b in one["lines"])
        assert {x["id"] for x in one["before"] + one["after"]} <= ids
    assert "SPARQLRule" in " ".join(b["text"] for b in t.one("FinanceCustomer")["lines"])


def test_scores_are_the_saved_ones_and_every_mark_opens_its_run():
    got, saved = runs.scores(), json.loads((RUNS / "summary.json").read_text())
    for t, s in zip(got["tests"], saved):
        assert t["id"] == s["name"] and all(v["score"] == s["setups"][k]["score"] for k, v in t["setups"].items())
    assert all(50 < v["seconds"] < 150 for t in got["tests"] for v in t["setups"].values())  # not thrown off by runs that slept
    marks = [m for f in got["grid"] for ms in f["setups"].values() for m in ms]
    assert len(marks) == len({m["id"] for m in marks}) == 324 == sum(len(results(t)) for t in runs.TESTS)
    for m in marks:
        test, qid, setup, rep = m["id"].split("/")
        r = runs.recording(test, qid, setup, int(rep))
        assert r["right"] == m["right"] and r["steps"] and r["setup"] == setup
    assert got["clear"] == []  # the page says nothing clearly won
    assert runs.recording("main-base", "../../ledger", "B", 1) is None


def test_the_stories_show_what_the_agents_really_answered():
    for s in runs.stories():
        assert len(s["columns"]) == 3
        for k in "BED":
            a = runs.recording(s["test"], s["qid"], k, s["rep"])["answer"]
            shown = float(s["cells"][k][2].replace(",", "").lstrip("£"))
            assert shown == (a["number"] if a["number"] is not None else len(a["ids"])), (s["qid"], k)
            assert ("Asked twice" in s["meta"]) == bool(s["again"][k]) and all(x["right"] == s["runs"][k]["right"] for x in s["again"][k])


# ---------------------------------------------------------------- live questions, with a stand-in for the agent

def fake(usd=0.01, wait=0.0, boom=""):
    def runner(question, setup, ledger, tag, on_step, model, world):
        if setup == boom:
            raise RuntimeError("no")
        held = ledger.reserve(1000, model)
        time.sleep(wait)
        on_step(dict(kind="text", text="looking"))
        ledger.settle(held, dict(usd=usd))
        return dict(status="submitted", answer=dict(number=1), usd=usd, usd_unknown=0.0, seconds=1.0)
    return runner


def desk(tmp_path, **kw):
    return Desk(Ledger(tmp_path / "l.jsonl", 1.0), fake(**kw), tmp_path / "live", tmp_path / ".lock")


def finish(d, i):
    for _ in range(200):
        if d.look(i)["done"] and not d.gate.locked():
            return d.look(i)
        time.sleep(0.01)
    raise AssertionError("never finished")


def test_a_live_question_asks_all_three_and_is_saved(tmp_path):
    d = desk(tmp_path)
    i = d.ask("How many customers?")
    job = finish(d, i)
    assert [a["status"] for a in job["agents"].values()] == ["submitted"] * 3 and d.left() == pytest.approx(0.97)
    d.jobs.clear()
    assert d.look(i)["done"] and d.look("../l") is None


def test_one_question_at_a_time_and_one_agent_failing_spares_the_rest(tmp_path):
    d = desk(tmp_path, wait=0.1, boom="E")
    i = d.ask("How many customers?")
    with pytest.raises(Busy):
        d.ask("And again?")
    job = finish(d, i)
    assert [a["status"] for a in job["agents"].values()] == ["submitted", "error", "submitted"]
    finish(d, d.ask("Now it is free?"))


def test_an_agent_stops_at_its_own_limit(tmp_path):
    from agent.pricing import HAIKU, OverBudget
    from server.ask import Purse
    p = Purse(Ledger(tmp_path / "l.jsonl", 25.0), limit=0.05)
    p.settle(p.reserve(1000, HAIKU), dict(usd=0.03))
    with pytest.raises(OverBudget):
        p.reserve(1000, HAIKU)
    assert p.ledger.held == pytest.approx(0)


def test_closing_the_app_starts_no_more_paid_calls(tmp_path):
    from agent.pricing import HAIKU, OverBudget
    from server.ask import Purse
    d = desk(tmp_path)
    p = Purse(d.ledger, closing=lambda: d.closing)
    held = p.reserve(1000, HAIKU)
    d.close()
    with pytest.raises(OverBudget):
        p.reserve(1000, HAIKU)
    before = d.ledger.spent()
    p.settle(held, dict(usd=0.01))  # one already sent is still recorded
    assert d.ledger.spent() == pytest.approx(before + 0.01) and d.ledger.held == pytest.approx(0)


def test_only_this_app_can_spend(monkeypatch):
    from starlette.testclient import TestClient

    from server import app as web
    monkeypatch.setattr(web.desk, "ready", lambda: "ok")
    monkeypatch.setattr(web.desk, "ask", lambda q: "abc")
    c, body = TestClient(web.app, base_url="http://127.0.0.1"), dict(question="How many customers?")
    assert c.post("/api/ask", json=body).status_code == 202
    assert c.post("/api/ask", json=body, headers={"origin": "https://elsewhere.example"}).status_code == 403
    assert c.post("/api/ask", json=dict(question="hi")).status_code == 422
    assert c.get("/api/accounts", headers={"host": "elsewhere.example"}).status_code == 400
    assert c.get("/api/terms/Nope").status_code == c.get("/api/terms/no such term").status_code == 404 and c.get("/api/outage?off=x").status_code == 404
    monkeypatch.setattr(web.desk, "ready", lambda: "no_key")
    assert c.post("/api/ask", json=body).status_code == 409
