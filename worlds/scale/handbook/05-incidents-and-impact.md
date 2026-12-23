# Incidents: what broke and who felt it

**Follow the chain.** A service goes down with anything it has a hard dependency on, and that carries on up the chain: if A needs B and B needs C, losing C takes out A. Soft dependencies don't take a service down. *(CP-14)*

**From services to features.** A feature is **impaired** when at least one service it *requires* has gone down, whether directly or through the chain. Enhancing services are nice to have, and losing one does not count as impairing the feature. *(CP-15)*

**Who is affected.** A customer is affected by an incident if, on the day the incident started, it was entitled to at least one impaired feature, and it has a live workspace (tenant) whose home region is one of the incident's regions. Trial and test workspaces (sandbox) never count. If a workspace has no home region recorded, we can't place it, so whether that workspace was hit cannot be determined. *(CP-16)*

**Beta features** come with no commitments. Leave them out when working out who was affected, and when working out uptime. *(CP-17)*

**Major incident** has a precise meaning here: an outage lasting 60 minutes or more that takes down a tier 1 service, either directly or through the dependency chain. A slowdown is never a major incident, however long it lasts. *(CP-28)*

**Incidents with no end time.** If nobody recorded when an incident ended, its length is unknown, and nothing that depends on the length can be determined. That includes the monthly uptime of the customers it affected. *(CP-29)*
