import { useTranslation } from "react-i18next";
import { Box } from "@mui/material";
import { useEffect, useMemo, useRef, useState } from "react";
import { useAudioGallery } from "../../../pages/media/AudioGallery";
import { useRadio } from "../../../state/radio";
import { RadioControls } from "./components/RadioControls";
import { RadioDisplay } from "./components/RadioDisplay";
import { RadioSeekBar } from "./components/RadioSeekBar";
import { RadioTrackList } from "./components/RadioTrackList";
import { RadioVolumePopover } from "./components/RadioVolumePopover";

export function RadioDock({ floating = false }: { floating?: boolean }) {
  const { t } = useTranslation();
  const { items } = useAudioGallery();
  const radio = useRadio();
  const track = radio.queue[radio.index];
  const [listOpen, setListOpen] = useState(false);
  const [volOpen, setVolOpen] = useState(false);
  const [showError, setShowError] = useState(false);
  const listBtnRef = useRef<HTMLButtonElement | null>(null);
  const volBtnRef = useRef<HTMLButtonElement | null>(null);
  const tracks = useMemo(() => items.filter(x => x.kind === "muzik"), [items]);

  useEffect(() => {
    useRadio.getState().prepare(tracks);
  }, [tracks]);

  useEffect(() => {
    if (!radio.error) {
      setShowError(false);
      return;
    }
    setShowError(true);
    const id = window.setTimeout(() => setShowError(false), 5000);
    return () => window.clearTimeout(id);
  }, [radio.error]);

  return (
    <>
      <Box
        className="theater-radio"
        sx={{
          position: floating ? "fixed" : "relative",
          ...(floating
            ? { right: 12, bottom: 70, width: 276, zIndex: 10 }
            : {}),
          flexShrink: 0,
          mx: floating ? 0 : 1.25,
          my: 1,
          p: 1.15,
          overflow: "hidden",
          isolation: "isolate",
          borderRadius: 0,
          bgcolor: floating ? "#190d12" : "transparent",
        }}
      >
        <Box sx={{ display: "flex", alignItems: "center", gap: "6px", color: "#d9b981", fontFamily: '"Milonga", Georgia, serif', fontSize: 12, letterSpacing: "1px" }}>
          {[false, true].map(right => <Box key={String(right)} component="svg" viewBox="0 0 100 18" aria-hidden="true" sx={{ flex: 1, minWidth: 0, height: 18, order: right ? 2 : 0, transform: right ? "scaleX(-1)" : "none" }}>
            <path d="M2 9H96 M96 9Q78 -5 72 4Q69 10 81 6 M96 9Q78 23 72 14Q69 8 81 12" fill="none" stroke="#b18b56" strokeWidth=".9" />
            <path d="M96 9L90 5L84 9L90 13Z" fill="#b18b56" />
          </Box>)}
          <Box component="span" sx={{ order: 1 }}>{t("shell.radio")}</Box>
        </Box>
        <RadioDisplay playing={radio.playing} showError={showError} trackName={track?.name} />
        <RadioSeekBar />
        <RadioControls listBtnRef={listBtnRef} volBtnRef={volBtnRef} listOpen={listOpen} volOpen={volOpen}
          toggleList={() => { setVolOpen(false); setListOpen(v => !v); }}
          toggleVolume={() => { setListOpen(false); setVolOpen(v => !v); }} />
      </Box>
      <RadioVolumePopover open={volOpen} anchor={volBtnRef.current} onClose={() => setVolOpen(false)} />
      <RadioTrackList open={listOpen} anchor={listBtnRef.current} onClose={() => setListOpen(false)} tracks={tracks} />
    </>
  );
}
