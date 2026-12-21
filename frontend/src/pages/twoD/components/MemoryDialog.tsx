import { translateUi as translateCatalog } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Alert, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField } from "@mui/material";
import { useEffect, useState } from "react";
import { api } from "../../../api/client";

type Memory = { preferences: string; handoff: string; version: number };
const endpoint = "/api/twod/memory";

export function MemoryDialog({ onClose }: Readonly<{ onClose: () => void }>) {
  useTranslation();
  const [memory, setMemory] = useState<Memory | null>(null);
  const [saved, setSaved] = useState<Memory | null>(null);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const dirty = memory?.preferences !== saved?.preferences || memory?.handoff !== saved?.handoff;

  useEffect(() => {
    api<Memory>(endpoint).then((data) => {
      setMemory(data);
      setSaved(data);
    }).catch((err: Error) => setError(err.message));
  }, []);

  async function save() {
    setSaving(true);
    setError("");
    try {
      await api<Memory>(endpoint, memory);
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open fullWidth maxWidth="sm" onClose={dirty || saving ? undefined : onClose}>
      <DialogTitle>{translateCatalog("ui.2dsMemory")}</DialogTitle>
      <DialogContent dividers sx={{ display: "grid", gap: 2 }}>
        {error && <Alert severity="error">{error}</Alert>}
        {memory ? (
          <>
            <TextField
              label={translateCatalog("ui.savedPreferences")}
              multiline
              minRows={4}
              maxRows={10}
              value={memory.preferences}
              disabled={saving}
              onChange={(event) => setMemory({ ...memory, preferences: event.target.value })}
              helperText={translateCatalog("ui.2dSavesPreferencesItLearnsFromConversationsHere")}
            />
            <TextField
              label="Handoff notu"
              multiline
              minRows={4}
              maxRows={10}
              value={memory.handoff}
              disabled={saving}
              onChange={(event) => setMemory({ ...memory, handoff: event.target.value })}
              helperText={translateCatalog("ui.2dCanSummarizeOngoingWorkAfter12User")}
            />
          </>
        ) : !error && translateCatalog("ui.loadingMemory")}
      </DialogContent>
      <DialogActions sx={{ flexWrap: "wrap" }}>
        <Button onClick={onClose} disabled={saving}>{dirty ? translateCatalog("ui.cancel") : "Kapat"}</Button>
        <Button variant="contained" onClick={save} disabled={!memory || !dirty || saving}>Kaydet</Button>
      </DialogActions>
    </Dialog>
  );
}
