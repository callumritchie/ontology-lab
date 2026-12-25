import { cleanup, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "../src/App";
import { agreement } from "../src/Ask";
import type { Account, LiveAgent } from "../src/api";
import { place } from "../src/crowd";
import data from "../src/story.json";

const pages = data as { claim: string; asks?: { text: string }[]; words?: { text: string }[] }[];

const acc = (id: string, name: string, kind: string, stage: string, finance: boolean): Account => ({
  id, name, kind, stage, counts: { company: kind === "customer" && "LW".includes(stage), account_management: kind === "customer" && stage === "L", finance },
});
const ACCOUNTS = [
  acc("AC-1", "Test One", "internal", "L", true), acc("AC-2", "Leaving Ltd", "customer", "W", true), acc("AC-3", "Subsidiary Ltd", "customer", "L", false),
  acc("AC-4", "Steady Ltd", "customer", "L", true), acc("AC-5", "Gone Ltd", "customer", "X", false), acc("AC-6", "Maybe Ltd", "customer", "P", false), acc("AC-7", "Friend Ltd", "partner", "L", false),
];
const term = (id: string, over = {}) => ({ id, name: id, also: [], kind: "type", meaning: "", before: [], after: [], attributes: [], lines: [{ file: "core.ttl", text: `mp:${id} a owl:Class .` }], ...over });
const outage = (off: string) => ({
  off, failed: { s1: "Document store" }, services: off ? { s1: "Document store" } : { s2: "File exporter", s1: "Document store" }, features: { f: "Pay export" },
  customers: off ? [["AC-4", "Steady Ltd"]] : [["AC-3", "Subsidiary Ltd"], ["AC-4", "Steady Ltd"]],
  reasons: { "AC-3": [{ text: "It depends on it.", made: true, rule: "takesDown-from-failed-then-propsUp" }], "AC-4": [{ text: "It pays directly.", made: false, rule: "" }] },
});
const agent = (over: Partial<LiveAgent> = {}): LiveAgent => ({ setup: "B", status: "submitted", steps: [], answer: { status: "answered", ids: ["AC-1", "AC-2"] }, usd: 0.01, seconds: 5, ...over });
const story = {
  test: "main-base", qid: "fees1", rep: 1, name: "Fees", ask: "What do they pay?", meta: "Standard test.", columns: ["a", "b", "c"], cells: { B: ["1", "2", "3"], E: ["1", "2", "3"], D: ["1", "2", "3"] }, title: "t", point: "p", rule: "r",
  evidence: { title: "e", text: "x", code: false }, runs: Object.fromEntries(["B", "E", "D"].map((s) => [s, { id: `main-base/fees1/${s}/1`, right: s !== "D", usd: 0.01 }])), again: {},
};
let replies: Record<string, unknown>, sent: string[];

beforeEach(() => {
  window.scrollTo = vi.fn();
  Element.prototype.scrollIntoView = vi.fn();
  sent = [];
  replies = {
    accounts: ACCOUNTS, terms: { size: { types: 2, links: 1 }, terms: [{ id: "Customer", name: "Customer", also: ["client"], kind: "type", area: "Accounts" }, { id: "Region", name: "Region", also: [], kind: "type", area: "Platform" }] },
    "terms/Customer": term("Customer", { after: [{ id: "Region", name: "Region", via: "lives in" }] }), "terms/Region": term("Region"),
    outage: outage(""), "outage?off=takesDown-from-failed-then-propsUp": outage("takesDown-from-failed-then-propsUp"), stories: [story], ask: { state: "ok", left: 2, each: 0.2, typical: 0.084 },
    "ask/j1": { id: "j1", question: "Who left?", began: 0, done: true, agents: { B: agent(), E: agent({ setup: "E" }), D: agent({ setup: "D", status: "budget", answer: null }) } },
  };
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    const path = url.replace("/api/", "");
    if (init?.method === "POST") return sent.push(String(init.body)), { ok: true, json: async () => ({ id: "j1" }) };
    return path in replies ? { ok: true, json: async () => replies[path] } : { ok: false, status: 404, json: async () => ({}) };
  }));
});
afterEach(cleanup);
const open = (hash: string) => ((window.location.hash = hash), render(<App />), userEvent.setup());

