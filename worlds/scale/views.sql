-- name: customers
-- also: client, live customer, winding down
-- policy: CP-01
-- about: Accounts marked as a customer that are live (L) or winding down (W). Prospects (P), closed accounts (X), partners and internal test accounts are not customers.
CREATE VIEW customers AS
SELECT acct_id, name, sector, country, parent_acct_id, lifecycle_cd FROM crm_accounts WHERE kind = 'customer' AND lifecycle_cd IN ('L', 'W');

-- name: accounts_above
-- also: group, family, parent company and its subsidiaries, ownership chain, owned by
-- policy: CP-02
-- about: Every account above each account, at any number of levels. steps_up 1 is the direct owner. A group is the top account together with everything below it. Already followed to any depth, so don't chain it yourself.
CREATE VIEW accounts_above AS
WITH RECURSIVE up(acct_id, above_acct_id, steps_up) AS (
  SELECT acct_id, parent_acct_id, 1 FROM crm_accounts WHERE parent_acct_id IS NOT NULL
  UNION ALL SELECT up.acct_id, a.parent_acct_id, up.steps_up + 1 FROM up JOIN crm_accounts a ON a.acct_id = up.above_acct_id WHERE a.parent_acct_id IS NOT NULL)
SELECT * FROM up;

-- name: master_agreements
-- also: MSA, main contract, group cover agreement, open-ended agreement, contract
-- policy: CP-03
-- about: The agreements that carry our promises, with the terms written on them. In force on a day when starts_on <= day, day <= the end date (no end date means open-ended), and any terminated_on is after the day. Terms are before amendments: see agreement_amendments. group_cover is Y when it also covers accounts owned by its holder. uptime_pct is a negotiated figure that replaces the one from the service class (CP-09), for Basic too, which then has an uptime commitment. credit_cap_pct is 20 if not stated.
CREATE VIEW master_agreements AS
SELECT g.agr_id, g.acct_id, g.signed_on, g.starts_on, g.ends_on, g.terminated_on,
  max(CASE WHEN term_key = 'service_class' THEN term_value END) AS service_class, max(CASE WHEN term_key = 'group_cover' THEN term_value END) AS group_cover,
  max(CASE WHEN term_key = 'uptime_pct' THEN CAST(term_value AS REAL) END) AS uptime_pct, max(CASE WHEN term_key = 'credit_cap_pct' THEN CAST(term_value AS REAL) END) AS credit_cap_pct,
  max(CASE WHEN term_key = 'notice_days' THEN CAST(term_value AS INTEGER) END) AS notice_days
FROM crm_agreements g LEFT JOIN crm_agreement_terms t USING (agr_id) WHERE g.kind = 'master' GROUP BY g.agr_id;

-- name: agreement_amendments
-- also: amended terms, new end date
-- policy: CP-07
-- about: What each amendment changes on the master agreement it amends, from its starts_on date. Only the terms it states change; the rest are null here. If two started amendments change the same term, the one signed later wins. new_ends_on replaces the end date.
CREATE VIEW agreement_amendments AS
SELECT g.agr_id, g.under_agr_id AS amends_agr_id, g.signed_on, g.starts_on,
  max(CASE WHEN term_key = 'service_class' THEN term_value END) AS service_class, max(CASE WHEN term_key = 'group_cover' THEN term_value END) AS group_cover,
  max(CASE WHEN term_key = 'uptime_pct' THEN CAST(term_value AS REAL) END) AS uptime_pct, max(CASE WHEN term_key = 'credit_cap_pct' THEN CAST(term_value AS REAL) END) AS credit_cap_pct,
  max(CASE WHEN term_key = 'notice_days' THEN CAST(term_value AS INTEGER) END) AS notice_days, max(CASE WHEN term_key = 'ends_on' THEN term_value END) AS new_ends_on
FROM crm_agreements g LEFT JOIN crm_agreement_terms t USING (agr_id) WHERE g.kind = 'amendment' GROUP BY g.agr_id;

-- name: non_binding_agreements
-- also: pilot agreement, order form
-- policy: CP-05, CP-06
-- about: Pilot agreements never carry commitments, and order forms only record purchases. Neither changes commitments, even if a service class is written on it. Ignore that class.
CREATE VIEW non_binding_agreements AS SELECT agr_id, acct_id, kind, under_agr_id, signed_on, starts_on FROM crm_agreements WHERE kind IN ('pilot', 'order');

-- name: cover_candidates
-- also: governing agreement
-- policy: CP-04
-- about: Every master agreement that could govern an account: its own (steps_up 0), plus group cover agreements held by accounts above it. The governing agreement on a day is the nearest one in force that day. See the guide to finding the governing agreement.
CREATE VIEW cover_candidates AS
SELECT acct_id, agr_id, acct_id AS holder_acct_id, 0 AS steps_up FROM master_agreements
UNION ALL SELECT a.acct_id, m.agr_id, m.acct_id, a.steps_up FROM master_agreements m JOIN accounts_above a ON a.above_acct_id = m.acct_id
WHERE m.group_cover = 'Y' OR EXISTS (SELECT 1 FROM agreement_amendments x WHERE x.amends_agr_id = m.agr_id AND x.group_cover = 'Y');

-- name: service_classes
-- also: gold, Assured, Standard, Basic, S1, S2, S3, uptime commitment
-- policy: CP-08
-- about: The level of promise in the governing agreement, with the monthly uptime we commit to. Assured is S1 (older documents say gold), Standard is S2, Basic is S3. Basic has no uptime commitment and no response targets. Nor does a customer with no governing agreement.
CREATE VIEW service_classes AS SELECT 'S1' AS service_class, 'Assured' AS name, 99.9 AS uptime_pct UNION ALL SELECT 'S2', 'Standard', 99.5 UNION ALL SELECT 'S3', 'Basic', NULL;

-- name: usable_subscriptions
-- also: active subscription, grace, cancelled, suspended
-- policy: CP-13
-- about: Subscriptions that are active (A), in grace (G) or cancelled (C), so not suspended (S). One is active on a day when it is listed here, start_date <= day, and day <= end_date if there is one. Only the latest state is kept, so apply it to any date. acct_id is the account that pays: use it for monthly fees.
CREATE VIEW usable_subscriptions AS
SELECT s.sub_no, b.crm_ref AS acct_id, s.sku, s.monthly_fee, b.currency, s.start_date, s.end_date, s.state FROM bill_subscriptions s JOIN bill_customers b USING (cust_no) WHERE s.state IN ('A', 'G', 'C');

-- name: benefits_from
-- also: entitlement, entitled to, group-wide product
-- policy: CP-12
-- about: Every usable subscription that reaches an account: its own, or a group-wide one (scope G) held by an account above, at any depth. Entitled to a feature on a day = a row here for a subscription active that day whose sku includes the feature in product_includes. own is 1 when the account pays for it itself.
CREATE VIEW benefits_from AS
SELECT acct_id, sub_no, sku, start_date, end_date, 1 AS own FROM usable_subscriptions WHERE acct_id IS NOT NULL
UNION ALL SELECT a.acct_id, u.sub_no, u.sku, u.start_date, u.end_date, 0 FROM usable_subscriptions u JOIN bill_skus k USING (sku) JOIN accounts_above a ON a.above_acct_id = u.acct_id WHERE k.scope_cd = 'G';

-- name: product_includes
-- also: plan, add-on, builds on, SKU
-- policy: CP-11
-- about: Every feature in each product, including those from the products it builds on.
CREATE VIEW product_includes AS
WITH RECURSIVE built(sku, part) AS (SELECT sku, sku FROM bill_skus UNION ALL SELECT built.sku, k.builds_on FROM built JOIN bill_skus k ON k.sku = built.part WHERE k.builds_on IS NOT NULL)
SELECT DISTINCT built.sku, f.feature_key FROM built JOIN prod_sku_features f ON f.sku = built.part;

-- name: committed_features
-- also: generally available, beta feature
-- policy: CP-17
-- about: Generally available features. Only these count for incident impact and uptime. Beta features carry no commitments, so leave them out.
CREATE VIEW committed_features AS SELECT feature_key, name, module FROM prod_features WHERE stage = 'ga';

-- name: service_takes_down
-- also: hard dependency, soft dependency, dependency chain, props up
-- policy: CP-14
-- about: If service_key is lost, takes_down goes down too, directly or along the chain of hard dependencies. Includes the service itself. Soft dependencies don't take a service down. Already followed to any depth.
CREATE VIEW service_takes_down AS
WITH RECURSIVE down(service_key, takes_down) AS (SELECT service_key, service_key FROM prod_services UNION SELECT down.service_key, d.service_key FROM down JOIN prod_service_deps d ON d.needs_key = down.takes_down AND d.mode = 'hard')
SELECT * FROM down;

-- name: service_impairs
-- also: impaired feature, requires, enhancing
-- policy: CP-15
-- about: If service_key is lost, every feature that loses a service it requires, directly or through the chain. Losing a service that only enhances a feature does not impair it. committed is 1 for generally available features, 0 for beta.
CREATE VIEW service_impairs AS
SELECT DISTINCT t.service_key, r.feature_key, f.stage = 'ga' AS committed FROM service_takes_down t JOIN prod_feature_services r ON r.service_key = t.takes_down AND r.role = 'required' JOIN prod_features f USING (feature_key);

