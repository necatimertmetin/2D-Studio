import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function feedbackOverrides({ surface, ink }: ThemeContext): Components<Theme> {
  return {
    MuiLinearProgress: {
      styleOverrides: {
        root: { height: 3, borderRadius: 2, background: surface.s4 },
        bar: { borderRadius: 2 },
      },
    },
    MuiSnackbarContent: {
      styleOverrides: {
        root: {
          background: surface.s4,
          color: ink.primary,
          border: `1px solid ${surface.lineStrong}`,
          boxShadow: "0 12px 32px rgba(0,0,0,.4)",
        },
      },
    },
  };
}
