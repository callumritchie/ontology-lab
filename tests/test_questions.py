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
    assert len(QS) == 48 and all(v == (6 if s == "test" else 2) for (_, s), v in n.items())
    gaps = [q["answer"]["determinable"] for q in QS if q["type"] == "gaps" and q["split"] == "test"]
    assert sorted(gaps) == [False] * 3 + [True] * 3
    assert len({q["question"] for q in QS}) == 48


def test_reference_code_never_touches_the_ontology():
    src = Path("evals/reference.py").read_text()
    code = [l for l in src.splitlines() if l.startswith(("import", "from"))]
    assert not [l for l in code if "pipeline" in l or "ontology" in l or "rdflib" in l or "oxigraph" in l]