-- name: incident_facts
-- also: outage, slowdown, degraded, cosmetic, excused incident, excluded cause, critical outage, tier 1, unclosed incident
-- policy: CP-18, CP-20, CP-28, CP-29
-- about: One row per incident. counts_at_rate: an outage counts in full (1), a slowdown at half its length after taking off maintenance (0.5), a cosmetic fault not at all (0). excused is 1 when the cause was the customer's own systems (CUS) or outside anyone's control (EXT), which doesn't count towards downtime; a supplier failure (SUP) is not excused. critical_outage is 1 for an outage that takes down a tier 1 service, directly or through the chain. unclosed is 1 when no end time was recorded, so its length, and anything that depends on its length, cannot be determined, including monthly uptime for the customers it affected.
CREATE VIEW incident_facts AS
SELECT i.inc_ref, i.service_key, i.impact, i.cause_cd, i.started_at, i.ended_at, (julianday(i.ended_at) - julianday(i.started_at)) * 1440 AS minutes,
  CASE i.impact WHEN 'outage' THEN 1.0 WHEN 'degraded' THEN 0.5 ELSE 0.0 END AS counts_at_rate, i.cause_cd IN ('CUS', 'EXT') AS excused,
  i.impact = 'outage' AND EXISTS (SELECT 1 FROM service_takes_down t JOIN prod_services s ON s.service_key = t.takes_down WHERE t.service_key = i.service_key AND s.tier = 1) AS critical_outage,
  i.ended_at IS NULL AS unclosed
FROM sup_incidents i;

-- name: incident_regions
-- also: regions hit
-- policy: CP-16
-- about: One row per incident and region it hit.
CREATE VIEW incident_regions AS SELECT i.inc_ref, r.region FROM sup_incidents i JOIN (SELECT 'uk' AS region UNION ALL SELECT 'eu' UNION ALL SELECT 'us' UNION ALL SELECT 'ap') r ON ',' || i.regions || ',' LIKE '%,' || r.region || ',%';

-- name: incident_impairs
-- also: impaired by incident
-- policy: CP-15, CP-17
-- about: Every feature each incident impaired. Keep committed = 1 for impact and uptime.
CREATE VIEW incident_impairs AS SELECT i.inc_ref, s.feature_key, s.committed FROM sup_incidents i JOIN service_impairs s USING (service_key);

-- name: account_workspaces
-- also: tenant, live workspace, sandbox, trial workspace, test workspace, unplaced workspace
-- policy: CP-16
-- about: Each account's workspaces. Only live ones count for incident impact and response targets, never sandbox. If home_region is null the workspace can't be placed, so whether an incident hit it cannot be determined.
CREATE VIEW account_workspaces AS SELECT b.crm_ref AS acct_id, t.tenant_key, t.home_region, t.env FROM prod_tenants t JOIN bill_customers b ON b.cust_no = t.bill_cust_no;

-- name: protected_windows
-- also: maintenance window, planned maintenance
-- policy: CP-19
-- about: Maintenance windows we gave notice of at least 5 days before the day they started. Incident minutes inside one, for the same service and region, don't count. Windows with shorter notice give no protection, so they aren't listed.
CREATE VIEW protected_windows AS SELECT mw_ref, service_key, region, starts_at, ends_at FROM sup_maintenance WHERE julianday(date(starts_at)) - julianday(notified_on) >= 5;

-- name: response_targets
-- also: first reply target
-- policy: CP-23
-- about: Longest time allowed for our first reply, by service class on the day the case was opened and confirmed severity. The clock runs day and night, weekends included. No target for Basic or for customers with no governing agreement.
CREATE VIEW response_targets AS
SELECT 'S1' AS service_class, 1 AS severity, 30 AS within_minutes UNION ALL SELECT 'S1', 2, 120 UNION ALL SELECT 'S1', 3, 480 UNION ALL SELECT 'S1', 4, 1440
UNION ALL SELECT 'S2', 1, 120 UNION ALL SELECT 'S2', 2, 480 UNION ALL SELECT 'S2', 3, 1440 UNION ALL SELECT 'S2', 4, 2880;

-- name: customer_cases
-- also: ticket, support case, confirmed severity, reported severity, sandbox case, unanswered case
-- policy: CP-24, CP-25
-- about: Support cases with the account that raised them. Targets always use sev_confirmed, set by our support team, never sev_reported, which the customer chose. sandbox is 1 when raised from a sandbox workspace: no target, so it can't miss one. first_reply_at is null when there has been no reply, and then the target is missed once its time has passed.
CREATE VIEW customer_cases AS SELECT c.case_no, w.acct_id, c.feature_key, c.sev_confirmed, c.sev_reported, c.opened_at, c.first_reply_at, w.env = 'sandbox' AS sandbox FROM sup_cases c JOIN account_workspaces w USING (tenant_key);

-- name: retirement_notice_rules
-- also: notice period for retiring a feature, sunset, deprecation
-- policy: CP-26
-- about: Fewest days between announcing a retirement and the retirement date, by service class on the announcement day. A customer with no governing agreement gets the Basic period.
CREATE VIEW retirement_notice_rules AS SELECT 'S1' AS service_class, 180 AS minimum_days UNION ALL SELECT 'S2', 90 UNION ALL SELECT 'S3', 30;

-- name: credit_bands
-- also: service credit percentage
-- policy: CP-22
-- about: Share of monthly fees credited, by how many percentage points uptime fell below the commitment: more than shortfall_over, up to and including shortfall_up_to.
CREATE VIEW credit_bands AS SELECT 0.0 AS shortfall_over, 0.25 AS shortfall_up_to, 5 AS credit_pct UNION ALL SELECT 0.25, 1.0, 10 UNION ALL SELECT 1.0, NULL, 25;

-- name: unlinked_billing
-- also: billing record, billing customer, lost CRM reference
-- policy: CP-30
-- about: Billing records that have lost their CRM reference. If a customer has no linked billing record, its fees and entitlements cannot be determined.
CREATE VIEW unlinked_billing AS SELECT cust_no, legal_name, currency FROM bill_customers WHERE crm_ref IS NULL;

-- guide: Find the governing agreement
-- also: which contract applies, governing agreement
-- policy: CP-04, CP-10
-- uses: cover_candidates, agreement_amendments, master_agreements
-- about: 1. Take the account's cover_candidates in force on the day. 2. Its own (steps_up 0) wins, even if a parent's is better. 3. Otherwise take the one held by the nearest account above. 4. None: no governing agreement. 5. If the nearest account has two candidates in force that day, or no service class is stated on the agreement or an amendment, the class and everything that flows from it cannot be determined. Apply amendments that had started by the day.

-- guide: Find who an incident affected
-- also: impact, affected customers
-- policy: CP-16, CP-17
-- uses: incident_impairs, benefits_from, product_includes, account_workspaces, incident_regions
-- about: A customer is affected if, on the day the incident started, it was entitled to at least one impaired committed feature and has a live workspace whose home_region is one of the incident's regions.

-- guide: Find major incidents
-- also: major incident
-- policy: CP-28
-- uses: incident_facts
-- about: A major incident is a critical_outage that lasted 60 minutes or more. A slowdown is never one, however long it lasts.

-- guide: Calculate monthly uptime
-- also: availability, SLA breach, breach
-- policy: CP-18, CP-19, CP-20, CP-21
-- uses: incident_facts, protected_windows
-- about: For one customer and calendar month: take incidents that started in the month and affected the customer, leaving out excused ones. Minutes = length minus overlap with protected_windows for the same service and region, then times counts_at_rate. With live workspaces in several affected regions, use the region with the most minutes. Uptime = 100 - 100 * minutes / minutes in the month. Breach if below the commitment in force on the last day of the month. No commitment, no breach.

-- guide: Calculate a service credit
-- also: compensation, refund
-- policy: CP-22
-- uses: credit_bands, usable_subscriptions, master_agreements
-- about: Only after a breach. Shortfall = commitment minus uptime, in percentage points. Take credit_pct from the matching credit_bands row, limited to the credit_cap_pct (20 unless the agreement or an amendment says otherwise). Multiply by the total monthly_fee of subscriptions the account holds itself that were active on the last day of the month. An account that pays nothing itself is owed nothing.

-- guide: Check a response target
-- also: missed target, late reply
-- policy: CP-25
-- uses: response_targets, customer_cases
-- about: Missed if first_reply_at is later than opened_at plus within_minutes, or there is no reply and that time has passed. Use the service class on the day the case was opened. A sandbox case has no target.

-- guide: Check retirement notice
-- also: short notice
-- policy: CP-26
-- uses: retirement_notice_rules, benefits_from, prod_retirements
-- about: Notice is owed to every customer entitled to the feature on the announcement day. Short notice if days from announced_on to retires_on are fewer than minimum_days for its class that day. Exception: if a replacement is named and the customer was already entitled to it on the announcement day, no notice is owed.

-- guide: Find the last day to give notice
-- also: renewal
-- policy: CP-27
-- uses: master_agreements, agreement_amendments
-- about: End date minus notice_days, after started amendments. An open-ended agreement has no last day for notice.

-- name: record_problems
-- also: data problems, checks, conflicting records, missing records
-- policy: CP-07, CP-10, CP-13, CP-16, CP-29, CP-30
-- about: Records that break a rule, each stated as a plain fact. What follows from it is in the policy.
CREATE VIEW record_problems AS
WITH m AS (SELECT a.agr_id, a.acct_id, a.starts_on, coalesce((SELECT x.new_ends_on FROM agreement_amendments x WHERE x.amends_agr_id = a.agr_id AND x.new_ends_on IS NOT NULL ORDER BY x.signed_on DESC LIMIT 1), a.ends_on, '9999-12-31') AS e, coalesce(a.terminated_on, '9999-12-31') AS t FROM master_agreements a)
SELECT a.acct_id AS record, 'OneMasterAtATime' AS rule, 'Two of this account''s own master agreements are both in force from ' || max(a.starts_on, b.starts_on) || '. Dates before that are not affected. Record: agreement/' || a.agr_id || '.' AS message
  FROM m a JOIN m b ON a.acct_id = b.acct_id AND a.agr_id <> b.agr_id WHERE b.e >= a.starts_on AND a.e >= b.starts_on AND b.t > a.starts_on AND a.t > b.starts_on
