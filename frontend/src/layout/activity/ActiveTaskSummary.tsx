import { localizedRecord } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Chip, LinearProgress, Typography } from "@mui/material";
import { Check, Circle, Pause, Play, X } from "lucide-react";
import { outputUrl, jobFileUrl } from "../../api/client";
import { Stack } from "../../components/Stack";
import { Cover } from "../../components/ui";
import { TASK_LABEL, useTaskOverview } from "../../pages/twoD/store/useTaskOverview";
import { navigateToSection } from "../../router/navigate";
import { confirmAction } from "../../state/notifications";

const clamp = (value: number) => Math.min(100, Math.max(0, value));
const percent = (value: number, total: number) => clamp(100 * value / Math.max(1, total));

function clock(seconds: number) {
  const total = Math.max(0, Math.floor(seconds));
  return [Math.floor(total / 60), total % 60].map((n) => String(n).padStart(2, "0")).join(":");
}

const pendingLabel: Record<string, string> = localizedRecord({
  running: "additional.r30fc84ac7a0a", waiting: "additional.re667b7ab0cd6", paused: "additional.rf75b63b75954",
});

/** Compact task telemetry; full task controls and context remain on the 2D page. */
export function ActiveTaskSummary() {
  useTranslation();
  const { task, activeCount, error, busy, control } = useTaskOverview();
  if (!task) return null;

  const outputs = Object.entries(task.assets).filter(([, asset]) => asset.kind !== "reference");
  const recent = outputs.slice(-3);
  const batch = task.batch;
  const paused = task.state === "paused";
  const pending = task.pending;
  const status = error ? "Bağlantı bekleniyor" : task.events.at(-1)?.text || "Hazırlanıyor";
  const budget = task.limits?.generations;
  const used = task.used?.generations ?? 0;
  const elapsed = clock(Date.now() / 1000 - task.created);
  const minutes = task.limits?.minutes;
  const batchProgress = batch
    ? percent(batch.queue ? batch.prepared + batch.queued : batch.prepared, batch.total * (batch.queue ? 2 : 1))
    : null;

  const cancel = async () => {
    if (await confirmAction(catalogText("additional.d3cb99c99ecf"), translateCatalog("ui.cancel4"), true)) {
      await control(task.id, "cancel");
    }
  };

  return (
    <Box component="section" aria-label={translateCatalog("ui.active2dTask")} sx={{ p: 2, borderTop: 1, borderColor: "divider" }}>
      <Stack gap={1.25}>
        <Stack direction="row" alignItems="center" gap={0.75}>
          <Typography sx={{ fontSize: 12, fontWeight: 700, letterSpacing: 1, color: "text.secondary", flex: 1 }}>
            {translateCatalog("ui.activeTask")}
          </Typography>
          <Chip size="small" label={TASK_LABEL[task.state]} color={task.state === "running" ? "primary" : "default"}
            sx={{ height: 22, fontSize: 10.5 }} />
        </Stack>
        <Typography title={task.goal} sx={{
          fontSize: 14, fontWeight: 700, lineHeight: 1.4, overflow: "hidden", overflowWrap: "anywhere",
          display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2,
        }}>
          {task.goal}
        </Typography>
        <Stack direction="row" justifyContent="space-between" alignItems="center" gap={0.5}>
          <Typography variant="caption" color="text.secondary">
            {batch ? (batch.queue ? `Kuyruk ${batch.queued}/${batch.total}` : `Prompt ${batch.prepared}/${batch.total}`)
              : `${outputs.length} çıktı${task.scenes?.length ? ` · ${task.scenes.length} plan adımı` : ""}`}
          </Typography>
          <Typography variant="caption" color="text.secondary" sx={{ fontVariantNumeric: "tabular-nums" }}>
            {elapsed}{minutes != null ? ` / ${minutes} dk` : ""}
          </Typography>
        </Stack>
        {batchProgress != null ? (
          <LinearProgress aria-label={translateCatalog("ui.batchTaskProgress")} variant="determinate" value={batchProgress}
            sx={{ height: 4, bgcolor: "surface.s3" }} />
        ) : budget != null && (
          <Box>
            <Stack direction="row" justifyContent="space-between" sx={{ mb: 0.5 }}>
              <Typography variant="caption" color="text.secondary">{translateCatalog("ui.generationBudget")}</Typography>
              <Typography variant="caption" sx={{ fontVariantNumeric: "tabular-nums" }}>{used}/{budget}</Typography>
            </Stack>
            <LinearProgress aria-label={translateCatalog("ui.generationBudgetUsed")} variant="determinate" value={percent(used, budget)}
              sx={{ height: 4, bgcolor: "surface.s3" }} />
          </Box>
        )}
        <Box sx={{ border: 1, borderColor: "divider", bgcolor: "surface.s2", p: 1.25 }}>
          <Stack gap={1.25}>
            {outputs.length > recent.length && <Typography variant="caption" color="text.secondary">
              +{outputs.length - recent.length}{' '}{translateCatalog("ui.previousOutputs")}
            </Typography>}
            {recent.map(([id, asset]) => {
              const video = asset.kind === "video";
              const href = video ? jobFileUrl(asset.path, `${asset.path}.mp4`) : outputUrl(asset.path);
              const type = video ? (asset.end_image ? "FLF" : "Video") : asset.source ? "I2I" : "T2I";
              return (
                <Stack key={id} direction="row" alignItems="center" gap={0.75}>
                  <Box component="span" sx={{ color: "success.main", flexShrink: 0, display: "flex" }}>
                    <Check size={15} />
                  </Box>
                  <Cover src={video ? jobFileUrl(asset.path, "baslangic.png") : href}
                    sx={{ width: 36, borderRadius: "3px" }} />
                  <Box sx={{ minWidth: 0, flex: 1 }}>
                    <Typography component="a" href={href} target="_blank" rel="noreferrer" noWrap title={asset.label}
                      sx={{ fontSize: 12, fontWeight: 600, display: "block", color: "text.primary", textDecoration: "none",
                        "&:hover": { color: "primary.main" } }}>
                      {asset.label}
                    </Typography>
                    <Typography variant="caption" color="text.secondary" noWrap sx={{ display: "block" }}>
                      {[asset.model, type, "Hazır"].filter(Boolean).join(" · ")}
                    </Typography>
                  </Box>
                </Stack>
              );
            })}
            {pending && (
              <Stack direction="row" alignItems="center" gap={0.75}>
                <Box sx={{ color: paused ? "text.disabled" : "primary.main", display: "flex", flexShrink: 0 }}><Circle size={15} /></Box>
                <Box sx={{ minWidth: 0, flex: 1 }}>
                  <Typography noWrap title={pending.label} sx={{ fontSize: 12, fontWeight: 600 }}>{pending.label}</Typography>
                  <Typography variant="caption" color="text.secondary">
                    {paused ? translateCatalog("ui.paused") : pendingLabel[pending.state] ?? pending.state}
                    {pending.progress ? ` · ${pending.progress[0]}/${pending.progress[1]} parça` : ""}
                  </Typography>
                  {!paused && !error && pending.state === "running" && <LinearProgress
                    aria-label={translateCatalog("ui.currentGenerationProgress")} variant={pending.progress ? "determinate" : "indeterminate"}
                    value={pending.progress ? percent(...pending.progress) : undefined} sx={{ mt: 0.5, height: 3 }} />}
                </Box>
              </Stack>
            )}
            <Typography variant="caption" color="text.secondary" title={error || status} sx={{
              overflow: "hidden", overflowWrap: "anywhere", display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 2,
            }}>
              {status}
            </Typography>
          </Stack>
        </Box>
        <Stack direction="row" alignItems="center" gap={0.5}>
          <Button size="small" variant="ghost" disabled={busy || !!error}
            startIcon={paused ? <Play size={13} /> : <Pause size={13} />}
            onClick={() => void control(task.id, paused ? "resume" : "pause")}>
            {paused ? "Devam" : "Duraklat"}
          </Button>
          <Button size="small" variant="ghost" color="error" disabled={busy || !!error} startIcon={<X size={13} />}
            onClick={() => void cancel()}>{translateCatalog("ui.cancel2")}</Button>
        </Stack>
        <Button size="small" variant="subtle" fullWidth onClick={() => navigateToSection("2d")}>
          {activeCount > 1 ? `2D görevleri · ${activeCount} aktif →` : translateCatalog("ui.goToThe2dTask")}
        </Button>
      </Stack>
    </Box>
  );
}