test("each team's verdict and count follow the account and the meaning", async () => {
  const user = open("#/explore/account");
  expect((await screen.findByRole("heading", { level: 1 })).textContent).toBe("Is Test One a customer?");
  const verdicts = () => within(screen.getByRole("group", { name: "Whose meaning" })).getAllByRole("button").map((b) => b.textContent!.match(/(Yes|No)$/)![0]);
  expect(verdicts()).toEqual(["No", "No", "Yes"]);
  await user.click(screen.getByRole("button", { name: /^Finance/ }));
  expect(screen.getByRole("heading", { name: "What Finance means" })).toBeTruthy();
  await user.type(screen.getByRole("searchbox", { name: /Find any of the/ }), "leaving");
  await user.click((await screen.findAllByRole("button", { name: "Leaving Ltd" })).at(-1)!);
  expect(verdicts()).toEqual(["Yes", "No", "Yes"]);
  await user.type(screen.getByRole("searchbox", { name: /Find any of the/ }), "zzz");
  expect(await screen.findByText("No account has that name.")).toBeTruthy();
});

test("every account has its own place in the crowd", () => {
  const dots = place(ACCOUNTS);
  for (const d of dots) expect(d.inside ?? d.wide).toBeTruthy();
  expect(dots.filter((d) => Object.values(d.account.counts).some(Boolean)).every((d) => d.inside)).toBe(true);
  expect(new Set(dots.map((d) => String(d.inside ?? d.wide))).size).toBe(ACCOUNTS.length);
});

test("terms can be searched and followed, and a wrong one says so", async () => {
  const user = open("#/explore/terms/Customer");
  await user.click(await screen.findByRole("link", { name: /lives in/ }));
  expect(await screen.findByRole("heading", { level: 3, name: "Region" })).toBeTruthy();
  await user.type(screen.getByRole("searchbox", { name: "Find a term" }), "client");
  expect(within(screen.getByRole("region", { name: "All terms" })).getAllByRole("link")).toHaveLength(1);
  cleanup();
  open("#/explore/terms/Nonsense");
  expect(await screen.findByText(/nothing at this address/)).toBeTruthy();
});

test("switching a rule off shows who goes missing and why, and back again", async () => {
  const user = open("#/explore/outage");
  await user.click(await screen.findByRole("button", { name: /a service goes down/ }));
  expect(await screen.findByRole("heading", { name: /1 customer goes missing/ })).toBeTruthy();
  expect(screen.getByText(/Switched off:/)).toBeTruthy();
  await user.click(screen.getByRole("button", { name: "Steady Ltd" }));
  expect(screen.getByRole("heading", { name: "Why Steady Ltd is on the list" })).toBeTruthy();
  expect(screen.queryByText(/Switched off:/)).toBeNull();
  await user.click(screen.getByRole("button", { name: "All rules on" }));
  expect(await screen.findByRole("heading", { name: "What happens when a rule is missing?" })).toBeTruthy();
});

test("a live question is sent once and its answers are compared", async () => {
  const user = open("#/explore/ask");
  const send = await screen.findByRole("button", { name: /Ask all three, about 8¢/ });
  await user.click(send);
  expect(screen.getByRole("alert").textContent).toBe("Write a full question first.");
  await user.type(screen.getByRole("textbox"), "Who left this year?");
  await user.click(send);
  expect(await screen.findByText("The two that answered gave the same answer.")).toBeTruthy();
  expect(screen.getByText("Stopped at its cost limit")).toBeTruthy();
  window.location.hash = "#/explore/agents/fees1"; // the live question is still there when you come back
  expect(await screen.findByRole("heading", { level: 2, name: "What do they pay?" })).toBeTruthy();
  window.location.hash = "#/explore/ask";
  expect(await screen.findByText("The two that answered gave the same answer.")).toBeTruthy();
  expect(sent).toEqual([JSON.stringify({ question: "Who left this year?" })]);
});