UNION ALL SELECT agr_id, 'MasterStatesClass', 'No service class on this master agreement. An amendment may supply one.' FROM master_agreements WHERE service_class IS NULL
UNION ALL SELECT inc_ref, 'IncidentHasEnd', 'No end time recorded.' FROM sup_incidents WHERE ended_at IS NULL
UNION ALL SELECT tenant_key, 'WorkspaceHasRegion', 'No home region recorded.' FROM prod_tenants WHERE home_region IS NULL
UNION ALL SELECT acct_id, 'CustomerHasBilling', 'No billing record is linked to this customer.' FROM customers WHERE acct_id NOT IN (SELECT crm_ref FROM bill_customers WHERE crm_ref IS NOT NULL)
UNION ALL SELECT agr_id, 'AmendmentHasMaster', 'This amendment points to a master agreement that does not exist.' FROM crm_agreements WHERE kind = 'amendment' AND under_agr_id NOT IN (SELECT agr_id FROM crm_agreements)
UNION ALL SELECT CAST(sub_no AS TEXT), 'SubscriptionDatesInOrder', 'This subscription ends before it starts, so it was never active.' FROM bill_subscriptions WHERE end_date < start_date;

-- name: active_supplier_agreement
-- also: open supplier agreement
-- policy: PR-01
-- about: A supplier agreement is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_supplier_agreement AS SELECT * FROM proc_supplier_agreements WHERE state IN ('A', 'G');

-- name: exempt_supplier_agreement
-- also: excluded supplier agreement
-- policy: PR-02
-- about: Supplier agreements of the kind "utilities" are exempt. Leave them out of every procurement count, target and total.
CREATE VIEW exempt_supplier_agreement AS SELECT * FROM proc_supplier_agreements WHERE kind = 'utilities';

-- name: large_supplier_agreement
-- also: high-value supplier agreement
-- policy: PR-03
-- about: A supplier agreement is large when its yearly value is 2,000 or more.
CREATE VIEW large_supplier_agreement AS SELECT * FROM proc_supplier_agreements WHERE amount >= 2000;

-- guide: Grade of a supplier agreement
-- also: supplier agreement service class
-- policy: PR-04
-- uses: proc_supplier_agreements
-- about: Supplier agreements are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a supplier agreement
-- also: supplier agreement first reply target
-- policy: PR-05
-- uses: proc_supplier_agreements
-- about: Procurement replies to a supplier agreement within 1 working day for S1, 2 for S2 and 5 for S3.

-- name: undated_supplier_agreement
-- also: supplier agreement with no due date
-- policy: PR-06
-- about: If a supplier agreement has no due date, whether it is late cannot be determined.
CREATE VIEW undated_supplier_agreement AS SELECT * FROM proc_supplier_agreements WHERE due_on IS NULL;

-- guide: Late supplier agreement
-- also: overdue supplier agreement
-- policy: PR-07
-- uses: proc_supplier_agreements
-- about: A supplier agreement is late once more than 7 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_supplier_agreement
-- also: major procurement incident
-- policy: PR-08
-- about: A major supplier agreement is one that is large, graded S1 and not exempt.
CREATE VIEW major_supplier_agreement AS SELECT * FROM proc_supplier_agreements WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'utilities';

-- guide: Approving a supplier agreement
-- also: supplier agreement approval limit
-- policy: PR-09
-- uses: proc_supplier_agreements
-- about: A line manager may approve a supplier agreement with a yearly value below 1,500. Anything from 1,500 up needs the head of procurement.

-- guide: Escalating a supplier agreement
-- also: supplier agreement escalation
-- policy: PR-10
-- uses: proc_supplier_agreements
-- about: If a supplier agreement graded S1 is still active 30 days after it was opened, it goes to the head of procurement that day.

-- guide: Notice for ending a supplier agreement
-- also: supplier agreement notice period
-- policy: PR-11
-- uses: proc_supplier_agreements
-- about: Ending a supplier agreement early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a supplier agreement
-- also: supplier agreement credit, supplier agreement refund
-- policy: PR-12
-- uses: proc_supplier_agreements
-- about: When procurement gets something wrong on a supplier agreement, the credit is 3% of its yearly value. It is never added to a customer's service credit.

-- guide: Region of a supplier agreement
-- also: supplier agreement home region
-- policy: PR-13
-- uses: proc_supplier_agreements
-- about: Supplier agreements belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of supplier agreements
-- also: supplier agreement retention
-- policy: PR-14
-- uses: proc_supplier_agreements
-- about: Records of supplier agreements are kept for 6 years after they close, then deleted.

-- guide: Closing a supplier agreement
-- also: supplier agreement end date
-- policy: PR-15
-- uses: proc_supplier_agreements
-- about: A supplier agreement counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_employment_contract
-- also: open employment contract
-- policy: PE-01
-- about: An employment contract is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_employment_contract AS SELECT * FROM people_contracts WHERE state IN ('A', 'G');

-- name: exempt_employment_contract
-- also: excluded employment contract
-- policy: PE-02
-- about: Employment contracts of the kind "intern" are exempt. Leave them out of every people count, target and total.
CREATE VIEW exempt_employment_contract AS SELECT * FROM people_contracts WHERE kind = 'intern';

-- name: large_employment_contract
-- also: high-value employment contract
-- policy: PE-03
-- about: An employment contract is large when its salary is 8,000 or more.
CREATE VIEW large_employment_contract AS SELECT * FROM people_contracts WHERE amount >= 8000;

-- guide: Grade of an employment contract
-- also: employment contract service class
-- policy: PE-04
-- uses: people_contracts
-- about: Employment contracts are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an employment contract
-- also: employment contract first reply target
-- policy: PE-05
-- uses: people_contracts
-- about: People replies to an employment contract within 5 working days for S1, 10 for S2 and 20 for S3.

-- name: undated_employment_contract
-- also: employment contract with no due date
-- policy: PE-06
-- about: If an employment contract has no due date, whether it is late cannot be determined.
CREATE VIEW undated_employment_contract AS SELECT * FROM people_contracts WHERE due_on IS NULL;

-- guide: Late employment contract
-- also: overdue employment contract
-- policy: PE-07
-- uses: people_contracts
-- about: An employment contract is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_employment_contract
-- also: major people incident
-- policy: PE-08
-- about: A major employment contract is one that is large, graded S1 and not exempt.
CREATE VIEW major_employment_contract AS SELECT * FROM people_contracts WHERE amount >= 8000 AND grade = 'S1' AND kind <> 'intern';

-- guide: Approving an employment contract
-- also: employment contract approval limit
-- policy: PE-09
-- uses: people_contracts
-- about: A line manager may approve an employment contract with a salary below 1,500. Anything from 1,500 up needs the people director.

-- guide: Escalating an employment contract
-- also: employment contract escalation
-- policy: PE-10
-- uses: people_contracts
-- about: If an employment contract graded S1 is still active 20 days after it was opened, it goes to the people director that day.

-- guide: Notice for ending an employment contract
-- also: employment contract notice period
-- policy: PE-11
-- uses: people_contracts
-- about: Ending an employment contract early takes 15 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an employment contract
-- also: employment contract credit, employment contract refund
-- policy: PE-12
-- uses: people_contracts
-- about: When people gets something wrong on an employment contract, the credit is 15% of its salary. It is never added to a customer's service credit.

-- guide: Region of an employment contract
-- also: employment contract home region
-- policy: PE-13
-- uses: people_contracts
-- about: Employment contracts belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of employment contracts
-- also: employment contract retention
-- policy: PE-14
-- uses: people_contracts
-- about: Records of employment contracts are kept for 5 years after they close, then deleted.

-- guide: Closing an employment contract
-- also: employment contract end date
-- policy: PE-15
-- uses: people_contracts
-- about: An employment contract counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_trip_claim
-- also: open trip claim
-- policy: TR-01
-- about: A trip claim is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_trip_claim AS SELECT * FROM travel_claims WHERE state IN ('A', 'G');

-- name: exempt_trip_claim
-- also: excluded trip claim
-- policy: TR-02
-- about: Trip claims of the kind "commuting" are exempt. Leave them out of every travel count, target and total.
CREATE VIEW exempt_trip_claim AS SELECT * FROM travel_claims WHERE kind = 'commuting';

-- name: large_trip_claim
-- also: high-value trip claim
-- policy: TR-03
-- about: A trip claim is large when its claimed amount is 5,000 or more.
CREATE VIEW large_trip_claim AS SELECT * FROM travel_claims WHERE amount >= 5000;

-- guide: Grade of a trip claim
-- also: trip claim service class
-- policy: TR-04
-- uses: travel_claims
-- about: Trip claims are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a trip claim
-- also: trip claim first reply target
-- policy: TR-05
-- uses: travel_claims
-- about: Travel replies to a trip claim within 10 working days for S1, 15 for S2 and 20 for S3.

-- name: undated_trip_claim
-- also: trip claim with no due date
-- policy: TR-06
-- about: If a trip claim has no due date, whether it is late cannot be determined.
CREATE VIEW undated_trip_claim AS SELECT * FROM travel_claims WHERE due_on IS NULL;

