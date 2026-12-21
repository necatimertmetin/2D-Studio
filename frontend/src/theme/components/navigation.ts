import { font } from "../fonts";
import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function navigationOverrides({ ink, accent }: ThemeContext): Components<Theme> {
  return {
    MuiTab: {
      styleOverrides: {
        root: {
          fontFamily: font.display,
          textTransform: "none",
          fontWeight: 600,
          minHeight: 40,
          paddingInline: 12,
          minWidth: 0,
          color: ink.secondary,
          "&.Mui-selected": { color: ink.primary },
        },
      },
    },
    MuiTabs: {
      styleOverrides: {
        root: { minHeight: 40 },
        indicator: { height: 2, background: accent.main },
      },
    },
  };
}
