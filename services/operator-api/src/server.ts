import { AuditLog } from "./audit.js";
import { parseTokens } from "./auth.js";
import { buildApp } from "./app.js";

const app = buildApp({
  engineUrl: process.env.UDT_ENGINE_URL ?? "http://127.0.0.1:8700",
  tokens: parseTokens(process.env.UDT_TOKENS),
  audit: new AuditLog(process.env.UDT_AUDIT_PATH ?? "audit.jsonl"),
});

app.listen({ host: process.env.HOST ?? "0.0.0.0", port: Number(process.env.PORT ?? 8080) }).catch((err) => {
  console.error(err);
  process.exit(1);
});