-- guide: Late trip claim
-- also: overdue trip claim
-- policy: TR-07
-- uses: travel_claims
-- about: A trip claim is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_trip_claim
-- also: major travel incident
-- policy: TR-08
-- about: A major trip claim is one that is large, graded S1 and not exempt.
CREATE VIEW major_trip_claim AS SELECT * FROM travel_claims WHERE amount >= 5000 AND grade = 'S1' AND kind <> 'commuting';

-- guide: Approving a trip claim
-- also: trip claim approval limit
-- policy: TR-09
-- uses: travel_claims
-- about: A line manager may approve a trip claim with a claimed amount below 500. Anything from 500 up needs the travel desk.

-- guide: Escalating a trip claim
-- also: trip claim escalation
-- policy: TR-10
-- uses: travel_claims
-- about: If a trip claim graded S1 is still active 30 days after it was opened, it goes to the travel desk that day.

-- guide: Notice for ending a trip claim
-- also: trip claim notice period
-- policy: TR-11
-- uses: travel_claims
-- about: Ending a trip claim early takes 60 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a trip claim
-- also: trip claim credit, trip claim refund
-- policy: TR-12
-- uses: travel_claims
-- about: When travel gets something wrong on a trip claim, the credit is 15% of its claimed amount. It is never added to a customer's service credit.

-- guide: Region of a trip claim
-- also: trip claim home region
-- policy: TR-13
-- uses: travel_claims
-- about: Trip claims belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of trip claims
-- also: trip claim retention
-- policy: TR-14
-- uses: travel_claims
-- about: Records of trip claims are kept for 5 years after they close, then deleted.

-- guide: Closing a trip claim
-- also: trip claim end date
-- policy: TR-15
-- uses: travel_claims
-- about: A trip claim counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_site_visit
-- also: open site visit
-- policy: FA-01
-- about: A site visit is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_site_visit AS SELECT * FROM fac_site_visits WHERE state IN ('A', 'G');

-- name: exempt_site_visit
-- also: excluded site visit
-- policy: FA-02
-- about: Site visits of the kind "tour" are exempt. Leave them out of every facilities count, target and total.
CREATE VIEW exempt_site_visit AS SELECT * FROM fac_site_visits WHERE kind = 'tour';

-- name: large_site_visit
-- also: high-value site visit
-- policy: FA-03
-- about: A site visit is large when its cost is 2,000 or more.
CREATE VIEW large_site_visit AS SELECT * FROM fac_site_visits WHERE amount >= 2000;

-- guide: Grade of a site visit
-- also: site visit service class
-- policy: FA-04
-- uses: fac_site_visits
-- about: Site visits are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a site visit
-- also: site visit first reply target
-- policy: FA-05
-- uses: fac_site_visits
-- about: Facilities replies to a site visit within 1 working day for S1, 5 for S2 and 20 for S3.

-- name: undated_site_visit
-- also: site visit with no due date
-- policy: FA-06
-- about: If a site visit has no due date, whether it is late cannot be determined.
CREATE VIEW undated_site_visit AS SELECT * FROM fac_site_visits WHERE due_on IS NULL;

-- guide: Late site visit
-- also: overdue site visit
-- policy: FA-07
-- uses: fac_site_visits
-- about: A site visit is late once more than 10 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_site_visit
-- also: major facilities incident
-- policy: FA-08
-- about: A major site visit is one that is large, graded S1 and not exempt.
CREATE VIEW major_site_visit AS SELECT * FROM fac_site_visits WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'tour';

-- guide: Approving a site visit
-- also: site visit approval limit
-- policy: FA-09
-- uses: fac_site_visits
-- about: A line manager may approve a site visit with a cost below 1,500. Anything from 1,500 up needs the facilities manager.

-- guide: Escalating a site visit
-- also: site visit escalation
-- policy: FA-10
-- uses: fac_site_visits
-- about: If a site visit graded S1 is still active 45 days after it was opened, it goes to the facilities manager that day.

-- guide: Notice for ending a site visit
-- also: site visit notice period
-- policy: FA-11
-- uses: fac_site_visits
-- about: Ending a site visit early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a site visit
-- also: site visit credit, site visit refund
-- policy: FA-12
-- uses: fac_site_visits
-- about: When facilities gets something wrong on a site visit, the credit is 3% of its cost. It is never added to a customer's service credit.

-- guide: Region of a site visit
-- also: site visit home region
-- policy: FA-13
-- uses: fac_site_visits
-- about: Site visits belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of site visits
-- also: site visit retention
-- policy: FA-14
-- uses: fac_site_visits
-- about: Records of site visits are kept for 5 years after they close, then deleted.

-- guide: Closing a site visit
-- also: site visit end date
-- policy: FA-15
-- uses: fac_site_visits
-- about: A site visit counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_security_event
-- also: open security event
-- policy: SE-01
-- about: A security event is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_security_event AS SELECT * FROM sec_events WHERE state IN ('A', 'G');

-- name: exempt_security_event
-- also: excluded security event
-- policy: SE-02
-- about: Security events of the kind "drill" are exempt. Leave them out of every information security count, target and total.
CREATE VIEW exempt_security_event AS SELECT * FROM sec_events WHERE kind = 'drill';

-- name: large_security_event
-- also: high-value security event
-- policy: SE-03
-- about: A security event is large when its estimated loss is 2,000 or more.
CREATE VIEW large_security_event AS SELECT * FROM sec_events WHERE amount >= 2000;

-- guide: Grade of a security event
-- also: security event service class
-- policy: SE-04
-- uses: sec_events
-- about: Security events are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a security event
-- also: security event first reply target
-- policy: SE-05
-- uses: sec_events
-- about: Information security replies to a security event within 2 working days for S1, 5 for S2 and 8 for S3.

-- name: undated_security_event
-- also: security event with no due date
-- policy: SE-06
-- about: If a security event has no due date, whether it is late cannot be determined.
CREATE VIEW undated_security_event AS SELECT * FROM sec_events WHERE due_on IS NULL;

-- guide: Late security event
-- also: overdue security event
-- policy: SE-07
-- uses: sec_events
-- about: A security event is late once more than 10 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_security_event
-- also: major information security incident
-- policy: SE-08
-- about: A major security event is one that is large, graded S1 and not exempt.
CREATE VIEW major_security_event AS SELECT * FROM sec_events WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'drill';

-- guide: Approving a security event
-- also: security event approval limit
-- policy: SE-09
-- uses: sec_events
-- about: A line manager may approve a security event with a estimated loss below 500. Anything from 500 up needs the security lead.

-- guide: Escalating a security event
-- also: security event escalation
-- policy: SE-10
-- uses: sec_events
-- about: If a security event graded S1 is still active 30 days after it was opened, it goes to the security lead that day.

-- guide: Notice for ending a security event
-- also: security event notice period
-- policy: SE-11
-- uses: sec_events
-- about: Ending a security event early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a security event
-- also: security event credit, security event refund
-- policy: SE-12
-- uses: sec_events
-- about: When information security gets something wrong on a security event, the credit is 3% of its estimated loss. It is never added to a customer's service credit.

-- guide: Region of a security event
-- also: security event home region
-- policy: SE-13
-- uses: sec_events
-- about: Security events belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of security events
-- also: security event retention
-- policy: SE-14
-- uses: sec_events
-- about: Records of security events are kept for 5 years after they close, then deleted.

-- guide: Closing a security event
-- also: security event end date
-- policy: SE-15
-- uses: sec_events
-- about: A security event counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_dispute
-- also: open dispute
-- policy: LE-01
-- about: A dispute is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_dispute AS SELECT * FROM legal_disputes WHERE state IN ('A', 'G');

-- name: exempt_dispute
-- also: excluded dispute
-- policy: LE-02
-- about: Disputes of the kind "enquiry" are exempt. Leave them out of every legal count, target and total.
CREATE VIEW exempt_dispute AS SELECT * FROM legal_disputes WHERE kind = 'enquiry';

-- name: large_dispute
-- also: high-value dispute
-- policy: LE-03
-- about: A dispute is large when its amount in dispute is 8,000 or more.
CREATE VIEW large_dispute AS SELECT * FROM legal_disputes WHERE amount >= 8000;

-- guide: Grade of a dispute
-- also: dispute service class
-- policy: LE-04
-- uses: legal_disputes
-- about: Disputes are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a dispute
-- also: dispute first reply target
-- policy: LE-05
-- uses: legal_disputes
-- about: Legal replies to a dispute within 3 working days for S1, 8 for S2 and 15 for S3.

-- name: undated_dispute
-- also: dispute with no due date
-- policy: LE-06
-- about: If a dispute has no due date, whether it is late cannot be determined.
CREATE VIEW undated_dispute AS SELECT * FROM legal_disputes WHERE due_on IS NULL;

-- guide: Late dispute
-- also: overdue dispute
-- policy: LE-07
-- uses: legal_disputes
-- about: A dispute is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_dispute
-- also: major legal incident
-- policy: LE-08
-- about: A major dispute is one that is large, graded S1 and not exempt.
CREATE VIEW major_dispute AS SELECT * FROM legal_disputes WHERE amount >= 8000 AND grade = 'S1' AND kind <> 'enquiry';

-- guide: Approving a dispute
-- also: dispute approval limit
-- policy: LE-09
-- uses: legal_disputes
-- about: A line manager may approve a dispute with a amount in dispute below 1,500. Anything from 1,500 up needs the general counsel.

-- guide: Escalating a dispute
-- also: dispute escalation
-- policy: LE-10
-- uses: legal_disputes
-- about: If a dispute graded S1 is still active 45 days after it was opened, it goes to the general counsel that day.

