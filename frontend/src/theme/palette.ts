import { alpha } from "@mui/material/styles";
import { roleHue } from "./colors";
import type { PaletteOptions } from "@mui/material/styles";
import type { ThemeContext } from "./themeContext";

export function createPalette({ mode, surface, ink, accent, status }: ThemeContext): PaletteOptions {
  return {
    mode,
    primary: { main: accent.main, dark: accent.strong, contrastText: accent.on },
    secondary: { main: ink.secondary },
    success: { main: status.ok },
    warning: { main: status.warn },
    error: { main: status.err },
    info: { main: status.info },
    background: { default: surface.s0, paper: surface.s2 },
    text: {
      primary: ink.primary,
      secondary: ink.secondary,
      disabled: ink.disabled,
    },
    divider: surface.line,
    action: {
      hover: alpha(ink.primary, 0.05),
      selected: accent.soft,
      disabled: ink.disabled,
      disabledBackground: surface.s3,
      focus: accent.soft,
    },
    surface,
    accentSoft: accent.soft,
    accentSofter: accent.softer,
    role: roleHue,
  };
}
