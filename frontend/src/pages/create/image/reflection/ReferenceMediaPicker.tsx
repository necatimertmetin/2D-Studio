import { useTranslation } from "react-i18next";
import { Button } from "@mui/material";
import { Panel } from "../../components/ProductionPanel";
import { FramePicker } from "../FramePicker";
import { usePhotoReferences } from "./model";

// Eklenen video/GIF icin kare secici; siradaki videoya gecer ya da sunucuda acar
export function ReferenceMediaPicker({
  kareEkle: frameAdd,
  videoAc: videoOpen,
}: {
  kareEkle: (v: HTMLVideoElement) => void;
  videoAc: (f?: File, sunucuda?: boolean) => void;
}) {
  const { t: translateUi } = useTranslation();
  const { secici: picker, sira: queue } = usePhotoReferences();
  if (!picker) return null;
  return (
    <Panel sx={{ p: 2 }}>
      <FramePicker
        key={picker.url || picker.id}
        url={picker.url || `/api/v1/videos/reference/video?id=${picker.id}`}
        sure={picker.sure}
        fps={picker.fps}
        uzakKare={
          picker.url
            ? undefined
            : (an) => `/api/v1/videos/reference/frame?id=${picker.id}&t=${an.toFixed(3)}`
        }
        eylem={(v) => (
          <>
            <Button
              size="small"
              variant="contained"
              onClick={() => frameAdd(v)}
            >
              Bu kareyi ekle
            </Button>
            <Button
              size="small"
              variant="ghost"
              onClick={() => {
                v.pause();
                videoOpen();
              }}
            >
              {queue.length ? "Sonraki video" : "Kapat"}
            </Button>
            {picker.url && (
              <Button
                size="small"
                variant="ghost"
                title={translateUi("ui.ifPlaybackFailsUploadTheVideoAndExtract")}
                onClick={() => {
                  v.pause();
                  videoOpen(picker.dosya, true);
                }}
              >
                {translateUi("ui.openOnTheServerIfTheVideoFails")}
              </Button>
            )}
          </>
        )}
      />
    </Panel>
  );
}
