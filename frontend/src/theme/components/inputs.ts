import { font } from "../fonts";
import { radius } from "../layout";
import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";

export function inputsOverrides({ density, surface, accent, status, bodySize }: ThemeContext): Components<Theme> {
  return {
    MuiOutlinedInput: {
      styleOverrides: {
        root: {
          background: surface.s1,
          borderRadius: radius.control,
          fontSize: bodySize,
          "& .MuiOutlinedInput-notchedOutline": { borderColor: surface.line },
          "&:hover .MuiOutlinedInput-notchedOutline": {
            borderColor: surface.lineStrong,
          },
          "&.Mui-focused .MuiOutlinedInput-notchedOutline": {
            borderColor: accent.main,
            borderWidth: 1,
          },
          "&.Mui-error .MuiOutlinedInput-notchedOutline": {
            borderColor: status.err,
          },
        },
        input: { paddingBlock: density === "compact" ? 7 : 11 },
      },
    },
    MuiSlider: {
      defaultProps: { size: "small" },
      styleOverrides: {
        root: { height: 4, paddingBlock: density === "compact" ? 10 : 16 },
        rail: { background: surface.s4, opacity: 1 },
        track: { border: 0 },
        thumb: {
          width: 14,
          height: 14,
          boxShadow: "none",
          "&:hover, &.Mui-focusVisible": { boxShadow: `0 0 0 6px ${accent.soft}` },
          "&.Mui-active": { boxShadow: `0 0 0 8px ${accent.soft}` },
        },
        mark: {
          background: surface.lineStrong,
          width: 2,
          height: 6,
          borderRadius: 1,
        },
        valueLabel: {
          fontFamily: font.mono,
          fontSize: 11,
          background: surface.s4,
          borderRadius: 4,
          padding: "2px 6px",
        },
      },
    },
    MuiSwitch: {
      styleOverrides: {
        root: { width: 34, height: 20, padding: 0 },
        switchBase: {
          padding: 3,
          "&.Mui-checked": {
            transform: "translateX(14px)",
            color: accent.on,
            "& + .MuiSwitch-track": { background: accent.main, opacity: 1 },
          },
        },
        thumb: { width: 14, height: 14, boxShadow: "none" },
        track: { borderRadius: 10, background: surface.s4, opacity: 1 },
      },
    },
  };
}
