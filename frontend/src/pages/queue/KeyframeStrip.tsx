import { translateUi as localizeExisting } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { approveKeyframes, regenerateKeyframe } from "../../api/endpoints";
import { jobFileUrl } from "../../api/client";
import type { JobRecord } from "../../api/types";
import { Stack } from "../../components/Stack";
import { KEYFRAME_MODEL_NAMES } from "../../lib/constants";
import { showNotification, runWithNotification } from "../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";

// anahtar.js anahtarBekliyor
export const isKeyframePending = (
  o: JobRecord,
  folder: string | null,
  running: boolean,
) =>
  !!o.anahtar &&
  o.anahtar.onay_gerek &&
  !o.anahtar.onay &&
  !o.video &&
  Array.from({ length: o.adet }, (_, k) => k + 1).every(
    (i) => o.biten.includes(i) || o.anahtar!.kareler[i],
  ) &&
  !(o.ad === folder && running);

// anahtar.js anahtarSeritHtml + anahtarBagla: kare basina Poz / Yenile, hepsine Onayla
export function KeyframeStrip({
  o,
  calisiyor: running,
}: {
  o: JobRecord;
  calisiyor: boolean;
}) {
  const { t: translateUi } = useTranslation();
  const d = useStudioStatus((s) => s.d);
  const [poz, setPoz] = useState<number | null>(null);
  const [pozYazi, setPozYazi] = useState("");
  const [timeout, setWait] = useState(false);
  const a = o.anahtar;
  if (!a || o.video) return null;
  const uretiliyor = running && d?.anahtar;
  const waiting = isKeyframePending(o, d?.klasor ?? null, !!d?.calisiyor);
  const status = uretiliyor
    ? `Anahtar kare üretiliyor: ${d!.anahtar![0]}/${d!.anahtar![1]}`
    : waiting
      ? "Kareler hazır. Yüzlere bak; beğenmediğini yeniden üret, sonra onayla."
      : a.onay || !a.onay_gerek
        ? "Kareler onaylı; parçalar bu karelerle biter."
        : "Kareler sırası gelince üretilir.";

  const refresh = async (no: number, end?: string) => {
    setWait(true);
    if (await runWithNotification(() => regenerateKeyframe(o.ad, no, end))) {
      setPoz(null);
      showNotification(queueStatusMessage(d, `${no}. anahtar kare yeniden üretilecek.`));
      refreshStatus();
    }
    setWait(false);
  };

  return (
    <Box
      sx={{
        p: 3,
        borderRadius: "8px",
        border: 1,
        borderColor: waiting ? "warning.main" : "divider",
        bgcolor: "surface.s1",
      }}
    >
      <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.5 }}>
        <Typography sx={{ fontWeight: 600 }}>Anahtar kareler</Typography>
        <Typography variant="mono" color="text.secondary">
          {KEYFRAME_MODEL_NAMES[a.model] ?? a.model}
        </Typography>
      </Stack>
      <Typography variant="body2" sx={{ mb: 2 }}>
        {status}
      </Typography>
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: "repeat(auto-fill, minmax(110px, 1fr))",
          gap: 2,
        }}
      >
        {Array.from({ length: o.adet }, (_, k) => k + 1).map((i) => {
          const surum = a.kareler[i],
            bitti = o.biten.includes(i);
          return (
            <Stack key={i} gap={1}>
              {surum ? (
                <Box
                  component="a"
                  href={`${jobFileUrl(o.ad, `anahtar_${String(i).padStart(2, "0")}.png`)}?v=${surum}`}
                  target="_blank"
                  title={a.pozlar[i - 1] || "hareketin sonundaki poz"}
                  sx={{
                    display: "block",
                    aspectRatio: "3/4",
                    borderRadius: "6px",
                    bgcolor: "surface.s3",
                    backgroundSize: "cover",
                    backgroundPosition: "center",
                    backgroundImage: `url('${jobFileUrl(o.ad, `anahtar_${String(i).padStart(2, "0")}.png`)}?v=${surum}')`,
                  }}
                />
              ) : (
                <Box
                  sx={{
                    aspectRatio: "3/4",
                    borderRadius: "6px",
                    bgcolor: "surface.s3",
                    display: "grid",
                    placeItems: "center",
                    color: "text.disabled",
                  }}
                >
                  {uretiliyor ? "…" : i}
                </Box>
              )}
              {bitti ? (
                <Typography variant="caption">{catalogText("additional.7ab0552409cb")}</Typography>
              ) : (
                <Stack direction="row" gap={0.5}>
                  <Button
                    size="small"
                    variant="ghost"
                    onClick={() => {
                      setPoz(poz === i ? null : i);
                      setPozYazi(a.pozlar[i - 1] || "");
                    }}
                  >
                    {poz === i ? "Kapat" : localizeExisting("additional.r4b3d133ea0e0")}
                  </Button>
                  <Button
                    size="small"
                    variant="subtle"
                    disabled={timeout || (running && !uretiliyor)}
                    onClick={() => refresh(i)}
                    title={translateUi("ui.regenerateThisFrame")}
                  >
                    Yenile
                  </Button>
                </Stack>
              )}
            </Stack>
          );
        })}
      </Box>
      {poz != null && (
        <Stack gap={1.5} sx={{ mt: 2 }}>
          <TextField
            multiline
            minRows={2}
            size="small"
            value={pozYazi}
            onChange={(e) => setPozYazi(e.target.value)}
            label={catalogText("additional.t1e405c03e237", { v0: (poz) })}
            placeholder={translateUi("ui.blankUseThePoseAtTheEndOf")}
          />
          <Button
            size="small"
            variant="contained"
            disabled={timeout}
            onClick={() => refresh(poz, pozYazi)}
            sx={{ alignSelf: "flex-start" }}
          >
            {translateUi("ui.regenerateWithThisPose")}
          </Button>
        </Stack>
      )}
      {waiting && (
        <Button
          variant="contained"
          sx={{ mt: 3 }}
          disabled={timeout}
          onClick={async () => {
            setWait(true);
            if (await runWithNotification(() => approveKeyframes(o.ad))) {
              showNotification(queueStatusMessage(d, "Kareler onaylandı, video başlıyor."));
              refreshStatus();
            }
            setWait(false);
          }}
        >
          {translateUi("ui.approveAndGenerateVideo")}
        </Button>
      )}
    </Box>
  );
}
