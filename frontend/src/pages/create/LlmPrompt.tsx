import { useTranslation } from "react-i18next";
import { Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { useCopy } from "../../lib/useCopy";

export function LlmPrompt({ instructions, title, initialRequest = "", onApply }: {
  instructions: string; title?: string; initialRequest?: string; onApply?: (response: string) => void;
}) {
  const { t: translateUi } = useTranslation();
  const [open, setOpen] = useState(false);
  const [request, setRequest] = useState(initialRequest);
  const [response, setResponse] = useState("");
  const { copied, copy } = useCopy(`${instructions}\n\n${translateUi("llmPrompt.requestLabel")}: ${request.trim() || translateUi("llmPrompt.requestPlaceholder")}`);
  return <>
    <Button size="small" variant="outlined" onClick={() => { setRequest(initialRequest); setResponse(""); setOpen(true); }}>Gemini / Claude</Button>
    <Dialog open={open} onClose={() => setOpen(false)} fullWidth maxWidth="sm">
      <DialogTitle>{title ?? translateUi("llmPrompt.title")}</DialogTitle>
      <DialogContent>
        <Typography variant="body2" sx={{ whiteSpace: "pre-wrap", mb: 2 }}>{instructions}</Typography>
        <TextField fullWidth multiline minRows={3} label={translateUi("ui.yourRequest")} value={request} onChange={e => setRequest(e.target.value)} />
        {onApply && <TextField fullWidth multiline minRows={3} label={translateUi("ui.pasteTheLlmResponse")} value={response} onChange={e => setResponse(e.target.value)} sx={{ mt: 2 }} />}
      </DialogContent>
      <DialogActions>
        <Button onClick={() => setOpen(false)}>{translateUi("shell.close")}</Button>
        <Button variant="contained" onClick={() => void copy()}>{copied ? translateUi("ui.copied") : translateUi("ui.copyPrompt")}</Button>
        {onApply && <Button disabled={!response.trim()} onClick={() => { onApply(response.trim()); setOpen(false); }}>{translateUi("llmPrompt.apply")}</Button>}
      </DialogActions>
    </Dialog>
  </>;
}
