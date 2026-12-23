"""The loop, cap, tools and grader, using a scripted stand-in for the model. No network, no cost."""
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import nullcontext
from pathlib import Path
from types import SimpleNamespace as NS

import anthropic
import pytest

httpx = pytest.importorskip("httpx2")

from agent import loop
from agent.pricing import HAIKU, Ledger, OverBudget, cost
from agent.setups import Toolbox, system, tools
from agent.tools import WORLDS, CodeTools, Handbook, OntologyTools, QueryWorker
from evals.grade import grade

QS = json.loads(Path("evals/questions.json").read_text())
ANSWER = dict(status="answered", ids=[], number=136, date=None, text=None, left_out=[], explanation="x")


def tool(name, **args):
    return NS(type="tool_use", id="t1", name=name, input=args)


def reply(*blocks, stop="tool_use", out=100):
    return NS(content=list(blocks), stop_reason=stop, model="claude-opus-5-6", stop_details=None,
              usage=NS(input_tokens=10, cache_creation_input_tokens=0, cache_read_input_tokens=0, output_tokens=out))


class Fake:
    def __init__(self, *replies):
        self.replies, self.sent = list(replies), []
        self.messages = NS(stream=lambda **kw: nullcontext(NS(get_final_message=lambda: self.create(**kw))))

    def create(self, **kw):
        self.sent.append(json.loads(json.dumps(kw, default=str)))
        return self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]


def go(tmp_path, *replies, setup="A", cap=25):
    f = Fake(*replies)
    return loop.run("How many?", setup, Ledger(tmp_path / "l.jsonl", cap), f), f


def test_a_normal_run(tmp_path):
    r, f = go(tmp_path, reply(tool("run_sql", query="SELECT count(*) n FROM crm_accounts")), reply(tool("submit_answer", **ANSWER)))
    assert r["status"] == "submitted" and r["answer"]["number"] == 136 and "154" in r["steps"][0]["output"]
    assert r["usd"] == pytest.approx(2 * cost(dict(input=10, cache_write=0, cache_read=0, output=100)))
    assert f.sent[1]["messages"][:1] == f.sent[0]["messages"]  # history only ever grows
    assert "tool_choice" not in f.sent[0] and "fallbacks" not in f.sent[0]


@pytest.mark.parametrize("stop,status", [("refusal", "refused"), ("max_tokens", "truncated")])
def test_cut_off_replies_never_run_their_tools(tmp_path, stop, status):
    r, _ = go(tmp_path, reply(tool("submit_answer", **ANSWER), stop=stop))
    assert r["status"] == status and r["answer"] is None and grade(QS[0], r)["outcome"] == "failed"


def test_bad_schema_reply_is_dropped_and_asked_again(tmp_path):
    r, f = go(tmp_path, reply(stop="schema_enforcement_failed"), reply(tool("submit_answer", **ANSWER)))
    assert r["status"] == "submitted" and f.sent[0]["messages"] == f.sent[1]["messages"]


def test_one_nudge_then_give_up(tmp_path):
    r, f = go(tmp_path, reply(NS(type="text", text="It is 136."), stop="end_turn"))
    assert r["status"] == "no_answer" and len(f.sent) == 2


def test_step_limit(tmp_path):
    r, _ = go(tmp_path, reply(tool("run_sql", query="SELECT 1")))
    assert r["status"] == "step_limit" and r["calls"] == loop.MAX_CALLS


def test_the_cap_stops_a_run_before_it_overspends(tmp_path):
    r, _ = go(tmp_path, reply(tool("run_sql", query="SELECT 1"), out=10_000), cap=1.0)
    assert r["status"] == "budget" and Ledger(tmp_path / "l.jsonl").spent() <= 1.0


def test_parallel_calls_wait_for_room_and_never_pass_the_cap(tmp_path):
    l, peak = Ledger(tmp_path / "l.jsonl", 1.0), []

    def call(_):
        try:
            held = l.reserve(1000)
        except OverBudget:
            return "stopped"
        peak.append(l.spent() + l.held)
        time.sleep(0.01)
        l.settle(held, {"usd": 0.1})
        return "ran"

    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(call, range(20)))
    assert max(peak) <= 1.0 and l.spent() <= 1.0 and l.held == pytest.approx(0)
    assert got.count("ran") >= 6 and "stopped" in got


