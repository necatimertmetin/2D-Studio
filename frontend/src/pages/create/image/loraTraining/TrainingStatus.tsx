import { useTranslation } from "react-i18next";
import { Box, Button, LinearProgress, Typography } from "@mui/material";
import { Stack } from "../../../../components/Stack";
import { formatClock, formatDuration, type TrainingProgress } from "./model";

const DURUM_AD: Record<string, string> = {
  hazirlaniyor: "Hazırlanıyor",
  calisiyor: "Eğitiliyor",
  bitti: "Bitti",
  hata: "Hata",
  iptal: "İptal edildi",
};

// Sunucudaki egitimin durumu: ilerleme, ara kayitlar, sonuc ve log
export function TrainingStatus({
  ed,
  suruyor,
  onIptal,
}: {
  ed: TrainingProgress;
  suruyor: boolean;
  onIptal: () => void;
}) {
  const { t: translateUi } = useTranslation();
  return (
    <Box
      sx={{
        p: 1.5,
        borderRadius: 1,
        border: 1,
        borderColor:
          ed.durum === "hata"
            ? "error.main"
            : ed.durum === "bitti"
              ? "success.main"
              : "divider",
      }}
    >
      <Stack direction="row" alignItems="center">
        <Typography sx={{ flex: 1, fontWeight: 600 }}>
          {DURUM_AD[ed.durum ?? ""]} · {ed.ad}
        </Typography>
        {suruyor && (
          <Button
            size="small"
            color="error"
            variant="outlined"
            onClick={onIptal}
          >
            {translateUi("ui.cancel2")}
          </Button>
        )}
      </Stack>
      <Typography variant="body2">{ed.asama}</Typography>
      {!!ed.toplam && (
        <>
          <LinearProgress
            variant="determinate"
            value={Math.round(((ed.adim || 0) / ed.toplam) * 100)}
            sx={{ my: 1 }}
          />
          <Typography variant="mono" color="text.secondary">
            ~{ed.adim}/{ed.toplam}{' '}{translateUi("ui.steps")}{' '}{formatDuration(ed.gecen_sn)}{' '}{translateUi("ui.elapsed")}
            {ed.kalan_sn
              ? ` · ~${formatDuration(ed.kalan_sn)} kaldı, ~${formatClock(ed.kalan_sn)}'de biter`
              : ""}
          </Typography>
        </>
      )}
      {ed.kayitlar?.length > 0 && (
        <Typography variant="mono" component="div" color="text.secondary">
          {translateUi("ui.checkpoints")}{' '}{ed.kayitlar.join(", ")}
        </Typography>
      )}
      {ed.sonuc && (
        <Typography variant="body2">
          {translateUi("ui.loraReady")}{' '}<code>{ed.sonuc}</code>. Ek LoRA'lar listesinde Yenile'ye
          bas; promptta tetik kelimeyi kullan.
        </Typography>
      )}
      {ed.hata && (
        <Typography variant="body2" color="error">
          {ed.hata}
        </Typography>
      )}
      <Box component="details" sx={{ mt: 1 }}>
        <summary style={{ cursor: "pointer" }}>{translateUi("ui.record")}</summary>
        <Box
          component="pre"
          sx={{
            fontSize: 11,
            whiteSpace: "pre-wrap",
            maxHeight: 240,
            overflow: "auto",
          }}
        >
          {(ed.log || []).join("\n")}
        </Box>
      </Box>
    </Box>
  );
}
