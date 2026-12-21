import { useTranslation } from "react-i18next";
import { Typography } from "@mui/material";
import { Stack } from "../../../../components/Stack";
import { Label } from "../../../../components/ui";
import { MpSlider } from "../../../../pages/create/MpSlider";
import { AspectRatioPicker } from "../../../../pages/create/AspectRatioPicker";
import { resetH3Settings, useDraft } from "../../../../state/draft";

export function VideoOutputSettings({ oran: ratio, mp }: { oran: string; mp: number }) {
  const { t: translate, i18n } = useTranslation();
  const update = useDraft((s) => s.updateDraft);
  return (
    <Stack gap={1.5}>
      <Label>{translate("output.ratio")}</Label>
      <AspectRatioPicker izgara sar deger={ratio} sec={(v) => update((t) => {
        resetH3Settings(t);
        t.oran = v;
      })} />
      <Label>{translate("output.resolution", { mp: mp.toLocaleString(i18n.resolvedLanguage) })}</Label>
      <MpSlider value={mp} min={0.4} max={4} step={0.1}
        onChange={(v) => update((t) => { resetH3Settings(t); t.mp = v; })} />
      {mp > 1 && <Typography variant="caption" color="warning.main">
        {translate("output.memoryWarning")}
      </Typography>}
    </Stack>
  );
}
