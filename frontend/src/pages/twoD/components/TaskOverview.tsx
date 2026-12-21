import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Alert, Box, Button, Chip, LinearProgress, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { outputUrl, jobFileUrl } from "../../../api/client";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { TASK_LABEL, type useTaskOverview } from "../store/useTaskOverview";

/** A small status surface, not another conversation or another composer. */
export function TaskOverview({ overview }: { overview: ReturnType<typeof useTaskOverview> }) {
  const { t: translateUi } = useTranslation();
  const { task, error, busy, control } = overview;
  const [expanded, setExpanded] = useState(false);
  useEffect(() => { setExpanded(false); }, [task?.id]);
  if (!task) return null;

  return (
    <Box sx={{ px: 2, py: 1, borderTop: 1, borderColor: "divider", flexShrink: 0 }}>
      {error && <Alert severity="warning" sx={{ mb: 1 }}>{error}</Alert>}
      {task && <Stack gap={0.75}>
        <Stack direction="row" gap={1} alignItems="center">
          <Typography variant="caption" sx={{ fontWeight: 700 }}>{translateUi("ui.activeTask2")}</Typography>
          <Chip size="small" label={TASK_LABEL[task.state]}
            color={task.state === "running" ? "primary" : "default"} />
          <Box sx={{ flex: 1 }} />
          <Button size="small" disabled={busy}
            onClick={() => void control(task.id, task.state === "paused" ? "resume" : "pause")}>
            {task.state === "paused" ? "Devam" : "Duraklat"}
          </Button>
          <Button size="small" color="error" disabled={busy} onClick={() => void control(task.id, "cancel")}>{translateUi("ui.cancel2")}</Button>
        </Stack>
        <Typography variant="caption" sx={{ overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }} title={task.goal}>
          {task.goal}
        </Typography>
        <Typography variant="caption" color="text.secondary">
          {task.pending?.label || task.events.at(-1)?.text || translateUi("ui.preparing")}
        </Typography>
        {task.report && <>
          <Typography variant="caption" sx={expanded ? { whiteSpace: "pre-wrap" } : {
            overflow: "hidden", display: "-webkit-box", WebkitBoxOrient: "vertical", WebkitLineClamp: 3,
          }}>{task.report}</Typography>
          {task.report.length > 180 && <Button size="small" sx={{ alignSelf: "flex-start" }}
            onClick={() => setExpanded((open) => !open)}>{expanded ? "Daralt" : translateUi("ui.openReport")}</Button>}
        </>}
        {task.batch && <>
          <Stack direction="row" alignItems="center" gap={1}>
            <Typography variant="caption" color="text.secondary">
              {task.batch.queued > 0
                ? `Kuyruğa eklendi: ${task.batch.queued}/${task.batch.total}`
                : `Prompt hazırlandı: ${task.batch.prepared}/${task.batch.total}`}
            </Typography>
            {task.batch.prepared > 0 && <Button size="small" onClick={() => setExpanded((open) => !open)}>
              {expanded ? translateUi("ui.hidePrompts") : `Promptları göster (${task.batch.prepared})`}
            </Button>}
          </Stack>
          <LinearProgress variant="determinate" value={
            100 * (task.batch.queue ? (task.batch.prepared + task.batch.queued) / 2
              : task.batch.prepared) / Math.max(1, task.batch.total)
          } />
          {expanded && <Box sx={{ maxHeight: 260, overflowY: "auto", display: "grid", gap: 1 }}>
            {task.batch.prompts.map((item, i) => <Box key={i} sx={{
              p: 1, bgcolor: "background.paper", borderRadius: 1, border: 1, borderColor: "divider",
            }}>
              <Stack direction="row" alignItems="center" gap={1}>
                <Typography variant="caption" sx={{ fontWeight: 700, flex: 1 }}>
                  {i + 1}. {item.label}
                </Typography>
                <Button size="small" onClick={() => {
                  void navigator.clipboard.writeText(item.prompt).catch(() => showNotification(catalogText("additional.47951c365308"), true));
                }}>Kopyala</Button>
              </Stack>
              <Typography variant="caption" sx={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {item.prompt}
              </Typography>
            </Box>)}
          </Box>}
        </>}
        {task.pending?.progress && <LinearProgress variant="determinate"
          value={100 * task.pending.progress[0] / Math.max(1, task.pending.progress[1])} />}
        {Object.entries(task.assets).filter(([, asset]) => asset.kind !== "reference").slice(-3).map(([id, asset]) =>
          <Button key={id} size="small" target="_blank" rel="noreferrer"
            href={asset.kind === "video" ? jobFileUrl(asset.path, `${asset.path}.mp4`) : outputUrl(asset.path)}>
            {asset.label}
          </Button>
        )}
      </Stack>}
    </Box>
  );
}
