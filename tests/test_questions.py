import json
from collections import Counter
from pathlib import Path

import pytest

from evals.graph_answers import compare
from evals.questions import build, digest

QS = json.loads(Path("evals/questions.json").read_text())


def test_two_independent_routes_agree_on_every_answer():
    assert compare(QS) == []


def test_file_matches_the_code_and_the_test_set_is_locked():
    assert json.loads(json.dumps(build())) == QS
    assert digest(QS) == Path("evals/test-set.sha256").read_text().strip()


def test_balance():
    n = Counter((q["type"], q["split"]) for q in QS)
    assert all(n[t, "test"] == 9 and n[t, "dev"] == 3 for t in ("money", "uptime", "time", "reach"))
    assert Counter(q["split"] for q in QS) == dict(dev=12, test=36, first_dev=12, first_test=36)
    assert len({q["question"] for q in QS}) == len({q["id"] for q in QS}) == 96


def test_no_portfolio_question_has_an_empty_or_catch_all_answer():
    for q in QS:
        if q["split"] in ("dev", "test"):
            v = q["answer"]["value"]
            assert v and (not isinstance(v, list) or len(v) <= 70), q["id"]


def test_unplaced_workspaces_never_make_an_answer_arguable(monkeypatch):
    """Three customers have one live workspace with a region and one without. If maintenance spared the placed one, someone could
    fairly count the unplaced one in full, or call the month unknown. Neither reading may change any answer."""
    from evals import portfolio as P
    from evals.reference import World, dt
    rows, plain, arguable = list(P.rows()), World.countable, set()
    before = {r[0]: P.attempt(r[5]) for r in rows}

    def in_full(self, a, inc):
        v, r = plain(self, a, inc), self.incidents[inc]
        live = [t["home_region"] for t in self.tenants_of[a] if t["env"] == "live"]
        if None in live and any(live) and r["impact"] != "cosmetic" and r["cause_cd"] not in ("CUS", "EXT") and self.affected(a, inc):
            full = (dt(r["ended_at"]) - dt(r["started_at"])).total_seconds() / 60 * (0.5 if r["impact"] == "degraded" else 1)
            if full != v:
                arguable.add((a, int(r["started_at"][5:7])))
            return full
        return v

    monkeypatch.setattr(World, "countable", in_full)
    assert {r[0]: P.attempt(r[5]) for r in rows} == before and arguable
    for r in rows:
        if r[6] == "unknown":
            assert all(a in before[r[0]] for a, m in arguable if m == r[7][0]), r[0]
