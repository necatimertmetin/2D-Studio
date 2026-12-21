import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { api } from "../../api/client";
import { removeQueuedJob } from "../../api/endpoints";
import { runWithNotification, confirmAction } from "../../state/notifications";

export function RecoveryChoice({ id, reason, yenile: refresh }: { id: number; reason: string; yenile: () => void }) {
  useTranslation();
  async function choose(action: "kurtarma_devam" | "kurtarma_yeniden" | "sil") {
    if (action === "kurtarma_yeniden" && !(await confirmAction(catalogText("additional.b1c2d1a268ec"), translateCatalog("ui.regenerate"), true))) return;
    if (action === "sil" && !(await confirmAction(catalogText("additional.a9222730c2c6"), translateCatalog("ui.cancel4"), true))) return;
    await runWithNotification(() => action === "sil" ? removeQueuedJob(id) : api("/api/sira", { id, islem: action }));
    refresh();
  }
  return (
    <Box sx={{ p: 1.5, borderTop: 1, borderColor: "divider" }}>
      <Typography variant="body2" color="warning.main">Kurtarma incelemesi</Typography>
      <Typography variant="caption" component="div">{reason}</Typography>
      <Box sx={{ display: "flex", flexWrap: "wrap", gap: 1, mt: 1 }}>
        <Button size="small" onClick={() => void choose("kurtarma_devam")}>Devam et</Button>
        <Button size="small" onClick={() => void choose("kurtarma_yeniden")}>{translateCatalog("ui.regenerate")}</Button>
        <Button size="small" onClick={() => void choose("sil")}>{translateCatalog("ui.cancel2")}</Button>
      </Box>
    </Box>
  );
}
