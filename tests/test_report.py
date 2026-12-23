import random

import pytest

from evals.report import paired, share, wilson


def test_known_difference_and_direction():
    x = {f"fam{i}{chr(97 + i)}{j}": 1.0 for i in range(9) for j in range(3)}
    y = {q: float(q[-1] != "0") for q in x}
    r = paired(x, y)
    assert r["diff"] == pytest.approx(1 / 3) and r["low"] > 0 and (r["only_first"], r["only_second"]) == (9, 0)
    assert paired(y, x)["diff"] == pytest.approx(-1 / 3)


def test_no_difference_covers_zero_and_only_shared_questions_count():
    r = paired({"a1": 1.0, "b1": 0.0, "c1": 1.0}, {"a1": 0.0, "b1": 1.0, "z1": 1.0})
    assert r["n"] == 2 and r["diff"] == 0 and r["low"] <= 0 <= r["high"] and r["sign_test_p"] == 1


def test_interval_is_about_as_wide_as_it_should_be():
    """Two equally good setups: the interval should miss zero only now and then."""
    rnd, miss = random.Random(3), 0
    for t in range(200):
        qs = [f"{chr(97 + f)}{n}" for f in range(12) for n in range(3)]
        r = paired({q: float(rnd.random() < .7) for q in qs}, {q: float(rnd.random() < .7) for q in qs}, draws=400, seed=t)
        miss += not r["low"] <= 0 <= r["high"]
    assert miss <= 24


def test_repeats_are_averaged_and_failures_are_not_right():
    rows = [dict(qid="a1", outcome=o) for o in ("right", "wrong")] + [dict(qid="b1", outcome="failed")]
    assert share(rows) == {"a1": 0.5, "b1": 0.0}


def test_wilson_never_claims_certainty():
    low, high = wilson(1.0, 12)
    assert 0.7 < low < 0.8 and high == 1.0
