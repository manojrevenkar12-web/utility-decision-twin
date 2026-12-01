import { render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { App } from "../App";
import type { Snapshot } from "../data/types";

const snap: Snapshot = {
  meta: { split: "dev", seed: 1, day: 3, date: "2026-03-05", design: "TWIN" },
  network: {
    junctions: [{ id: "J0001", x: 0, y: 0, dma: "DMA-A" }, { id: "J0002", x: 190, y: 0, dma: "DMA-A" }],
    pipes: [{ id: "P00001", a: "J0001", b: "J0002", dma: "DMA-A", material: "CI", year: 1931, diameter_m: 0.1, risk: 0.2 }],
    loggers: [],
  },
  dmas: [{ id: "DMA-A", properties: 120, metered_share: 0.5, km: 0.2, alarm: true, excess_ls: 0.8,
           night_flow: [{ date: "2026-03-04", ls: 3, excess_ls: 0.8 }, { date: "2026-03-05", ls: 3.1, excess_ls: null }] }],
  plan: [],
  integration: { issues: { duplicate_pipe: 2 }, quality: { loggers: 1, loggers_matched: 1, loggers_matched_raw: 0, work_orders: 3, work_orders_attached: 3, work_orders_attached_raw: 1 }, validation_errors: 0 },
  agent: [{ question: "Is there a leak alarm in DMA-A?", tool: "dma_status", args: { dma: "DMA-A" }, answer: "DMA-A: alarm on.", cites: ["DMA-A"], refused: false }],
  lab_truth: { running_leak_pipes: ["P00001"], located_awaiting_repair: [] },
  lineage_examples: [],
};

function mockFetch(map: Record<string, unknown | number>) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(map).find((k) => url.endsWith(k));
    const v = key ? map[key] : 404;
    return typeof v === "number" ? new Response("", { status: v }) : new Response(JSON.stringify(v), { status: 200 });
  }));
}

afterEach(() => vi.unstubAllGlobals());

describe("App", () => {
  it("shows a loading state first", () => {
    vi.stubGlobal("fetch", vi.fn(() => new Promise(() => {})));
    render(<App />);
    expect(screen.getByRole("status").textContent).toMatch(/Loading today/);
  });

  it("explains a missing snapshot", async () => {
    mockFetch({ "snapshot.json": 404, "results.json": {} });
    render(<App />);
    expect((await screen.findByRole("alert")).textContent).toMatch(/udt snapshot/);
  });

  it("renders the day, an empty plan and the assistant's grounded answer", async () => {
    mockFetch({ "snapshot.json": snap, "results.json": {} });
    render(<App />);
    expect(await screen.findByText(/No crew work planned today/)).toBeTruthy();
    expect(screen.getByText("DMA-A: alarm on.")).toBeTruthy();
    expect(screen.getByText(/1 in alarm/)).toBeTruthy();
    expect(screen.getByText(/No results yet/)).toBeTruthy();
    expect(screen.getByRole("button", { name: "Ask" }).hasAttribute("disabled")).toBe(true);
  });
});
