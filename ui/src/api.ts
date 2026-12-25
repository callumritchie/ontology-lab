import { useEffect, useState } from "react";

export type Agent = "B" | "E" | "D";
export const AGENTS: { id: Agent; name: string }[] = [
  { id: "B", name: "Written document" },
  { id: "E", name: "Database code" },
  { id: "D", name: "Ontology" },
];
export const agentName = (id: Agent) => AGENTS.find((a) => a.id === id)!.name;
export const each = <T,>(f: (id: Agent, name: string) => T) => AGENTS.map((a) => f(a.id, a.name));

export type Team = "company" | "account_management" | "finance";
export type Account = { id: string; name: string; kind: string; stage: string; counts: Record<Team, boolean> };
export type TermRow = { id: string; name: string; also: string[]; kind: "type" | "link" | "attribute" | "value"; area: string };
export type TermList = { size: { types: number; links: number }; terms: TermRow[] };
export type Neighbour = { id: string; name: string; via: string };
export type Term = Omit<TermRow, "area"> & { meaning: string; before: Neighbour[]; after: Neighbour[]; attributes: string[]; lines: { file: string; text: string }[] };
export type Reason = { text: string; made: boolean; rule: string };
export type Outage = {
  off: string;
  failed: Record<string, string>;
  services: Record<string, string>;
  features: Record<string, string>;
  customers: [string, string][];
  reasons: Record<string, Reason[]>;
};
export type Brief = { id: string; test: string; setup: Agent; rep: number; right: boolean; why: string; usd: number; seconds: number };
export type Story = {
  test: string; qid: string; rep: number; name: string; ask: string; meta: string; columns: string[]; cells: Record<Agent, string[]>;
  title: string; point: string; rule: string; evidence: { title: string; text: string; code: boolean };
  runs: Record<Agent, Brief>; again: Record<Agent, Brief[]>;
};
export type Score = { score: number; range: [number, number]; right: number; runs: number; usd: number; seconds: number };
export type Results = {
  tests: { id: string; setups: Record<Agent, Score> }[];
  grid: { id: string; name: string; setups: Record<Agent, Brief[]> }[];
  cost: Record<Agent, number>;
};
export type Answer = { status?: string; ids?: string[]; number?: number | null; date?: string | null; text?: string | null; left_out?: string[]; explanation?: string };
export type Step = { at: number; kind: "thinking" | "text" | "tool" | "answer"; text?: string | null; tool?: string; input?: Record<string, unknown>; output?: string; failed?: boolean };
export type Recording = Brief & {
  question: string; status: string; answer: Answer | null; steps: Step[]; calls: number; family: string; kind: "ids" | "number" | "date" | "text";
  correct: { determinable: boolean; value?: string[] | number | string | null };
};
export type LiveAgent = { setup: Agent; status: string; steps: Step[]; answer: Answer | null; usd: number; seconds: number | null };
export type Job = { id: string; question: string; began: number; done: boolean; agents: Record<Agent, LiveAgent> };
export type CanAsk = { state: "ok" | "no_key" | "no_money"; left: number; each: number; typical: number };

export async function get<T>(path: string): Promise<T> {
  const r = await fetch("/api/" + path);
  if (!r.ok) throw new Error(r.status === 404 ? "missing" : "failed");
  return r.json();
}

/** Loads a path, keeping the last answer on screen while the next one arrives. */
export function useApi<T>(path: string | null) {
  const [state, set] = useState<{ data?: T; error?: string; path?: string | null }>({});
  const [tries, retry] = useState(0);
  useEffect(() => {
    if (!path) return;
    let live = true;
    get<T>(path).then(
      (data) => live && set({ data, path }),
      (e: Error) => live && set((s) => ({ ...s, error: e.message, path })),
    );
    return () => {
      live = false;
    };
  }, [path, tries]);
  return { data: state.data, error: state.path === path ? state.error : undefined, busy: state.path !== path, retry: () => (set((s) => ({ ...s, path: undefined })), retry((n) => n + 1)) };
}

export const cents = (usd: number) => (usd * 100).toFixed(1) + "¢";
export const percent = (x: number) => Math.round(x * 100) + "%";
