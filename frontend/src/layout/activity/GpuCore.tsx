import { useTranslation } from "react-i18next";
import { Box } from "@mui/material";
import { type ReactNode } from "react";
import { font } from "../../theme/fonts";

export function GpuCore({ load, children }: { load?: number; children?: ReactNode }) {
  const { t: translateUi } = useTranslation();
  const fraction = load == null ? null : Math.min(1, Math.max(0, load / 100));
  // The gold ornament between the subdials is the existing needle pivot.
  const pivotY = 300;
  const angle = -55 + (fraction ?? 0) * 110;
  return (
    <Box role="group" aria-label={translateUi("ui.circularGauge")}
      sx={{ position: "relative", width: "min(100%, 320px)", mx: "auto", my: 0.5 }}>
      <img src="/images/live-core-round.webp" alt="" draggable={false}
        style={{ display: "block", width: "100%", height: "auto", pointerEvents: "none" }} />
      <svg viewBox="0 0 1000 1000" preserveAspectRatio="none"
        role="img" aria-label={load == null ? "GPU bilinmiyor" : `GPU %${Math.round(load)}`}
        style={{ position: "absolute", inset: 0, width: "100%", height: "100%", pointerEvents: "none" }}>
        {fraction != null && <g transform={`translate(500 ${pivotY}) rotate(${angle})`}>
          <path d="M 0 -137 L 9 -82 L 5 -22 L 10 0 L 0 10 L -10 0 L -5 -22 L -9 -82 Z"
            fill="#f6d18b" stroke="#805122" strokeWidth="3" />
          <path d="M 0 -124 L 3 -40 L 0 -15 L -3 -40 Z" fill="#fff0ba" />
          <circle r="10" fill="#8f2632" stroke="#f2ce87" strokeWidth="3" />
        </g>}
        <g fill="#ffe0a1" textAnchor="middle" fontWeight="700" stroke="#380c13" strokeWidth="3" paintOrder="stroke">
          <text x="315" y={pivotY - 45} fontSize="40" letterSpacing="3">GPU</text>
          <text x="690" y={pivotY - 45} fontSize="44" fontFamily={font.mono}>{load == null ? "—" : `${Math.round(load)}%`}</text>
        </g>
      </svg>
      {children}
    </Box>
  );
}
