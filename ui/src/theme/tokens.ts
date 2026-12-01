/** Design tokens. Colours come from the street: blue MDPE water main, yellow hydrant plate, alarm red, concrete. */
export const color = {
  paper: "#EEF1EE",
  surface: "#FFFFFF",
  ink: "#14232E",
  inkSoft: "#4A5B66",
  muted: "#8A9AA3",
  rule: "#CDD5D3",
  main: "#1E5FA8",
  mainSoft: "#9DB8D6",
  plate: "#E9B400",
  alarm: "#B42318",
  ok: "#2F7D4F",
} as const;

/** Sequential risk ramp: one hue, light to dark, for pipe strokes. */
export const riskRamp = ["#B9CBE0", "#8FAED1", "#6491C2", "#3B71AD", "#1E5FA8", "#123F73"] as const;

export const motion = {
  quick: 0.18,
  standard: 0.28,
  emphasised: 0.9,
  easeOut: [0.2, 0, 0, 1] as const,
  easeIn: [0.4, 0, 1, 1] as const,
} as const;

export const space = (n: number) => `${n * 4}px`;
