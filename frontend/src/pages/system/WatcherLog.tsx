import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
// Bekçi kayıtları: en yeni üstte; sınır aşımı ve kapatmalar kırmızı, bildirimler sarı
import { Box, Typography } from "@mui/material";
import { useEffect } from "react";
import { Label } from "../../components/ui";
import { keyByContent } from "../../lib/keys";
import { requestStatusData, useStudioStatus } from "../../state/status";

const LINE_COLORS = {
  bad: "error.main",
  warning: "warning.main",
  normal: "text.secondary",
};

function lineTone(text: string): keyof typeof LINE_COLORS {
  if (/LIMIT|kapatildi|hata|kapandi/i.test(text)) return "bad";
  if (text.includes("bildirim")) return "warning";
  return "normal";
}

// "21:32:59 bekci basladi" → saat ve metin
function splitLine(line: string) {
  const space = line.indexOf(" ");
  if (space < 0) return { time: "", text: line };
  return { time: line.slice(0, space), text: line.slice(space + 1) };
}

export function WatcherLog() {
  const { t: translateUi } = useTranslation();
  // Bu sayfa açıkken kayıtlar da yoklanır
  useEffect(() => requestStatusData("log"), []);
  const lines = useStudioStatus((s) => s.log);

  const newestFirst = keyByContent([...lines].reverse(), (line) => line);

  return (
    <Box sx={{ px: 2.5, py: 2, minWidth: 0 }}>
      <Label>{translateUi("ui.watchdogLogs")}{' '}{newestFirst.length} {catalogText("additional.3b5908944835")}</Label>
      <Box sx={{ height: 220, overflow: "auto", bgcolor: "background.default", border: 1, borderColor: "divider", p: 1.25, fontFamily: "monospace" }}>
        {newestFirst.length === 0 && (
          <Typography variant="body2" color="text.secondary" sx={{ py: 1 }}>
            {translateUi("ui.noRecords")}
          </Typography>
        )}

        {newestFirst.map(
          ({ item, key }) => {
            const { time, text } = splitLine(item);
            return (
              <Box
                key={key}
                sx={{
                  display: "flex",
                  gap: 1.5,
                  py: 0.45,
                  fontSize: 13,
                  color: LINE_COLORS[lineTone(text)],
                  overflowWrap: "anywhere",
                }}
              >
                <Typography
                  variant="mono"
                  sx={{ fontSize: 12, color: "text.disabled", flexShrink: 0 }}
                >
                  {time}
                </Typography>
                <span>{text}</span>
              </Box>
            );
          },
        )}
      </Box>
    </Box>
  );
}
