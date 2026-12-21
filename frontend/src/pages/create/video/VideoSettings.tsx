import { translateUi as localizeReview } from "../../../utils/translate";
import { getLocale } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, IconButton, TextField, Typography } from "@mui/material";
import { Minus, Plus } from "lucide-react";
import { Label } from "../../../components/ui";
import { Panel } from "../components/ProductionPanel";
import { Stack } from "../../../components/Stack";
import { useDraft } from "../../../state/draft";
import { GenerationEstimate } from "../GenerationEstimate";
import { SETTINGS, getSegmentFrameCount, getTotalSeconds } from "./shared";

// 2026-12-07: Wan silindi, video yalniz H3. Ayarlar sade: parca sayisi, parca suresi, cozunurluk.
// Model secimi, renk esitleme, SVI, anahtar kare, ek LoRA, cetvel ve profiller kalkti (git gecmisinde).

function Adimli({ ad: name }: { ad: "parca_sayisi" | "parca_sn" }) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const a = SETTINGS[name],
    v = t[name] as number,
    max = name === "parca_sayisi" ? SETTINGS.parca_sayisi.max : Infinity;
  const d = (y: number) =>
    update((x) => {
      x[name] = Math.min(max, Math.max(a.min, +(v + y * a.adim).toFixed(2)));
    });
  return (
    <Stack
      direction="row"
      alignItems="center"
      sx={{
        border: 1,
        borderColor: "divider",
        borderRadius: "2px",
        bgcolor: "surface.s1",
        width: "fit-content",
      }}
    >
      <IconButton
        size="small"
        aria-label={
          name === "parca_sn" ? translateUi("ui.decreaseSegmentDuration") : translateUi("ui.decreaseSegmentCount")
        }
        disabled={v <= a.min}
        onClick={() => d(-1)}
      >
        <Minus size={15} />
      </IconButton>
      <Typography variant="mono" sx={{ minWidth: 64, textAlign: "center" }}>
        {a.yaz(v)}
      </Typography>
      <IconButton
        size="small"
        aria-label={translateUi("ui.increase")}
        disabled={v >= max}
        onClick={() => d(1)}
      >
        <Plus size={15} />
      </IconButton>
    </Stack>
  );
}

export function VideoSettings({ ciktiOrani: ciktiRatio }: { ciktiOrani: string }) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  return (
    <Panel sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography
        variant="mono"
        color="primary.main"
        sx={{ fontSize: 11, letterSpacing: ".12em", mb: 1 }}
      >
        {translateUi("ui.03Output")}
      </Typography>
      <Label
        action={
          <Typography variant="mono" color="text.secondary">
            {getTotalSeconds(t)} sn · {getSegmentFrameCount(t)}{' '}{translateUi("ui.framesPerSegment")}
          </Typography>
        }
      >
        {translateUi("ui.generationSettings")}
      </Label>
      <Stack direction="row" gap={3} flexWrap="wrap">
        <Box>
          <Typography variant="caption" component="div" sx={{ mb: 0.5 }}>
            {translateUi("ui.segment")}
          </Typography>
          <Adimli ad="parca_sayisi" />
        </Box>
        <Box>
          <Typography variant="caption" component="div" sx={{ mb: 0.5 }}>
            {translateUi("ui.segmentDuration")}
          </Typography>
          <Adimli ad="parca_sn" />
        </Box>
      </Stack>
      <Typography
        variant="caption"
        color="text.secondary"
        component="div"
        sx={{ mt: 1.5 }}
      >
        {ciktiRatio} · {t.mp.toLocaleString(getLocale())} MP
        {t.h3_varsayilan_cikti && localizeReview("reviewedUi.27fb4a37b045")}
      </Typography>
      <Stack gap={1.5} sx={{ mt: 2 }}>
        <TextField
          size="small"
          label="Seed"
          placeholder="Seed"
          value={t.seed ?? ""}
          slotProps={{ htmlInput: { inputMode: "numeric" } }}
          onChange={(e) => {
            const v = e.target.value;
            if (v && (!/^\d+$/.test(v) || !Number.isSafeInteger(Number(v))))
              return;
            update((x) => {
              x.seed = v ? Number(v) : null;
            });
          }}
        />
        <GenerationEstimate
          ayar={{ tur: "video", mp: String(t.mp), sn: String(getTotalSeconds(t)) }}
        />
      </Stack>
    </Panel>
  );
}
