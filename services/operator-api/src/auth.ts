import { z } from "zod";

export const Role = z.enum(["viewer", "planner", "admin"]);
export type Role = z.infer<typeof Role>;

export const Principal = z.object({ user: z.string().min(1), role: Role });
export type Principal = z.infer<typeof Principal>;

const RANK: Record<Role, number> = { viewer: 0, planner: 1, admin: 2 };

/** UDT_TOKENS is a JSON object of bearer token -> {user, role}, mounted from a Kubernetes secret. */
export function parseTokens(raw: string | undefined): Map<string, Principal> {
  const parsed = z.record(Principal).parse(JSON.parse(raw ?? "{}"));
  return new Map(Object.entries(parsed));
}

export function allowed(p: Principal, need: Role): boolean {
  return RANK[p.role] >= RANK[need];
}