-- guide: Notice for ending a dispute
-- also: dispute notice period
-- policy: LE-11
-- uses: legal_disputes
-- about: Ending a dispute early takes 60 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a dispute
-- also: dispute credit, dispute refund
-- policy: LE-12
-- uses: legal_disputes
-- about: When legal gets something wrong on a dispute, the credit is 8% of its amount in dispute. It is never added to a customer's service credit.

-- guide: Region of a dispute
-- also: dispute home region
-- policy: LE-13
-- uses: legal_disputes
-- about: Disputes belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of disputes
-- also: dispute retention
-- policy: LE-14
-- uses: legal_disputes
-- about: Records of disputes are kept for 6 years after they close, then deleted.

-- guide: Closing a dispute
-- also: dispute end date
-- policy: LE-15
-- uses: legal_disputes
-- about: A dispute counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_campaign
-- also: open campaign
-- policy: MA-01
-- about: A campaign is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_campaign AS SELECT * FROM mkt_campaigns WHERE state IN ('A', 'G');

-- name: exempt_campaign
-- also: excluded campaign
-- policy: MA-02
-- about: Campaigns of the kind "internal" are exempt. Leave them out of every marketing count, target and total.
CREATE VIEW exempt_campaign AS SELECT * FROM mkt_campaigns WHERE kind = 'internal';

-- name: large_campaign
-- also: high-value campaign
-- policy: MA-03
-- about: A campaign is large when its budget is 2,000 or more.
CREATE VIEW large_campaign AS SELECT * FROM mkt_campaigns WHERE amount >= 2000;

-- guide: Grade of a campaign
-- also: campaign service class
-- policy: MA-04
-- uses: mkt_campaigns
-- about: Campaigns are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a campaign
-- also: campaign first reply target
-- policy: MA-05
-- uses: mkt_campaigns
-- about: Marketing replies to a campaign within 3 working days for S1, 10 for S2 and 15 for S3.

-- name: undated_campaign
-- also: campaign with no due date
-- policy: MA-06
-- about: If a campaign has no due date, whether it is late cannot be determined.
CREATE VIEW undated_campaign AS SELECT * FROM mkt_campaigns WHERE due_on IS NULL;

-- guide: Late campaign
-- also: overdue campaign
-- policy: MA-07
-- uses: mkt_campaigns
-- about: A campaign is late once more than 7 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_campaign
-- also: major marketing incident
-- policy: MA-08
-- about: A major campaign is one that is large, graded S1 and not exempt.
CREATE VIEW major_campaign AS SELECT * FROM mkt_campaigns WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'internal';

-- guide: Approving a campaign
-- also: campaign approval limit
-- policy: MA-09
-- uses: mkt_campaigns
-- about: A line manager may approve a campaign with a budget below 500. Anything from 500 up needs the marketing director.

-- guide: Escalating a campaign
-- also: campaign escalation
-- policy: MA-10
-- uses: mkt_campaigns
-- about: If a campaign graded S1 is still active 20 days after it was opened, it goes to the marketing director that day.

-- guide: Notice for ending a campaign
-- also: campaign notice period
-- policy: MA-11
-- uses: mkt_campaigns
-- about: Ending a campaign early takes 15 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a campaign
-- also: campaign credit, campaign refund
-- policy: MA-12
-- uses: mkt_campaigns
-- about: When marketing gets something wrong on a campaign, the credit is 8% of its budget. It is never added to a customer's service credit.

-- guide: Region of a campaign
-- also: campaign home region
-- policy: MA-13
-- uses: mkt_campaigns
-- about: Campaigns belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of campaigns
-- also: campaign retention
-- policy: MA-14
-- uses: mkt_campaigns
-- about: Records of campaigns are kept for 6 years after they close, then deleted.

-- guide: Closing a campaign
-- also: campaign end date
-- policy: MA-15
-- uses: mkt_campaigns
-- about: A campaign counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_referral_deal
-- also: open referral deal
-- policy: PA-01
-- about: A referral deal is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_referral_deal AS SELECT * FROM partner_deals WHERE state IN ('A', 'G');

-- name: exempt_referral_deal
-- also: excluded referral deal
-- policy: PA-02
-- about: Referral deals of the kind "goodwill" are exempt. Leave them out of every partnerships count, target and total.
CREATE VIEW exempt_referral_deal AS SELECT * FROM partner_deals WHERE kind = 'goodwill';

-- name: large_referral_deal
-- also: high-value referral deal
-- policy: PA-03
-- about: A referral deal is large when its deal value is 12,000 or more.
CREATE VIEW large_referral_deal AS SELECT * FROM partner_deals WHERE amount >= 12000;

-- guide: Grade of a referral deal
-- also: referral deal service class
-- policy: PA-04
-- uses: partner_deals
-- about: Referral deals are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a referral deal
-- also: referral deal first reply target
-- policy: PA-05
-- uses: partner_deals
-- about: Partnerships replies to a referral deal within 1 working day for S1, 2 for S2 and 5 for S3.

-- name: undated_referral_deal
-- also: referral deal with no due date
-- policy: PA-06
-- about: If a referral deal has no due date, whether it is late cannot be determined.
CREATE VIEW undated_referral_deal AS SELECT * FROM partner_deals WHERE due_on IS NULL;

-- guide: Late referral deal
-- also: overdue referral deal
-- policy: PA-07
-- uses: partner_deals
-- about: A referral deal is late once more than 7 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_referral_deal
-- also: major partnerships incident
-- policy: PA-08
-- about: A major referral deal is one that is large, graded S1 and not exempt.
CREATE VIEW major_referral_deal AS SELECT * FROM partner_deals WHERE amount >= 12000 AND grade = 'S1' AND kind <> 'goodwill';

-- guide: Approving a referral deal
-- also: referral deal approval limit
-- policy: PA-09
-- uses: partner_deals
-- about: A line manager may approve a referral deal with a deal value below 1,500. Anything from 1,500 up needs the partnerships lead.

-- guide: Escalating a referral deal
-- also: referral deal escalation
-- policy: PA-10
-- uses: partner_deals
-- about: If a referral deal graded S1 is still active 30 days after it was opened, it goes to the partnerships lead that day.

-- guide: Notice for ending a referral deal
-- also: referral deal notice period
-- policy: PA-11
-- uses: partner_deals
-- about: Ending a referral deal early takes 45 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a referral deal
-- also: referral deal credit, referral deal refund
-- policy: PA-12
-- uses: partner_deals
-- about: When partnerships gets something wrong on a referral deal, the credit is 12% of its deal value. It is never added to a customer's service credit.

-- guide: Region of a referral deal
-- also: referral deal home region
-- policy: PA-13
-- uses: partner_deals
-- about: Referral deals belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of referral deals
-- also: referral deal retention
-- policy: PA-14
-- uses: partner_deals
-- about: Records of referral deals are kept for 5 years after they close, then deleted.

-- guide: Closing a referral deal
-- also: referral deal end date
-- policy: PA-15
-- uses: partner_deals
-- about: A referral deal counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_invoice
-- also: open invoice
-- policy: RE-01
-- about: An invoice is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_invoice AS SELECT * FROM ar_invoices WHERE state IN ('A', 'G');

-- name: exempt_invoice
-- also: excluded invoice
-- policy: RE-02
-- about: Invoices of the kind "internal" are exempt. Leave them out of every receivables count, target and total.
CREATE VIEW exempt_invoice AS SELECT * FROM ar_invoices WHERE kind = 'internal';

-- name: large_invoice
-- also: high-value invoice
-- policy: RE-03
-- about: An invoice is large when its invoice total is 8,000 or more.
CREATE VIEW large_invoice AS SELECT * FROM ar_invoices WHERE amount >= 8000;

-- guide: Grade of an invoice
-- also: invoice service class
-- policy: RE-04
-- uses: ar_invoices
-- about: Invoices are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an invoice
-- also: invoice first reply target
-- policy: RE-05
-- uses: ar_invoices
-- about: Receivables replies to an invoice within 2 working days for S1, 5 for S2 and 8 for S3.

-- name: undated_invoice
-- also: invoice with no due date
-- policy: RE-06
-- about: If an invoice has no due date, whether it is late cannot be determined.
CREATE VIEW undated_invoice AS SELECT * FROM ar_invoices WHERE due_on IS NULL;

-- guide: Late invoice
-- also: overdue invoice
-- policy: RE-07
-- uses: ar_invoices
-- about: An invoice is late once more than 14 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_invoice
-- also: major receivables incident
-- policy: RE-08
-- about: A major invoice is one that is large, graded S1 and not exempt.
CREATE VIEW major_invoice AS SELECT * FROM ar_invoices WHERE amount >= 8000 AND grade = 'S1' AND kind <> 'internal';

-- guide: Approving an invoice
-- also: invoice approval limit
-- policy: RE-09
-- uses: ar_invoices
-- about: A line manager may approve an invoice with an invoice total below 1,500. Anything from 1,500 up needs the credit controller.

-- guide: Escalating an invoice
-- also: invoice escalation
-- policy: RE-10
-- uses: ar_invoices
-- about: If an invoice graded S1 is still active 20 days after it was opened, it goes to the credit controller that day.

-- guide: Notice for ending an invoice
-- also: invoice notice period
-- policy: RE-11
-- uses: ar_invoices
-- about: Ending an invoice early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an invoice
-- also: invoice credit, invoice refund
-- policy: RE-12
-- uses: ar_invoices
-- about: When receivables gets something wrong on an invoice, the credit is 12% of its invoice total. It is never added to a customer's service credit.

