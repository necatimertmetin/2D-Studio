import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function surfacesOverrides({ surface }: ThemeContext): Components<Theme> {
  return {
    MuiPaper: {
      defaultProps: { elevation: 0 },
      styleOverrides: { root: { backgroundImage: "none" } },
    },
    MuiDivider: { styleOverrides: { root: { borderColor: surface.line } } },
    MuiChip: {
      styleOverrides: {
        root: {
          borderRadius: 999,
          fontWeight: 500,
          height: 26,
          fontSize: 12.5,
        },
        outlined: { borderColor: surface.lineStrong },
        sizeSmall: { height: 22, fontSize: 11.5 },
      },
    },
  };
}
