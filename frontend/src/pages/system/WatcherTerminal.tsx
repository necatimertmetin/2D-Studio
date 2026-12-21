import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { useStudioStatus } from "../../state/status";

const colors: Record<string, string> = {
  Cyan: "#67e8f9",
  Green: "#86efac",
  Red: "#fca5a5",
  Yellow: "#fde047",
  White: "#f5f5f5",
  Gray: "#d1d5db",
  DarkGray: "#a1a1aa",
  DarkYellow: "#fbbf24",
};

export function WatcherTerminal() {
  const { t: translateUi } = useTranslation();
  const terminal = useStudioStatus((s) => s.baglanti ? s.d?.bekci?.terminal : undefined);
  return (
    <Box role="region" aria-label={translateUi("ui.liveWatchdogTerminal")} sx={{ mx: 2, mb: 2, p: 1.5, maxHeight: 420, bgcolor: "#111113", border: "1px solid #303036", overflow: "auto" }}>
      {terminal?.length ? terminal.map((line, index) => (
        <Box key={index} sx={{ fontFamily: "monospace", fontSize: 12, lineHeight: 1.6,
          whiteSpace: "pre-wrap", overflowWrap: "anywhere", color: colors[line.renk] ?? "#d1d5db", minHeight: "1.6em" }}>
          {line.metin}
        </Box>
      )) : (
        <Typography variant="body2" sx={{ color: "#a1a1aa" }}>
          {translateUi("ui.waitingForLiveWatchdogOutput")}
        </Typography>
      )}
    </Box>
  );
}