-- guide: Region of an invoice
-- also: invoice home region
-- policy: RE-13
-- uses: ar_invoices
-- about: Invoices belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of invoices
-- also: invoice retention
-- policy: RE-14
-- uses: ar_invoices
-- about: Records of invoices are kept for 7 years after they close, then deleted.

-- guide: Closing an invoice
-- also: invoice end date
-- policy: RE-15
-- uses: ar_invoices
-- about: An invoice counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_pay_adjustment
-- also: open pay adjustment
-- policy: PY-01
-- about: A pay adjustment is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_pay_adjustment AS SELECT * FROM pay_adjustments WHERE state IN ('A', 'G');

-- name: exempt_pay_adjustment
-- also: excluded pay adjustment
-- policy: PY-02
-- about: Pay adjustments of the kind "correction" are exempt. Leave them out of every payroll count, target and total.
CREATE VIEW exempt_pay_adjustment AS SELECT * FROM pay_adjustments WHERE kind = 'correction';

-- name: large_pay_adjustment
-- also: high-value pay adjustment
-- policy: PY-03
-- about: A pay adjustment is large when its gross amount is 2,000 or more.
CREATE VIEW large_pay_adjustment AS SELECT * FROM pay_adjustments WHERE amount >= 2000;

-- guide: Grade of a pay adjustment
-- also: pay adjustment service class
-- policy: PY-04
-- uses: pay_adjustments
-- about: Pay adjustments are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a pay adjustment
-- also: pay adjustment first reply target
-- policy: PY-05
-- uses: pay_adjustments
-- about: Payroll replies to a pay adjustment within 3 working days for S1, 5 for S2 and 8 for S3.

-- name: undated_pay_adjustment
-- also: pay adjustment with no due date
-- policy: PY-06
-- about: If a pay adjustment has no due date, whether it is late cannot be determined.
CREATE VIEW undated_pay_adjustment AS SELECT * FROM pay_adjustments WHERE due_on IS NULL;

-- guide: Late pay adjustment
-- also: overdue pay adjustment
-- policy: PY-07
-- uses: pay_adjustments
-- about: A pay adjustment is late once more than 10 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_pay_adjustment
-- also: major payroll incident
-- policy: PY-08
-- about: A major pay adjustment is one that is large, graded S1 and not exempt.
CREATE VIEW major_pay_adjustment AS SELECT * FROM pay_adjustments WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'correction';

-- guide: Approving a pay adjustment
-- also: pay adjustment approval limit
-- policy: PY-09
-- uses: pay_adjustments
-- about: A line manager may approve a pay adjustment with a gross amount below 900. Anything from 900 up needs the payroll manager.

-- guide: Escalating a pay adjustment
-- also: pay adjustment escalation
-- policy: PY-10
-- uses: pay_adjustments
-- about: If a pay adjustment graded S1 is still active 20 days after it was opened, it goes to the payroll manager that day.

-- guide: Notice for ending a pay adjustment
-- also: pay adjustment notice period
-- policy: PY-11
-- uses: pay_adjustments
-- about: Ending a pay adjustment early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a pay adjustment
-- also: pay adjustment credit, pay adjustment refund
-- policy: PY-12
-- uses: pay_adjustments
-- about: When payroll gets something wrong on a pay adjustment, the credit is 5% of its gross amount. It is never added to a customer's service credit.

-- guide: Region of a pay adjustment
-- also: pay adjustment home region
-- policy: PY-13
-- uses: pay_adjustments
-- about: Pay adjustments belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of pay adjustments
-- also: pay adjustment retention
-- policy: PY-14
-- uses: pay_adjustments
-- about: Records of pay adjustments are kept for 6 years after they close, then deleted.

-- guide: Closing a pay adjustment
-- also: pay adjustment end date
-- policy: PY-15
-- uses: pay_adjustments
-- about: A pay adjustment counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_course_booking
-- also: open course booking
-- policy: LD-01
-- about: A course booking is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_course_booking AS SELECT * FROM training_bookings WHERE state IN ('A', 'G');

-- name: exempt_course_booking
-- also: excluded course booking
-- policy: LD-02
-- about: Course bookings of the kind "induction" are exempt. Leave them out of every training count, target and total.
CREATE VIEW exempt_course_booking AS SELECT * FROM training_bookings WHERE kind = 'induction';

-- name: large_course_booking
-- also: high-value course booking
-- policy: LD-03
-- about: A course booking is large when its course fee is 2,000 or more.
CREATE VIEW large_course_booking AS SELECT * FROM training_bookings WHERE amount >= 2000;

-- guide: Grade of a course booking
-- also: course booking service class
-- policy: LD-04
-- uses: training_bookings
-- about: Course bookings are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a course booking
-- also: course booking first reply target
-- policy: LD-05
-- uses: training_bookings
-- about: Training replies to a course booking within 5 working days for S1, 8 for S2 and 10 for S3.

-- name: undated_course_booking
-- also: course booking with no due date
-- policy: LD-06
-- about: If a course booking has no due date, whether it is late cannot be determined.
CREATE VIEW undated_course_booking AS SELECT * FROM training_bookings WHERE due_on IS NULL;

-- guide: Late course booking
-- also: overdue course booking
-- policy: LD-07
-- uses: training_bookings
-- about: A course booking is late once more than 7 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_course_booking
-- also: major training incident
-- policy: LD-08
-- about: A major course booking is one that is large, graded S1 and not exempt.
CREATE VIEW major_course_booking AS SELECT * FROM training_bookings WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'induction';

-- guide: Approving a course booking
-- also: course booking approval limit
-- policy: LD-09
-- uses: training_bookings
-- about: A line manager may approve a course booking with a course fee below 500. Anything from 500 up needs the training manager.

-- guide: Escalating a course booking
-- also: course booking escalation
-- policy: LD-10
-- uses: training_bookings
-- about: If a course booking graded S1 is still active 30 days after it was opened, it goes to the training manager that day.

-- guide: Notice for ending a course booking
-- also: course booking notice period
-- policy: LD-11
-- uses: training_bookings
-- about: Ending a course booking early takes 15 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a course booking
-- also: course booking credit, course booking refund
-- policy: LD-12
-- uses: training_bookings
-- about: When training gets something wrong on a course booking, the credit is 12% of its course fee. It is never added to a customer's service credit.

-- guide: Region of a course booking
-- also: course booking home region
-- policy: LD-13
-- uses: training_bookings
-- about: Course bookings belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of course bookings
-- also: course booking retention
-- policy: LD-14
-- uses: training_bookings
-- about: Records of course bookings are kept for 6 years after they close, then deleted.

-- guide: Closing a course booking
-- also: course booking end date
-- policy: LD-15
-- uses: training_bookings
-- about: A course booking counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_equipment_loan
-- also: open equipment loan
-- policy: EQ-01
-- about: An equipment loan is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_equipment_loan AS SELECT * FROM eq_loans WHERE state IN ('A', 'G');

-- name: exempt_equipment_loan
-- also: excluded equipment loan
-- policy: EQ-02
-- about: Equipment loans of the kind "spare" are exempt. Leave them out of every equipment count, target and total.
CREATE VIEW exempt_equipment_loan AS SELECT * FROM eq_loans WHERE kind = 'spare';

-- name: large_equipment_loan
-- also: high-value equipment loan
-- policy: EQ-03
-- about: An equipment loan is large when its replacement value is 5,000 or more.
CREATE VIEW large_equipment_loan AS SELECT * FROM eq_loans WHERE amount >= 5000;

-- guide: Grade of an equipment loan
-- also: equipment loan service class
-- policy: EQ-04
-- uses: eq_loans
-- about: Equipment loans are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an equipment loan
-- also: equipment loan first reply target
-- policy: EQ-05
-- uses: eq_loans
-- about: Equipment replies to an equipment loan within 5 working days for S1, 15 for S2 and 30 for S3.

-- name: undated_equipment_loan
-- also: equipment loan with no due date
-- policy: EQ-06
-- about: If an equipment loan has no due date, whether it is late cannot be determined.
CREATE VIEW undated_equipment_loan AS SELECT * FROM eq_loans WHERE due_on IS NULL;

-- guide: Late equipment loan
-- also: overdue equipment loan
-- policy: EQ-07
-- uses: eq_loans
-- about: An equipment loan is late once more than 7 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_equipment_loan
-- also: major equipment incident
-- policy: EQ-08
-- about: A major equipment loan is one that is large, graded S1 and not exempt.
CREATE VIEW major_equipment_loan AS SELECT * FROM eq_loans WHERE amount >= 5000 AND grade = 'S1' AND kind <> 'spare';

-- guide: Approving an equipment loan
-- also: equipment loan approval limit
-- policy: EQ-09
-- uses: eq_loans
-- about: A line manager may approve an equipment loan with a replacement value below 1,500. Anything from 1,500 up needs the equipment desk.

-- guide: Escalating an equipment loan
-- also: equipment loan escalation
-- policy: EQ-10
-- uses: eq_loans
-- about: If an equipment loan graded S1 is still active 30 days after it was opened, it goes to the equipment desk that day.

-- guide: Notice for ending an equipment loan
-- also: equipment loan notice period
-- policy: EQ-11
-- uses: eq_loans
-- about: Ending an equipment loan early takes 45 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an equipment loan
-- also: equipment loan credit, equipment loan refund
-- policy: EQ-12
-- uses: eq_loans
-- about: When equipment gets something wrong on an equipment loan, the credit is 3% of its replacement value. It is never added to a customer's service credit.

