import type { ReactNode } from "react";

export function Loading({ what }: { what: string }) {
  return (
    <div className="state" role="status" aria-live="polite">
      <div className="skeleton" />
      <p className="soft small">Loading {what}…</p>
    </div>
  );
}

export function Failed({ message, hint }: { message: string; hint?: string }) {
  return (
    <div className="state state-error" role="alert">
      <p><strong>Could not load the data.</strong> {message}</p>
      {hint && <p className="soft small">{hint}</p>}
    </div>
  );
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="state state-empty"><p className="soft">{children}</p></div>;
}
