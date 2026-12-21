import { accentVariants, creativeLinkColors, ink, status, surfaces } from "./colors";
import type { AccentChoice } from "./colors";
import { sizes } from "./layout";
import type { Mode, Density } from "./types";

export function createThemeContext(mode: Mode, density: Density, accentChoice: AccentChoice = "crimson") {
  return {
  mode, density,
  surface: surfaces[mode],
  ink: ink[mode],
  accent: accentVariants[accentChoice][mode],
  creativeLink: creativeLinkColors[mode],
  status: status[mode],
  size: sizes[density],
  bodySize: density === "compact" ? 13.5 : 15,
  focusRing: { outline: `2px solid ${accentVariants[accentChoice][mode].main}`, outlineOffset: 2 },
  };
}
export type ThemeContext = ReturnType<typeof createThemeContext>;