-- guide: Region of an equipment loan
-- also: equipment loan home region
-- policy: EQ-13
-- uses: eq_loans
-- about: Equipment loans belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of equipment loans
-- also: equipment loan retention
-- policy: EQ-14
-- uses: eq_loans
-- about: Records of equipment loans are kept for 6 years after they close, then deleted.

-- guide: Closing an equipment loan
-- also: equipment loan end date
-- policy: EQ-15
-- uses: eq_loans
-- about: An equipment loan counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_insurance_claim
-- also: open insurance claim
-- policy: IN-01
-- about: An insurance claim is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_insurance_claim AS SELECT * FROM ins_claims WHERE state IN ('A', 'G');

-- name: exempt_insurance_claim
-- also: excluded insurance claim
-- policy: IN-02
-- about: Insurance claims of the kind "query" are exempt. Leave them out of every insurance count, target and total.
CREATE VIEW exempt_insurance_claim AS SELECT * FROM ins_claims WHERE kind = 'query';

-- name: large_insurance_claim
-- also: high-value insurance claim
-- policy: IN-03
-- about: An insurance claim is large when its claim value is 12,000 or more.
CREATE VIEW large_insurance_claim AS SELECT * FROM ins_claims WHERE amount >= 12000;

-- guide: Grade of an insurance claim
-- also: insurance claim service class
-- policy: IN-04
-- uses: ins_claims
-- about: Insurance claims are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an insurance claim
-- also: insurance claim first reply target
-- policy: IN-05
-- uses: ins_claims
-- about: Insurance replies to an insurance claim within 5 working days for S1, 20 for S2 and 30 for S3.

-- name: undated_insurance_claim
-- also: insurance claim with no due date
-- policy: IN-06
-- about: If an insurance claim has no due date, whether it is late cannot be determined.
CREATE VIEW undated_insurance_claim AS SELECT * FROM ins_claims WHERE due_on IS NULL;

-- guide: Late insurance claim
-- also: overdue insurance claim
-- policy: IN-07
-- uses: ins_claims
-- about: An insurance claim is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_insurance_claim
-- also: major insurance incident
-- policy: IN-08
-- about: A major insurance claim is one that is large, graded S1 and not exempt.
CREATE VIEW major_insurance_claim AS SELECT * FROM ins_claims WHERE amount >= 12000 AND grade = 'S1' AND kind <> 'query';

-- guide: Approving an insurance claim
-- also: insurance claim approval limit
-- policy: IN-09
-- uses: ins_claims
-- about: A line manager may approve an insurance claim with a claim value below 900. Anything from 900 up needs the risk manager.

-- guide: Escalating an insurance claim
-- also: insurance claim escalation
-- policy: IN-10
-- uses: ins_claims
-- about: If an insurance claim graded S1 is still active 45 days after it was opened, it goes to the risk manager that day.

-- guide: Notice for ending an insurance claim
-- also: insurance claim notice period
-- policy: IN-11
-- uses: ins_claims
-- about: Ending an insurance claim early takes 15 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an insurance claim
-- also: insurance claim credit, insurance claim refund
-- policy: IN-12
-- uses: ins_claims
-- about: When insurance gets something wrong on an insurance claim, the credit is 5% of its claim value. It is never added to a customer's service credit.

-- guide: Region of an insurance claim
-- also: insurance claim home region
-- policy: IN-13
-- uses: ins_claims
-- about: Insurance claims belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of insurance claims
-- also: insurance claim retention
-- policy: IN-14
-- uses: ins_claims
-- about: Records of insurance claims are kept for 3 years after they close, then deleted.

-- guide: Closing an insurance claim
-- also: insurance claim end date
-- policy: IN-15
-- uses: ins_claims
-- about: An insurance claim counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_customer_study
-- also: open customer study
-- policy: RS-01
-- about: A customer study is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_customer_study AS SELECT * FROM research_studies WHERE state IN ('A', 'G');

-- name: exempt_customer_study
-- also: excluded customer study
-- policy: RS-02
-- about: Customer studies of the kind "pilot" are exempt. Leave them out of every research count, target and total.
CREATE VIEW exempt_customer_study AS SELECT * FROM research_studies WHERE kind = 'pilot';

-- name: large_customer_study
-- also: high-value customer study
-- policy: RS-03
-- about: A customer study is large when its incentive cost is 5,000 or more.
CREATE VIEW large_customer_study AS SELECT * FROM research_studies WHERE amount >= 5000;

-- guide: Grade of a customer study
-- also: customer study service class
-- policy: RS-04
-- uses: research_studies
-- about: Customer studies are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a customer study
-- also: customer study first reply target
-- policy: RS-05
-- uses: research_studies
-- about: Research replies to a customer study within 5 working days for S1, 10 for S2 and 20 for S3.

-- name: undated_customer_study
-- also: customer study with no due date
-- policy: RS-06
-- about: If a customer study has no due date, whether it is late cannot be determined.
CREATE VIEW undated_customer_study AS SELECT * FROM research_studies WHERE due_on IS NULL;

-- guide: Late customer study
-- also: overdue customer study
-- policy: RS-07
-- uses: research_studies
-- about: A customer study is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_customer_study
-- also: major research incident
-- policy: RS-08
-- about: A major customer study is one that is large, graded S1 and not exempt.
CREATE VIEW major_customer_study AS SELECT * FROM research_studies WHERE amount >= 5000 AND grade = 'S1' AND kind <> 'pilot';

-- guide: Approving a customer study
-- also: customer study approval limit
-- policy: RS-09
-- uses: research_studies
-- about: A line manager may approve a customer study with a incentive cost below 500. Anything from 500 up needs the research lead.

-- guide: Escalating a customer study
-- also: customer study escalation
-- policy: RS-10
-- uses: research_studies
-- about: If a customer study graded S1 is still active 45 days after it was opened, it goes to the research lead that day.

-- guide: Notice for ending a customer study
-- also: customer study notice period
-- policy: RS-11
-- uses: research_studies
-- about: Ending a customer study early takes 45 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a customer study
-- also: customer study credit, customer study refund
-- policy: RS-12
-- uses: research_studies
-- about: When research gets something wrong on a customer study, the credit is 12% of its incentive cost. It is never added to a customer's service credit.

-- guide: Region of a customer study
-- also: customer study home region
-- policy: RS-13
-- uses: research_studies
-- about: Customer studies belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of customer studies
-- also: customer study retention
-- policy: RS-14
-- uses: research_studies
-- about: Records of customer studies are kept for 7 years after they close, then deleted.

-- guide: Closing a customer study
-- also: customer study end date
-- policy: RS-15
-- uses: research_studies
-- about: A customer study counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_vacancy
-- also: open vacancy
-- policy: RC-01
-- about: A vacancy is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_vacancy AS SELECT * FROM hiring_vacancies WHERE state IN ('A', 'G');

-- name: exempt_vacancy
-- also: excluded vacancy
-- policy: RC-02
-- about: Vacancies of the kind "speculative" are exempt. Leave them out of every recruitment count, target and total.
CREATE VIEW exempt_vacancy AS SELECT * FROM hiring_vacancies WHERE kind = 'speculative';

-- name: large_vacancy
-- also: high-value vacancy
-- policy: RC-03
-- about: A vacancy is large when its agency fee is 5,000 or more.
CREATE VIEW large_vacancy AS SELECT * FROM hiring_vacancies WHERE amount >= 5000;

-- guide: Grade of a vacancy
-- also: vacancy service class
-- policy: RC-04
-- uses: hiring_vacancies
-- about: Vacancies are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a vacancy
-- also: vacancy first reply target
-- policy: RC-05
-- uses: hiring_vacancies
-- about: Recruitment replies to a vacancy within 3 working days for S1, 10 for S2 and 15 for S3.

-- name: undated_vacancy
-- also: vacancy with no due date
-- policy: RC-06
-- about: If a vacancy has no due date, whether it is late cannot be determined.
CREATE VIEW undated_vacancy AS SELECT * FROM hiring_vacancies WHERE due_on IS NULL;

-- guide: Late vacancy
-- also: overdue vacancy
-- policy: RC-07
-- uses: hiring_vacancies
-- about: A vacancy is late once more than 10 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_vacancy
-- also: major recruitment incident
-- policy: RC-08
-- about: A major vacancy is one that is large, graded S1 and not exempt.
CREATE VIEW major_vacancy AS SELECT * FROM hiring_vacancies WHERE amount >= 5000 AND grade = 'S1' AND kind <> 'speculative';

-- guide: Approving a vacancy
-- also: vacancy approval limit
-- policy: RC-09
-- uses: hiring_vacancies
-- about: A line manager may approve a vacancy with a agency fee below 900. Anything from 900 up needs the hiring lead.

-- guide: Escalating a vacancy
-- also: vacancy escalation
-- policy: RC-10
-- uses: hiring_vacancies
-- about: If a vacancy graded S1 is still active 20 days after it was opened, it goes to the hiring lead that day.

-- guide: Notice for ending a vacancy
-- also: vacancy notice period
-- policy: RC-11
-- uses: hiring_vacancies
-- about: Ending a vacancy early takes 45 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a vacancy
-- also: vacancy credit, vacancy refund
-- policy: RC-12
-- uses: hiring_vacancies
-- about: When recruitment gets something wrong on a vacancy, the credit is 5% of its agency fee. It is never added to a customer's service credit.

-- guide: Region of a vacancy
-- also: vacancy home region
-- policy: RC-13
-- uses: hiring_vacancies
-- about: Vacancies belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of vacancies
-- also: vacancy retention
-- policy: RC-14
-- uses: hiring_vacancies
-- about: Records of vacancies are kept for 6 years after they close, then deleted.

