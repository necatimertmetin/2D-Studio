import { useTranslation } from "react-i18next";
import { Box, IconButton } from "@mui/material";
import { ListMusic, Pause, Play, SkipBack, SkipForward, Volume2, VolumeX } from "lucide-react";
import type { RefObject } from "react";
import { useRadio } from "../../../../state/radio";

export function RadioControls({ listBtnRef, volBtnRef, listOpen, volOpen, toggleList, toggleVolume }: {
  listBtnRef: RefObject<HTMLButtonElement | null>;
  volBtnRef: RefObject<HTMLButtonElement | null>;
  listOpen: boolean; volOpen: boolean; toggleList: () => void; toggleVolume: () => void;
}) {
  const { t: translateUi } = useTranslation();
  const radio = useRadio();
  const dial = { width: "30px !important", height: "30px !important", borderRadius: "50% !important", border: "1px solid #a6814e", background: "radial-gradient(circle at 35% 25%,#50212b,#1d0a11 75%)", boxShadow: "inset 0 0 0 2px #1b0b10, inset 0 0 0 3px #765333" };
  const vol = Math.min(1, Math.max(0, radio.volume));
  return (
        <Box
          sx={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            width: "100%",
            mt: 0.9,
            px: 0.25,
          }}
        >
          <IconButton
            ref={listBtnRef}
            type="button"
            size="small"
            aria-label={translateUi("ui.trackList")}
            aria-expanded={listOpen}
            onClick={toggleList}
            sx={{ ...dial, p: 0.7, color: listOpen ? "#ff6b78" : "#dfb686" }}
          >
            <ListMusic size={18} />
          </IconButton>
          <IconButton
            type="button"
            size="small"
            aria-label={translateUi("ui.previousTrack")}
            onClick={radio.previous}
            sx={{ ...dial, p: 0.7, color: "#ecc99d" }}
          >
            <SkipBack size={18} />
          </IconButton>
          <IconButton
            type="button"
            aria-label={radio.playing ? "Duraklat" : "Oynat"}
            onClick={radio.toggle}
            sx={{
              width: "46px !important",
              height: "46px !important",
              borderRadius: "50% !important",
              color: "#fff0da",
              position: "relative",
              border: "2px solid #c9a36b",
              "&::before": { content: '""', position: "absolute", inset: 3, border: "1px solid #a27a49", borderRadius: "50%", pointerEvents: "none" },
              "&:hover": { background: "radial-gradient(circle at 35% 25%,#8b3547,#42121e 75%)" },
              background: "radial-gradient(circle at 35% 25%,#70283a,#35101b 65%,#210a12)",
              boxShadow: "inset 0 0 0 3px #2a1017,inset 0 0 0 4px #a27a49,0 3px 8px #00000090",
            }}
          >
            {radio.playing ? (
              <Pause size={17} fill="currentColor" />
            ) : (
              <Play size={17} fill="currentColor" />
            )}
          </IconButton>
          <IconButton
            type="button"
            size="small"
            aria-label={translateUi("ui.nextTrack")}
            onClick={radio.next}
            sx={{ ...dial, p: 0.7, color: "#ecc99d" }}
          >
            <SkipForward size={18} />
          </IconButton>
          <IconButton
            type="button"
            size="small"
            ref={volBtnRef}
            aria-label={translateUi("ui.volume")}
            aria-expanded={volOpen}
            onClick={toggleVolume}
            sx={{
              ...dial, p: 0.7,
              color: volOpen || vol === 0 ? "#ff6b78" : "#dfb686",
            }}
          >
            {vol === 0 ? <VolumeX size={18} /> : <Volume2 size={18} />}
          </IconButton>
        </Box>
  );
}
