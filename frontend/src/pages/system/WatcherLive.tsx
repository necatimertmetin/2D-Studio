import { translateUi as localizeReview } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
// Bekçinin canlı durumu: durum satırı, kalan süre, RAM/Commit/CPU/GPU ölçerleri,
// aşamalar ve yüklü modeller (eski: durum.js bekciCiz)
import { Box, LinearProgress, Typography } from "@mui/material";
import type { WatchdogStatus } from "../../api/types";
import { Dot, Label } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { formatDuration } from "../../lib/time";
import { useStudioStatus } from "../../state/status";

const DOT_TONES: Record<string, "iyi" | "uyari" | "kotu" | "bos"> = {
  iyi: "iyi",
  uyari: "uyari",
  kotu: "kotu",
};

function TimeLeft({ watcher }: Readonly<{ watcher: WatchdogStatus }>) {
  const total = watcher.toplam;
  const secondsLeft = total ? total.sn : watcher.asama_kalan;
  if (secondsLeft == null) return null;

  let note = "";
  if (total?.gecmissiz) {
    note = ` · ${total.gecmissiz} aşamanın geçmişi yok, uzayabilir`;
  }

  return (
    <Box sx={{ px: 2, py: 1.5 }}>
      <Stack
        direction="row"
        justifyContent="space-between"
        alignItems="baseline"
        gap={1}
      >
        <Typography variant="mono" sx={{ fontSize: 26, fontWeight: 600 }}>
          ~{formatDuration(secondsLeft)}
        </Typography>
        <Typography variant="caption">
          {total ? `~${total.bitis} civarı biter` : localizeReview("reviewedUi.d19d174aad22")}
        </Typography>
      </Stack>
      {total && (
        <Typography variant="caption" component="div">
          {total.kalan_asama} {catalogText("additional.c75c6c7f419b")}{note}
        </Typography>
      )}
    </Box>
  );
}

function StageRow({
  stage,
  stageLeft,
}: Readonly<{ stage: WatchdogStatus["asamalar"][number]; stageLeft: number | null }>) {
  const left =
    stage.simdi && stageLeft != null ? ` · ~${formatDuration(stageLeft)} kaldı` : "";

  return (
    <Stack
      component="li"
      direction="row"
      justifyContent="space-between"
      gap={1.5}
      sx={{
        py: 0.5,
        borderTop: 1,
        borderColor: "divider",
        "&:first-of-type": { borderTop: 0 },
        color: stage.simdi ? "primary.main" : "text.secondary",
        fontWeight: stage.simdi ? 600 : 400,
        fontSize: 14,
      }}
    >
      <span>
        {stage.simdi ? "▸ " : "✓ "}
        {stage.ad}
      </span>
      <Typography variant="mono" sx={{ fontSize: 12, flexShrink: 0 }}>
        {formatDuration(stage.sn)}
        {left}
      </Typography>
    </Stack>
  );
}

function Stages({ watcher }: Readonly<{ watcher: WatchdogStatus }>) {
  const { t: translateUi } = useTranslation();
  if (watcher.asamalar.length === 0) return null;
  const step = watcher.adim;

  return (
    <Box sx={{ px: 2, py: 1.5 }}>
      <Label
        sx={{ mb: 1 }}
        action={
          watcher.gecen != null && (
            <Typography variant="mono" sx={{ fontSize: 12 }}>
              {formatDuration(watcher.gecen)}
            </Typography>
          )
        }
      >
        {translateUi("ui.stages")}
      </Label>

      {step && (
        <Box sx={{ mb: 1 }}>
          <Stack direction="row" justifyContent="space-between">
            <Typography variant="body2">
              {translateUi("ui.step")}{' '}{step.v}/{step.max}
            </Typography>
            <Typography variant="mono" sx={{ fontSize: 12 }}>
              {formatDuration(step.sn)}{catalogText("additional.1425bd5e178c")}
            </Typography>
          </Stack>
          <LinearProgress
            variant="determinate"
            value={(100 * step.v) / Math.max(1, step.max)}
            sx={{ mt: 0.75, height: 6, borderRadius: 9 }}
          />
        </Box>
      )}

      <Box component="ul" sx={{ m: 0, p: 0, listStyle: "none" }}>
        {watcher.asamalar.map((stage) => (
          <StageRow
            key={stage.ad}
            stage={stage}
            stageLeft={watcher.asama_kalan ?? null}
          />
        ))}
      </Box>
    </Box>
  );
}

function LoadedModels({ watcher }: Readonly<{ watcher: WatchdogStatus }>) {
  if (watcher.modeller.length === 0) return null;

  return (
    <Box sx={{ px: 2, py: 1.5 }}>
      <Label sx={{ mb: 1 }}>Son bildirilen modeller</Label>
      {watcher.modeller.map((model) => (
        <Stack
          key={model.ad}
          direction="row"
          justifyContent="space-between"
          gap={1.5}
          sx={{ py: 0.75, fontSize: 14 }}
        >
          <Box sx={{ minWidth: 0, overflowWrap: "anywhere" }}>{model.ad}</Box>
          <Typography variant="mono" sx={{ fontSize: 12, flexShrink: 0 }}>
            {model.yer}
          </Typography>
        </Stack>
      ))}
    </Box>
  );
}

export function WatcherLive() {
  const { t: translateUi } = useTranslation();
  const watcher = useStudioStatus((s) => s.baglanti ? s.d?.bekci ?? null : null);

  const active = useStudioStatus((s) => Boolean(s.baglanti && (s.d?.calisiyor || s.d?.yan?.calisiyor)));

  if (!watcher) {
    return (
      <Box sx={{ px: 2, py: 1.5 }}>
        <Stack direction="row" alignItems="center" gap={1.25}>
          <Dot ton="bos" />
          <Typography variant="body2">
            {translateUi("ui.theWatchdogIsOfflineIfComfyuiIsOff")}
          </Typography>
        </Stack>
      </Box>
    );
  }

  const status = watcher.durum ?? { metin: "?", ton: "bos" };
  const dotTone = DOT_TONES[status.ton] ?? "bos";
  // Son olayın başındaki saat damgası atılır
  const lastEvent = watcher.son_olay?.replace(/^\S+\s/, "");

  return (
    <Stack gap={1.5}>
      <Box sx={{ px: 2, py: 1.5 }}>
        <Stack direction="row" alignItems="center" gap={1.25}>
          <Dot ton={dotTone} nabiz={dotTone === "iyi"} />
          <Typography sx={{ fontWeight: 500 }}>{status.metin}</Typography>
        </Stack>
      </Box>

      {active && <TimeLeft watcher={watcher} />}
      <Box sx={{ display: "grid", gap: 1.5, gridTemplateColumns: { xs: "minmax(0,1fr)", md: "repeat(2,minmax(0,1fr))" }, alignItems: "start" }}>
        {active ? <Stages watcher={watcher} /> : <Box sx={{ p: 2 }}><Label>{translateUi("ui.generation")}</Label><Typography color="text.secondary" variant="body2">{translateUi("ui.noGenerationRunning")}</Typography></Box>}
        <LoadedModels watcher={watcher} />
      </Box>

      {lastEvent && (
        <Typography
          variant="caption"
          sx={{ overflowWrap: "anywhere", px: 0.25 }}
        >
          Son olay: {lastEvent}
        </Typography>
      )}
    </Stack>
  );
}
