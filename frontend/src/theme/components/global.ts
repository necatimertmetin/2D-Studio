import { alpha } from "@mui/material/styles";
import type { Components, Theme } from "@mui/material/styles";
import type { ThemeContext } from "../themeContext";
import { legacyColorTokens } from "../legacyColors";

export function globalOverrides({ surface, ink, accent, creativeLink }: ThemeContext): Components<Theme> {
  return {
    MuiCssBaseline: {
      styleOverrides: {
        "html, body, #root": {
          height: "100%",
          ...Object.fromEntries(
            Object.entries(creativeLink).map(([name, value]) => [
              "--cl-" + name.replace(/[A-Z]/g, (letter) => "-" + letter.toLowerCase()),
              value,
            ]),
          ),
          ...Object.fromEntries(
            Object.entries(legacyColorTokens).map(([name, value]) => [
              "--legacy-" + name,
              name === "hex-ff2e63" || name === "hex-ed164c"
                ? accent.main
                : name === "rgb-rgba-255-46-99-p10"
                  ? alpha(accent.main, 0.1)
                  : name === "rgb-rgba-255-46-99-p09"
                    ? alpha(accent.main, 0.09)
                    : value,
            ]),
          ),
          "--cl-signal": accent.main,
          "--cl-accent": accent.strong,
          "--cl-signal-dots": alpha(accent.main, 0.15),
          "--cl-signal-stripe": alpha(accent.main, 0.16),
          "--cl-signal-hover": alpha(accent.strong, 0.85),
        },
        body: {
          background: surface.s0,
          WebkitFontSmoothing: "antialiased",
          overscrollBehavior: "none",
        },
        "::selection": { background: accent.soft },
        "*::-webkit-scrollbar": { width: 10, height: 10, cursor: "pointer" },
        "*::-webkit-scrollbar-thumb": {
          cursor: "pointer",
          background: surface.s4,
          borderRadius: 8,
          border: `3px solid ${surface.s1}`,
        },
        "*::-webkit-scrollbar-track": { background: "transparent", cursor: "pointer" },
        // Açılır bölümler yerel <details>/<summary> ile; görünüm burada bir kez tanımlı
        summary: {
          cursor: "pointer",
          fontSize: 12,
          color: ink.muted,
          userSelect: "none",
          "&:hover": { color: ink.primary },
        },
        "details[open] > summary": { marginBottom: 8 },
      },
    },
  };
}
