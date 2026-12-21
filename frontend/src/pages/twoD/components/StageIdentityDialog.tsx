import { useTranslation } from "react-i18next";
import { Alert, Box, Button, Dialog, DialogActions, DialogContent, DialogTitle, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { api } from "../../../api/client";

export type StageIdentity = { address_name?: string | null; version: number };
const endpoint = "/api/twod/memory";
export const getStageIdentity = () => api<StageIdentity>(endpoint);

export function StageIdentityDialog({ initial, onClose }: Readonly<{ initial: StageIdentity; onClose: () => void }>) {
  const { t: translateUi } = useTranslation();
  const [name, setName] = useState(initial.address_name ?? "");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const first = initial.address_name == null;

  async function save(value: string) {
    setSaving(true);
    setError("");
    try {
      const latest = await getStageIdentity();
      await api<StageIdentity>(endpoint, { version: latest.version, address_name: value.trim() });
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  }

  return (
    <Dialog open fullWidth maxWidth="xs" onClose={saving ? undefined : onClose}
      slotProps={{ paper: { sx: {
        position: "relative", overflow: "visible", borderRadius: 0, border: "1px solid #806442",
        background: "radial-gradient(ellipse at top, #421421 0%, #190c12 65%, #10090d 100%)",
        color: "#efe4d2", boxShadow: "0 18px 70px #000b", px: 2, py: 2,
      } } }}>
      <Box aria-hidden sx={{ position: "absolute", inset: 6, border: "1px solid #b59a7040", pointerEvents: "none" }} />
      {["top-left", "top-right", "bottom-left", "bottom-right"].map(corner => (
        <Box key={corner} aria-hidden sx={{ position: "absolute", width: 32, height: 32,
          [corner.startsWith("top") ? "top" : "bottom"]: -3,
          [corner.endsWith("left") ? "left" : "right"]: -3,
          transform: `rotate(${({"top-left":0,"top-right":90,"bottom-right":180,"bottom-left":270} as Record<string, number>)[corner]}deg)`,
          pointerEvents: "none" }}>
          <svg viewBox="0 0 32 32" width="32" height="32" fill="none">
            <path d="M2 30V2H30M6 22V6H22M2 15Q15 15 15 2M6 12Q18 18 12 6" stroke="#b59a70" strokeWidth="1.2"/>
            <path d="M2 2L7 0L12 7L7 12L0 7Z" fill="#74172e" stroke="#d2b480"/>
          </svg>
        </Box>
      ))}
      <DialogTitle sx={{ textAlign: "center", fontFamily: "Milonga, serif", color: "#efe4d2", fontSize: 26, pt: 1, pb: 2 }}>
        {first ? translateUi("ui.theCurtainIsUp") : translateUi("ui.yourStageIdentity")}
      </DialogTitle>
      <DialogContent sx={{ display: "grid", gap: 2, textAlign: "center" }}>
        <Typography sx={{ color: "#d6c5b3", fontSize: 14, lineHeight: 1.85 }}>
          {translateUi("ui.iDontKnowWhatWonderfulDisastersWellMake")}
        </Typography>
        {error && <Alert severity="error">{error}</Alert>}
        <TextField autoFocus fullWidth variant="outlined" placeholder={translateUi("ui.yourNameOrStageName")} aria-label={translateUi("ui.yourNameOrStageName2")}
          sx={{ mt: 1, "& input": { textAlign: "center", color: "#efe4d2", fontFamily: "Milonga, serif", fontSize: 19 }, "& .MuiOutlinedInput-root": { borderRadius: 0, bgcolor: "#10090d", "& fieldset": { borderColor: "#806442" }, "&:hover fieldset": { borderColor: "#b59a70" }, "&.Mui-focused fieldset": { borderColor: "#d2b480" } } }}
          value={name} onChange={event => setName(event.target.value)}
          slotProps={{ htmlInput: { maxLength: 80 } }} disabled={saving}
          onKeyDown={event => { if (event.key === "Enter" && name.trim() && !saving) void save(name); }} />
      </DialogContent>
      <DialogActions sx={{ justifyContent: "center", flexDirection: "column-reverse", gap: 1, pb: 2, pt: 2, "& > :not(style) ~ :not(style)": { ml: 0 } }}>
        <Button sx={{ color: "#b59a70", fontSize: 12, textTransform: "none" }} disabled={saving} onClick={() => void save("")}>{first ? translateUi("ui.illStayMysteriousForNow") : translateUi("ui.removeName")}</Button>
        <Button variant="contained" sx={{ color: "#efe4d2", bgcolor: "#74172e", fontFamily: "Milonga, serif", fontSize: 18, px: 4, py: 1, minWidth: 180, borderRadius: 0, border: "1px solid #b59a70", boxShadow: "none", "&:hover": { bgcolor: "#92213b", boxShadow: "none" }, "&.Mui-disabled": { bgcolor: "#351720", color: "#b59a7080", borderColor: "#80644280" } }} disabled={saving || !name.trim()} onClick={() => void save(name)}>{first ? translateUi("ui.letsMeet") : "Kaydet"}</Button>
      </DialogActions>
    </Dialog>
  );
}
