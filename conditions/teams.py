"""The ambiguity condition: twelve terms that four other teams use in their own way. Each is written once per format, side by side."""

RULE = ("When a question asks for {team}'s definitions, the meanings here replace the shared ones, and anything built on a term uses {team}'s version of it. "
        "Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.")
TEAMS = {"Finance": "finance", "Support Operations": "support-operations", "Product": "product", "Account Management": "account-management"}
# code, team, term, meaning in prose, kind, ontology name, ontology axiom or rule, view name, view SQL
T = [
    ("TM-01", "Finance", "customer", "any account, whatever its CRM kind or lifecycle code, that itself holds at least one subscription that is active today in Finance's sense",
     "FinanceCustomer", "rule: CONSTRUCT { ?a a mp:FinanceCustomer } WHERE { ?a mp:holds ?s . ?s a mp:FinanceActiveSubscription ; mp:startedOn ?b . FILTER (?b <= '2026-11-30'^^xsd:date) FILTER NOT EXISTS { ?s mp:endedOn ?e FILTER (?e < '2026-11-30'^^xsd:date) } }",
     "finance_customers", "SELECT DISTINCT acct_id FROM finance_active_subscriptions WHERE acct_id IS NOT NULL AND start_date <= '2026-11-30' AND (end_date IS NULL OR end_date >= '2026-11-30')"),
    ("TM-02", "Finance", "active subscription", "one in state A only, that has started and whose end date, if any, has not passed. Grace and cancelled subscriptions don't count. Finance uses this for fees, credits and who counts as a customer. What a customer is entitled to use still follows the shared rule",
     "FinanceActiveSubscription", "same as: mp:CurrentSubscription", "finance_active_subscriptions", "SELECT * FROM usable_subscriptions WHERE state = 'A'"),
    ("TM-03", "Finance", "service credit", "the shared calculation, using Finance's active subscriptions for the monthly fees, except that a customer's credit for a month is not paid if it comes to less than 50 in the billing currency. Treat such a credit as nothing owed", "FinanceServiceCredit", None, None, None),
    ("TM-04", "Support Operations", "affected customer", "every customer with a live workspace whose home region is one of the incident's regions, whatever it is entitled to and whichever features were impaired", "supportAffectedBy", "link: CONSTRUCT { ?a mp:supportAffectedBy ?i } WHERE { ?a a mp:Customer ; mp:hasWorkspace ?w . ?w a mp:LiveWorkspace ; mp:homeRegion ?r . ?i a mp:Incident ; mp:inRegion ?r }",
     "support_affected_customers", "SELECT DISTINCT c.acct_id, r.inc_ref FROM customers c JOIN account_workspaces w ON w.acct_id = c.acct_id AND w.env = 'live' JOIN incident_regions r ON r.region = w.home_region"),
    ("TM-05", "Support Operations", "major incident", "an outage or a slowdown that lasted 30 minutes or more and takes down a tier 1 service, directly or through the dependency chain",
     "SupportMajorIncident", "rule: CONSTRUCT { ?i a mp:SupportMajorIncident } WHERE { ?i mp:takesDown ?s . ?s a mp:CriticalService . ?i mp:impact ?x ; mp:startedAt ?b ; mp:endedAt ?e . FILTER (?x IN ('outage', 'degraded')) FILTER ((?e - ?b) >= 'PT30M'^^xsd:dayTimeDuration) }",
     "support_major_incidents", "SELECT i.inc_ref, i.started_at, i.ended_at FROM incident_facts i WHERE julianday(i.ended_at) - julianday(i.started_at) >= 0.0208333 AND i.impact IN ('outage', 'degraded') AND EXISTS (SELECT 1 FROM service_takes_down t JOIN prod_services s ON s.service_key = t.takes_down WHERE t.service_key = i.service_key AND s.tier = 1)"),
    ("TM-06", "Support Operations", "missed first reply target", "the shared rule, except that the target is set by the severity the customer reported, not the one our team confirmed", "SupportMissedTarget", None, None, None),
    ("TM-07", "Product", "affected customer", "every customer that, on the day the incident started, was entitled to at least one impaired feature, beta features included, and has any workspace, live or sandbox, whose home region is one of the incident's regions", "ProductAffectedCustomer", None, None, None),
    ("TM-08", "Product", "uptime", "the shared calculation, with Product's affected customers, except that every cause counts, maintenance is never taken off, and a slowdown counts in full. A cosmetic fault still counts for nothing. The regions compared are those of all the customer's workspaces, sandbox included", "ProductUptime", None, None, None),
    ("TM-09", "Product", "breach", "any month in which a customer's uptime, in Product's sense, was below 99.5%. This applies to every customer, whatever its service class or agreement", "ProductBreach", None, None, None),
    ("TM-10", "Account Management", "customer", "an account marked as a customer in the CRM that is live (L). Accounts that are winding down don't count", "AccountManagementCustomer", "same as: mp:LiveCustomer", "account_management_customers", "SELECT * FROM customers WHERE lifecycle_cd = 'L'"),
    ("TM-11", "Account Management", "last day to give notice", "14 days earlier than the shared rule gives, to leave time for paperwork", "AccountManagementNoticeDeadline", None, None, None),
    ("TM-12", "Account Management", "short notice", "fewer than 120 days between announcing a feature's retirement and the retirement date, whatever the customer's service class. The exception for a customer already entitled to the replacement still applies", "AccountManagementShortNotice", None, None, None),
]


