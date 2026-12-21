import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Button, Dialog, DialogContent, DialogTitle } from "@mui/material";
import { Film } from "lucide-react";
import { useEffect, useState } from "react";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { drawVideoFrame, useInputs } from "../inputs";
import { VideoSlot } from "../video/VideoSlot";
import { FramePicker } from "./FramePicker";

export function VideoFramePicker() {
  const { t: translateUi } = useTranslation();
  const { video1, videoKoy: videoSet, koy: set } = useInputs();
  const [open, setOpen] = useState(false);
  const [timeout, setWait] = useState(false);
  const [url, setUrl] = useState<string>();

  useEffect(() => {
    if (!open || !video1) return setUrl(undefined);
    const u = URL.createObjectURL(video1);
    setUrl(u);
    return () => URL.revokeObjectURL(u);
  }, [open, video1]);

  async function kareyiKullan(video: HTMLVideoElement) {
    if (video.readyState < 2 || video.seeking)
      return showNotification(catalogText("additional.afade07c020f"), true);
    video.pause();
    const an = video.currentTime;
    setWait(true);
    try {
      const frame = await drawVideoFrame(video);
      if (!frame.size) throw new Error("Kare alınamadı.");
      set(1, frame, `Kare · ${an.toFixed(1)} sn`);
      setOpen(false);
    } catch {
      showNotification(catalogText("additional.1f6eced2185c"), true);
    } finally {
      setWait(false);
    }
  }

  return (
    <>
      <Button
        size="small"
        variant="ghost"
        startIcon={<Film size={14} />}
        onClick={() => setOpen(true)}
      >
        {translateUi("ui.selectAVideoFrame")}
      </Button>
      <Dialog
        open={open}
        onClose={() => { if (!timeout) setOpen(false); }}
        fullWidth
        maxWidth="md"
        aria-labelledby="videodan-kare-baslik"
      >
        <DialogTitle id="videodan-kare-baslik">{translateUi("ui.selectAVideoFrame")}</DialogTitle>
        <DialogContent>
          <Stack gap={2}>
            <VideoSlot
              baslik="Kaynak video"
              dosya={video1}
              ayarla={videoSet}
              onizleme={false}
            />
            {url && (
              <FramePicker
                key={url}
                url={url}
                eylem={(v) => (
                  <Button
                    variant="contained"
                    disabled={timeout}
                    onClick={() => kareyiKullan(v)}
                  >
                    Bu kareyi kullan
                  </Button>
                )}
              />
            )}
            <Button
              size="small"
              variant="ghost"
              disabled={timeout}
              onClick={() => setOpen(false)}
              sx={{ alignSelf: "flex-start" }}
            >
              {translateUi("ui.cancel")}
            </Button>
          </Stack>
        </DialogContent>
      </Dialog>
    </>
  );
}
