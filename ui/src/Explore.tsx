import AgentScreen from "./Agent";
import { type TermList, useApi } from "./api";
import Ask from "./Ask";
import How from "./How";
import Account from "./What";
import { Head } from "./parts";
import Terms from "./Terms";
import Worth from "./Worth";

export const DETAIL = [
  { id: "account", name: "Is this account a customer?", note: "Pick any account and see what each team would say" },
  { id: "terms", name: "Every term in the ontology", note: "What each one means and what it links to" },
  { id: "outage", name: "Why is this customer affected?", note: "Follow each link, then see who is missed when a rule is left out" },
  { id: "agents", name: "Where the agents went wrong", note: "Six recorded questions, step by step" },
  { id: "ask", name: "Ask your own question", note: "Three agents answer it live" },
  { id: "results", name: "Every test result", note: "All 324 runs, and what they can’t tell you" },
] as const;

let latest: string | undefined; // the last question asked is still there when you come back

export default function Explore({ at: [screen, which] }: { at: string[] }) {
  if (screen === "ask" && which) latest = which;
  if (!DETAIL.some((d) => d.id === screen)) return <Menu />;
  return (
    <>
      <p className="back"><a href="#/explore">All of Explore</a></p>
      {screen === "account" ? <Account /> : screen === "terms" ? <Terms at={which} /> : screen === "outage" ? <How /> : screen === "agents" ? <AgentScreen at={which} /> : screen === "ask" ? <Ask job={which ?? latest} /> : <Worth />}
    </>
  );
}

function Menu() {
  const { data } = useApi<TermList>("terms");
  return (
    <>
      <Head title="Explore the detail">Everything behind the four pages.</Head>
      <ul className="menu">
        {DETAIL.map((d) => <li key={d.id}><a href={`#/explore/${d.id}`}><strong>{d.id === "terms" && data ? `All ${data.terms.length} terms in the ontology` : d.name}</strong><span>{d.note}</span></a></li>)}
      </ul>
    </>
  );
}
