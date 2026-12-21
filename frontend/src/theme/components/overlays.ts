import { radius } from "../layout";
import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function overlaysOverrides({ mode, surface, ink, accent, size }: ThemeContext): Components<Theme> {
  return {
    MuiMenu: {
      styleOverrides: {
        paper: {
          background: surface.s3,
          border: `1px solid ${surface.lineStrong}`,
          boxShadow: "0 12px 32px rgba(0,0,0,.35)",
          minWidth: 200,
        },
      },
    },
    MuiMenuItem: {
      styleOverrides: {
        root: {
          minHeight: size.control,
          fontSize: 13.5,
          borderRadius: 4,
          marginInline: 4,
          "&.Mui-selected": { background: accent.soft },
        },
      },
    },
    MuiPopover: {
      styleOverrides: {
        paper: {
          background: surface.s3,
          border: `1px solid ${surface.lineStrong}`,
          boxShadow: "0 12px 32px rgba(0,0,0,.35)",
        },
      },
    },
    MuiDialog: {
      styleOverrides: {
        paper: {
          background: surface.s2,
          border: `1px solid ${surface.line}`,
          borderRadius: radius.sheet,
          boxShadow: "0 24px 64px rgba(0,0,0,.45)",
        },
      },
    },
    MuiBackdrop: {
      styleOverrides: {
        root: {
          backgroundColor:
            mode === "dark" ? "rgba(5,6,7,.72)" : "rgba(30,28,24,.35)",
        },
      },
    },
    MuiDrawer: {
      styleOverrides: { paper: { background: surface.s1, borderColor: surface.line } },
    },
    MuiTooltip: {
      defaultProps: { enterDelay: 350, arrow: false },
      styleOverrides: {
        tooltip: {
          background: surface.s4,
          color: ink.primary,
          fontSize: 12,
          border: `1px solid ${surface.lineStrong}`,
          padding: "5px 8px",
          maxWidth: 280,
        },
      },
    },
  };
}
