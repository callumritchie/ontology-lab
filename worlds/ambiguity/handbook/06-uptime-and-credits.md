# Monthly uptime and service credits

Uptime is worked out for each customer and each calendar month.

**Countable minutes.** Start with the incidents that affected the customer and began in that month. An outage counts in full. A slowdown (impact "degraded") counts at half its length. A cosmetic fault counts for nothing. *(CP-18)*

**Planned maintenance.** Minutes that fall inside a maintenance window don't count, provided the window was for the same service and the same region and we gave notice at least 5 days before the day it started. Shorter notice gives us no protection, so those minutes count as normal. If a customer has live workspaces in several affected regions, work out that incident's minutes for each region and use the highest, then add up the incidents. Take the maintenance minutes off before halving a slowdown. *(CP-19)*

**Causes that don't count.** We leave out incidents caused by the customer's own systems (cause code CUS) and by events outside anyone's control such as national telecoms failures (EXT). A failure at one of our own suppliers (SUP) is still our problem and does count. *(CP-20)*

**Uptime and breach.** Monthly uptime is 100% minus the countable minutes as a percentage of all the minutes in that calendar month. An incident belongs entirely to the month it started in. If uptime is below the commitment, that is a **breach**. Use the commitment in force on the last day of the month. No commitment means no breach. *(CP-21)*

**Service credits.** A breach earns a credit, as a percentage of the customer's monthly fees:

- up to and including 0.25 percentage points below the commitment: 5%
- more than 0.25 and up to 1 point below: 10%
- more than 1 point below: 25%

The credit is capped at 20% of monthly fees, unless the agreement or an amendment sets a different cap (`credit_cap_pct`). Monthly fees means the total of the customer's own subscriptions that were active on the last day of the month. Only the account that pays gets a credit, so a subsidiary that uses a parent's group subscription and pays us nothing itself is owed nothing. *(CP-22)*
