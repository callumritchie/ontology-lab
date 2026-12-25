import { useState } from "react";
import { type Outage, useApi } from "./api";
import { Head, Waiting } from "./parts";
import { undecided } from "./Story";

const CHAIN = "takesDown-from-failed-then-propsUp", PLANS = "includes-from-buildsOn-then-includes";
const MODES = [
  { off: "", name: "All rules on", note: "Switch one off. The answer still looks reasonable, but customers go missing from it." },
  { off: CHAIN, name: "Switch off “a service goes down with anything it depends on”", note: "The file exporter needs the document store. Without the rule it looks fine, so nobody counts the customers who only lost its features." },
  { off: PLANS, name: "Switch off “a plan includes everything in the plan it builds on”", note: "These are subsidiaries using their parent company’s top plan. Without the rule, that plan appears not to include the features that failed." },
];
const some = (names: string[]) => (names.length > 4 ? `${names.slice(0, 3).join(", ")} and ${names.length - 3} more` : names.join(", "));

export default function How() {
  const [off, setOff] = useState(""), [who, setWho] = useState("");
  const full = useApi<Outage>("outage"), now = useApi<Outage>("outage" + (off && `?off=${off}`));
  if (!full.data || !now.data) return <Waiting error={full.error ?? now.error} retry={() => (full.retry(), now.retry())} />;
  const all = full.data.customers, seen = now.data, mode = MODES.find((m) => m.off === seen.off)!; // what's on screen always matches the rules it came from
  const still = new Set(seen.customers.map(([id]) => id)), missing = all.length - still.size;
  const chosen = all.find(([id]) => id === who) ?? all.find(([id]) => !still.has(id)) ?? all[0], gone = !still.has(chosen[0]);
  const services = [...new Set([...Object.values(seen.failed), ...Object.values(seen.services)])], features = Object.values(seen.features).sort((a, b) => a.localeCompare(b));
  const steps = [
    { rule: "Typed in by the support team", n: 1, name: "service failed", list: Object.values(seen.failed).join(", ") },
    { rule: "A service goes down with anything it depends on", n: services.length, name: services.length === 1 ? "service down" : "services down", list: some(services) },
    { rule: "A feature fails if it loses a service it requires", n: features.length, name: "features hit", list: some(features) },
    { rule: "A customer is affected if its plan includes one of them", n: still.size, name: "customers affected", list: missing ? `${missing} missed` : "Listed below" },
  ];
  return (
    <>
      <Head title={`One recorded fact, ${all.length} affected customers`}>
        On 2 August the database recorded that Marlpit’s document store had failed. Nobody typed in who that affected. The ontology’s rules worked it out before any agent asked.
      </Head>
      <section>
        <ol className="chain">
          {steps.map((s, i) => (
            <li key={s.name + i}>
              <p className="soft">{s.rule}</p>
              <div className={i ? "fact made" : "fact"}><span className="big">{s.n}</span><strong>{s.name}</strong><span className="soft">{s.list}</span></div>
            </li>
          ))}
        </ol>
        <p className="key soft"><span><i />Recorded in the database</span><span><i className="made" />Worked out by a rule</span></p>
      </section>
      <section className="panel" aria-busy={now.busy}>
        <div>
          <h2 aria-live="polite">{missing ? `Without that rule, ${missing} ${missing === 1 ? "customer goes" : "customers go"} missing` : "What happens when a rule is missing?"}</h2>
          <p className="lead">{mode.note}</p>
        </div>
        <div className="row" role="group" aria-label="Rules in use">
          {MODES.map((m) => <button key={m.off} className="chip" aria-pressed={m.off === off} onClick={() => (setOff(m.off), setWho(""))}>{m.name}</button>)}
        </div>
        {now.error && <Waiting error={now.error} retry={now.retry} />}
        <div className="two">
          <div>
            <h3>Customers affected</h3>
            <div className="people">
              {all.map(([id, name]) => (
                <button key={id} className={still.has(id) ? "person" : "person gone"} aria-pressed={id === chosen[0]} onClick={() => setWho(id)}>
                  {name}{!still.has(id) && <span className="sr"> (missed)</span>}
                </button>
              ))}
            </div>
          </div>
          <div className="why">
            <h3>{gone ? `${chosen[1]} is missed, because one link is gone` : `Why ${chosen[1]} is on the list`}</h3>
            <ol>
              {seen.reasons[chosen[0]].map((r) => {
                const cut = !!seen.off && r.rule === seen.off;
                return <li key={r.text} className={(r.made ? "made" : "") + (cut ? " cut" : "")}><i /><span>{cut && "Switched off: "}{r.text}</span></li>;
              })}
            </ol>
          </div>
        </div>
      </section>
      <p className="narrow">Some accounts can’t be checked, because their records are missing a region or a billing link. Page 3’s totals leave them out: {undecided.slice(0, -1).join(", ")} and {undecided.at(-1)} accounts, in the order of its buttons.</p>
    </>
  );
}
