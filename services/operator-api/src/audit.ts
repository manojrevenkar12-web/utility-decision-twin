import { createHash } from "node:crypto";
import { appendFileSync, existsSync, readFileSync } from "node:fs";

export interface AuditEntry {
  seq: number;
  at: string;
  user: string;
  role: string;
  action: string;
  detail: unknown;
  prev: string;
  hash: string;
}

const GENESIS = "0".repeat(64);

function digest(e: Omit<AuditEntry, "hash">): string {
  return createHash("sha256").update(JSON.stringify([e.seq, e.at, e.user, e.role, e.action, e.detail, e.prev])).digest("hex");
}

/** Append-only audit log; each line carries the hash of the previous one, so an edited or deleted line is detectable. */
export class AuditLog {
  private entries: AuditEntry[] = [];

  constructor(private readonly path?: string, private readonly now: () => Date = () => new Date()) {
    if (path && existsSync(path)) {
      this.entries = readFileSync(path, "utf8").split("\n").filter(Boolean).map((l) => JSON.parse(l) as AuditEntry);
    }
  }

  append(user: string, role: string, action: string, detail: unknown): AuditEntry {
    const last = this.entries.at(-1);
    const base = { seq: (last?.seq ?? -1) + 1, at: this.now().toISOString(), user, role, action, detail, prev: last?.hash ?? GENESIS };
    const entry: AuditEntry = { ...base, hash: digest(base) };
    this.entries.push(entry);
    if (this.path) appendFileSync(this.path, JSON.stringify(entry) + "\n");
    return entry;
  }

  list(): readonly AuditEntry[] {
    return this.entries;
  }

  verify(entries: readonly AuditEntry[] = this.entries): { ok: boolean; brokenAt: number | null } {
    let prev = GENESIS;
    for (const e of entries) {
      const { hash, ...base } = e;
      if (e.prev !== prev || digest(base) !== hash) return { ok: false, brokenAt: e.seq };
      prev = hash;
    }
    return { ok: true, brokenAt: null };
  }
}
