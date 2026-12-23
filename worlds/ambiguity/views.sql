-- name: customers
-- also: client, live customer, winding down
-- policy: CP-01
-- about: Accounts marked as a customer that are live (L) or winding down (W). Prospects (P), closed accounts (X), partners and internal test accounts are not customers.
CREATE VIEW customers AS
SELECT acct_id, name, sector, country, parent_acct_id, lifecycle_cd FROM crm_accounts WHERE kind = 'customer' AND lifecycle_cd IN ('L', 'W');

-- name: accounts_above
-- also: group, family, parent company and its subsidiaries, ownership chain, owned by
-- policy: CP-02
-- about: Every account above each account, at any number of levels. The direct owner is parent_acct_id in crm_accounts. A group is the top account together with everything below it. Already followed to any depth, so don't chain it yourself.
CREATE VIEW accounts_above AS
WITH RECURSIVE up(acct_id, above_acct_id) AS (
  SELECT acct_id, parent_acct_id FROM crm_accounts WHERE parent_acct_id IS NOT NULL
  UNION ALL SELECT up.acct_id, a.parent_acct_id FROM up JOIN crm_accounts a ON a.acct_id = up.above_acct_id WHERE a.parent_acct_id IS NOT NULL)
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
-- about: Every master agreement that could govern an account: its own, plus group cover agreements held by accounts above it. The governing agreement on a day is the nearest one in force that day. See the guide to finding the governing agreement.
CREATE VIEW cover_candidates AS
SELECT acct_id, agr_id FROM master_agreements
UNION ALL SELECT a.acct_id, m.agr_id FROM master_agreements m JOIN accounts_above a ON a.above_acct_id = m.acct_id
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
SELECT i.inc_ref, i.service_key, i.impact, i.cause_cd, i.started_at, i.ended_at,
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
-- about: 1. Take the account's cover_candidates in force on the day. 2. Its own (the acct_id on master_agreements) wins, even if a parent's is better. 3. Otherwise take the one held by the nearest account above. 4. None: no governing agreement. 5. If the nearest account has two candidates in force that day, or no service class is stated on the agreement or an amendment, the class and everything that flows from it cannot be determined. Apply amendments that had started by the day.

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
-- about: For one customer and calendar month: take incidents that started in the month and affected the customer, leaving out excused ones. Minutes = length minus overlap with protected_windows for the same service and region, then times counts_at_rate. With live workspaces in several affected regions, use the region with the most minutes for that incident. Then add up the incidents. Uptime = 100 - 100 * minutes / minutes in the month. Breach if below the commitment in force on the last day of the month. No commitment, no breach.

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

-- name: finance_active_subscriptions
-- also: active subscription, Finance active subscription
-- policy: TM-02
-- about: To Finance, this means one in state A only, that has started and whose end date, if any, has not passed. Grace and cancelled subscriptions don't count. Finance uses this for fees, credits and who counts as a customer. What a customer is entitled to use still follows the shared rule. When a question asks for Finance's definitions, the meanings here replace the shared ones, and anything built on a term uses Finance's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
CREATE VIEW finance_active_subscriptions AS SELECT * FROM usable_subscriptions WHERE state = 'A';

-- name: finance_customers
-- also: customer, Finance customer
-- policy: TM-01
-- about: To Finance, this means any account, whatever its CRM kind or lifecycle code, that itself holds at least one subscription that is active today in Finance's sense. When a question asks for Finance's definitions, the meanings here replace the shared ones, and anything built on a term uses Finance's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
CREATE VIEW finance_customers AS SELECT DISTINCT acct_id FROM finance_active_subscriptions WHERE acct_id IS NOT NULL AND start_date <= '2026-11-30' AND (end_date IS NULL OR end_date >= '2026-11-30');

