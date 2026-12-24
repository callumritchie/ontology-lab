import type { Account, Team } from "./api";

/** Where each account's dot sits, inside the circle and beside it. Units are hundredths of the drawing's width. */
export const GROUPS = [
  { id: "prospect", text: "prospects", wide: [56, 5], tall: [0, 55] },
  { id: "closed", text: "closed", wide: [78, 5], tall: [27, 55] },
  { id: "partner", text: "partners", wide: [56, 14.5], tall: [0, 64] },
  { id: "test", text: "internal test accounts", wide: [78, 14.5], tall: [27, 64] },
  { id: "wind", text: "winding down", wide: [56, 24], tall: [0, 73] },
  { id: "nosub", text: "live, no active subscription", wide: [56, 33.5], tall: [0, 82] },
] as const;
export type Group = (typeof GROUPS)[number]["id"] | "stay";

export function groupOf(a: Account): Group {
  if (a.kind === "internal") return "test";
  if (a.kind === "partner") return "partner";
  if (a.stage === "P") return "prospect";
  if (a.stage === "X") return "closed";
  if (a.stage === "W") return "wind";
  return a.counts.finance ? "stay" : "nosub";
}

type Spot = [number, number];
export type Dot = { account: Account; group: Group; inside: Spot | null; wide: Spot | null; tall: Spot | null };

export function place(accounts: Account[]): Dot[] {
  const of = new Map<Group, Account[]>();
  accounts.forEach((a) => of.set(groupOf(a), [...(of.get(groupOf(a)) ?? []), a]));
  const get = (g: Group) => [...(of.get(g) ?? [])].sort((a, b) => +a.counts.finance - +b.counts.finance);
  const movers = [...get("test"), ...get("wind"), ...get("nosub")], everyone = [...movers, ...get("stay")];
  // rings of dots, with the ones that come and go nearest the right-hand side
  const rings = [13.2, 16.2, 19.2, 22.2], total = rings.reduce((a, b) => a + b);
  const sizes = rings.map((r) => Math.round((everyone.length * r) / total));
  sizes[3] += everyone.length - sizes.reduce((a, b) => a + b);
  const spots = rings.flatMap((r, k) => Array.from({ length: sizes[k] }, (_, i): Spot => [25.5 + r * Math.cos((2 * Math.PI * (i + 0.5)) / sizes[k]), 25.5 + r * Math.sin((2 * Math.PI * (i + 0.5)) / sizes[k])])).sort((a, b) => b[0] - a[0] || b[1] - a[1]);
  const tests = get("test").length;
  const order = [...spots.slice(0, tests), ...spots.slice(tests, movers.length).sort((a, b) => a[1] - b[1]), ...spots.slice(movers.length)];
  const inside = new Map(everyone.map((a, i) => [a.id, order[i]]));
  return accounts.map((account) => {
    const group = groupOf(account), g = GROUPS.find((x) => x.id === group), j = g ? get(group).indexOf(account) : 0;
    const out = (at: readonly [number, number], across: number): Spot => [at[0] + (j % across) * 2.9 + 1, at[1] + 3 + Math.floor(j / across) * 2.9 + 1];
    return { account, group, inside: inside.get(account.id) ?? null, wide: g ? out(g.wide, 14) : null, tall: g ? out(g.tall, group === "nosub" ? 17 : 9) : null };
  });
}

export const inTeam = (d: Dot, team: Team) => d.account.counts[team];
