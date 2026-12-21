import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Alert,
  Button,
  Dialog,
  DialogActions,
  DialogContent,
  DialogTitle,
  TextField,
  Tooltip,
} from "@mui/material";
import { Braces, ListPlus } from "lucide-react";
import { useState } from "react";
import { api } from "../../../api/client";
import { showNotification } from "../../../state/notifications";
import { refreshStatus } from "../../../state/status";
import { LlmPrompt } from "../LlmPrompt";

export function ImageBatch({
  bolgeselOrnek,
  kompakt: compact = false,
}: {
  bolgeselOrnek?: object;
  kompakt?: boolean;
}) {
  const { t: translateUi } = useTranslation();
  const bolgesel = bolgeselOrnek !== undefined;
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  async function queue() {
    const json = text.trim().replace(/^```(?:json)?\s*([\s\S]*?)\s*```$/i, "$1");
    let payload: { isler?: unknown };
    try {
      payload = JSON.parse(json);
    } catch {
      setError("JSON okunamadı. Tırnakları, virgülleri ve parantezleri kontrol et.");
      return;
    }
    if (!Array.isArray(payload?.isler) || payload.isler.length === 0) {
      setError('JSON, en az bir iş içeren bir "isler" listesi taşımalı.');
      return;
    }

    setError("");
    setLoading(true);
    try {
      const result = await api<{ is: number; adet: number }>(
        bolgesel ? "/api/bolgesel_toplu" : "/api/duzenle_toplu",
        // Ham JSON, JavaScript'in güvenli tamsayı aralığını aşan seed'leri korur.
        new Blob([json], { type: "application/json" }),
      );
      setText("");
      setOpen(false);
      showNotification(catalogText("additional.t192b7ee12117", { v0: (result.is), v1: (result.adet) }));
      void refreshStatus();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <>
      {compact ? (
        <Tooltip title={translateUi("ui.pasteBatchJson")}>
          <Button size="small" variant="outlined" startIcon={<Braces size={15} />} onClick={() => setOpen(true)} aria-label={translateUi("ui.pasteBatchJson")} sx={{ minWidth: 0, px: 1, color: "text.secondary", borderColor: "divider", "& .MuiButton-startIcon": { color: "primary.main", mr: 0.5 } }}>JSON</Button>
        </Tooltip>
      ) : (
      <Button
        variant="outlined"
        startIcon={<ListPlus size={16} />}
        onClick={() => setOpen(true)}
        sx={{ alignSelf: "flex-start" }}
      >
        {translateUi("ui.pasteBatchJson")}
      </Button>
      )}
      <Dialog
        open={open}
        onClose={() => { if (!loading) setOpen(false); }}
        aria-labelledby="toplu-gorsel-baslik"
        fullWidth
        maxWidth="md"
      >
        <DialogTitle id="toplu-gorsel-baslik">
          {bolgesel ? translateUi("ui.batchMultipersonGeneration") : translateUi("ui.batchGeneration")}
        </DialogTitle>
        <DialogContent>
          <LlmPrompt instructions={translateUi(bolgesel ? "llmPrompt.regional" : "llmPrompt.batch")} title={translateUi(bolgesel ? "llmPrompt.regionalTitle" : "llmPrompt.batchTitle")}
            onApply={json => { setText(json); setError(""); }} />
          {bolgesel && (
            <Button
              size="small"
              disabled={loading || !!text.trim()}
              onClick={() => {
                setText(JSON.stringify({ isler: [bolgeselOrnek] }, null, 2));
                setError("");
              }}
            >
              {translateUi("ui.generateJsonFromCurrentSettings")}
            </Button>
          )}
          <TextField
            label={translateUi("ui.jobJson")}
            placeholder={
              bolgesel
                ? '{"isler": [{"sahne": "Two people by a window.", "bolgeler": [{"prompt": "Person on the left."}, {"prompt": "Person on the right."}]}]}'
                : '{"isler": [{"prompt": "A rainy street at night.", "boyut": "3:4", "adet": 1}]}'
            }
            value={text}
            onChange={(e) => {
              setText(e.target.value);
              setError("");
            }}
            multiline
            minRows={8}
            maxRows={16}
            fullWidth
            autoFocus
            disabled={loading}
            sx={{ mt: 1 }}
          />
          {error && <Alert severity="error" sx={{ mt: 1.5 }}>{error}</Alert>}
        </DialogContent>
        <DialogActions>
          <Button disabled={loading} onClick={() => setOpen(false)}>Kapat</Button>
          <Button variant="contained" loading={loading} disabled={!text.trim()} onClick={queue}>
            {translateUi("ui.addToQueue")}
          </Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
