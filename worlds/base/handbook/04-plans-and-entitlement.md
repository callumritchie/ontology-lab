# Plans, add-ons and what customers can use

A customer is **entitled** to a feature when an active subscription that reaches it includes that feature.

**Plans build on each other.** Plus contains everything in Core, Enterprise contains everything in Plus, and Enterprise Group contains everything in Enterprise. The price book lists only what each plan adds, so follow the "builds on" link all the way down. Add-ons can build on other add-ons in the same way. *(CP-11)*

**Who a subscription reaches.** Most products (scope O) serve only the account that pays for them. Group products (scope G) serve the paying account and every account beneath it, at any depth. *(CP-12)*

**Is the subscription active?** It has to have started, and any end date must not have passed. The end date itself still counts. After that, look at the state:

- A, active: counts.
- G, in grace because a payment is late: still counts. We don't cut people off in grace.
- C, cancelled: still counts up to and including the end date.
- S, suspended: does not count at all.

Billing keeps only the latest state and no history, so apply today's state to any date you are asked about. *(CP-13)*

Billing and the CRM are linked by the CRM reference on the billing customer. If a customer's billing record has lost its CRM reference, we can't say what it pays, and we can't determine which features it is entitled to. *(CP-30)*
