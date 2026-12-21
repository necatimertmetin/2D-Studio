import { translateUi as catalogText } from "../../../utils/translate";
import { translateUi as translateCatalog } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, IconButton,
  LinearProgress, Typography,
} from "@mui/material";
import { Check, ChevronDown, Film, Image, Layers, Pause, Play, ScrollText, X } from "lucide-react";
import { useState, type CSSProperties, type ReactNode } from "react";
import { outputUrl, jobFileUrl } from "../../../api/client";
import { Cover } from "../../../components/ui";
import { Stack } from "../../../components/Stack";
import { useSecondTicker } from "../../../lib/hooks";
import { confirmAction } from "../../../state/notifications";
import { useStudioStatus } from "../../../state/status";
import { taskRelicColors } from "../../../theme/colors";
import { TASK_LABEL, type useTaskOverview } from "../store/useTaskOverview";
import { TaskOverview } from "./TaskOverview";

type Overview = ReturnType<typeof useTaskOverview>;
type CardTone = "done" | "active" | "waiting";
const materials = Object.fromEntries(Object.entries(taskRelicColors).map(([key, value]) =>
  [`--relic-${key}`, value])) as CSSProperties;

const percentage = (value: number, max: number) => Math.max(0, Math.min(100, value * 100 / Math.max(1, max)));

function LinkChain() {
  return <div className="cl-relic-chain" aria-hidden="true"><i /><i /><i /></div>;
}

function Relic({ tone, title, subtitle, icon, detail, progress, result, onClick }: {
  tone: CardTone; title: string; subtitle: string; icon: ReactNode; detail?: string;
  progress?: number | "indeterminate"; result?: ReactNode; onClick: () => void;
}) {
  return (
    <button type="button" className="cl-relic" data-tone={tone} data-has-output={!!result} onClick={onClick}
      aria-label={`${title} · ${subtitle}${detail ? ` · ${detail}` : ""}`}>
      <span className="cl-relic-icon">{icon}</span>
      <span className="cl-relic-body">
        <span className="cl-relic-title" title={title}>{title}</span>
        <span className="cl-relic-subtitle" title={subtitle}>{subtitle}</span>
        {detail && <span className="cl-relic-detail" title={detail}>
          {tone === "done" && <Check size={11} aria-hidden="true" />}{detail}
        </span>}
        {progress != null && <span className="cl-relic-progress">
          <LinearProgress aria-label={`${title} ilerlemesi`}
            variant={progress === "indeterminate" ? "indeterminate" : "determinate"}
            value={typeof progress === "number" ? progress : undefined}
            sx={{ flex: 1, height: 4, borderRadius: 2, bgcolor: "var(--relic-metalDark)" }} />
          {typeof progress === "number" && <span>%{Math.floor(progress)}</span>}
        </span>}
      </span>
      {result && <span className="cl-result-polaroid">{result}</span>}
      {tone === "done" && !result && <img className="cl-relic-seal" src="/images/2d-task-seal.webp" alt="" aria-hidden="true" />}
    </button>
  );
}

function clock(seconds: number) {
  const n = Math.max(0, Math.floor(seconds));
  return [Math.floor(n / 60), n % 60].map(v => String(v).padStart(2, "0")).join(":");
}

