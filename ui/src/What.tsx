import { type CSSProperties, useDeferredValue, useEffect, useMemo, useState } from "react";
import { type Account, type Team, useApi } from "./api";
import { GROUPS, groupOf, inTeam, place } from "./crowd";
import { Next, Waiting } from "./parts";
import Terms from "./Terms";

const TEAMS: { id: Team; name: string; who: string; english: string; from: string; code: string; term: string }[] = [
  { id: "company", name: "Company rule", who: "the company", term: "Customer", from: "crm_accounts: kind, lifecycle_cd",
    english: "An account marked as a customer that is live or winding down. Prospects, closed accounts, partners and internal test accounts are not customers.",
    code: "mp:Customer owl:equivalentClass [\n  owl:unionOf ( mp:LiveCustomer\n                mp:WindingDownCustomer ) ] ." },
  { id: "account_management", name: "Account Management", who: "Account Management", term: "AccountManagementCustomer", from: "crm_accounts: kind, lifecycle_cd",
    english: "An account marked as a customer that is live. Accounts that are winding down don’t count.",
    code: "mp:AccountManagementCustomer\n  owl:equivalentClass mp:LiveCustomer ." },
  { id: "finance", name: "Finance", who: "Finance", term: "FinanceCustomer", from: "bill_customers and bill_subscriptions: state, start_date, end_date",
    english: "Any account that itself holds a subscription active today, whatever the CRM says about it. Late-paying and cancelled subscriptions don’t count.",
    code: "CONSTRUCT { ?a a mp:FinanceCustomer }\nWHERE { ?a mp:holds ?s .\n  ?s a mp:FinanceActiveSubscription ; … }" },
];
const KIND: Record<string, string> = { customer: "marked as a customer", partner: "a partner", internal: "an internal test account" };
const STAGE: Record<string, string> = { L: "live", W: "winding down", P: "still a prospect", X: "closed" };

function checks(a: Account): Record<Team, [boolean, string][]> {
  const customer = a.kind === "customer";
  return {
    company: [[customer, "Marked as a customer"], [a.stage === "L" || a.stage === "W", "Live or winding down"]],
    account_management: [[customer, "Marked as a customer"], [a.stage === "L", "Live"]],
    finance: [[a.counts.finance, "Has its own active subscription"]],
  };
}

export default function What({ term }: { term?: string }) {
  const { data, error, retry } = useApi<Account[]>("accounts");
  return (
    <>
      {data ? <Crowd accounts={data} /> : <Waiting error={error} retry={retry} />}
      {(data || error) && <Terms at={term} />}
      <Next to="#/how" lead="Once meanings are linked, a computer can work out facts nobody typed in.">See how it works</Next>
    </>
  );
}

