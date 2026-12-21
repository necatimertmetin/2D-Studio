import { localizedRecord } from "../utils/translate";
import { translateUi as catalogText } from "../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, LinearProgress, Typography } from "@mui/material";
import { useSecondTicker } from "../lib/hooks";
import type { GenerationTelemetry } from "../api/types";

const phases: Record<string, string> = localizedRecord({
  h3_kosul: "additional.rb93cb6ce191a",
  h3_sampling: "additional.rba78619172bc",
  h3_decode: "additional.r3cc8ed909622",
});

function nodeLabel(node?: string | null) {
  if (!node) return null;
  if (/^(UNETLoader|CheckpointLoader|CLIPLoader|DualCLIPLoader|VAELoader|LoraLoader)/i.test(node))
    return catalogText("additional.l254f06cf8da5");
  if (/Sampler/i.test(node)) return catalogText("generationStatus.sampling");
  if (/VAEDecode/i.test(node)) return catalogText("additional.lfc2e47d4c281");
  if (/VAEEncode/i.test(node)) return catalogText("additional.l7e4e9a19b9da");
  if (/CLIPTextEncode|TextEncode|MiniMaxH3ImageToVideo|MiniMaxH3ReferenceToVideo/i.test(node))
    return catalogText("additional.l72de4372d477");
  if (/Save|H3KosulKaydet/i.test(node)) return catalogText("additional.l2fd532cac86a");
  if (/Load|H3KosulYukle/i.test(node)) return catalogText("additional.l6271b045b9a3");
  return node;
}

function age(seconds: number) {
  const n = Math.max(0, Math.floor(seconds));
  return n < 60 ? catalogText("time.seconds", { seconds: n })
    : catalogText("time.minutesSeconds", { minutes: Math.floor(n / 60), seconds: n % 60 });
}

export function GenerationStatus({ data, bar = false, compact = false, titleOnly = false }: { data: GenerationTelemetry; bar?: boolean; compact?: boolean; titleOnly?: boolean }) {
  const { t: translateUi } = useTranslation();
  useSecondTicker();
  const now = Date.now() / 1000;
  const last = data.olay_zamani ?? data.baslangic;
  const elapsed = Math.max(0, now - last);
  const step = data.adim;
  const waiting = data.basladi === false;
  const title = waiting ? catalogText("additional.l78662158c844") : phases[data.asama ?? ""] ?? nodeLabel(data.sinif) ?? catalogText("additional.bd3705537f9b");
  const detail = waiting ? null : nodeLabel(data.sinif);
  if (titleOnly) return <Typography aria-live="polite" sx={{ fontSize: 11, color: "#c5aa89" }}>{title}</Typography>;
  return (
    <Box sx={{ minWidth: 0 }}>
      <Typography aria-live="polite" sx={{ fontSize: 13, fontWeight: 600 }}>{title}</Typography>
      {detail && detail !== title && <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
        {detail}{step ? ` · ${translateUi("ui.step")} ${step.v}/${step.max}` : ""}
      </Typography>}
      {step && !detail && <Typography variant="caption" color="text.secondary" sx={{ display: "block" }}>
        {translateUi("ui.step")}{' '}{step.v}/{step.max}
      </Typography>}
      {bar && <LinearProgress
        aria-label={translateUi("ui.comfyuiNodeProgress")}
        variant={step ? "determinate" : "indeterminate"}
        value={step ? Math.min(100, Math.max(0, 100 * step.v / step.max)) : undefined}
        sx={compact ? { height: 2, my: 0.75, border: "0 !important", backgroundColor: "#634532", "& .MuiLinearProgress-bar": { backgroundColor: "#c4a06b" } } : { height: 5, my: 1 }}
      />}
      {(!compact || elapsed >= 90 || !data.bagli || !data.olay_zamani) && <Typography variant="caption" color={elapsed >= 90 || !data.bagli ? "warning.main" : "text.secondary"} sx={{ display: "block" }}>
        {waiting ? catalogText("additional.84348cb31b35") : !data.bagli ? catalogText("additional.dbdea559483f")
          : !data.olay_zamani ? translateUi("generationStatus.firstEvent", { age: age(now - data.baslangic) })
          : translateUi("generationStatus.lastSignal", { age: age(elapsed) })}
        {elapsed >= 90 ? ` · ${translateUi("generationStatus.unverified")}` : ""}
      </Typography>}
    </Box>
  );
}

export function getH3WaitingStage(log: string[]) {
  for (const line of [...log].reverse()) {
    if (line.includes("H3 asama 3/")) return catalogText("additional.26b8f8bfb787");
    if (line.includes("H3 asama 2/")) return catalogText("additional.541be3fc5619");
    if (line.includes("H3 asama 1/")) return catalogText("additional.be5c8a92166d");
    if (/\[\d+\/\d+\] H3 /.test(line)) return catalogText("additional.d3573d044f9a");
  }
  return null;
}