export function TaskChain({ overview }: { overview: Overview }) {
  useTranslation();
  const { task, busy, error, control, activeCount } = overview;
  const [selection, setSelection] = useState<string | null>(null);
  useSecondTicker();
  const d = useStudioStatus(s => s.d);
  const connected = useStudioStatus(s => s.baglanti);
  if (!task) return null;

  const paused = task.state === "paused";
  const pending = task.pending;
  const outputs = Object.entries(task.assets).filter(([, asset]) => asset.kind !== "reference");
  const recent = outputs.slice(-3);
  const batch = task.batch;
  const cards: { key: string; node: ReactNode }[] = [];
  const open = (id: string) => setSelection(id);
  const selected = selection && task.assets[selection];
  const lastEvent = task.events.at(-1)?.text || "Hazırlanıyor";
  const progress = pending?.progress
    ? percentage(...pending.progress)
    : connected && pending?.queue_id != null && d?.yan?.calisiyor &&
      d.yan.sira_id === pending.queue_id && d.bekci?.adim?.max
      ? percentage(d.bekci.adim.v, d.bekci.adim.max)
      : "indeterminate";
  const playing = !paused && !error && pending?.state === "running";
  const source = pending?.source ? task.assets[pending.source] : undefined;
  const endImage = pending?.end_image ? task.assets[pending.end_image] : undefined;
  const startThumb = source?.kind === "image" ? outputUrl(source.path) : undefined;
  const endThumb = endImage?.kind === "image" ? outputUrl(endImage.path) : undefined;
  const pendingType = pending?.kind === "video" ? pending.end_image ? "FLFVA" : "Video"
    : pending?.kind === "image" ? pending.source ? "I2I" : "T2I" : undefined;
  const pendingIcon = startThumb ? (
    <Stack direction="row" gap={0.25} alignItems="center">
      <Cover src={startThumb} sx={{ width: endThumb ? 22 : 46, borderRadius: "3px" }} />
      {endThumb && <Cover src={endThumb} sx={{ width: 22, borderRadius: "3px" }} />}
    </Stack>
  ) : pending?.kind === "video" ? <Film size={24} /> : <Image size={24} />;

  const cancel = async () => {
    if (await confirmAction(catalogText("additional.10e1ac252bd3"), translateCatalog("ui.cancel4"), true)) {
      await control(task.id, "cancel");
    }
  };

  if (batch) {
    const prepared = batch.prepared >= batch.total;
    cards.push({ key: "batch-prepare", node: <Relic tone={prepared ? "done" : paused ? "waiting" : "active"}
      title={translateCatalog("ui.promptPreparation")} subtitle={`${batch.prepared} / ${batch.total} prompt`} icon={<ScrollText size={26} />}
      detail={prepared ? catalogText("additional.c31f6a74347c") : paused ? translateCatalog("ui.paused") : catalogText("additional.0ca3e07b51dc")}
      progress={percentage(batch.prepared, batch.total)} onClick={() => open("batch")} /> });
    if (batch.queue) {
      const queued = batch.queued >= batch.total;
      cards.push({ key: "batch-queue", node: <Relic tone={queued ? "done" : prepared && !paused ? "active" : "waiting"}
        title={translateCatalog("ui.generationQueue")} subtitle={catalogText("additional.t249e1f2a9dc3", { v0: (batch.queued), v1: (batch.total) })} icon={<Layers size={26} />}
        detail={queued ? catalogText("additional.f29066a77039") : !prepared ? catalogText("additional.58ea8969cd7c") : paused ? translateCatalog("ui.paused") : catalogText("additional.7315ea0a24bc")}
        progress={prepared ? percentage(batch.queued, batch.total) : undefined} onClick={() => open("batch")} /> });
    }
  } else {
    if (outputs.length > recent.length) {
      cards.push({ key: "older", node: <button type="button" className="cl-relic-more" onClick={() => open("task")}>
        +{outputs.length - recent.length}{' '}{translateCatalog("ui.previousOutputs")}
      </button> });
    }
    for (const [id, asset] of recent) {
      const video = asset.kind === "video";
      const type = video ? asset.end_image ? "FLFVA" : "Video" : asset.source ? "I2I" : "T2I";
      cards.push({ key: id, node: <Relic tone="done" title={asset.label} subtitle={[asset.model?.toUpperCase(), type].filter(Boolean).join(" · ")}
        detail={catalogText("additional.0dbadb331f6c")} icon={<Check size={27} />} result={<Cover src={video ? `/kapak/is/${encodeURIComponent(asset.path)}/${encodeURIComponent(asset.path)}.mp4` : "/kapak" + outputUrl(asset.path)}
          sx={{ width: 53, borderRadius: 0 }} />} onClick={() => open(id)} /> });
    }
    if (pending) {
      cards.push({ key: "pending", node: <Relic tone={playing ? "active" : "waiting"} title={pending.label}
        subtitle={[pending.model?.toUpperCase(), pendingType].filter(Boolean).join(" · ") || translateCatalog("ui.generation")}
        icon={pendingIcon} detail={paused ? translateCatalog("ui.paused") : pending.progress ? `${pending.progress[0]} / ${pending.progress[1]} parça` : pending.state === "running" ? catalogText("additional.30fc84ac7a0a") : catalogText("additional.e667b7ab0cd6")}
        progress={playing ? progress : undefined} onClick={() => open("task")} /> });
    } else {
      cards.push({ key: "deciding", node: <Relic tone={paused ? "waiting" : "active"} title={paused ? translateCatalog("ui.paused") : translateCatalog("ui.2dIsReviewing")}
        subtitle={lastEvent} icon={<ScrollText size={24} />} onClick={() => open("task")} /> });
    }
    if (task.scenes?.length) {
      cards.push({ key: "plan", node: <Relic tone="waiting" title={translateCatalog("ui.generationPlan")} subtitle={catalogText("additional.td2c0631bd1e0", { v0: (task.scenes.length) })}
        icon={<Layers size={24} />} onClick={() => open("plan")} /> });
    }
  }

  return (
    <>
      <aside className="cl-task-chain" style={materials} aria-label={translateCatalog("ui.2dGenerationWorkflow")}>
        <div className="cl-relic-clasp">
          <button type="button" className="cl-relic-heading" onClick={() => open("task")} title={task.goal}>
            {translateCatalog("ui.generationWorkflow")}{' '}<ChevronDown size={12} />
          </button>
          <button type="button" className="cl-relic-action" title={paused ? "Devam et" : "Duraklat"}
            aria-label={paused ? translateCatalog("ui.resumeTask") : translateCatalog("ui.pauseTask")} disabled={busy || !!error}
            onClick={() => void control(task.id, paused ? "resume" : "pause")}>
            {paused ? <Play size={13} /> : <Pause size={13} />}
          </button>
          <button type="button" className="cl-relic-action cl-relic-cancel" title={translateCatalog("ui.cancel4")}
            aria-label={translateCatalog("ui.cancelTask")} disabled={busy || !!error} onClick={() => void cancel()}><X size={15} /></button>
        </div>
        <div className="cl-relic-meter" title={task.goal}>
          <span>{error ? translateCatalog("ui.offline") : TASK_LABEL[task.state]}</span>
          <span>{clock(Date.now() / 1000 - task.created)}
            {task.limits?.minutes != null ? ` / ${task.limits.minutes} dk` : ""}</span>
        </div>
        {task.limits?.generations != null && !batch && <div className="cl-relic-budget">
          {task.used?.generations ?? 0}/{task.limits.generations}{' '}{translateCatalog("ui.generationBudget2")}
        </div>}
        {cards.map(({ key, node }) => <div className="cl-relic-node" key={key}><LinkChain />{node}</div>)}
        {activeCount > 1 && <div className="cl-relic-budget">+{activeCount - 1}{' '}{translateCatalog("ui.activeTask3")}</div>}
      </aside>
      <Dialog open={selection !== null} onClose={() => setSelection(null)} fullWidth maxWidth="sm">
        <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1 }}>
          <Box sx={{ flex: 1, minWidth: 0, overflowWrap: "anywhere" }}>{selected ? selected.label : translateCatalog("ui.generationWorkflow")}</Box>
          <IconButton aria-label="Kapat" onClick={() => setSelection(null)}><X size={18} /></IconButton>
        </DialogTitle>
        <DialogContent dividers>
          <Stack gap={2}>
            {selected ? (
              <>
                <Typography color="text.secondary" variant="body2">{selected.model} · {selected.kind === "video" ? "Video" : translateCatalog("output.image")}</Typography>
                <Cover src={selected.kind === "video" ? jobFileUrl(selected.path, "baslangic.png") : outputUrl(selected.path)}
                  oran={selected.kind === "video" ? 16 / 9 : 1} sx={{ maxHeight: 440, "& img": { objectFit: "contain" } }} />
                <Button variant="outlined" target="_blank" rel="noreferrer"
                  href={selected.kind === "video" ? jobFileUrl(selected.path, `${selected.path}.mp4`) : outputUrl(selected.path)}
                  startIcon={selected.kind === "video" ? <Film size={15} /> : <Image size={15} />}>{translateCatalog("ui.openOutput")}</Button>
              </>
            ) : (
              <>
                <Typography sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>{task.goal}</Typography>
                {task.scenes && task.scenes.length > 0 && <Box>
                  <Typography variant="label">{translateCatalog("ui.taskPlan")}</Typography>
                  <Box component="ol" sx={{ pl: 3, mt: 1, mb: 0 }}>
                    {task.scenes.map((scene, i) => <Typography key={i} component="li" variant="body2" sx={{ mb: 1, overflowWrap: "anywhere" }}>{scene}</Typography>)}
                  </Box>
                </Box>}
                <TaskOverview overview={overview} />
                {outputs.length > 0 && <Box>
                  <Typography variant="label">{translateCatalog("ui.taskOutputs")}</Typography>
                  {outputs.map(([id, asset]) => <Button size="small" key={id} onClick={() => open(id)}>{asset.label}</Button>)}
                </Box>}
                <Box>
                  <Typography variant="label">Son etkinlikler</Typography>
                  {task.events.slice(-8).map((event, i) => <Typography key={i} color="text.secondary" variant="body2" sx={{ mt: 0.75, overflowWrap: "anywhere" }}>{event.text}</Typography>)}
                </Box>
              </>
            )}
          </Stack>
        </DialogContent>
        <DialogActions>
          {selected && <Button onClick={() => open("task")}>{translateCatalog("ui.returnToTask")}</Button>}
          <Button onClick={() => setSelection(null)}>Kapat</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}

