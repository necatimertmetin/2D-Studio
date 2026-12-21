import { Box, Typography } from "@mui/material";
import { AudioLines, Music2, Play } from "lucide-react";
import { useRadio, type RadioTrack } from "../../../../state/radio";

export function RadioTrackRow({ track, index, list, active, playing }: {
  track: RadioTrack; index: number; list: RadioTrack[]; active: boolean; playing: boolean;
}) {
  return (
    <Box component="button" type="button" aria-current={active ? "true" : undefined}
      onClick={() => useRadio.getState().select(track, list)}
      sx={{
        display: "flex", alignItems: "center", gap: 1, width: "100%", textAlign: "left",
        border: "1px solid", borderColor: active ? "#78404b" : "transparent",
        borderRadius: "8px", px: 0.9, py: 0.8, mb: 0.35, cursor: "pointer",
        bgcolor: active ? "#57212c" : "transparent", color: active ? "#ffb3ba" : "#ecd5b4",
        "&:hover": { bgcolor: active ? "#652834" : "#351b20" },
      }}>
      <Box sx={{ width: 30, height: 30, flexShrink: 0, display: "grid", placeItems: "center",
        borderRadius: "7px", bgcolor: active ? "#8c3545" : "#352026", color: active ? "#ffe0df" : "#bb9675" }}>
        {active && playing ? <AudioLines size={17} /> : <Music2 size={16} />}
      </Box>
      <Typography variant="caption" sx={{ color: "#b79477", fontVariantNumeric: "tabular-nums" }}>
        {String(index + 1).padStart(2, "0")}
      </Typography>
      <Typography noWrap sx={{ flex: 1, minWidth: 0, fontSize: 13, fontWeight: active ? 700 : 500 }}>
        {track.name}
      </Typography>
      {!active && <Play size={14} style={{ opacity: 0.6, flexShrink: 0 }} />}
    </Box>
  );
}
