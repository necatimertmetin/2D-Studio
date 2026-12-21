import { getLocale } from "../../utils/translate";
import { Slider, Typography } from "@mui/material";
import { Stack } from "../../components/Stack";

export function MpSlider({ value, min, max, step, onChange }: {
  value: number; min: number; max: number; step: number; onChange: (value: number) => void;
}) {
  return (
    <Stack gap={0.25}>
      <Slider min={min} max={max} step={step} value={Math.min(max, Math.max(min, value))}
        onChange={(_, v) => { if (typeof v === "number") onChange(v); }}
        aria-label="Megapiksel" valueLabelDisplay="auto" />
      <Stack direction="row" justifyContent="space-between">
        <Typography variant="caption" color="text.secondary">{min.toLocaleString(getLocale())} MP</Typography>
        <Typography variant="caption" color="text.secondary">{max.toLocaleString(getLocale())} MP</Typography>
      </Stack>
    </Stack>
  );
}
