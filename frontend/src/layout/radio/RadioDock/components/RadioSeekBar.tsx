import { useEffect, useRef } from "react";
import { Box } from "@mui/material";
import { useRadio } from "../../../../state/radio";

export function RadioSeekBar() {
  const radio = useRadio();
  const bars = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const pulse = (event: Event) => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const bass = Boolean((event as CustomEvent<number>).detail);
      bars.current?.animate([{ filter: "brightness(1.8) drop-shadow(0 0 4px #c78a52)", transform: "scaleY(1.18)" }, { filter: "none", transform: "scaleY(1)" }], { duration: bass ? 280 : 180, easing: "ease-out" });
    };
    window.addEventListener("radio-beat", pulse);
    return () => window.removeEventListener("radio-beat", pulse);
  }, []);
  const stop = radio.duration || 0;
  const pct = stop > 0 ? Math.min(100, Math.max(0, (radio.position / stop) * 100)) : 0;
  return (
        <Box
          sx={{
            position: "relative",
            height: 32,
            border: "1px solid #8e693d", borderRadius: "3px", bgcolor: "#190b10", px: "4px",
            mt: 0.7,
            display: "flex",
            alignItems: "center",
          }}
        >
          <Box
            ref={bars}
            aria-hidden="true"
            sx={{ width: "100%", height: 28, display: "flex", alignItems: "center", gap: "2px" }}
          >
            {Array.from({ length: 52 }, (_, i) => {
              const height = 4 + 18 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.31));
              return <Box key={i} sx={{
                flex: 1, height, borderRadius: "2px",
                bgcolor: i / 52 * 100 <= pct && pct > 0 ? "#d7a76a" : "#785339",
              }} />;
            })}
          </Box>
          <Box aria-hidden="true" sx={{ position: "absolute", left: `${pct}%`, top: 0, bottom: 0, width: "1px", bgcolor: "#e1bb80", pointerEvents: "none", "&::before": { content: '""', position: "absolute", top: 0, left: "-3px", borderLeft: "3px solid transparent", borderRight: "3px solid transparent", borderTop: "5px solid #e1bb80" } }} />
          <input
            aria-label="Radyo oynatma konumu"
            type="range"
            min={0}
            max={stop || 1}
            step="0.1"
            value={Math.min(radio.position, stop || 1)}
            disabled={!stop}
            onChange={(e) => radio.seek(Number(e.target.value))}
            style={{
              position: "absolute",
              inset: 0,
              width: "100%",
              opacity: 0,
              cursor: stop ? "pointer" : "default",
              margin: 0,
            }}
          />
        </Box>

  );
}
