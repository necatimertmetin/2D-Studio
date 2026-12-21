import { alpha } from "@mui/material/styles";
import { font } from "../fonts";
import { radius } from "../layout";
import { motion } from "../motion";
import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function buttonsOverrides({ surface, ink, accent, status, size, focusRing }: ThemeContext): Components<Theme> {
  return {
    MuiButtonBase: {
      defaultProps: { disableRipple: true },
      styleOverrides: { root: { "&.Mui-focusVisible": focusRing } },
    },
    MuiButton: {
      defaultProps: { disableElevation: true, size: "medium" },
      styleOverrides: {
        root: {
          minHeight: size.control,
          borderRadius: radius.control,
          paddingInline: 14,
          transition: `background ${motion.fast}, color ${motion.fast}, border-color ${motion.fast}`,
          whiteSpace: "nowrap",
        },
        sizeSmall: {
          minHeight: size.controlSm,
          paddingInline: 10,
          fontSize: 12.5,
        },

        outlined: {
          borderColor: surface.lineStrong,
          color: ink.primary,
          "&:hover": {
            borderColor: ink.muted,
            background: alpha(ink.primary, 0.04),
          },
        },
      },
      variants: [
        {
          props: { variant: "contained", color: "primary" },
          style: { "&:hover": { background: accent.strong } },
        },
        {
          props: { variant: "ghost" },
          style: {
            color: ink.secondary,
            "&:hover": {
              color: ink.primary,
              background: alpha(ink.primary, 0.06),
            },
          },
        },
        {
          props: { variant: "subtle" },
          style: {
            background: surface.s3,
            color: ink.primary,
            "&:hover": { background: surface.s4 },
          },
        },
        {
          props: { variant: "subtle", color: "error" },
          style: {
            color: status.err,
            background: alpha(status.err, 0.1),
            "&:hover": { background: alpha(status.err, 0.18) },
          },
        },
      ],
    },
    MuiIconButton: {
      styleOverrides: {
        root: {
          borderRadius: radius.control,
          color: ink.secondary,
          "&:hover": { color: ink.primary, background: alpha(ink.primary, 0.06) },
        },
        sizeSmall: { width: size.controlSm, height: size.controlSm },
        sizeMedium: { width: size.control, height: size.control },
      },
    },
    MuiToggleButtonGroup: {
      styleOverrides: {
        root: {
          background: surface.s1,
          border: `1px solid ${surface.line}`,
          borderRadius: radius.control + 2,
          padding: 2,
          gap: 2,
        },
        grouped: {
          border: 0,
          borderRadius: `${radius.control}px !important`,
          margin: 0,
        },
      },
    },
    MuiToggleButton: {
      styleOverrides: {
        root: {
          minHeight: size.controlSm,
          paddingInline: 12,
          color: ink.secondary,
          fontFamily: font.display,
          textTransform: "none",
          fontWeight: 600,
          fontSize: 12.5,
          border: 0,
          "&:hover": { background: alpha(ink.primary, 0.05), color: ink.primary },
          "&.Mui-selected, &.Mui-selected:hover": {
            background: surface.s4,
            color: ink.primary,
            boxShadow: `inset 0 0 0 1px ${surface.lineStrong}`,
          },
        },
      },
    },
  };
}
