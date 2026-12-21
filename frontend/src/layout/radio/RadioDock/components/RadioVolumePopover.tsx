import { useTranslation } from "react-i18next";
import { Box, IconButton, Popover, Slider, Typography } from "@mui/material";
import { Volume2, VolumeX } from "lucide-react";
import { useRadio } from "../../../../state/radio";

const mono = { fontVariantNumeric: "tabular-nums" };

export function RadioVolumePopover({ open, anchor, onClose }: {
  open: boolean; anchor: HTMLButtonElement | null; onClose: () => void;
}) {
  const { t: translateUi } = useTranslation();
  const radio = useRadio();
  const vol = Math.min(1, Math.max(0, radio.volume));
  const volPct = Math.round(vol * 100);
  return (
      <Popover
        open={open}
        anchorEl={anchor}
        onClose={onClose}
        disableRestoreFocus
        disableScrollLock
        anchorOrigin={{ vertical: "top", horizontal: "center" }}
        transformOrigin={{ vertical: "bottom", horizontal: "center" }}
        slotProps={{
          root: { sx: { zIndex: 2000 } },
          paper: {
            sx: {
              overflow: "hidden",
              mt: -0.75,
              border: "1px solid #9d7142",
              bgcolor: "#1a0b0e",
              color: "#f6e0be",
            },
          },
        }}
      >
        <Box
          sx={{
            boxSizing: "border-box",
            overflow: "hidden",
            width: 170,
            px: 1.5,
            py: 1,
            display: "flex",
            alignItems: "center",
            gap: 1,
          }}
        >
          <IconButton
            type="button"
            size="small"
            aria-label={vol === 0 ? translateUi("ui.unmute") : "Sessize al"}
            onClick={() => radio.setVolume(vol === 0 ? 0.8 : 0)}
            sx={{ p: 0.25, color: "#d5ad7e" }}
          >
            {vol === 0 ? <VolumeX size={14} /> : <Volume2 size={14} />}
          </IconButton>
          <Slider
            size="small"
            min={0}
            max={1}
            step={0.01}
            value={vol}
            aria-label={translateUi("ui.volume")}
            onChange={(_, v) => typeof v === "number" && radio.setVolume(v)}
            sx={{ color: "#d93848", py: 0.5, minWidth: 0, flex: 1 }}
          />
          <Typography
            variant="caption"
            sx={{ minWidth: 32, textAlign: "right", ...mono }}
          >
            {volPct}%
          </Typography>
        </Box>
      </Popover>

  );
}