def handbook():
    """{page name: text}"""
    out = {}
    for n, (team, slug) in enumerate(TEAMS.items(), 10):
        mine = [t for t in T if t[1] == team]
        out[f"{n}-{slug}-definitions"] = f"# {team} definitions\n\n{RULE.format(team=team)}\n\n" + "\n\n".join(f"**{t[2][0].upper() + t[2][1:]}**, to {team}, means {t[3]}. *({t[0]})*" for t in mine) + "\n"
    return out


def _title(t):
    return f"{t[2][0].upper() + t[2][1:]} ({t[1]})"


def ontology():
    out = ['@prefix mp: <https://marlpit.example/ontology#> .', '@prefix owl: <http://www.w3.org/2002/07/owl#> .', '@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .',
           '@prefix skos: <http://www.w3.org/2004/02/skos/core#> .', '@prefix sh: <http://www.w3.org/ns/shacl#> .', '']
    for code, team, term, says, name, axiom, *_ in T:
        text = f"To {team}, this means {says}. {RULE.format(team=team)}"
        kind = "mp:Procedure" if not axiom else "owl:ObjectProperty" if axiom.startswith("link: ") else "owl:Class"
        out.append(f'mp:{name} a {kind} ; mp:area "Team definitions" ; rdfs:label "{_title((code, team, term))}" ; skos:altLabel "{term}" , "{team} {term}" ; mp:policy "{code}" ; skos:definition "{text}" .')
        if axiom and axiom.startswith("link: "):  # the only link so far runs from a customer to an incident
            out.append(f"mp:{name} rdfs:domain mp:Customer ; rdfs:range mp:Incident .")
        if axiom and axiom.startswith("same as: "):
            out.append(f"mp:{name} owl:equivalentClass {axiom[9:]} .")
        elif axiom:
            out.append(f'mp:Derive{name} a sh:NodeShape ; mp:policy "{code}" ; rdfs:label "{_title((code, team, term))}" ; sh:rule [ a sh:SPARQLRule ; sh:prefixes mp:prefixes ; sh:construct "{axiom[6:]}" ] .')
    return "\n".join(out) + "\n"


def views():
    order = sorted(T, key=lambda t: t[6] != "finance_active_subscriptions")  # defined before it is used
    out = []
    for code, team, term, says, _, _, view, sql in order:
        out.append(f"-- {'name: ' + view if view else 'guide: ' + _title((code, team, term))}\n-- also: {term}, {team} {term}\n-- policy: {code}\n-- about: To {team}, this means {says}. {RULE.format(team=team)}"
                   + (f"\nCREATE VIEW {view} AS {sql};" if view else ""))
    return "\n\n".join(out) + "\n"
