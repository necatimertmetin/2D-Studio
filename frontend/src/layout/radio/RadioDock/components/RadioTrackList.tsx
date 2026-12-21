import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Popover, Typography } from "@mui/material";
import { Repeat, Repeat1, Shuffle } from "lucide-react";
import { useRadio, type RadioTrack } from "../../../../state/radio";
import { RadioTrackRow } from "./RadioTrackRow";

export function RadioTrackList({ open, anchor, onClose, tracks }: {
  open: boolean; anchor: HTMLButtonElement | null; onClose: () => void; tracks: RadioTrack[];
}) {
  const { t: translateUi } = useTranslation();
  const radio = useRadio();
  const repeatLabel = radio.repeat === "one" ? "Tek parça" : radio.repeat === "all" ? "Tüm liste" : "Kapalı";

  return (
    <Popover
      open={open}
      anchorEl={anchor}
      onClose={onClose}
      disableRestoreFocus
      disableScrollLock
      anchorOrigin={{ vertical: "top", horizontal: "right" }}
      transformOrigin={{ vertical: "bottom", horizontal: "right" }}
      slotProps={{
        root: { sx: { zIndex: 2000 } },
        paper: {
          sx: {
            mt: -0.75, border: "1px solid #9d7142", borderRadius: "12px",
            bgcolor: "#1a0b0e", color: "#f6e0be",
            backgroundImage: "linear-gradient(145deg, #35151b, #1a0b0e 65%)",
          },
        },
      }}
    >
      <Box sx={{ width: 316, maxWidth: "88vw", p: 1.5 }}>
        <Box sx={{ display: "flex", alignItems: "baseline", justifyContent: "space-between", mb: 1 }}>
          <Typography sx={{ fontFamily: "Georgia,serif", fontSize: 19, fontWeight: 600 }}>
            {translateUi("ui.trackList")}
          </Typography>
          <Typography variant="caption" sx={{ color: "#c5a17b" }}>{tracks.length}{' '}{translateUi("ui.tracks")}</Typography>
        </Box>
        <Box sx={{ display: "flex", gap: 0.75, mb: 1.25 }}>
          <Button size="small" onClick={radio.cycleRepeat}
            aria-label={catalogText("additional.t0017b76fc45f", { v0: (repeatLabel) })}
            startIcon={radio.repeat === "one" ? <Repeat1 size={16} /> : <Repeat size={16} />}
            sx={{ flex: 1, textTransform: "none", color: radio.repeat === "off" ? "#c5a17b" : "#ff9ca4",
              border: "1px solid #72454a", borderRadius: "8px" }}>
            {repeatLabel}
          </Button>
          <Button size="small" onClick={radio.toggleShuffle} aria-pressed={radio.shuffle}
            startIcon={<Shuffle size={16} />}
            sx={{ flex: 1, textTransform: "none", color: radio.shuffle ? "#ff9ca4" : "#c5a17b",
              border: "1px solid #72454a", borderRadius: "8px" }}>
            {translateUi("ui.shuffle")}
          </Button>
        </Box>
        <Box sx={{ maxHeight: "min(360px, 55vh)", overflowY: "auto", pr: 0.4 }}>
          {tracks.length ? tracks.map((track, index) => (
            <RadioTrackRow key={track.path} track={track} index={index}
              list={tracks} active={radio.queue[radio.index]?.path === track.path} playing={radio.playing} />
          )) : (
            <Typography variant="body2" sx={{ py: 2, color: "#c5a17b" }}>{translateUi("ui.noMusicFound")}</Typography>
          )}
        </Box>
      </Box>
    </Popover>
  );
}
