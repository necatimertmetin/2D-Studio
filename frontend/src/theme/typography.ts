import { font } from "./fonts";
import type { ThemeOptions } from "@mui/material/styles";
import type { ThemeContext } from "./themeContext";

export function createTypography({
  ink,
  bodySize,
}: ThemeContext): ThemeOptions["typography"] {
  return {
    fontFamily: font.body,
    fontSize: bodySize,

    h1: {
      fontFamily: font.milonga,
      fontWeight: 400,
      fontSize: 34,
      letterSpacing: "0.025em",
      lineHeight: 1.2,
    },

    h2: {
      fontFamily: font.milonga,
      fontWeight: 400,
      fontSize: 26,
      letterSpacing: "0.02em",
      lineHeight: 1.25,
    },

    h3: {
      fontFamily: font.serif,
      fontWeight: 700,
      fontSize: 24,
      letterSpacing: "0.01em",
      lineHeight: 1.2,
    },

    h4: {
      fontFamily: font.serif,
      fontWeight: 600,
      fontSize: 21,
      lineHeight: 1.25,
    },

    h5: {
      fontFamily: font.serif,
      fontWeight: 600,
      fontSize: 19,
      lineHeight: 1.3,
    },

    h6: {
      fontFamily: font.serif,
      fontWeight: 600,
      fontSize: 17,
      lineHeight: 1.3,
    },

    subtitle1: {
      fontFamily: font.serif,
      fontSize: 19,
      fontWeight: 600,
      lineHeight: 1.3,
    },

    subtitle2: {
      fontFamily: font.serif,
      fontSize: 16,
      fontWeight: 600,
      lineHeight: 1.3,
    },

    body1: {
      fontFamily: font.body,
      fontSize: bodySize,
      lineHeight: 1.55,
    },

    body2: {
      fontFamily: font.body,
      fontSize: bodySize - 1,
      lineHeight: 1.5,
      color: ink.secondary,
    },

    caption: {
      fontFamily: font.body,
      fontSize: 12,
      lineHeight: 1.4,
      color: ink.muted,
    },

    label: {
      fontFamily: font.display,
      fontSize: 10,
      fontWeight: 600,
      letterSpacing: "0.12em",
      textTransform: "uppercase",
      color: ink.muted,
      lineHeight: 1.4,
    },

    mono: {
      fontFamily: font.mono,
      fontSize: 12,
      fontVariantNumeric: "tabular-nums",
      lineHeight: 1.4,
    },

    button: {
      fontFamily: font.serif,
      fontSize: 18,
      fontWeight: 700,
      fontStyle: "normal",
      textTransform: "none",
      letterSpacing: "0.015em",
      lineHeight: 1.2,
    },
  };
}
