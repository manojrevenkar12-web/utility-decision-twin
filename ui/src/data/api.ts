import type { QA } from "./types";

/** Live questions go to the operator API (roles + audit log) when the build is configured with one. */
export const OPERATOR_API = (import.meta.env.VITE_OPERATOR_API as string | undefined) ?? "";
const TOKEN = (import.meta.env.VITE_OPERATOR_TOKEN as string | undefined) ?? "";

export async function ask(question: string): Promise<QA> {
  const r = await fetch(`${OPERATOR_API}/v1/ask`, {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${TOKEN}` },
    body: JSON.stringify({ question }),
  });
  if (!r.ok) throw new Error(r.status === 401 || r.status === 403 ? "Your role cannot ask questions here." : `The operator API returned ${r.status}.`);
  const b = await r.json();
  return { question, tool: b.tool, args: b.args ?? {}, answer: b.answer, cites: b.cites ?? [], refused: b.refused };
}