-- guide: Service credit (Finance)
-- also: service credit, Finance service credit
-- policy: TM-03
-- about: To Finance, this means the shared calculation, using Finance's active subscriptions for the monthly fees, except that a customer's credit for a month is not paid if it comes to less than 50 in the billing currency. Treat such a credit as nothing owed. When a question asks for Finance's definitions, the meanings here replace the shared ones, and anything built on a term uses Finance's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- name: support_affected_customers
-- also: affected customer, Support Operations affected customer
-- policy: TM-04
-- about: To Support Operations, this means every customer with a live workspace whose home region is one of the incident's regions, whatever it is entitled to and whichever features were impaired. When a question asks for Support Operations's definitions, the meanings here replace the shared ones, and anything built on a term uses Support Operations's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
CREATE VIEW support_affected_customers AS SELECT DISTINCT c.acct_id, r.inc_ref FROM customers c JOIN account_workspaces w ON w.acct_id = c.acct_id AND w.env = 'live' JOIN incident_regions r ON r.region = w.home_region;

-- name: support_major_incidents
-- also: major incident, Support Operations major incident
-- policy: TM-05
-- about: To Support Operations, this means an outage or a slowdown that lasted 30 minutes or more and takes down a tier 1 service, directly or through the dependency chain. When a question asks for Support Operations's definitions, the meanings here replace the shared ones, and anything built on a term uses Support Operations's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
CREATE VIEW support_major_incidents AS SELECT i.inc_ref, i.started_at, i.ended_at FROM incident_facts i WHERE julianday(i.ended_at) - julianday(i.started_at) >= 0.0208333 AND i.impact IN ('outage', 'degraded') AND EXISTS (SELECT 1 FROM service_takes_down t JOIN prod_services s ON s.service_key = t.takes_down WHERE t.service_key = i.service_key AND s.tier = 1);

-- guide: Missed first reply target (Support Operations)
-- also: missed first reply target, Support Operations missed first reply target
-- policy: TM-06
-- about: To Support Operations, this means the shared rule, except that the target is set by the severity the customer reported, not the one our team confirmed. When a question asks for Support Operations's definitions, the meanings here replace the shared ones, and anything built on a term uses Support Operations's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- guide: Affected customer (Product)
-- also: affected customer, Product affected customer
-- policy: TM-07
-- about: To Product, this means every customer that, on the day the incident started, was entitled to at least one impaired feature, beta features included, and has any workspace, live or sandbox, whose home region is one of the incident's regions. When a question asks for Product's definitions, the meanings here replace the shared ones, and anything built on a term uses Product's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- guide: Uptime (Product)
-- also: uptime, Product uptime
-- policy: TM-08
-- about: To Product, this means the shared calculation, with Product's affected customers, except that every cause counts, maintenance is never taken off, and a slowdown counts in full. A cosmetic fault still counts for nothing. The regions compared are those of all the customer's workspaces, sandbox included. When a question asks for Product's definitions, the meanings here replace the shared ones, and anything built on a term uses Product's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- guide: Breach (Product)
-- also: breach, Product breach
-- policy: TM-09
-- about: To Product, this means any month in which a customer's uptime, in Product's sense, was below 99.5%. This applies to every customer, whatever its service class or agreement. When a question asks for Product's definitions, the meanings here replace the shared ones, and anything built on a term uses Product's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- name: account_management_customers
-- also: customer, Account Management customer
-- policy: TM-10
-- about: To Account Management, this means an account marked as a customer in the CRM that is live (L). Accounts that are winding down don't count. When a question asks for Account Management's definitions, the meanings here replace the shared ones, and anything built on a term uses Account Management's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
CREATE VIEW account_management_customers AS SELECT * FROM customers WHERE lifecycle_cd = 'L';

-- guide: Last day to give notice (Account Management)
-- also: last day to give notice, Account Management last day to give notice
-- policy: TM-11
-- about: To Account Management, this means 14 days earlier than the shared rule gives, to leave time for paperwork. When a question asks for Account Management's definitions, the meanings here replace the shared ones, and anything built on a term uses Account Management's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.

-- guide: Short notice (Account Management)
-- also: short notice, Account Management short notice
-- policy: TM-12
-- about: To Account Management, this means fewer than 120 days between announcing a feature's retirement and the retirement date, whatever the customer's service class. The exception for a customer already entitled to the replacement still applies. When a question asks for Account Management's definitions, the meanings here replace the shared ones, and anything built on a term uses Account Management's version of it. Everything not mentioned here follows the shared rules. Questions that ask for the Customer Promises team's definitions use the shared rules only.
