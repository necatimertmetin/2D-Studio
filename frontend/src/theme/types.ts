import type { surfaces, roleHue } from "./colors";
import type { sizes, radius } from "./layout";
import type { motion } from "./motion";
import type { CSSProperties } from "react";

export type Mode = "dark" | "light";
export type Density = "compact" | "comfortable";

declare module "@mui/material/styles" {
  interface Palette {
    surface: typeof surfaces.dark;
    accentSoft: string;
    accentSofter: string;
    role: typeof roleHue;
  }
  interface PaletteOptions {
    surface?: typeof surfaces.dark;
    accentSoft?: string;
    accentSofter?: string;
    role?: typeof roleHue;
  }
  interface Theme {
    z: {
      density: Density;
      size: typeof sizes.compact;
      motion: typeof motion;
      radius: typeof radius;
    };
  }
  interface ThemeOptions {
    z?: Theme["z"];
  }
  interface TypographyVariants {
    mono: CSSProperties;
    label: CSSProperties;
  }
  interface TypographyVariantsOptions {
    mono?: CSSProperties;
    label?: CSSProperties;
  }
}
declare module "@mui/material/Typography" {
  interface TypographyPropsVariantOverrides {
    mono: true;
    label: true;
  }
}
declare module "@mui/material/Button" {
  interface ButtonPropsVariantOverrides {
    ghost: true;
    subtle: true;
  }
}
