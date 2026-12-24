import { useEffect, useState, type ReactNode } from "react";
import { type Account, type Answer, type Step, useApi } from "./api";

const parts = () => window.location.hash.replace(/^#\/?/, "").split("/").map(safe).filter(Boolean);
function safe(s: string) {
  try {
    return decodeURIComponent(s);
  } catch {
    return "";
  }
}

/** The address after the #, so every screen, term and recording has its own link. */
export function useRoute() {
  const [at, set] = useState(parts);
  useEffect(() => {
    const on = () => set(parts());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return at;
}

export function Head({ title, children }: { title: ReactNode; children: ReactNode }) {
  return (
    <div className="head">
      <h1>{title}</h1>
      <p className="lead">{children}</p>
    </div>
  );
}

export function Next({ to, lead, children }: { to: string; lead: string; children: ReactNode }) {
  return (
    <div className="next">
      <p>{lead}</p>
      <a className="go" href={to}>{children}</a>
    </div>
  );
}

/** Shown while a screen has nothing to draw yet, or when the server can't be reached. */
export function Waiting({ error, retry }: { error?: string; retry?: () => void }) {
  if (!error) return <p className="waiting" role="status">Loading…</p>;
  if (error === "missing") return <p className="waiting" role="alert">There’s nothing at this address. <a href="#/what">Go to the first screen</a></p>;
  return (
    <div className="waiting" role="alert">
      <p>The app can’t reach its server. Check that it’s still running, then try again.</p>
      <button className="plain" onClick={retry}>Try again</button>
    </div>
  );
}

export function Mark({ right }: { right: boolean }) {
  return <span className={right ? "mark" : "mark wrong"} aria-hidden="true">{right ? "✓" : "✗"}</span>;
}

/** An answer in words. Account IDs are shown with their names. */
export function AnswerText({ answer, money }: { answer: Answer; money?: boolean }) {
  const { data } = useApi<Account[]>(answer.ids?.length || answer.left_out?.length ? "accounts" : null);
  if (answer.status === "cannot_be_determined" && !answer.ids?.length) return <strong className="answer">Can’t be determined</strong>;
  const ids = answer.ids ?? [], name = (i: string) => data?.find((a) => a.id === i)?.name;
  const left = (answer.left_out ?? []).map((i) => name(i) ?? i);
  const single = answer.number != null && answer.number !== ids.length ? (money ? answer.number.toLocaleString("en-GB", { minimumFractionDigits: 2 }) : answer.number.toLocaleString("en-GB")) : answer.date || answer.text;
  return (
    <div className="answerbox">
      {single != null && single !== "" && <strong className="answer">{single}</strong>}
      {single == null || single === "" ? <strong className="answer">{ids.length ? `${ids.length} found` : "None"}</strong> : null}
      {ids.length > 0 && (
        <details>
          <summary>Show the list</summary>
          <ul className="ids">{ids.map((i) => <li key={i}>{name(i) ?? i}{name(i) && <span className="soft"> {i}</span>}</li>)}</ul>
        </details>
      )}
      {left.length > 0 && left.length <= 6 && <p className="soft">Left out because they can’t be determined: {left.join(", ")}</p>}
      {left.length > 6 && <details><summary>Show {left.length} left out because they can’t be determined</summary><p className="soft">{left.join(", ")}</p></details>}
    </div>
  );
}

const DID: Record<string, string> = {
  run_sql: "Queried the database", search_handbook: "Searched the handbook", read_handbook_page: "Read a handbook page", look_up_view: "Looked up the database code",
  look_up_concept: "Looked up the ontology", query_graph: "Queried the facts the ontology worked out", check_records: "Checked records for faults",
};

const input = (s: Step) => Object.values(s.input ?? {}).map((v) => (Array.isArray(v) ? v.join(", ") || "Everything" : String(v))).join("\n");

export function Steps({ steps }: { steps: Step[] }) {
  return (
    <ol className="steps">
      {steps.filter((s) => s.kind !== "answer").map((s, i) => (
        <li key={i}>
          <span className="soft time">{Math.round(s.at)}s</span>
          {s.kind === "tool" ? (
            <div>
              <h3>{DID[s.tool!] ?? s.tool}{s.failed && <span className="failed"> (this failed)</span>}</h3>
              <pre>{input(s)}</pre>
              <details>
                <summary>Show what came back</summary>
                <pre className="out">{s.output}</pre>
              </details>
            </div>
          ) : (
            <div>
              <h3>{s.kind === "thinking" ? "Thought" : "Said"}</h3>
              <p className="said">{s.text}</p>
            </div>
          )}
        </li>
      ))}
    </ol>
  );
}
