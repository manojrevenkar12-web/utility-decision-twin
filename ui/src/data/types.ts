export interface Junction { id: string; x: number; y: number; dma: string }
export interface Pipe { id: string; a: string; b: string; dma: string; material: string; year: number; diameter_m: number; risk: number }
export interface NightPoint { date: string; ls: number; excess_ls: number | null }
export interface Dma { id: string; properties: number; metered_share: number; km: number; night_flow: NightPoint[]; alarm: boolean; excess_ls: number }
export interface Job { kind: string; ref: string; hours: number; value_m3: number; dma: string; pipes: string[] }
export interface QA { question: string; tool: string | null; args: Record<string, unknown>; answer: string; cites: string[]; refused: boolean }
export interface Lineage { source: string; row: number; rule: string; original: unknown }
export interface LineageExample { id: string; attrs: Record<string, unknown>; lineage: Record<string, Lineage> }

export interface Snapshot {
  meta: { split: string; seed: number; day: number; date: string; design: string };
  network: { junctions: Junction[]; pipes: Pipe[]; loggers: { id: string; node: string }[] };
  dmas: Dma[];
  plan: Job[];
  integration: { issues: Record<string, number>; quality: Record<string, number | boolean>; validation_errors: number };
  agent: QA[];
  lab_truth: { running_leak_pipes: string[]; located_awaiting_repair: string[] };
  lineage_examples: LineageExample[];
}

export interface DesignResult {
  label: string; water_ml: number; saving_vs_status_quo_pct: number; saving_ci95: [number, number]; wins_vs_status_quo: number;
  mean_running_days: number; bursts: number; crew_h: number; cost_gbp_k: number;
}
export interface Report { split: string; utilities: number; designs: Record<string, DesignResult>; twin_vs_analytics: { saving_pct: number; ci95: [number, number]; wins: number } }
export type Results = Partial<Record<"dev" | "heldout", Report>>;
