import { useTranslation } from "react-i18next";
// İş hatası uyarıları; hatayla duran iş "Yeniden dene" ile sıraya geri konur
import { Box, Button, Typography, IconButton } from "@mui/material";
import { ChevronDown, RotateCcw } from "lucide-react";
import { useEffect, useState } from "react";
import { retryJob } from "../../api/endpoints";
import { Dot, Label } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { keyByContent } from "../../lib/keys";
import { showNotification } from "../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";
import type { Warning } from "./types";

// İş hatası uyarıları. Kayıt eski arayüzle ortak: localStorage "zincir_uyarilar"
// (yazan: state/durum.ts isBitti). Sistem açılınca hepsi görülmüş sayılır.
// İş hatası uyarıları. Kayıt eski arayüzle ortak: localStorage "zincir_uyarilar"
// (yazan: state/durum.ts isBitti). Sistem açılınca hepsi görülmüş sayılır.

const STORAGE_KEY = "zincir_uyarilar";

function readWarnings(): Warning[] {
  try {
    const saved = JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
    return Array.isArray(saved) ? saved : [];
  } catch {
    // Bozuk ya da kapalı depolama: uyarı yok say
    return [];
  }
}

function saveWarnings(warnings: Warning[]) {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(warnings));
  } catch {
    // Depolama kapalıysa yalnız bu oturumda kalır
  }
}

function useWarnings() {
  const [warnings, setWarnings] = useState(readWarnings);
  // Yoklama her geldiğinde yeniden oku: iş hatası yeni uyarı yazmış olabilir
  const lastPoll = useStudioStatus((s) => s.an);

  useEffect(() => {
    const current = readWarnings();
    setWarnings(current);

    // Sayfa açıkken gelen uyarılar görülmüş sayılır
    if (current.some((warning) => warning.yeni)) {
      saveWarnings(current.map((warning) => ({ ...warning, yeni: false })));
    }
  }, [lastPoll]);

  const update = (next: Warning[]) => {
    saveWarnings(next);
    setWarnings(next);
  };

  const remove = (target: Warning) => {
    update(warnings.filter((warning) => warning !== target));
  };

  const clear = () => update([]);

  return { warnings, remove, clear };
}

// İş hatası uyarıları; hatayla duran iş "Yeniden dene" ile sıraya geri konur

function WarningCard({
  warning,
  onRetried,
}: Readonly<{ warning: Warning; onRetried: () => void }>) {
  const { t: translateUi } = useTranslation();
  const [retrying, setRetrying] = useState(false);
  const [expanded, setExpanded] = useState(false);

  const retry = async () => {
    if (warning.sira == null) return;
    setRetrying(true);
    try {
      await retryJob(warning.sira);
      onRetried();
      showNotification(queueStatusMessage(useStudioStatus.getState().d, "Yeniden sıraya eklendi."));
      refreshStatus();
    } catch (error) {
      showNotification((error as Error).message, true);
      setRetrying(false);
    }
  };

  return (
    <Box sx={{ py: 0.75, borderBottom: 1, borderColor: "divider", minWidth: 0 }}>
      <Stack direction="row" gap={1} alignItems="center">
        <Dot ton="kotu" />
        <Typography variant="mono" sx={{ fontSize: 11, flexShrink: 0 }}>{warning.saat}</Typography>
        <Typography variant="body2" noWrap sx={{ flex: 1, minWidth: 0 }}>{warning.metin}</Typography>
        {warning.sira != null && <IconButton size="small" title="Yeniden dene" aria-label="Yeniden dene" disabled={retrying} onClick={retry}><RotateCcw size={15}/></IconButton>}
        <IconButton size="small" aria-label={translateUi("ui.errorDetails")} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}><ChevronDown size={16} style={{ transform: expanded ? "rotate(180deg)" : undefined }}/></IconButton>
      </Stack>
      {expanded && <Typography variant="body2" sx={{ p: 1, overflowWrap: "anywhere", color: "text.secondary" }}>{warning.metin}</Typography>}
    </Box>
  );
}

export function Warnings() {
  const { t: translateUi } = useTranslation();
  const { warnings, remove, clear } = useWarnings();
  if (warnings.length === 0) return <Box sx={{ p: 2 }}><Label>{translateUi("system.events")}</Label><Typography variant="body2" color="text.secondary">{translateUi("ui.noWarnings")}</Typography></Box>;

  const keyed = keyByContent(warnings, (w) => `${w.saat} ${w.metin}`);

  return (
    <Box sx={{ p: 1.5, minWidth: 0 }}>
      <Label
        sx={{ mb: 0 }}
        action={
          <Button size="small" variant="ghost" onClick={clear}>
            Temizle
          </Button>
        }
      >
        {translateUi("ui.systemEvents")}{' '}{warnings.length}
      </Label>
      <Box sx={{ maxHeight: 300, overflow: "auto" }}>
      {keyed.map(({ item, key }) => (
        <WarningCard key={key} warning={item} onRetried={() => remove(item)} />
      ))}
      </Box>
    </Box>
  );
}
