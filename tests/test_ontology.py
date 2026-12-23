import sqlite3

import pytest

from data.generate import build
from pipeline.graph import ONT, Knowledge, mp, rec
from pipeline.validate import check


@pytest.fixture(scope="module")
def k():
    return Knowledge()


def test_same_seed_same_data(tmp_path):
    dumps = []
    for n in ("a", "b"):
        build(tmp_path / n)
        dumps.append(list(sqlite3.connect(tmp_path / n).iterdump()))
    assert dumps[0] == dumps[1]


def test_checks_catch_every_planted_fault(k, tmp_path):
    _, f = build(tmp_path / "x")
    found = {(r["rule"], r["record"]) for r in check(k)}
    want = ({("OneMasterAtATime", f"account/{a}") for a in f["two_masters"]} | {("IncidentHasEnd", f"incident/{i}") for i in f["no_end"]}
            | {("WorkspaceHasRegion", f"workspace/{t}") for t in f["no_region"]} | {("CustomerHasBilling", f"account/{a}") for a in f["billing_unlinked"]}
            | {("AmendmentHasMaster", f"agreement/{a}") for a in f["orphan_amendment"]} | {("SubscriptionDatesInOrder", f"subscription/{s}") for s in f["dates_reversed"]})
    assert want <= found
    extra = {r for r in found - want}
    assert {r for r, _ in extra} == {"MasterStatesClass"} and len(extra) == len(f["no_class"])


def test_switching_off_a_rule_removes_only_what_rested_on_it(k):
    without = Knowledge(off=["DeriveGroupCover"])
    gone = set(k.why) - set(without.why)
    assert gone and {p for _, p, _ in gone} == {mp("coverCandidate")}
    assert {t for t in gone} == {t for t, r in k.why.items() if r == "DeriveGroupCover"}
    assert set(without.why) <= set(k.why)


def test_no_final_answers_are_stored(k):
    preds = {p.value.removeprefix(ONT) for _, p, _ in list(k.source) + list(k.why)}
    assert not {p for p in preds if any(w in p.lower() for w in ("creditdue", "breach", "missed", "affected", "governedby", "shortnotice"))}


def test_stated_and_inferred_never_overlap(k):
    assert not set(k.source) & set(k.why)
    assert rec("account/AC-1001") in {s for s, _, _ in k.source}


def test_protected_windows_never_overlap(k):
    """Both answer routes subtract each window in turn, which is only right if none overlap."""
    rows = k.rows("SELECT ?w ?s ?e ?v ?r { ?w a mp:ProtectedWindow ; mp:startedAt ?s ; mp:endedAt ?e ; mp:maintains ?v ; mp:inRegion ?r }")
    spans = [(r["v"].value, r["r"].value, r["s"].value, r["e"].value) for r in rows]
    assert not [(a, b) for i, a in enumerate(spans) for b in spans[i + 1:] if a[:2] == b[:2] and a[2] < b[3] and b[2] < a[3]]
