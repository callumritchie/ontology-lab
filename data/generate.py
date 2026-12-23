"""Builds data/marlpit.sqlite: four mock business systems for a fictional shift-planning software company.

Everything is synthetic and seeded, so the same seed always gives the same file.
A small set of deliberate faults (see FAULTS) gives the validation rules something real to catch.
"""
import random
import sqlite3
from datetime import date, datetime, timedelta
from pathlib import Path

HERE = Path(__file__).parent
DB = HERE / "marlpit.sqlite"
SEED = 4127
TODAY = date(2026, 11, 30)
REGIONS = ["uk", "eu", "us", "ap"]

SKUS = [  # sku, description, kind, builds_on, scope (O = the paying account only, G = its whole group)
    ("MP-100", "Marlpit Core", "plan", None, "O"),
    ("MP-200", "Marlpit Plus", "plan", "MP-100", "O"),
    ("MP-300", "Marlpit Enterprise", "plan", "MP-200", "O"),
    ("MP-350", "Marlpit Enterprise Group", "plan", "MP-300", "G"),
    ("MX-10", "Demand Forecasting add-on", "addon", None, "O"),
    ("MX-20", "Pay Export add-on", "addon", None, "O"),
    ("MX-30", "Working Time Compliance add-on", "addon", None, "O"),
    ("MX-40", "Open Integrations add-on", "addon", None, "O"),
    ("MX-50", "Insights add-on", "addon", None, "O"),
    ("MX-55", "Insights for Groups add-on", "addon", "MX-50", "G"),
]
FEE = {"MP-100": (400, 1200), "MP-200": (1200, 3600), "MP-300": (3600, 9500), "MP-350": (9500, 24000),
       "MX-10": (300, 1500), "MX-20": (200, 900), "MX-30": (250, 1100), "MX-40": (300, 1000),
       "MX-50": (300, 1200), "MX-55": (1500, 4000)}

