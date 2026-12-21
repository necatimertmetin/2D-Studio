import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { useEffect, useRef } from "react";

export function RadioDisplay({ playing, showError, trackName }: {
  playing: boolean; showError: boolean; trackName?: string;
}) {
  const { t: translateUi } = useTranslation();
  const beatRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const pulse = (event: Event) => {
      if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
      const bass = Boolean((event as CustomEvent<number>).detail);
      beatRef.current?.animate(
        [
          { opacity: 1, filter: "brightness(1.6)" },
          { opacity: 0.5 },
        ],
        { duration: bass ? 280 : 180, easing: "ease-out" },
      );
    };
    window.addEventListener("radio-beat", pulse);
    return () => window.removeEventListener("radio-beat", pulse);
  }, []);

  return (
        <Box
          
          sx={{
            position: "relative",
            overflow: "hidden",
            minHeight: 34,
            px: 1.1,
            py: 0.85,
            
            bgcolor: "transparent",
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            gap: 0.9,
          }}
        >
          <Box
            ref={beatRef}
            sx={{
              position: "absolute",
              inset: 0,
              pointerEvents: "none",
              opacity: playing ? 0.5 : 0,
              transition: "opacity 220ms ease-out",
              background:
                "radial-gradient(ellipse at 50% 50%, #c735507d, transparent 85%)",
              mixBlendMode: "screen",
            }}
          />
          <Typography
            noWrap
            title={showError ? translateUi("ui.couldNotPlayAudio") : trackName}
            sx={{
              position: "relative",
              zIndex: 1,
              flex: 1,
              minWidth: 0,
              overflow: "hidden",
              textOverflow: "ellipsis",
              whiteSpace: "nowrap",
              fontFamily: "Georgia,serif",
              color: showError ? "#ff8d98" : "#fae5c6",
              fontSize: 13,
              textAlign: "center",
              fontWeight: 700,
              lineHeight: 1.25,
              textShadow: "0 1px 2px #000",
            }}
          >
            {showError ? translateUi("ui.couldNotPlayAudio") : trackName || translateUi("ui.chooseATrack")}
          </Typography>
        </Box>

  );
}
