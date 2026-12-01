import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useState } from "react";
import { ask, OPERATOR_API } from "../../data/api";
import type { QA } from "../../data/types";
import { motion as m } from "../../theme/tokens";

export function Assistant({ examples }: { examples: QA[] }) {
  const reduce = useReducedMotion();
  const [current, setCurrent] = useState<QA | null>(examples[0] ?? null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const live = OPERATOR_API !== "";

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!text.trim()) return;
    setBusy(true);
    setError(null);
    try {
      setCurrent(await ask(text.trim()));
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="panel" aria-labelledby="ask-h">
      <header>
        <h2 id="ask-h">Ask the model</h2>
        <span className="small soft">Answers come from the network model; every answer names its objects</span>
      </header>
      <div className="chips" role="list">
        {examples.map((q) => (
          <button key={q.question} role="listitem" className={`chip ${current?.question === q.question ? "on" : ""}`} onClick={() => setCurrent(q)}>
            {q.question}
          </button>
        ))}
      </div>
      <form onSubmit={submit} className="ask-form">
        <label htmlFor="q" className="small soft">{live ? "Your question" : "Connect the operator API (VITE_OPERATOR_API) to ask your own question"}</label>
        <div className="ask-row">
          <input id="q" value={text} onChange={(e) => setText(e.target.value)} disabled={!live || busy} placeholder="Which cast iron pipes in DMA-D were laid before 1950?" />
          <button type="submit" disabled={!live || busy || !text.trim()}>{busy ? "Asking…" : "Ask"}</button>
        </div>
        {error && <p className="small" role="alert" style={{ color: "var(--alarm)" }}>{error}</p>}
      </form>
      <AnimatePresence mode="wait">
        {current && (
          <motion.div key={current.question} className={`answer ${current.refused ? "refused" : ""}`}
            initial={reduce ? false : { opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: m.quick * 0.7 } }}
            transition={{ duration: m.quick, ease: m.easeOut }}>
            <p>{current.answer}</p>
            <p className="small soft">
              {current.refused ? "Refused: no tool covers this question." : <>Tool <code>{current.tool}</code>{Object.keys(current.args).length > 0 && <> with <code>{JSON.stringify(current.args)}</code></>}</>}
            </p>
            {current.cites.length > 0 && (
              <p className="cites small">{current.cites.slice(0, 10).map((c) => <span key={c} className="cite num">{c}</span>)}
                {current.cites.length > 10 && <span className="soft"> +{current.cites.length - 10} more</span>}</p>
            )}
          </motion.div>
        )}
      </AnimatePresence>
    </section>
  );
}