SERVICES = [  # key, name, tier
    ("sv-ident", "Sign-in", 1), ("sv-gate", "Request gateway", 1), ("sv-dir", "Staff directory", 1),
    ("sv-rota", "Rota engine", 1), ("sv-sync", "Shift sync", 1), ("sv-clock", "Clock-in intake", 1),
    ("sv-store", "Primary datastore", 1), ("sv-queue", "Event queue", 1), ("sv-leave", "Leave ledger", 2),
    ("sv-swap", "Swap broker", 2), ("sv-notify", "Notification sender", 2), ("sv-push", "Mobile push relay", 2),
    ("sv-sms", "Text message relay", 3), ("sv-email", "Email relay", 3), ("sv-pay", "Pay calculator", 1),
    ("sv-export", "File exporter", 2), ("sv-fcast", "Forecast trainer", 2), ("sv-demand", "Demand reader", 2),
    ("sv-weather", "Weather feed", 3), ("sv-rules", "Working time rules", 1), ("sv-audit", "Audit trail", 2),
    ("sv-hooks", "Webhook dispatcher", 2), ("sv-api", "Public API", 1), ("sv-lake", "Reporting store", 2),
    ("sv-dash", "Dashboard renderer", 2), ("sv-geo", "Site locator", 3), ("sv-search", "Search index", 3),
    ("sv-files", "Document store", 2), ("sv-trans", "Translation service", 3), ("sv-assist", "Rota assistant", 3),
]
DEPS = [  # service, needs, mode
    ("sv-gate", "sv-ident", "hard"), ("sv-ident", "sv-store", "hard"), ("sv-dir", "sv-store", "hard"),
    ("sv-rota", "sv-dir", "hard"), ("sv-rota", "sv-rules", "soft"), ("sv-rota", "sv-search", "soft"),
    ("sv-sync", "sv-queue", "hard"), ("sv-sync", "sv-geo", "soft"), ("sv-clock", "sv-sync", "hard"),
    ("sv-clock", "sv-geo", "soft"), ("sv-leave", "sv-dir", "hard"), ("sv-swap", "sv-sync", "hard"),
    ("sv-swap", "sv-notify", "soft"), ("sv-notify", "sv-queue", "hard"), ("sv-push", "sv-notify", "hard"),
    ("sv-sms", "sv-notify", "hard"), ("sv-email", "sv-notify", "hard"), ("sv-pay", "sv-clock", "hard"),
    ("sv-pay", "sv-leave", "hard"), ("sv-export", "sv-files", "hard"), ("sv-export", "sv-email", "soft"),
    ("sv-fcast", "sv-lake", "hard"), ("sv-fcast", "sv-weather", "soft"), ("sv-demand", "sv-fcast", "hard"),
    ("sv-rules", "sv-dir", "hard"), ("sv-audit", "sv-queue", "hard"), ("sv-hooks", "sv-queue", "hard"),
    ("sv-api", "sv-gate", "hard"), ("sv-lake", "sv-export", "soft"), ("sv-dash", "sv-lake", "hard"),
    ("sv-files", "sv-gate", "soft"), ("sv-assist", "sv-rota", "hard"), ("sv-assist", "sv-trans", "soft"),
    ("sv-search", "sv-dir", "soft"),
]
FEATURES = [  # key, name, module, stage, sku, required services, enhancing services
    ("rota-builder", "Rota builder", "Planning", "ga", "MP-100", ["sv-rota"], ["sv-search"]),
    ("rota-templates", "Rota templates", "Planning", "ga", "MP-100", ["sv-rota"], []),
    ("shift-publish", "Shift publishing", "Planning", "ga", "MP-100", ["sv-sync"], ["sv-push"]),
    ("staff-profiles", "Staff profiles", "People", "ga", "MP-100", ["sv-dir"], ["sv-files"]),
    ("leave-requests", "Leave requests", "People", "ga", "MP-100", ["sv-leave"], ["sv-email"]),
    ("web-clock", "Web clock-in", "Time", "ga", "MP-100", ["sv-clock"], []),
    ("mobile-rota", "Mobile rota", "Planning", "ga", "MP-100", ["sv-gate"], ["sv-push"]),
    ("email-alerts", "Email alerts", "Messaging", "ga", "MP-100", ["sv-email"], []),
    ("shift-swaps", "Shift swaps", "Planning", "ga", "MP-200", ["sv-swap"], ["sv-push"]),
    ("open-shifts", "Open shift board", "Planning", "ga", "MP-200", ["sv-swap"], ["sv-geo"]),
    ("geo-clock", "Location clock-in", "Time", "ga", "MP-200", ["sv-clock", "sv-geo"], []),
    ("push-alerts", "Push alerts", "Messaging", "ga", "MP-200", ["sv-push"], []),
    ("sms-alerts", "Text alerts", "Messaging", "ga", "MP-200", ["sv-sms"], []),
    ("doc-vault", "Staff document vault", "People", "ga", "MP-200", ["sv-files"], ["sv-search"]),
    ("break-tracking", "Break tracking", "Time", "ga", "MP-200", ["sv-clock"], []),
    ("timesheet-approve", "Timesheet approval", "Time", "ga", "MP-200", ["sv-clock", "sv-dir"], []),
    ("multi-site", "Multi-site planning", "Planning", "ga", "MP-300", ["sv-rota"], ["sv-geo"]),
    ("audit-log", "Audit log", "Admin", "ga", "MP-300", ["sv-audit"], []),
    ("sso", "Single sign-on", "Admin", "ga", "MP-300", ["sv-ident"], []),
    ("role-design", "Custom roles", "Admin", "ga", "MP-300", ["sv-dir"], []),
    ("bulk-import", "Bulk import", "Admin", "ga", "MP-300", ["sv-files", "sv-dir"], []),
    ("multi-language", "Multi-language screens", "Admin", "ga", "MP-300", ["sv-trans"], []),
    ("rota-assistant", "Rota assistant", "Planning", "beta", "MP-300", ["sv-assist"], []),
    ("group-directory", "Group staff directory", "People", "ga", "MP-350", ["sv-dir", "sv-search"], []),
    ("staff-lending", "Cross-company staff lending", "Planning", "ga", "MP-350", ["sv-swap", "sv-dir"], []),
    ("group-rollup", "Group rota roll-up", "Planning", "ga", "MP-350", ["sv-rota", "sv-lake"], []),
    ("demand-forecast", "Demand forecast", "Forecasting", "ga", "MX-10", ["sv-demand"], ["sv-weather"]),
    ("auto-staffing", "Automatic staffing levels", "Forecasting", "ga", "MX-10", ["sv-demand", "sv-rota"], []),
    ("weather-adjust", "Weather-adjusted demand", "Forecasting", "beta", "MX-10", ["sv-weather"], []),
    ("pay-export", "Pay export", "Pay", "ga", "MX-20", ["sv-pay", "sv-export"], []),
    ("overtime-rules", "Overtime rules", "Pay", "ga", "MX-20", ["sv-pay"], []),
    ("legacy-csv", "Classic pay file", "Pay", "ga", "MX-20", ["sv-export"], []),
    ("rest-checks", "Rest period checks", "Compliance", "ga", "MX-30", ["sv-rules"], []),
    ("hours-cap", "Weekly hours cap", "Compliance", "ga", "MX-30", ["sv-rules", "sv-clock"], []),
    ("inspection-pack", "Inspection pack", "Compliance", "ga", "MX-30", ["sv-audit", "sv-export"], []),
    ("rest-api", "Data API", "Integrations", "ga", "MX-40", ["sv-api"], []),
    ("webhooks", "Webhooks", "Integrations", "ga", "MX-40", ["sv-hooks"], []),
    ("legacy-feed", "Nightly data feed", "Integrations", "ga", "MX-40", ["sv-export"], []),
    ("labour-dash", "Labour cost dashboard", "Insights", "ga", "MX-50", ["sv-dash"], []),
    ("absence-trends", "Absence trends", "Insights", "ga", "MX-50", ["sv-dash", "sv-leave"], []),
    ("custom-reports", "Report designer", "Insights", "ga", "MX-50", ["sv-lake"], ["sv-export"]),
    ("group-insights", "Group comparison", "Insights", "ga", "MX-55", ["sv-dash"], []),
]
RETIREMENTS = [  # feature, announced, retires, replaced by
    ("legacy-csv", "2026-09-14", "2027-01-31", "rest-api"),
    ("legacy-feed", "2026-10-05", "2026-12-28", "custom-reports"),
    ("sms-alerts", "2026-10-19", "2027-02-14", "push-alerts"),
    ("rota-templates", "2026-08-03", "2026-12-31", "multi-site"),
    ("bulk-import", "2026-11-02", "2027-01-29", None),
    ("absence-trends", "2026-07-20", "2026-12-31", "group-insights"),
    ("doc-vault", "2026-09-28", "2027-01-15", None),
]
A = ("Alder Amber Ashby Aston Barrow Birch Bramble Calder Cedar Copper Corbel Dovetail Dunmore Eastgate Ember Fairlea "
     "Fenwick Foxley Garnet Glenmoor Hallam Harbour Hazel Heron Ivybridge Juniper Kestrel Kingsmead Larch Linden Lomond "
     "Maple Merrow Millbrook Norbury Oakhurst Orchard Otter Pemberton Pinewood Quarry Redfern Rowan Saddler Selby Silver "
     "Sorrel Stanton Tarn Thistle Upton Vale Wainwright Westerly Willow Yarrow").split()
