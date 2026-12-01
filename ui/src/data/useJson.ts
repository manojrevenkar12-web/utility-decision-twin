import { useEffect, useState } from "react";

export type Load<T> = { state: "loading" } | { state: "error"; message: string } | { state: "ready"; data: T };

export function useJson<T>(url: string): Load<T> {
  const [s, set] = useState<Load<T>>({ state: "loading" });
  useEffect(() => {
    let live = true;
    fetch(url)
      .then(async (r) => {
        if (!r.ok) throw new Error(`${url} returned ${r.status}`);
        return (await r.json()) as T;
      })
      .then((data) => live && set({ state: "ready", data }))
      .catch((e: Error) => live && set({ state: "error", message: e.message }));
    return () => {
      live = false;
    };
  }, [url]);
  return s;
}
