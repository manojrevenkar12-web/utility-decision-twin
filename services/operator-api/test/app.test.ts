import { mkdtempSync, readFileSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { buildApp } from "../src/app.js";
import { AuditLog } from "../src/audit.js";
import { parseTokens } from "../src/auth.js";

const tokens = parseTokens(JSON.stringify({ v: { user: "ana", role: "viewer" }, p: { user: "radu", role: "planner" }, a: { user: "ops", role: "admin" } }));

function fakeEngine(): typeof fetch {
  return (async (url: string | URL | Request, init?: RequestInit) => {
    const path = String(url).replace("http://engine", "");
    const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });
    if (path === "/plan") return json({ date: "2026-03-26", jobs: [{ ref: "DMA-A#0" }, { ref: "DMA-A#1" }] });
    if (path === "/dmas") return json([{ id: "DMA-A", alarm: true }]);
    if (path === "/ask") {
      const q = JSON.parse(String(init?.body)).question as string;
      return json({ answer: "ok", tool: q.includes("plan") ? "plan" : null, cites: ["P00001"], refused: !q.includes("plan") });
    }
    if (path.startsWith("/objects/")) return json({ detail: "no object" }, 404);
    return json({});
  }) as typeof fetch;
}

function app(audit = new AuditLog()) {
  return { audit, app: buildApp({ engineUrl: "http://engine", tokens, audit, fetchImpl: fakeEngine() }) };
}

const auth = (t: string) => ({ authorization: `Bearer ${t}` });

describe("roles", () => {
  it("rejects missing and unknown tokens", async () => {
    const { app: a } = app();
    expect((await a.inject({ url: "/v1/dmas" })).statusCode).toBe(401);
    expect((await a.inject({ url: "/v1/dmas", headers: auth("nope") })).statusCode).toBe(401);
  });

  it("lets a viewer read but not approve, and audits the denial", async () => {
    const { app: a, audit } = app();
    expect((await a.inject({ url: "/v1/dmas", headers: auth("v") })).json()).toEqual([{ id: "DMA-A", alarm: true }]);
    const r = await a.inject({ method: "POST", url: "/v1/plan/approve", headers: auth("v"), payload: { date: "2026-03-26", jobs: ["DMA-A#0"] } });
    expect(r.statusCode).toBe(403);
    expect(audit.list().at(-1)?.action).toBe("denied");
  });

  it("keeps the audit log for admins only", async () => {
    const { app: a } = app();
    expect((await a.inject({ url: "/v1/audit", headers: auth("p") })).statusCode).toBe(403);
    expect((await a.inject({ url: "/v1/audit", headers: auth("a") })).json().ok).toBe(true);
  });
});

describe("plan approval", () => {
  it("approves jobs that are in today's plan", async () => {
    const { app: a, audit } = app();
    const r = await a.inject({ method: "POST", url: "/v1/plan/approve", headers: auth("p"), payload: { date: "2026-03-26", jobs: ["DMA-A#0"], note: "ok" } });
    expect(r.statusCode).toBe(201);
    expect(audit.list().at(-1)).toMatchObject({ user: "radu", action: "approve_plan" });
  });

  it("refuses a stale date, unknown jobs and malformed bodies", async () => {
    const { app: a } = app();
    const post = (payload: unknown) => a.inject({ method: "POST", url: "/v1/plan/approve", headers: auth("p"), payload: payload as object });
    expect((await post({ date: "2026-03-25", jobs: ["DMA-A#0"] })).statusCode).toBe(409);
    expect((await post({ date: "2026-03-26", jobs: ["DMA-Z#9"] })).json().unknown).toEqual(["DMA-Z#9"]);
    expect((await post({ date: "yesterday", jobs: [] })).statusCode).toBe(400);
  });
});

describe("assistant", () => {
  it("proxies questions and records them in the audit log", async () => {
    const { app: a, audit } = app();
    const r = await a.inject({ method: "POST", url: "/v1/ask", headers: auth("v"), payload: { question: "what is the plan" } });
    expect(r.json().tool).toBe("plan");
    expect(audit.list().at(-1)).toMatchObject({ action: "ask", detail: { question: "what is the plan", cites: ["P00001"] } });
    expect((await a.inject({ method: "POST", url: "/v1/ask", headers: auth("v"), payload: { question: "   " } })).statusCode).toBe(400);
  });

  it("rejects odd object ids before they reach the engine", async () => {
    const { app: a } = app();
    expect((await a.inject({ url: "/v1/objects/..%2Fetc", headers: auth("v") })).statusCode).toBe(400);
    expect((await a.inject({ url: "/v1/objects/P99999", headers: auth("v") })).statusCode).toBe(404);
  });
});

describe("audit log", () => {
  it("detects an edited line after a restart", () => {
    const dir = mkdtempSync(join(tmpdir(), "audit-"));
    const path = join(dir, "audit.jsonl");
    const log = new AuditLog(path);
    log.append("ana", "viewer", "ask", { q: 1 });
    log.append("radu", "planner", "approve_plan", { jobs: ["DMA-A#0"] });
    log.append("ops", "admin", "ask", { q: 2 });
    expect(new AuditLog(path).verify().ok).toBe(true);
    const lines = readFileSync(path, "utf8").split("\n");
    lines[1] = lines[1]!.replace("DMA-A#0", "DMA-B#0");
    writeFileSync(path, lines.join("\n"));
    expect(new AuditLog(path).verify()).toEqual({ ok: false, brokenAt: 1 });
  });
});
