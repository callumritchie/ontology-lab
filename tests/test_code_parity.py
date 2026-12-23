"""The database code and the ontology must work out the same facts, find the same faults and carry the same policies."""
import re
import sqlite3
from pathlib import Path

import pytest

from pipeline.graph import Knowledge, short
from pipeline.validate import check

SQL = Path("code/views.sql").read_text()


@pytest.fixture(scope="module")
def db():
    con = sqlite3.connect(":memory:")
    sqlite3.connect("file:data/marlpit.sqlite?mode=ro", uri=True).backup(con)
    con.executescript(SQL)
    return con


@pytest.fixture(scope="module")
def k():
    return Knowledge()


ID = "/mp:recordId"
PAIRS = {
    "customers": ("SELECT acct_id FROM customers", "SELECT ?a { ?x a mp:Customer ; mp:recordId ?a }"),
    "groups": ("SELECT acct_id, above_acct_id FROM accounts_above", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:ultimatelyOwnedBy/mp:recordId ?b }"),
    "cover": ("SELECT acct_id, agr_id FROM cover_candidates", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:coverCandidate/mp:recordId ?b }"),
    "benefits": ("SELECT acct_id, sub_no FROM benefits_from", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:benefitsFrom ?s . ?s a mp:UsableSubscription ; mp:recordId ?b }"),
    "holds": ("SELECT acct_id, sub_no FROM usable_subscriptions WHERE acct_id IS NOT NULL", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:holds ?s . ?s a mp:UsableSubscription ; mp:recordId ?b }"),
    "includes": ("SELECT sku, feature_key FROM product_includes", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:includes/mp:recordId ?b }"),
    "chain": ("SELECT service_key, takes_down FROM service_takes_down WHERE service_key <> takes_down", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:propsUp/mp:recordId ?b }"),
    "impairs": ("SELECT inc_ref, feature_key FROM incident_impairs WHERE committed", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:impairs ?f . ?f a mp:CommittedFeature ; mp:recordId ?b }"),
    "critical": ("SELECT inc_ref FROM incident_facts WHERE critical_outage", "SELECT ?a { ?x a mp:CriticalOutage ; mp:recordId ?a }"),
    "excused": ("SELECT inc_ref FROM incident_facts WHERE excused", "SELECT ?a { ?x a mp:ExcusedIncident ; mp:recordId ?a }"),
    "unclosed": ("SELECT inc_ref FROM incident_facts WHERE unclosed", "SELECT ?a { ?x a mp:UnclosedIncident ; mp:recordId ?a }"),
    "regions": ("SELECT inc_ref, region FROM incident_regions", "SELECT ?a ?b { ?x a mp:Incident ; mp:recordId ?a ; mp:inRegion/mp:recordId ?b }"),
    "protected": ("SELECT mw_ref FROM protected_windows", "SELECT ?a { ?x a mp:ProtectedWindow ; mp:recordId ?a }"),
    "live": ("SELECT acct_id, tenant_key FROM account_workspaces WHERE env = 'live' AND acct_id IS NOT NULL", "SELECT ?a ?b { ?x mp:recordId ?a ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:recordId ?b }"),
    "cases": ("SELECT case_no, acct_id FROM customer_cases WHERE NOT sandbox AND acct_id IS NOT NULL", "SELECT ?a ?b { ?x a mp:SupportCase ; mp:recordId ?a ; mp:raisedBy/mp:recordId ?b FILTER NOT EXISTS { ?x a mp:SandboxCase } }"),
    "targets": ("SELECT name, severity, within_minutes FROM response_targets JOIN service_classes USING (service_class)", "SELECT ?a ?b ?c { ?x mp:forClass/rdfs:label ?a ; mp:forSeverity ?b ; mp:withinMinutes ?c }"),
    "notice": ("SELECT name, minimum_days FROM retirement_notice_rules JOIN service_classes USING (service_class)", "SELECT ?a ?b { ?x mp:forClass/rdfs:label ?a ; mp:minimumDays ?b }"),
}


@pytest.mark.parametrize("name", PAIRS)
def test_same_facts(db, k, name):
    sql, sparql = PAIRS[name]
    left = {tuple(map(str, r)) for r in db.execute(sql)}
    right = {tuple(v.value for v in r) for r in k.query(sparql)}
    assert left and left == right, (sorted(left - right)[:5], sorted(right - left)[:5])


def test_same_faults(db, k):
    assert {(str(r[0]), r[1]) for r in db.execute("SELECT record, rule FROM record_problems")} == {(p["record"].split("/")[-1], p["rule"]) for p in check(k)}


def test_same_policies():
    assert set(re.findall(r"CP-\d\d", SQL)) == {f"CP-{i:02d}" for i in range(1, 31)}


def test_same_guides():
    onto = Path("ontology/core.ttl").read_text()
    assert set(re.findall(r"-- guide: (.*)", SQL)) == set(re.findall(r'a mp:Procedure ; rdfs:label "(.*?)"', onto))
