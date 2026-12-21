// Zemin katmanlari: derinlik golgeyle degil tonla anlatilir (0 en alt).
export const surfaces = {
  dark: {
    s0: "#0b0b0b",
    s1: "#111111",
    s2: "#191818",
    s3: "#242121",
    s4: "#302b2c",
    line: "#302b2c",
    lineStrong: "#494044",
  },
  light: {
    s0: "#f3f2ef",
    s1: "#fbfaf8",
    s2: "#ffffff",
    s3: "#efeee9",
    s4: "#e6e4de",
    line: "#e2e0da",
    lineStrong: "#cfccc4",
  },
};

export const ink = {
  dark: {
    primary: "#f5f0e6",
    secondary: "#b9afb0",
    muted: "#9a8e91",
    disabled: "#71666a",
  },
  light: {
    primary: "#1a1b1e",
    secondary: "#4f535a",
    muted: "#7a7d84",
    disabled: "#aeb0b5",
  },
};

// Tek accentChoice: signal pink. Yalniz birincil eylem, secili durum, ilerleme.
export const accent = {
  dark: {
    main: "#ff2e63",
    strong: "#ff527a",
    soft: "rgba(255,46,99,0.14)",
    softer: "rgba(255,46,99,0.07)",
    on: "#ffffff",
  },
  light: {
    main: "#c71948",
    strong: "#a9123b",
    soft: "rgba(199,25,72,0.12)",
    softer: "rgba(199,25,72,0.06)",
    on: "#ffffff",
  },
};

export const status = {
  dark: { ok: "#5cc58a", warn: "#e2b04d", err: "#ec5f5f", info: "#7aa7e0" },
  light: { ok: "#1f8a55", warn: "#9a6500", err: "#c23a3a", info: "#2f69b3" },
};

// LoRA rol tonlari: dusuk doygunluk, yalniz rozet ve ince kenar.
export const roleHue = {
  karakter: "#d99a6c",
  realism: "#8fb7a0",
  kiyafet: "#b59ad6",
  poz: "#7fa6d6",
  ifade: "#d6a2b8",
  efekt: "#c9b26a",
  stil: "#9aa3ad",
  hareket: "#7fc0c4",
} as const;

 
/** Brand accents are the only source of interactive theme color values. */
export type AccentChoice = "crimson" | "orange";

export const accentVariants = {
  crimson: accent,
  orange: {
    dark: {
      main: "#ff892e",
      strong: "#ffae63",
      soft: "rgba(255,137,46,0.16)",
      softer: "rgba(255,137,46,0.08)",
      on: "#1b120b",
    },
    light: {
      main: "#b44d05",
      strong: "#963f00",
      soft: "rgba(180,77,5,0.13)",
      softer: "rgba(180,77,5,0.07)",
      on: "#ffffff",
    },
  },
} as const;

/** CSS bridge for non-MUI creativeLink.css; values stay in this theme module. */
export const creativeLinkColors = {
  dark: {
    paper: "#333333", ink: "#e0e0e0", muted: "#b5b5b5",
    surface: "#101010", code: "#222222", line: "#ffffff18",
    brandInk: "#eee4d4", header: "#141213", cover: "#191719",
    textStrong: "#f0f0f0", textEm: "#c5c5c5", textSoft: "#eeeeee",
    table: "#282828", tableStripe: "#ffffff04", codeAccent: "#f1b2c2",
    border: "#393939", softSurface: "#211b1e", textDim: "#cccccc",
    darkSurface: "#181617", white: "#ffffff", black: "#000000",
    coverDot: "#ffffff20", veil: "#cf1043",
  },
  light: {
    paper: "#f6f4f0", ink: "#252128", muted: "#68616b",
    surface: "#f0eeeb", code: "#e9e6e2", line: "#24212918",
    brandInk: "#fff7ed", header: "#e9e4df", cover: "#292428",
    textStrong: "#211e23", textEm: "#464149", textSoft: "#302e32",
    table: "#eae5df", tableStripe: "#00000004", codeAccent: "#9d3f50",
    border: "#d2cbc8", softSurface: "#e5dedb", textDim: "#514b50",
    darkSurface: "#ddd6d4", white: "#ffffff", black: "#000000",
    coverDot: "#ffffff20", veil: "#c51d4b",
  },
} as const;

/** Material colors for the gothic production-chain cards. */
export const taskRelicColors = {
  parchment: "#dfc6a8",
  parchmentLight: "#f4e0c7",
  parchmentEdge: "#ac805f",
  parchmentInk: "#302017",
  metal: "#b6956e",
  metalLight: "#f2d5a0",
  metalDark: "#5c4031",
  burgundy: "#531422",
  burgundyDark: "#291017",
  coal: "#211a1c",
  coalDark: "#100d10",
  ivory: "#f4e6d4",
  subdued: "#c9ad99",
  shadow: "rgba(0,0,0,.54)",
} as const;
