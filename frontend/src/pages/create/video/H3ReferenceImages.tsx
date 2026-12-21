import { translateUi as localizeReview } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, MenuItem, Slider, TextField, Typography } from "@mui/material";
import { ImageSlot } from "../ImageSlot";
import { Stack } from "../../../components/Stack";
import { useInputs, type H3ImageInput } from "../inputs";
import { useDraft } from "../../../state/draft";
import { useEffect } from "react";

let sonrakiId = 0;

export function H3ReferenceImages({ cokParcali }: { cokParcali: boolean }) {
  const { t: translateUi } = useTranslation();
  const images = useInputs((g) => g.h3Gorseller);
  const duration = useDraft().draft.parca_sn;
  const max = Math.max(0.1, Math.round(duration * 10 - 1) / 10);
  const sinirla = (sn: number) => Math.min(max, Math.max(0.1, sn));
  useEffect(() => {
    if (!images.some(extra => extra.rol === "kare" && (extra.sn == null || extra.sn < 0.1 || extra.sn > max))) return;
    useInputs.setState(g => ({ h3Gorseller: g.h3Gorseller.map(extra => extra.rol === "kare" ? { ...extra, sn: Math.min(max, Math.max(0.1, extra.sn ?? Math.round(duration * 5) / 10)) } : extra) }));
  }, [images, max, duration]);
  const update = (id: string, settings: Partial<H3ImageInput>) =>
    useInputs.setState((g) => ({
      h3Gorseller: g.h3Gorseller.map((extra) => extra.id === id ? { ...extra, ...settings } : extra),
    }));
  let referansNo = 1;

  return (
    <Stack gap={1.5}>
      {images.length > 0 && (
        <Typography variant="body2" color="text.secondary">
          {cokParcali && localizeReview("reviewedUi.3d25c34dd086")}
          {translateUi("ui.withAReferencePicture1IsTheOpening")}
        </Typography>
      )}
      {images.map((extra) => {
        const etiket = extra.rol === "referans" && extra.dosya ? `<Picture ${++referansNo}>` : "";
        return (
          <Box key={extra.id}>
            <ImageSlot
              title={etiket || translateUi("ui.additionalImage")}
              compact
              file={extra.dosya}
              fileName={extra.dosya?.name}
              onChange={(file) => {
                if (file) update(extra.id, { dosya: file });
                else useInputs.setState((g) => ({ h3Gorseller: g.h3Gorseller.filter(({ id }) => id !== extra.id) }));
              }}
            />
            <Stack direction="row" flexWrap="wrap" gap={1} sx={{ mt: 1 }}>
              <TextField
                select size="small" label={translateUi("ui.imageRole")} value={extra.rol}
                onChange={(e) => update(extra.id, { rol: e.target.value as H3ImageInput["rol"] })}
              >
                <MenuItem value="referans">{translateUi("ui.referencePersonObjectOrPlace")}</MenuItem>
                <MenuItem value="kare">{translateUi("ui.frameGuideSpecificTime")}</MenuItem>
                <MenuItem value="son">Son kare · video burada bitsin</MenuItem>
              </TextField>
              {!extra.dosya && (
                <Button size="small" onClick={() => useInputs.setState((g) => ({
                  h3Gorseller: g.h3Gorseller.filter(({ id }) => id !== extra.id),
                }))}>{translateUi("ui.remove")}</Button>
              )}
            </Stack>
            {extra.rol === "kare" && (
              <Box sx={{ mt: 2, px: 1 }}>
                <Stack direction="row" alignItems="center" justifyContent="space-between">
                  <Typography variant="caption">{translateUi("ui.frameTime")}</Typography>
                  <Typography variant="mono">{sinirla(extra.sn ?? duration / 2).toFixed(1)} sn</Typography>
                  <Button size="small" onClick={() => update(extra.id, { sn: sinirla(Math.round(duration * 5) / 10) })}>Tam orta</Button>
                </Stack>
                <Slider aria-label={translateUi("ui.frameTime")} min={0.1} max={max} step={0.1}
                  value={sinirla(extra.sn ?? duration / 2)} valueLabelDisplay="auto"
                  valueLabelFormat={v => `${v.toFixed(1)} sn`}
                  onChange={(_, v) => update(extra.id, { sn: v as number })} />
                <Stack direction="row" justifyContent="space-between">
                  <Typography variant="caption" color="text.secondary">{translateUi("ui.0SStart")}</Typography>
                  <Typography variant="caption" color="text.secondary">{duration} sn · Son</Typography>
                </Stack>
              </Box>
            )}
          </Box>
        );
      })}
      {images.length < 8 && (
        <Box>
          <Button size="small" variant="outlined" onClick={() => useInputs.setState((g) => ({
            h3Gorseller: [...g.h3Gorseller, { id: String(++sonrakiId), dosya: null, rol: "referans", sn: 2 }],
          }))}>{translateUi("ui.addAnotherImage")}</Button>
        </Box>
      )}
    </Stack>
  );
}