def test_setups_differ_only_in_knowledge():
    names = {s: [t["name"] for t in tools(s)] for s in "ABCDE"}
    assert names["A"] == names["C"] and all(n[0] == "run_sql" and n[-1] == "submit_answer" for n in names.values())
    assert system("A") == system("B") == system("D") == system("E") and system("C").startswith(system("A"))


def test_nothing_the_agent_sees_leaks_an_answer():
    for world in ("base", "scale", "ambiguity"):
        for s in "ABCDE":
            seen = system(s, world) + json.dumps(tools(s, world))
            assert not [q["id"] for q in QS if q["question"] in seen]


def test_no_concept_card_gives_away_a_count_or_an_answer():
    o = OntologyTools()
    cards = "\n".join(o.card(n) for n in o.terms)
    assert "Records:" not in cards and not re.search(r"(?<![-\w])136(?![-\w])", cards)  # MW-136 is only an id
    for q in QS:
        v = q["answer"]["value"]
        if isinstance(v, list) and len(v) > 2:
            assert not any(all(x in c for x in v) for c in map(o.card, o.terms)), q["id"]


def test_checks_state_facts_and_leave_conclusions_to_the_agent():
    t = OntologyTools().check_records(["AC-1113", "AC-1116", "AC-1131", "INC-0408-18"])
    assert "determined" not in t and "2025-12-01" in t and "AGR-3179" in t


class Flaky(Fake):
    def __init__(self, errors, *replies):
        super().__init__(*replies)
        self.errors = errors

    def create(self, **kw):
        if self.errors:
            raise self.errors.pop(0)
        return super().create(**kw)


def test_billing_when_calls_fail(tmp_path, monkeypatch):
    monkeypatch.setattr(loop, "RETRY_WAIT", 0)
    req = httpx.Request("POST", "https://x")
    busy = lambda: anthropic.RateLimitError("busy", response=httpx.Response(429, request=req), body=None)
    l = Ledger(tmp_path / "a.jsonl")
    r = loop.run("q", "A", l, Flaky([busy(), busy()], reply(tool("submit_answer", **ANSWER))))
    assert r["status"] == "submitted" and l.spent() == pytest.approx(r["usd"]) and l.spent() < 0.01  # turned down means not billed
    l = Ledger(tmp_path / "b.jsonl")
    r = loop.run("q", "A", l, Flaky([anthropic.APIConnectionError(request=req)], reply(tool("submit_answer", **ANSWER))))
    assert r["status"] == "submitted" and l.spent() > 0.3 and l.held == pytest.approx(0)  # unknown means assume the worst


def test_a_call_with_no_reply_is_cut_off_and_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(loop, "RETRY_WAIT", 0)
    stuck = anthropic.APITimeoutError(request=httpx.Request("POST", "https://x"))
    l = Ledger(tmp_path / "t.jsonl")
    r = loop.run("q", "A", l, Flaky([stuck], reply(tool("submit_answer", **ANSWER))))
    assert r["status"] == "submitted" and r["calls"] == 1 and l.spent() > 0.3 and loop.TIMEOUT <= 180


def test_haiku_is_charged_more_for_long_prompts(tmp_path):
    use = lambda n: dict(input=0, cache_write=0, cache_read=n, output=1_000_000)
    assert cost(use(100_000), HAIKU) == pytest.approx(0.501) and cost(use(100_001), HAIKU) == pytest.approx(2.505, abs=1e-4)
    f = Fake(reply(tool("submit_answer", **ANSWER)))
    r = loop.run("q", "A", Ledger(tmp_path / "h.jsonl"), f, model=HAIKU)
    assert f.sent[0]["model"] == HAIKU == r["model"] and r["usd"] < 0.001


def test_a_reply_that_breaks_off_partway_is_paid_for_and_tried_again(tmp_path, monkeypatch):
    monkeypatch.setattr(loop, "RETRY_WAIT", 0)
    req = httpx.Request("POST", "https://x")
    for broken in (anthropic.APIStatusError("overloaded", response=httpx.Response(200, request=req), body=None), httpx.RemoteProtocolError("cut")):
        l = Ledger(tmp_path / f"{type(broken).__name__}.jsonl")
        r = loop.run("q", "A", l, Flaky([broken], reply(tool("submit_answer", **ANSWER))))
        assert r["status"] == "submitted" and l.spent() > 0.3 and l.held == pytest.approx(0)


def test_the_database_is_read_only():
    b = Toolbox("A")
    assert b.run("run_sql", {"query": "DELETE FROM crm_accounts"})[1] and b.run("query_graph", {"sparql": "ASK {}"})[1]
    assert "154" in b.run("run_sql", {"query": "SELECT count(*) FROM crm_accounts"})[0]


