import { Box, Typography } from "@mui/material";
import { useEffect } from "react";
import { useTranslation } from "react-i18next";
import { Label, Panel } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { requestStatusData, useStudioStatus } from "../../state/status";
import { RunningPipeline, BackgroundJob } from "./CurrentJobs";
import { QueueList, QueueSummary } from "./QueueList";
import { UnfinishedJobs } from "./UnfinishedJobs";

export function QueuePage() {
  const { t } = useTranslation();
  useEffect(() => requestStatusData("isler"), []);
  useEffect(() => requestStatusData("log"), []);
  const d = useStudioStatus((s) => s.d);
  const connected = useStudioStatus((s) => s.baglanti);
  const zincir = d?.calisiyor && d.is_ ? d.is_ : null;
  const gpuOturumu = d?.qwen?.durum === "acik" && d.cevirici_acik;
  return (
    <Stack gap={3} sx={{ width: "100%", mx: "auto" }}>
      <Stack direction="row" alignItems="center" justifyContent="space-between">
        <Box sx={{ position: "relative", pl: 2.5, pt: 1 }}>
          <Box component="svg" viewBox="0 0 76 58" aria-hidden="true" sx={{ position: "absolute", top: -5, left: -5, width: 64, height: 49, color: "text.secondary", opacity: 0.48, pointerEvents: "none" }}>
            <g fill="none" stroke="currentColor" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 52V7H70 M12 35V12H48" />
              <path d="M7 49C21 40 4 32 17 22C28 14 31 30 21 29C15 28 17 22 22 23" />
              <path d="M69 7C57 20 49 2 37 15C29 24 44 29 45 20C45 15 39 16 39 20" />
              <path d="M12 12C29 12 30 29 19 39 M12 12C12 29 29 30 39 19" />
              <path d="M7 36C2 30 3 23 7 20 M36 7C30 2 23 3 20 7" />
              <path d="M7 52L4 56M70 7L74 4" />
            </g>
          </Box>
          <Typography variant="h2" sx={{ position: "relative" }}>{t("nav.kuyruk")}</Typography>
          <QueueSummary />
        </Box>
      </Stack>
      {!connected && (
        <Typography
          sx={{
            p: 2,
            borderRadius: "8px",
            bgcolor: "var(--legacy-rgb-rgba-236-95-95-p1)",
            color: "error.main",
            fontSize: 13,
          }}
        >
          {t("queue.offline")}
        </Typography>
      )}
      {!d ? (
        <Typography variant="body2">{t("loading")}</Typography>
      ) : (
        <>
          {(zincir || d.yan?.calisiyor || d.yan?.hata || gpuOturumu) && (
            <Box
              sx={{
                "&:not(:has(> [data-current-jobs] > *))": { display: "none" },
              }}
            >
              <Label>{t("queue.now")}</Label>
              <Stack gap={2} data-current-jobs>
                {zincir && <RunningPipeline key={zincir.ad} o={zincir} />}
                <BackgroundJob />
                {gpuOturumu && (
                  <Panel>
                    <Typography variant="h3">{t("queue.gpu")}</Typography>
                    {d.qwen.kalan_sn != null && (
                      <Typography variant="body2" color="text.secondary">
                        {t("queue.idleClose", { minutes: Math.max(1, Math.ceil(d.qwen.kalan_sn / 60)) })}
                      </Typography>
                    )}
                  </Panel>
                )}
              </Stack>
            </Box>
          )}
          {!zincir && !d.yan?.calisiyor && !gpuOturumu && !d.sira.length && (
            <Typography variant="body2" color="text.secondary">
              {t("queue.empty")}
            </Typography>
          )}
          <Box>
            <QueueList />
          </Box>
          <UnfinishedJobs />
        </>
      )}
    </Stack>
  );
}