test("without a key, asking is off and says why", async () => {
  replies.ask = { state: "no_key", left: 2, each: 0.2, typical: 0.084 };
  open("#/explore/ask");
  expect(await screen.findByText(/ANTHROPIC_API_KEY/)).toBeTruthy();
  expect((screen.getByRole("button", { name: /Ask all three/ }) as HTMLButtonElement).disabled).toBe(true);
});

test("when the server is down, a retry brings the screen back", async () => {
  const up = globalThis.fetch;
  vi.stubGlobal("fetch", vi.fn(async () => { throw new Error("down"); }));
  const user = open("#/explore/outage");
  const again = await screen.findByRole("button", { name: "Try again" });
  vi.stubGlobal("fetch", up);
  await user.click(again);
  await waitFor(() => expect(screen.getByRole("heading", { level: 1 }).textContent).toMatch(/2 affected customers/));
});

test("agreement is judged on the answer, not its order or wording", () => {
  const ids = (...x: string[]) => agent({ answer: { status: "answered", ids: x, number: x.length, explanation: String(Math.random()) } });
  const none = agent({ answer: { status: "cannot_be_determined", ids: [] } });
  expect(agreement([ids("a", "b"), ids("b", "a"), ids("a", "b")])).toBe("All three gave the same answer.");
  expect(agreement([ids("a"), ids("a"), none])).toBe("Two agree and one doesn’t.");
  expect(agreement([ids("a"), ids("b"), none])).toBe("All three gave different answers.");
  const only = (n: number) => agent({ answer: { status: "answered", ids: [], number: n } });
  expect(agreement([ids("a", "b"), only(2), ids("b", "a")])).toBe("All three gave the same answer.");
  expect(agreement([ids("a", "b"), only(3), ids("b", "a")])).toBe("Two agree and one doesn’t.");
  expect(agreement([ids("a"), agent({ answer: null, status: "error" }), agent({ answer: null, status: "error" })])).toBe("Only one agent gave an answer.");
});

test("each page makes its claim, every example can be picked, and Next leads on to Explore", async () => {
  const user = open("#/1");
  for (const [i, page] of pages.entries()) {
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(page.claim);
    const names = (page.asks ?? page.words)!.map((o) => o.text);
    for (const name of names) {
      await user.click(screen.getByRole("button", { name }));
      await waitFor(() => expect(screen.getByRole("button", { name }).getAttribute("aria-pressed")).toBe("true"));
      expect(screen.getAllByRole("button", { pressed: true })).toHaveLength(1);
    }
    await user.click(screen.getByRole("link", { name: i < 3 ? "Next" : "Explore the detail" }));
    await waitFor(() => expect(screen.getByRole("heading", { level: 1 }).textContent).not.toBe(page.claim));
  }
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Explore the detail");
  expect(within(screen.getByRole("main")).getAllByRole("link")).toHaveLength(6);
});

test("a link to one example opens it, and a wrong one opens the first", () => {
  open("#/1/3");
  expect(screen.getByText("24 incidents")).toBeTruthy();
  cleanup();
  open("#/3/9");
  expect(screen.getByText("79 have a problem")).toBeTruthy();
});

test.each([["#/what", "#/explore/account"], ["#/what/Region", "#/explore/terms/Region"], ["#/how", "#/explore/outage"], ["#/agent/fees1", "#/explore/agents/fees1"], ["#/agent/ask/j1", "#/explore/ask/j1"], ["#/agent", "#/explore/agents"], ["#/worth", "#/explore/results"]])("the old address %s still works", async (old, now) => {
  replies.results = { tests: ["base", "scale", "ambiguity"].map((t) => ({ id: "main-" + t, setups: Object.fromEntries(["B", "E", "D"].map((s) => [s, { score: 0.5, range: [0.4, 0.6], right: 1, runs: 2, usd: 0.01, seconds: 1 }])) })), grid: [], cost: { B: 0.01, E: 0.01, D: 0.01 } };
  open(old);
  await waitFor(() => expect(window.location.hash).toBe(now));
  expect(await screen.findByRole("heading", { level: 1 })).toBeTruthy();
});
