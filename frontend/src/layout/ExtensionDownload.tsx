import { useTranslation } from "react-i18next";
import { Puzzle } from "lucide-react";
import { IconButton, Tooltip, Button, Dialog, DialogActions, DialogContent, DialogTitle, Typography } from "@mui/material";
import { useEffect, useState } from "react";

const dismissed = "2d-extension-dismissed";
const closed = "2d-extension-closed";
const openEvent = "2d-extension-open";

export function ExtensionDownloadLink({ onClick, iconOnly = false }: { onClick?: () => void; iconOnly?: boolean }) {
  const { t } = useTranslation();
  if (iconOnly) return (
    <Tooltip title={t("shell.extension")} placement="right">
      <IconButton aria-label={t("shell.extension")} onClick={() => {
        onClick?.();
        window.dispatchEvent(new Event(openEvent));
      }} sx={{ width: 42, height: 42, color: "#B59A70", borderRadius: "50%", "&:hover": { color: "#EFE4D2", bgcolor: "transparent" } }}>
        <Puzzle size={23} strokeWidth={1.5} />
      </IconButton>
    </Tooltip>
  );
  return (
    <Button size="small" variant="text" onClick={() => {
      onClick?.();
      window.dispatchEvent(new Event(openEvent));
    }} sx={{
      color: "#f2d5a0", fontSize: 11, textTransform: "none",
      textShadow: "0 0 5px #ff2e63, 0 0 12px #b50836",
      "&:hover": { color: "#fff0cb", textShadow: "0 0 7px #ff2e63, 0 0 16px #ff174f" },
    }}>
      {t("shell.extension")}
    </Button>
  );
}

export function ExtensionDownload() {
  const { t } = useTranslation();
  const [open, setOpen] = useState(() => !localStorage.getItem(dismissed) && !sessionStorage.getItem(closed));
  useEffect(() => {
    const show = () => setOpen(true);
    window.addEventListener(openEvent, show);
    return () => window.removeEventListener(openEvent, show);
  }, []);
  const close = () => {
    sessionStorage.setItem(closed, "1");
    setOpen(false);
  };
  return (
    <Dialog open={open} onClose={close} maxWidth="xs" fullWidth
      slotProps={{ paper: { sx: { bgcolor: "#211217", color: "#f5f0e6", border: "1px solid #5c4031", borderRadius: 2 } } }}>
      <DialogTitle sx={{ display: "flex", alignItems: "center", gap: 1.5, fontFamily: "Georgia, serif" }}>
        <img src="/images/icon.webp" alt="" width={42} height={42} style={{ borderRadius: 8 }} />
        {t("shell.extension")}
      </DialogTitle>
      <DialogContent>
        <Typography variant="body2" sx={{ color: "#cdbdb5" }}>
          {t("shell.extensionDescription")}
        </Typography>
        <Typography variant="caption" sx={{ display: "block", mt: 1.5, color: "#b9afb0" }}>
          {t("shell.extensionInstall")}
        </Typography>
      </DialogContent>
      <DialogActions sx={{ flexWrap: "wrap", px: 2, pb: 2 }}>
        <Button size="small" onClick={() => { localStorage.setItem(dismissed, "1"); close(); }}>{t("shell.dontShowAgain")}</Button>
        <Button size="small" onClick={close}>{t("shell.close")}</Button>
        <Button component="a" href="/downloads/2D-chrome.zip" download onClick={close}
          variant="contained" sx={{ bgcolor: "#ff2e63", color: "white", "&:hover": { bgcolor: "#d91d50" } }}>
          {t("shell.download")}
        </Button>
      </DialogActions>
    </Dialog>
  );
}