B = {"Hospitality": ["Hotels", "Kitchens", "Taverns", "Leisure"], "Care": ["Care Homes", "Nursing", "Homecare", "Clinics"],
     "Logistics": ["Freight", "Couriers", "Warehousing", "Haulage"], "Retail": ["Stores", "Grocers", "Outfitters", "Markets"]}
COUNTRY_REGION = {"GB": "uk", "IE": "eu", "DE": "eu", "NL": "eu", "US": "us", "CA": "us", "AU": "ap", "SG": "ap"}
CASE_FEATURES = [f[0] for f in FEATURES]


def iso(d):
    return d.isoformat() if d else None


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M") if dt else None


def build(path=DB, seed=SEED):
    rnd = random.Random(seed)
    path = Path(path)
    path.unlink(missing_ok=True)
    con = sqlite3.connect(path)
    con.executescript((HERE / "schema.sql").read_text())
    ins = lambda t, rows: rows and con.executemany(f"INSERT INTO {t} VALUES ({','.join('?' * len(rows[0]))})", rows)

    ins("bill_skus", SKUS)
    ins("prod_services", SERVICES)
    ins("prod_service_deps", DEPS)
    ins("prod_features", [f[:4] for f in FEATURES])
    ins("prod_sku_features", [(f[4], f[0]) for f in FEATURES])
    ins("prod_feature_services", [(f[0], s, "required") for f in FEATURES for s in f[5]] +
        [(f[0], s, "enhancing") for f in FEATURES for s in f[6]])
    ins("prod_retirements", RETIREMENTS)

    # --- accounts: 20 groups up to three levels deep, then standalone accounts, partners and internal test accounts
    accounts, used = [], set()

    def new_account(kind="customer", parent=None, sector=None, country=None, stem=None, life=None):
        sector = sector or rnd.choice(list(B))
        while True:
            s = stem or rnd.choice(A)
            name = f"{s} {rnd.choice(B[sector])}" if not stem else f"{stem} {rnd.choice(A)} {rnd.choice(B[sector])}"
            if name not in used:
                break
        used.add(name)
        a = dict(id=f"AC-{1001 + len(accounts)}", name=name, kind=kind, sector=sector,
                 country=country or rnd.choices(list(COUNTRY_REGION), [40, 6, 12, 8, 18, 6, 6, 4])[0],
                 parent=parent, life=life or rnd.choices("LWX", [86, 6, 8])[0])
        accounts.append(a)
        return a

    groups = []
    for i in range(20):
        stem = A[i * 2]
        sector = rnd.choice(list(B))
        top = new_account(sector=sector, life="L")
        used.discard(top["name"])
        top["name"] = f"{stem} Group"
        used.add(top["name"])
        members = [top]
        for _ in range(rnd.randint(2, 4)):
            c = new_account(parent=top["id"], sector=sector, stem=stem, life=rnd.choices("LW", [92, 8])[0])
            members.append(c)
            if rnd.random() < 0.35:
                members.append(new_account(parent=c["id"], sector=sector, stem=stem, life="L"))
        groups.append(members)
    grouped = {a["id"] for g in groups for a in g}
    while len(accounts) < 138:
        new_account()
    for _ in range(6):
        new_account(kind="partner", life="L")
    for i in range(6):
        a = new_account(kind="internal", life="L")
        a["name"] = f"Marlpit Test {i + 1}"
    for _ in range(4):
        new_account(life="P")
    ins("crm_accounts", [(a["id"], a["name"], a["kind"], a["sector"], a["country"], a["parent"], a["life"]) for a in accounts])

    # --- agreements
    agreements, terms = [], []

    def agree(acct, kind, signed, starts, ends, under=None, terminated=None, **t):
        aid = f"AGR-{3001 + len(agreements)}"
        agreements.append((aid, acct, kind, under, iso(signed), iso(starts), iso(ends), iso(terminated)))
        terms.extend((aid, k, str(v)) for k, v in t.items())
        return aid

    def master(acct, start, months=None, cls=None, group=False, **extra):
        ends = date(start.year + months // 12, start.month, start.day) - timedelta(days=1) if months else None
        t = dict(service_class=cls or rnd.choices(["S1", "S2", "S3"], [35, 45, 20])[0],
                 group_cover="Y" if group else "N", notice_days=rnd.choice([30, 60, 90]))
        t.update(extra)
        return agree(acct, "master", start - timedelta(days=rnd.randint(3, 25)), start, ends, **t)

    def start_date(lo=2023, hi=2025):
        return date(rnd.randint(lo, hi), rnd.randint(1, 12), 1)

    masters = {}
    for g in groups:
        top = g[0]
        covers = rnd.random() < 0.7
        masters[top["id"]] = master(top["id"], start_date(), rnd.choice([None, 36, 48]), rnd.choice(["S1", "S1", "S2"]), covers)
        for m in g[1:]:
            if rnd.random() < (0.3 if covers else 0.65):
                masters[m["id"]] = master(m["id"], start_date(), rnd.choice([None, 36, 48]),
                                          rnd.choice(["S2", "S3", "S3", "S1"]), rnd.random() < 0.25)
    for a in accounts:
        if a["kind"] == "customer" and a["id"] not in grouped and a["life"] in "LW":
            r = rnd.random()
            if r < 0.09:
                agree(a["id"], "pilot", date(2026, 6, 10), date(2026, 7, 1), date(2027, 1, 31), service_class="S1", notice_days=14)
            elif r < 0.24:  # replaced this year: the class in force depends on the date asked about
                start = start_date(2023, 2024)
                switch = date(2026, rnd.randint(4, 10), 1)
                first = rnd.choice(["S1", "S2", "S3"])
                aid = master(a["id"], start, None, first)
                row = list(agreements[-1])
                row[6] = iso(switch - timedelta(days=1))
                agreements[-1] = tuple(row)
                masters[a["id"]] = master(a["id"], switch, 24, rnd.choice([c for c in ("S1", "S2", "S3") if c != first]))
            elif r < 0.95:
                masters[a["id"]] = master(a["id"], start_date(), rnd.choice([None, None, 36, 48]))
    for acct, aid in list(masters.items()):
        if rnd.random() < 0.28:
            when = date(2026, rnd.randint(1, 11), rnd.randint(1, 25))
            change = rnd.choice([dict(service_class="S1"), dict(service_class="S2"), dict(notice_days=120), dict(notice_days=45),
                                 dict(credit_cap_pct=30), dict(credit_cap_pct=10), dict(uptime_pct=99.95), dict(uptime_pct=99.7),
                                 dict(ends_on=iso(date(2027, rnd.randint(3, 12), 28)))])
            agree(acct, "amendment", when, when + timedelta(days=rnd.choice([0, 5, 14])), None, under=aid, **change)
            if rnd.random() < 0.3:
                w2 = min(when + timedelta(days=rnd.randint(20, 90)), date(2026, 11, 20))
                agree(acct, "amendment", w2, w2, None, under=aid, **rnd.choice([dict(notice_days=75), dict(service_class="S2"), dict(credit_cap_pct=15)]))
        if rnd.random() < 0.72:
            w = start_date(2025, 2026) if rnd.random() < .5 else date(2026, rnd.randint(1, 10), 1)
            agree(acct, "order", w, w, None, under=aid, service_class=rnd.choice(["S1", "S2"]))
    live_masters = [x for x in masters.items()]
    for acct, aid in rnd.sample(live_masters, 5):  # ended early
        i = next(k for k, r in enumerate(agreements) if r[0] == aid)
        row = list(agreements[i])
        row[7] = iso(date(2026, rnd.randint(3, 10), 15))
        agreements[i] = tuple(row)

    # --- billing
    customers, subs = [], []
    cust = {}
    for a in accounts:
        if a["kind"] == "partner" or a["life"] == "P":
            continue
        no = 50210 + len(customers) * 7
        cust[a["id"]] = no
        customers.append([no, a["name"].upper() + rnd.choice([" LTD", " LIMITED", " INC", " BV", ""]), a["id"],
                          {"uk": "GBP", "eu": "EUR", "us": "USD", "ap": "AUD"}[COUNTRY_REGION[a["country"]]]])

    def sub(acct, sku, start=None, end=None, state="A"):
        lo, hi = FEE[sku]
        subs.append([700001 + len(subs), cust[acct], sku, float(round(rnd.uniform(lo, hi) / 10) * 10),
                     iso(start or start_date(2023, 2025)), iso(end), state])

    def buy(acct, plan, addons, life):
        state = "C" if life == "X" else rnd.choices("AGS", [90, 6, 4])[0]
        end = date(2026, rnd.randint(1, 9), 28) if state == "C" else None
        if plan:
            if state == "A" and plan in ("MP-200", "MP-300") and rnd.random() < 0.16:  # upgraded during 2026
                sw = date(2026, rnd.randint(3, 10), 1)
                sub(acct, {"MP-200": "MP-100", "MP-300": "MP-200"}[plan], end=sw - timedelta(days=1), state="C")
                sub(acct, plan, start=sw)
            else:
                sub(acct, plan, end=end, state=state)
        for x in addons:
            s2 = "C" if state == "C" else rnd.choices("AGCS", [84, 5, 8, 3])[0]
            sub(acct, x, end=end or (date(2026, rnd.randint(2, 12), 28) if s2 == "C" else None), state=s2)

    ADDONS = ["MX-10", "MX-20", "MX-30", "MX-40", "MX-50"]
    for g in groups:
        on_group_plan = rnd.random() < 0.55
        for i, m in enumerate(g):
            if on_group_plan:
                if i == 0:
                    buy(m["id"], "MP-350", rnd.sample(ADDONS, 2) + (["MX-55"] if rnd.random() < 0.5 else []), "L")
                elif rnd.random() < 0.45:
                    buy(m["id"], None, rnd.sample(ADDONS, rnd.randint(1, 2)), m["life"])
            else:
                buy(m["id"], rnd.choice(["MP-100", "MP-200", "MP-300"]), rnd.sample(ADDONS, rnd.choice([0, 1, 1, 2])), m["life"])
    for a in accounts:
        if a["id"] in cust and a["id"] not in grouped:
            buy(a["id"], rnd.choices(["MP-100", "MP-200", "MP-300"], [35, 40, 25])[0],
                rnd.sample(ADDONS, rnd.choice([0, 1, 1, 2, 3])), a["life"])

    # --- tenants
    tenants = []
    by_id = {a["id"]: a for a in accounts}
    for acct, no in cust.items():
        a = by_id[acct]
        slug = "".join(c for c in a["name"].lower() if c.isalpha())[:9]
        home = COUNTRY_REGION[a["country"]]
        if a["kind"] == "internal":
            tenants.append((f"t-{slug}-{no % 1000:03d}", a["name"], no, home, "sandbox"))
            continue
        tenants.append((f"t-{slug}-{no % 1000:03d}", a["name"], no, home, "live"))
        if rnd.random() < 0.12:
            other = rnd.choice([r for r in REGIONS if r != home])
            tenants.append((f"t-{slug}-{no % 1000:03d}{other}", f"{a['name']} ({other.upper()})", no, other, "live"))
        if rnd.random() < 0.22:
            tenants.append((f"t-{slug}-{no % 1000:03d}x", f"{a['name']} trial area", no, rnd.choice(REGIONS), "sandbox"))

    # --- incidents, never overlapping in time so downtime minutes simply add up
    incidents, windows = [], []
    weights = {"sv-store": 3, "sv-queue": 6, "sv-sync": 6, "sv-dir": 4, "sv-ident": 3, "sv-lake": 4, "sv-export": 5, "sv-rules": 4,
               "sv-clock": 4, "sv-files": 4, "sv-notify": 4, "sv-geo": 4, "sv-search": 3, "sv-weather": 3, "sv-pay": 3, "sv-trans": 2,
               "sv-gate": 3, "sv-fcast": 3, "sv-assist": 2, "sv-api": 2, "sv-sms": 2, "sv-leave": 3, "sv-audit": 2}
    names = {k: n for k, n, _ in SERVICES}
    n_inc = 60
    span = (date(2026, 11, 26) - date(2026, 1, 6)).days
    for i in range(n_inc):
        day = date(2026, 1, 6) + timedelta(days=int(i * span / n_inc) + rnd.randint(0, 3))
        start = datetime(day.year, day.month, day.day, rnd.randint(1, 15), rnd.choice([0, 5, 10, 20, 25, 40, 50]))
        svc = rnd.choices(list(weights), list(weights.values()))[0]
        impact = rnd.choices(["outage", "degraded", "cosmetic"], [62, 28, 10])[0]
        mins = rnd.choice([18, 35, 50, 70, 95, 120, 150, 180, 240, 310, 420])
        regs = sorted(rnd.sample(REGIONS, rnd.choices([1, 2, 4], [40, 30, 30])[0]), key=REGIONS.index)
        cause = rnd.choices(["CHG", "CAP", "BUG", "SUP", "CUS", "EXT"], [24, 18, 26, 16, 6, 10])[0]
        end = start + timedelta(minutes=mins)
        incidents.append([f"INC-{day:%m%d}-{i + 1:02d}", f"{names[svc]} {'down' if impact == 'outage' else 'slow' if impact == 'degraded' else 'display fault'}",
                          svc, ",".join(regs), impact, stamp(start), stamp(end), cause])
        if impact == "outage" and rnd.random() < 0.3:  # part or all of it sat inside planned maintenance
            early = rnd.choice([7, 9, 14, 2, 3])
            for r in regs if rnd.random() < 0.6 else regs[:1]:
                windows.append((f"MW-{len(windows) + 101}", svc, r, iso(day - timedelta(days=early)),
                                stamp(start - timedelta(minutes=30)), stamp(start + timedelta(minutes=rnd.choice([30, 60, mins + 30])))))
    for _ in range(14):  # maintenance that caused no incident
        day = date(2026, rnd.randint(1, 11), rnd.randint(1, 28))
        st = datetime(day.year, day.month, day.day, 22, 0)
        windows.append((f"MW-{len(windows) + 101}", rnd.choice(SERVICES)[0], rnd.choice(REGIONS), iso(day - timedelta(days=rnd.choice([4, 7, 10]))),
                        stamp(st), stamp(st + timedelta(minutes=90))))

    # --- support cases
    cases = []
    for i in range(800):
        t = rnd.choice(tenants)
        opened = datetime(2026, 1, 2) + timedelta(minutes=rnd.randint(0, 331 * 1440))
        rep = rnd.choices([1, 2, 3, 4], [10, 25, 40, 25])[0]
        conf = rep if rnd.random() < 0.72 else min(4, max(1, rep + rnd.choice([-1, 1, 1])))
        reply = opened + timedelta(minutes=int(rnd.lognormvariate({1: 3.6, 2: 4.9, 3: 6.1, 4: 6.8}[conf], 0.85)))
        if reply.date() > TODAY or rnd.random() < 0.012:
            reply = None
        close = reply + timedelta(hours=rnd.randint(2, 200)) if reply else None
        cases.append((88001 + i, t[0], rnd.choice(CASE_FEATURES), rep, conf, stamp(opened), stamp(reply),
                      stamp(close) if close and close.date() <= TODAY else None))

    # --- deliberate faults
    faults = {}
    singles = [a["id"] for a in accounts if a["id"] in masters and a["id"] not in grouped and a["life"] == "L"]
    clash = rnd.sample(singles, 3)
    for acct in clash:
        i = next(k for k, r in enumerate(agreements) if r[0] == masters[acct])
        row = list(agreements[i]); row[5] = "2025-02-01"; row[4] = "2025-01-20"; row[6] = None; row[7] = None
        agreements[i] = tuple(row)
        old = next(t for t in terms if t[0] == masters[acct] and t[1] == "service_class")[2]
        agree(acct, "master", date(2025, 11, 4), date(2025, 12, 1), None,
              service_class="S1" if old != "S1" else "S3", group_cover="N", notice_days=60)
    faults["two_masters"] = clash
    rest = [s for s in singles if s not in clash]
    no_class = rnd.sample(rest, 2)
    terms = [t for t in terms if not (t[1] == "service_class" and t[0] in {r[0] for r in agreements if r[1] in no_class})]
    faults["no_class"] = no_class
    rest = [s for s in rest if s not in no_class]
    unlinked = rnd.sample(rest, 2)
    for c in customers:
        if c[2] in unlinked:
            c[2] = None
    faults["billing_unlinked"] = unlinked
    outs = [x for x in incidents if x[4] == "outage"]
    open_inc = rnd.sample(outs, 3)
    for x in open_inc:
        x[6] = None
    faults["no_end"] = [x[0] for x in open_inc]
    live_t = [k for k, t in enumerate(tenants) if t[4] == "live" and t[2] in {cust[s] for s in rest if s not in unlinked}]
    noreg = rnd.sample(live_t, 3)
    for k in noreg:
        t = list(tenants[k]); t[3] = None; tenants[k] = tuple(t)
    faults["no_region"] = [tenants[k][0] for k in noreg]
    agree(rest[0], "amendment", date(2026, 5, 5), date(2026, 5, 5), None, under="AGR-9999", service_class="S1")
    faults["orphan_amendment"] = [agreements[-1][0]]
    s = next(x for x in subs if x[6] == "C" and x[2].startswith("MX"))
    s[4] = "2026-12-01"
    faults["dates_reversed"] = [s[0]]

    ins("crm_agreements", agreements)
    ins("crm_agreement_terms", terms)
    ins("bill_customers", [tuple(c) for c in customers])
    ins("bill_subscriptions", [tuple(x) for x in subs])
    ins("prod_tenants", tenants)
    ins("sup_incidents", [tuple(x) for x in incidents])
    ins("sup_maintenance", windows)
    ins("sup_cases", cases)
    con.commit()
    counts = {t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
              for (t,) in con.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY 1")}
    con.close()
    return counts, faults


if __name__ == "__main__":
    counts, faults = build()
    for k, v in counts.items():
        print(f"{k:24}{v:>5}")
    print(faults)