function Crowd({ accounts }: { accounts: Account[] }) {
  const dots = useMemo(() => place(accounts), [accounts]);
  const tries = useMemo(() => {
    const first = (g: string, also = (_: Account) => true) => accounts.find((a) => groupOf(a) === g && also(a));
    return [first("test"), first("wind", (a) => a.counts.finance), first("nosub"), first("stay"), first("closed")].filter((a) => !!a);
  }, [accounts]);
  const [team, setTeam] = useState<Team>("company"), [id, setId] = useState(tries[0].id), [typed, type] = useState(""), [gathered, gather] = useState(() => !!window.matchMedia?.("(prefers-reduced-motion: reduce)").matches);
  useEffect(() => {
    const t = setTimeout(() => gather(true), 350); // long enough to see everyone start outside
    return () => clearTimeout(t);
  }, []);
  const q = useDeferredValue(typed).trim().toLowerCase();
  const found = q ? accounts.filter((a) => a.name.toLowerCase().includes(q) || a.id.toLowerCase() === q) : [];
  const t = TEAMS.find((x) => x.id === team)!, a = accounts.find((x) => x.id === id)!, pass = checks(a);
  const pick = (i: string) => (setId(i), type(""));
  const count = accounts.filter((x) => x.counts[team]).length;
  return (
    <>
      <div className="head">
        <h1>Is <span className="name">{a.name}</span> a customer?</h1>
        <p className="lead wide">
          The database says it’s {KIND[a.kind] ?? a.kind}, {STAGE[a.stage] ?? a.stage}, {a.counts.finance ? "with an active subscription of its own." : "with no active subscription of its own."} An agent can read that, but it can’t know which meaning of “customer” you want. An ontology writes each one down in a form a computer can apply.
        </p>
      </div>
      <div className="opening">
        <section className="crowd" aria-label={`All ${accounts.length} accounts`}>
          <div className="field">
            <div className="canvas">
              <div className="circle" />
              <div className="count">
                <strong>Customer</strong>
                <span className="big" aria-live="polite">{count}</span>
                <span>to {t.who}</span>
              </div>
              {GROUPS.map((g) => {
                const n = dots.filter((d) => d.group === g.id && !(gathered && inTeam(d, team))).length;
                return <div key={g.id} className="label" style={spot(g.wide, g.tall, n ? 1 : 0)}><strong>{n || ""}</strong> {g.text}</div>;
              })}
              <div aria-hidden="true">
                {dots.map((d) => {
                  const on = gathered && inTeam(d, team), at = on ? d.inside! : (d.wide ?? d.inside!), tall = on ? d.inside! : (d.tall ?? d.inside!);
                  const looks = [on && "in", on && d.group === "test" && "odd", d.account.id === id && "me"].filter(Boolean).join(" ");
                  return <span key={d.account.id} className={"dot " + looks} title={d.account.name} onClick={() => pick(d.account.id)} style={spot([at[0] - 1, at[1] - 1], [tall[0] - 1, tall[1] - 1])} />;
                })}
              </div>
            </div>
          </div>
          <p className="note">
            Each dot is an account. The ringed one is {a.name}, {a.counts[team] ? "in the circle" : "left out"}. {team === "finance" ? "The dark dots are test accounts that Finance’s rule lets in." : "Pick any dot to ask about it."}
          </p>
        </section>
        <div className="verdicts" role="group" aria-label="Whose meaning">
          {TEAMS.map((x) => (
            <button key={x.id} className="verdict" aria-pressed={x.id === team} onClick={() => setTeam(x.id)}>
              <span>
                <strong>{x.name}</strong>
                {pass[x.id].map(([ok, text]) => <span className="check" key={text}><b aria-label={ok ? "Yes:" : "No:"}>{ok ? "✓" : "✗"}</b> {text}</span>)}
              </span>
              <span className="say">{a.counts[x.id] ? "Yes" : "No"}</span>
            </button>
          ))}
        </div>
      </div>
      <div className="tries">
        <div className="row" role="group" aria-label="Try another account">
          <strong>Try another account</strong>
          {tries.map((x) => <button key={x.id} className="chip" aria-pressed={x.id === id} onClick={() => pick(x.id)}>{x.name}</button>)}
          <input type="search" aria-label={`Find any of the ${accounts.length} accounts`} placeholder="Find by name" value={typed} onChange={(e) => type(e.target.value)} />
        </div>
        {q && (
          <div className="row" role="status">
            {found.slice(0, 8).map((x) => <button key={x.id} className="chip" onClick={() => pick(x.id)}>{x.name}</button>)}
            <span>{!found.length ? "No account has that name." : found.length > 8 ? `and ${found.length - 8} more. Keep typing to narrow it down.` : ""}</span>
          </div>
        )}
      </div>
      <section className="panel two">
        <div>
          <h2>What {t.who} means</h2>
          <p className="english">{t.english}</p>
          <p className="soft anywhere">Read from {t.from}</p>
        </div>
        <div>
          <h2>The same meaning, in the ontology</h2>
          <pre className="white" tabIndex={0}>{t.code}</pre>
          <p className="soft">The real rule from the file, shortened. <a href={`#/what/${t.term}`}>See it in full below</a></p>
        </div>
      </section>
    </>
  );
}

/** Two positions at once: the stylesheet uses the first on wide screens and the second on narrow ones. */
function spot(wide: readonly [number, number], tall: readonly [number, number], opacity?: number) {
  return { "--x": wide[0], "--y": wide[1], "--tx": tall[0], "--ty": tall[1], opacity } as CSSProperties;
}