def test_graph_queries_work_and_runaways_are_stopped():
    w = QueryWorker()
    assert "136" in w.ask("SELECT (COUNT(*) AS ?n) { ?a a mp:Customer }")
    with pytest.raises(ValueError):
        w.ask("SELECT nonsense")
    w.LIMIT = 1
    with pytest.raises(TimeoutError):
        w.ask("SELECT (COUNT(*) AS ?n) { ?a ?b ?c . ?d ?e ?f . ?g ?h ?i }")
    w.LIMIT = 15
    assert "136" in w.ask("SELECT (COUNT(*) AS ?n) { ?a a mp:Customer }")
    w.proc.kill()


LOOKUPS = [  # what someone might search for, and the policy they need. The same list tests both knowledge tools.
    ("customer", "CP-01"), ("group of companies", "CP-02"), ("agreement in force", "CP-03"), ("governing agreement", "CP-04"), ("pilot agreement", "CP-05"), ("order form", "CP-06"),
    ("amendment", "CP-07"), ("service class S1", "CP-08"), ("negotiated uptime", "CP-09"), ("two master agreements conflict", "CP-10"), ("plan includes features", "CP-11"),
    ("group subscription", "CP-12"), ("active subscription suspended", "CP-13"), ("service dependency", "CP-14"), ("feature impaired", "CP-15"), ("affected by incident", "CP-16"), ("beta features", "CP-17"),
    ("degraded slowdown", "CP-18"), ("maintenance window", "CP-19"), ("excluded cause", "CP-20"), ("monthly uptime breach", "CP-21"), ("service credit", "CP-22"), ("first reply target", "CP-23"),
    ("confirmed severity", "CP-24"), ("missed target", "CP-25"), ("short notice retirement", "CP-26"), ("last day to give notice", "CP-27"), ("major incident", "CP-28"), ("incident no end time", "CP-29"), ("billing record CRM reference", "CP-30")]


TEAM_LOOKUPS = [("Finance customer", "TM-01"), ("Finance active subscription", "TM-02"), ("Finance service credit", "TM-03"), ("Support Operations affected", "TM-04"), ("Support Operations major incident", "TM-05"),
                ("Support Operations missed first reply target", "TM-06"), ("Product affected customer", "TM-07"), ("Product uptime", "TM-08"), ("Product breach", "TM-09"), ("Account Management customer", "TM-10"),
                ("Account Management last day to give notice", "TM-11"), ("Account Management short notice", "TM-12")]


@pytest.mark.parametrize("world", ["base", "scale", "ambiguity"])
def test_every_knowledge_tool_finds_the_right_policy(world):
    asks = LOOKUPS + (TEAM_LOOKUPS if world == "ambiguity" else [])
    find = dict(handbook=Handbook(WORLDS / world / "handbook").search, code=CodeTools(world).look_up, ontology=OntologyTools(world=world).look_up)
    miss = {n: [q for q, cp in asks if cp not in f(q)] for n, f in find.items()}
    print(world, miss)
    assert max(map(len, miss.values())) <= 3 and max(map(len, miss.values())) - min(map(len, miss.values())) <= 2  # an even match


def test_no_view_card_gives_away_an_answer():
    for world in ("base", "scale", "ambiguity"):
        c = CodeTools(world)
        assert not re.search(r"(?<![-\w])136(?![-\w])", "\n".join(map(c.card, c.items)))


def test_grader_accepts_right_answers_and_rejects_the_rest():
    for q in QS:
        a, v = q["answer"], q["answer"]["value"]
        good = dict(ANSWER, number=None, status="answered" if a["determinable"] else "cannot_be_determined")
        if a["determinable"]:
            good[q["kind"]] = v
        rec = lambda x: dict(status="submitted", answer=x)
        assert grade(q, rec(good))["outcome"] == "right", q["id"]
        flipped = dict(good, status="cannot_be_determined" if a["determinable"] else "answered")
        assert grade(q, rec(flipped))["outcome"] == "wrong"
        assert grade(q, rec(dict(ANSWER, number=None)))["outcome"] == "wrong"
        if a["determinable"]:
            bad = dict(good, **{q["kind"]: v[1:] if isinstance(v, list) else v + 1 if isinstance(v, (int, float)) else "zz"})
            assert grade(q, rec(bad))["outcome"] == "wrong", q["id"]