-- guide: Closing a vacancy
-- also: vacancy end date
-- policy: RC-15
-- uses: hiring_vacancies
-- about: A vacancy counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_event_booking
-- also: open event booking
-- policy: EV-01
-- about: An event booking is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_event_booking AS SELECT * FROM event_bookings WHERE state IN ('A', 'G');

-- name: exempt_event_booking
-- also: excluded event booking
-- policy: EV-02
-- about: Event bookings of the kind "social" are exempt. Leave them out of every events count, target and total.
CREATE VIEW exempt_event_booking AS SELECT * FROM event_bookings WHERE kind = 'social';

-- name: large_event_booking
-- also: high-value event booking
-- policy: EV-03
-- about: An event booking is large when its booking cost is 12,000 or more.
CREATE VIEW large_event_booking AS SELECT * FROM event_bookings WHERE amount >= 12000;

-- guide: Grade of an event booking
-- also: event booking service class
-- policy: EV-04
-- uses: event_bookings
-- about: Event bookings are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an event booking
-- also: event booking first reply target
-- policy: EV-05
-- uses: event_bookings
-- about: Events replies to an event booking within 2 working days for S1, 8 for S2 and 20 for S3.

-- name: undated_event_booking
-- also: event booking with no due date
-- policy: EV-06
-- about: If an event booking has no due date, whether it is late cannot be determined.
CREATE VIEW undated_event_booking AS SELECT * FROM event_bookings WHERE due_on IS NULL;

-- guide: Late event booking
-- also: overdue event booking
-- policy: EV-07
-- uses: event_bookings
-- about: An event booking is late once more than 10 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_event_booking
-- also: major events incident
-- policy: EV-08
-- about: A major event booking is one that is large, graded S1 and not exempt.
CREATE VIEW major_event_booking AS SELECT * FROM event_bookings WHERE amount >= 12000 AND grade = 'S1' AND kind <> 'social';

-- guide: Approving an event booking
-- also: event booking approval limit
-- policy: EV-09
-- uses: event_bookings
-- about: A line manager may approve an event booking with a booking cost below 1,500. Anything from 1,500 up needs the events manager.

-- guide: Escalating an event booking
-- also: event booking escalation
-- policy: EV-10
-- uses: event_bookings
-- about: If an event booking graded S1 is still active 20 days after it was opened, it goes to the events manager that day.

-- guide: Notice for ending an event booking
-- also: event booking notice period
-- policy: EV-11
-- uses: event_bookings
-- about: Ending an event booking early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an event booking
-- also: event booking credit, event booking refund
-- policy: EV-12
-- uses: event_bookings
-- about: When events gets something wrong on an event booking, the credit is 5% of its booking cost. It is never added to a customer's service credit.

-- guide: Region of an event booking
-- also: event booking home region
-- policy: EV-13
-- uses: event_bookings
-- about: Event bookings belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of event bookings
-- also: event booking retention
-- policy: EV-14
-- uses: event_bookings
-- about: Records of event bookings are kept for 6 years after they close, then deleted.

-- guide: Closing an event booking
-- also: event booking end date
-- policy: EV-15
-- uses: event_bookings
-- about: An event booking counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_data_request
-- also: open data request
-- policy: DP-01
-- about: A data request is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_data_request AS SELECT * FROM dp_requests WHERE state IN ('A', 'G');

-- name: exempt_data_request
-- also: excluded data request
-- policy: DP-02
-- about: Data requests of the kind "test" are exempt. Leave them out of every data protection count, target and total.
CREATE VIEW exempt_data_request AS SELECT * FROM dp_requests WHERE kind = 'test';

-- name: large_data_request
-- also: high-value data request
-- policy: DP-03
-- about: A data request is large when its handling cost is 2,000 or more.
CREATE VIEW large_data_request AS SELECT * FROM dp_requests WHERE amount >= 2000;

-- guide: Grade of a data request
-- also: data request service class
-- policy: DP-04
-- uses: dp_requests
-- about: Data requests are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for a data request
-- also: data request first reply target
-- policy: DP-05
-- uses: dp_requests
-- about: Data protection replies to a data request within 3 working days for S1, 5 for S2 and 10 for S3.

-- name: undated_data_request
-- also: data request with no due date
-- policy: DP-06
-- about: If a data request has no due date, whether it is late cannot be determined.
CREATE VIEW undated_data_request AS SELECT * FROM dp_requests WHERE due_on IS NULL;

-- guide: Late data request
-- also: overdue data request
-- policy: DP-07
-- uses: dp_requests
-- about: A data request is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_data_request
-- also: major data protection incident
-- policy: DP-08
-- about: A major data request is one that is large, graded S1 and not exempt.
CREATE VIEW major_data_request AS SELECT * FROM dp_requests WHERE amount >= 2000 AND grade = 'S1' AND kind <> 'test';

-- guide: Approving a data request
-- also: data request approval limit
-- policy: DP-09
-- uses: dp_requests
-- about: A line manager may approve a data request with a handling cost below 1,500. Anything from 1,500 up needs the data protection officer.

-- guide: Escalating a data request
-- also: data request escalation
-- policy: DP-10
-- uses: dp_requests
-- about: If a data request graded S1 is still active 20 days after it was opened, it goes to the data protection officer that day.

-- guide: Notice for ending a data request
-- also: data request notice period
-- policy: DP-11
-- uses: dp_requests
-- about: Ending a data request early takes 21 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on a data request
-- also: data request credit, data request refund
-- policy: DP-12
-- uses: dp_requests
-- about: When data protection gets something wrong on a data request, the credit is 12% of its handling cost. It is never added to a customer's service credit.

-- guide: Region of a data request
-- also: data request home region
-- policy: DP-13
-- uses: dp_requests
-- about: Data requests belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of data requests
-- also: data request retention
-- policy: DP-14
-- uses: dp_requests
-- about: Records of data requests are kept for 7 years after they close, then deleted.

-- guide: Closing a data request
-- also: data request end date
-- policy: DP-15
-- uses: dp_requests
-- about: A data request counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.

-- name: active_audit_finding
-- also: open audit finding
-- policy: QA-01
-- about: An audit finding is active when its state is A or G. State C means closed and S means suspended, and neither is active.
CREATE VIEW active_audit_finding AS SELECT * FROM qa_findings WHERE state IN ('A', 'G');

-- name: exempt_audit_finding
-- also: excluded audit finding
-- policy: QA-02
-- about: Audit findings of the kind "observation" are exempt. Leave them out of every quality count, target and total.
CREATE VIEW exempt_audit_finding AS SELECT * FROM qa_findings WHERE kind = 'observation';

-- name: large_audit_finding
-- also: high-value audit finding
-- policy: QA-03
-- about: An audit finding is large when its cost to fix is 8,000 or more.
CREATE VIEW large_audit_finding AS SELECT * FROM qa_findings WHERE amount >= 8000;

-- guide: Grade of an audit finding
-- also: audit finding service class
-- policy: QA-04
-- uses: qa_findings
-- about: Audit findings are graded S1, S2 or S3 by urgency, S1 being the most urgent. These grades have nothing to do with customers' service classes.

-- guide: Response target for an audit finding
-- also: audit finding first reply target
-- policy: QA-05
-- uses: qa_findings
-- about: Quality replies to an audit finding within 3 working days for S1, 5 for S2 and 8 for S3.

-- name: undated_audit_finding
-- also: audit finding with no due date
-- policy: QA-06
-- about: If an audit finding has no due date, whether it is late cannot be determined.
CREATE VIEW undated_audit_finding AS SELECT * FROM qa_findings WHERE due_on IS NULL;

-- guide: Late audit finding
-- also: overdue audit finding
-- policy: QA-07
-- uses: qa_findings
-- about: An audit finding is late once more than 5 days have passed since its due date and it is still active. The due date itself is not counted.

-- name: major_audit_finding
-- also: major quality incident
-- policy: QA-08
-- about: A major audit finding is one that is large, graded S1 and not exempt.
CREATE VIEW major_audit_finding AS SELECT * FROM qa_findings WHERE amount >= 8000 AND grade = 'S1' AND kind <> 'observation';

-- guide: Approving an audit finding
-- also: audit finding approval limit
-- policy: QA-09
-- uses: qa_findings
-- about: A line manager may approve an audit finding with a cost to fix below 900. Anything from 900 up needs the quality manager.

-- guide: Escalating an audit finding
-- also: audit finding escalation
-- policy: QA-10
-- uses: qa_findings
-- about: If an audit finding graded S1 is still active 30 days after it was opened, it goes to the quality manager that day.

-- guide: Notice for ending an audit finding
-- also: audit finding notice period
-- policy: QA-11
-- uses: qa_findings
-- about: Ending an audit finding early takes 15 days' notice in writing. Count from the day after the notice is received.

-- guide: Credit on an audit finding
-- also: audit finding credit, audit finding refund
-- policy: QA-12
-- uses: qa_findings
-- about: When quality gets something wrong on an audit finding, the credit is 8% of its cost to fix. It is never added to a customer's service credit.

-- guide: Region of an audit finding
-- also: audit finding home region
-- policy: QA-13
-- uses: qa_findings
-- about: Audit findings belong to the region where the work is done, not where the person who opened it sits.

-- guide: Keeping records of audit findings
-- also: audit finding retention
-- policy: QA-14
-- uses: qa_findings
-- about: Records of audit findings are kept for 3 years after they close, then deleted.

-- guide: Closing an audit finding
-- also: audit finding end date
-- policy: QA-15
-- uses: qa_findings
-- about: An audit finding counts as closed on the day it is signed off, even if payment comes later. The closing day still counts as active.
