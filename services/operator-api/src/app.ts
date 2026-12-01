import Fastify, { type FastifyInstance, type FastifyReply, type FastifyRequest } from "fastify";
import { z } from "zod";
import { AuditLog } from "./audit.js";
import { allowed, type Principal, type Role } from "./auth.js";

export interface Deps {
  engineUrl: string;
  tokens: Map<string, Principal>;
  audit: AuditLog;
  fetchImpl?: typeof fetch;
}

const AskBody = z.object({ question: z.string().trim().min(1).max(500) });
const ApproveBody = z.object({
  date: z.string().regex(/^\d{4}-\d{2}-\d{2}$/),
  jobs: z.array(z.string().min(1)).min(1).max(200),
  note: z.string().max(1000).optional(),
});

declare module "fastify" {
  interface FastifyRequest {
    principal?: Principal;
  }
}

export function buildApp(deps: Deps): FastifyInstance {
  const app = Fastify({ logger: false });
  const f = deps.fetchImpl ?? fetch;

  const guard = (need: Role) => async (req: FastifyRequest, reply: FastifyReply) => {
    const tok = (req.headers.authorization ?? "").replace(/^Bearer\s+/i, "");
    const p = deps.tokens.get(tok);
    if (!p) return reply.code(401).send({ error: "unknown or missing token" });
    if (!allowed(p, need)) {
      deps.audit.append(p.user, p.role, "denied", { route: req.routeOptions.url, need });
      return reply.code(403).send({ error: `needs role ${need}` });
    }
    req.principal = p;
  };

  async function engine(path: string, init?: RequestInit): Promise<{ status: number; body: unknown }> {
    const r = await f(`${deps.engineUrl}${path}`, { ...init, headers: { "content-type": "application/json", ...(init?.headers ?? {}) } });
    return { status: r.status, body: await r.json() };
  }

  app.get("/healthz", async () => ({ ok: true }));

  for (const path of ["/dmas", "/plan", "/network", "/integration"]) {
    app.get(`/v1${path}`, { preHandler: guard("viewer") }, async (_req, reply) => {
      const r = await engine(path);
      return reply.code(r.status).send(r.body);
    });
  }

  app.get<{ Params: { id: string } }>("/v1/objects/:id", { preHandler: guard("viewer") }, async (req, reply) => {
    if (!/^[A-Za-z0-9_-]{1,40}$/.test(req.params.id)) return reply.code(400).send({ error: "bad id" });
    const r = await engine(`/objects/${encodeURIComponent(req.params.id)}`);
    return reply.code(r.status).send(r.body);
  });

  app.post("/v1/ask", { preHandler: guard("viewer") }, async (req, reply) => {
    const body = AskBody.safeParse(req.body);
    if (!body.success) return reply.code(400).send({ error: body.error.issues[0]?.message });
    const r = await engine("/ask", { method: "POST", body: JSON.stringify(body.data) });
    const p = req.principal!;
    const out = r.body as { tool: string | null; cites: string[]; refused: boolean };
    deps.audit.append(p.user, p.role, "ask", { question: body.data.question, tool: out.tool, cites: out.cites?.slice(0, 20), refused: out.refused });
    return reply.code(r.status).send(r.body);
  });

  app.post("/v1/plan/approve", { preHandler: guard("planner") }, async (req, reply) => {
    const body = ApproveBody.safeParse(req.body);
    if (!body.success) return reply.code(400).send({ error: body.error.issues[0]?.message });
    const plan = (await engine("/plan")).body as { date: string; jobs: { ref: string }[] };
    if (plan.date !== body.data.date) return reply.code(409).send({ error: `plan is for ${plan.date}` });
    const known = new Set(plan.jobs.map((j) => j.ref));
    const unknown = body.data.jobs.filter((j) => !known.has(j));
    if (unknown.length) return reply.code(422).send({ error: "jobs not in today's plan", unknown });
    const p = req.principal!;
    const e = deps.audit.append(p.user, p.role, "approve_plan", body.data);
    return reply.code(201).send({ approved: body.data.jobs.length, audit_seq: e.seq });
  });

  app.get("/v1/audit", { preHandler: guard("admin") }, async () => ({ entries: deps.audit.list(), ...deps.audit.verify() }));

  return app;
}
