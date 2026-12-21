import { useTranslation } from "react-i18next";
import { Box, Slider, Typography } from "@mui/material";
import { Volume2 } from "lucide-react";
import { useRadio } from "../../state/radio";

export function RadioVolume() {
  const { t: translateUi } = useTranslation();
  const volume = useRadio(s => s.volume);
  const setVolume = useRadio(s => s.setVolume);
  return <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
    <Volume2 size={16} />
    <Slider size="small" min={0} max={1} step={.01} value={volume} aria-label={translateUi("ui.volume")}
      onChange={(_, value) => { if (typeof value === "number") setVolume(value); }} />
    <Typography variant="caption" sx={{ minWidth: 32, textAlign: "right" }}>{Math.round(volume * 100)}%</Typography>
  </Box>;
}
