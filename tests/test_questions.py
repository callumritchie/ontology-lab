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


def test_a_missing_record_only_blocks_an_answer_it_could_change():
    """AC-1128 has one live workspace with no region. Its exact May uptime is open, but it is below 99.5% wherever that workspace is."""
    from evals.reference import Unknown, World
    w = World()
    assert w.below("AC-1128", 2026, 5, 99.5) and not w.below("AC-1128", 2026, 5, 90)
    with pytest.raises(Unknown):
        w.uptime("AC-1128", 2026, 5)
    with pytest.raises(Unknown):
        w.below("AC-1131", 2026, 5, 99.5)  # nothing ties it to a billing record, so there is no range at all
