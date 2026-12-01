import type { ReactNode } from "react";

export interface Tip { x: number; y: number; body: ReactNode }

export function Tooltip({ tip }: { tip: Tip | null }) {
  if (!tip) return null;
  return <div className="tip num" style={{ left: tip.x, top: tip.y }}>{tip.body}</div>;
}
