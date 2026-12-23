"""What the four teams with their own meanings would answer, in plain Python. Only the differences are written here."""
from datetime import timedelta

from evals.reference import TODAY, Unknown, World, d, dt


class Finance(World):
    def counts(self, a):
        return a in self.cust_of and bool(self.fee_subs(a, TODAY))

    def fee_subs(self, a, on):
        return [s for s in self.own_active(a, on) if s["state"] == "A"]

    def payable(self, amount):
        return amount if amount >= 50 else 0.0


class SupportOperations(World):
    def affected(self, a, inc):
        if a not in self.cust_of:
            raise Unknown(f"{a} has no linked billing record, so its workspaces aren't known")
        homes = {t["home_region"] for t in self.tenants_of[a] if t["env"] == "live"}
        if homes & set(self.incidents[inc]["regions"].split(",")):
            return True
        if None in homes:
            raise Unknown(f"{a} has a workspace with no region")
        return False

    def is_major(self, inc):
        r = self.incidents[inc]
        return r["impact"] in ("outage", "degraded") and any(self.services[s]["tier"] == 1 for s in self.down_with(r["service_key"])) and self.length(inc) >= 30

    def severity(self, case):
        return case["sev_reported"]


class Product(World):
    def countable(self, a, inc):
        r = self.incidents[inc]
        if r["impact"] == "cosmetic" or not self.entitled(a, dt(r["started_at"]).date()) & self.impaired(inc, beta=True):
            return 0.0, 0.0
        homes = {t["home_region"] for t in self.tenants_of[a]}
        sure = bool(homes & set(r["regions"].split(",")))
        if not sure and None not in homes:
            return 0.0, 0.0
        if not r["ended_at"]:
            return 0.0, float("inf")
        return (self.length(inc) if sure else 0.0), self.length(inc)

    def breach(self, a, y, m):
        return self.below(a, y, m, 99.5)


class AccountManagement(World):
    def counts(self, a):
        return self.is_customer(a) and self.accounts[a]["lifecycle_cd"] == "L"

    def notice_deadline(self, a, on=TODAY):
        z = super().notice_deadline(a, on)
        return z and z - timedelta(days=14)

    def short_notice(self, a, f):
        r = self.retirements[f]
        have = self.entitled(a, d(r["announced_on"]))
        return f in have and not (r["replaced_by"] and r["replaced_by"] in have) and (d(r["retires_on"]) - d(r["announced_on"])).days < 120


WORLDS = {"Customer Promises": World, "Finance": Finance, "Support Operations": SupportOperations, "Product": Product, "Account Management": AccountManagement}
