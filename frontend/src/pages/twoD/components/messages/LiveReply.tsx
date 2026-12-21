import { Box, LinearProgress, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { useTranslation } from "react-i18next";
import { Stack } from "../../../../components/Stack";
import { keyByContent } from "../../../../lib/keys";
import type { TwoDStatus } from "../../types";
import { TwoDReply, StepItem, stepListStyle, WebResults } from "./MessageParts";

function TypingDots() {
  return (
    <Box
      component="span"
      sx={{
        display: "inline-flex",
        gap: "3px",
        ml: 0.75,
        verticalAlign: "middle",
        "& i": {
          width: 4,
          height: 4,
          borderRadius: 9,
          bgcolor: "primary.main",
          animation: "twodDot 1.2s infinite ease-in-out",
        },
        "& i:nth-of-type(2)": { animationDelay: ".15s" },
        "& i:nth-of-type(3)": { animationDelay: ".3s" },
        "@keyframes twodDot": {
          "0%, 80%, 100%": { opacity: 0.25 },
          "40%": { opacity: 1 },
        },
      }}
    >
      <i />
      <i />
      <i />
    </Box>
  );
}

export function LiveReply({ status }: Readonly<{ status: TwoDStatus }>) {
  const { t } = useTranslation();
  const [mountedAt] = useState(Date.now);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(timer);
  }, []);

  const seconds = Math.max(0, Math.floor((now - (status.started_at ? status.started_at * 1000 : mountedAt)) / 1000));
  const silence = status.updated_at ? Math.max(0, Math.floor(now / 1000 - status.updated_at)) : 0;
  const thoughts = status.live.trim();
  const stageKey = status.stage ?? "running";
  const videoStage = status.video && ["preparing", "waiting_model", "processing"].includes(stageKey);
  const waitingKey = status.session === "sirada"
    ? "waitingForGpu"
    : status.session === "kapaniyor" || status.session === "acik" ? "closingGpu" : "startingGpu";
  const label = status.waiting
    ? t(`twoD.status.${waitingKey}`)
    : t(`twoD.reply.${videoStage ? "video_" : ""}${stageKey}`);
  const duration = (value: number) => value < 60
    ? t("twoD.reply.seconds", { seconds: value })
    : t("twoD.reply.minutesAndSeconds", { minutes: Math.floor(value / 60), seconds: value % 60 });
  const progress = status.progress;
  const stalled = !status.waiting && silence >= 60;

  return (
    <TwoDReply>
      {status.steps.length > 0 && (
        <Box
          component="ol"
          sx={{
            ...stepListStyle,
            mb: 1,
            p: 1.5,
            pl: 3.5,
            borderRadius: "8px",
            bgcolor: "surface.s2",
          }}
        >
          {keyByContent(status.steps, (step) => step).map(({ item, key }) => (
            <StepItem key={key} step={item} />
          ))}
        </Box>
      )}

      <Stack
        direction="row"
        alignItems="baseline"
        gap={1}
      >
        <Typography sx={{ fontSize: 13.5, lineHeight: 1.5 }}>
          {label}
          <TypingDots />
        </Typography>
        <Typography
          variant="mono"
          sx={{ fontSize: 10.5, color: "text.secondary", flexShrink: 0 }}
        >
          {duration(seconds)}
        </Typography>
      </Stack>

      {progress && (
        <Box sx={{ mt: 0.75 }}>
          <LinearProgress variant="determinate" value={100 * progress.processed / progress.total} />
          <Typography variant="caption" color="text.secondary">
            {t("twoD.reply.input", { processed: progress.processed, total: progress.total })}
            {progress.cached != null ? ` · ${t("twoD.reply.cached", { count: progress.cached })}` : ""}
            {!stalled && progress.remaining !== null && progress.remaining > 0
              ? ` · ${t("twoD.reply.remaining", { duration: duration(progress.remaining) })}`
              : ""}
          </Typography>
        </Box>
      )}
      {stalled && (
        <Typography variant="caption" color="warning.main" sx={{ display: "block", mt: 0.5 }}>
          {t("twoD.reply.noProgress", { duration: duration(silence) })}
        </Typography>
      )}
      {thoughts && (
        <Typography
          component="div"
          sx={{ mt: 0.5, fontSize: 12.5, color: "text.secondary", whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
        >
          {thoughts}
        </Typography>
      )}
      <WebResults results={status.web_results} />
    </TwoDReply>
  );
}
