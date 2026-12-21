import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { MpSlider } from "./MpSlider";
import { Stack } from "../../components/Stack";
import { getImageOutputSettings, useDraft } from "../../state/draft";

// Ölçüm 3:4 ve 8 adım içindir. Krea varsayılanı 6 MP.
const MP_OLCUM = [
  [0.53, 20],
  [1.03, 28],
  [1.53, 38],
  [1.95, 45],
  [2.41, 54],
  [3.05, 61],
  [3.62, 65],
  [3.98, 72],
  [4.92, 81],
  [5.95, 99],
  [8.31, 108],
];
function mpSure(mp: number) {
  const o = MP_OLCUM;
  if (mp <= o[0][0]) return o[0][1];
  for (let i = 1; i < o.length; i++)
    if (mp <= o[i][0])
      return (
        o[i - 1][1] +
        ((o[i][1] - o[i - 1][1]) * (mp - o[i - 1][0])) / (o[i][0] - o[i - 1][0])
      );
  return o[o.length - 1][1];
}
export function ResolutionPicker() {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const { mp } = getImageOutputSettings(t);
  return (
    <Box>
      <Stack
        direction="row"
        alignItems="baseline"
        justifyContent="space-between"
      >
        <Typography variant="label">{translateUi("ui.resolution")}</Typography>
        <Typography variant="mono" sx={{ fontSize: 12 }}>
          <b>{mp.toFixed(1)} MP</b> · ~{Math.round(mpSure(mp))} sn
        </Typography>
      </Stack>
      <MpSlider value={mp} min={0.25} max={16} step={0.25}
        onChange={(v) => update((x) => { x.duzenle_mp = String(v); })} />
      <Box
        component="details"
        sx={{
          mt: 1,
          "& summary": {
            cursor: "pointer",
            color: "text.secondary",
            fontSize: 12.5,
          },
        }}
      >
        <summary>{translateUi("ui.vramAndAspectRatioNotes")}</summary>
        <Typography variant="caption" component="div" sx={{ mt: 0.75 }}>
          {translateUi("ui.at4MpEyelashesHairAndSkinTexture")}
        </Typography>
      </Box>
    </Box>
  );
}

