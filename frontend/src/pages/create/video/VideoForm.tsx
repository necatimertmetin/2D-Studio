import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { Film } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { Stack } from "../../../components/Stack";
import { Segmented } from "../../../components/ui";
import { Panel } from "../components/ProductionPanel";
import { useDraft } from "../../../state/draft";
import { useInputs } from "../inputs";
import { ImageSlot } from "../ImageSlot";
import { captureOpeningFrame, VIDEO_MODES, getVideoMode } from "./shared";
import { H3ReferenceImages } from "./H3ReferenceImages";
import { VideoSettings } from "./VideoSettings";
import { VideoEditor } from "./VideoEditor";
import { VideoSlot } from "./VideoSlot";

export function VideoForm() {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [eylemYeri, setEylemYeri] = useState<HTMLDivElement | null>(null);
  const videoInput = useRef<HTMLInputElement>(null);
  const { gorsel: image, ad: name, koy: set, video1, videoKoy: videoSet } = useInputs();
  useEffect(() => {
    const p = (e: ClipboardEvent) => {
      const f = [...(e.clipboardData?.files ?? [])].find((f) =>
        f.type.startsWith("image/"),
      );
      if (f) {
        set(1, f, f.name);
        update((x) => {
          x.bas = "gorsel";
        });
      }
    };
    addEventListener("paste", p);
    return () => removeEventListener("paste", p);
  }, [set, update]);
  const start = captureOpeningFrame(t, { gorsel: image, video1 });

  const videoAdd = (file: File) => {
    videoSet(file);
    update((x) => {
      x.bas = "video";
    });
  };

  return (
    <Box
      sx={{
        display: "grid",
        gap: { xs: 2, lg: 3 },
        alignItems: "start",
        gridTemplateColumns: {
          xs: "minmax(0, 1fr)",
          lg: "minmax(0, 1fr) minmax(280px, 32%)",
        },
        gridTemplateAreas: {
          xs: '"kaynak" "prompt" "ayar"',
          lg: '"kaynak ayar" "prompt ayar"',
        },
        gridTemplateRows: { lg: "auto 1fr" },
      }}
    >
      <Panel
        sx={{ gridArea: "kaynak", p: { xs: 2, sm: 2.5 } }}
        onDragOver={(e) => {
          if (e.dataTransfer.types.includes("Files")) e.preventDefault();
        }}
        onDropCapture={(e) => {
          const file = e.dataTransfer.files[0];
          if (start === "video" && file?.type.startsWith("image/")) {
            e.preventDefault();
            e.stopPropagation();
            set(1, file, file.name);
            update((x) => {
              x.bas = "gorsel";
            });
            return;
          }
          if (!file?.type.startsWith("video/")) return;
          e.preventDefault();
          e.stopPropagation();
          videoAdd(file);
        }}
      >
        <Stack gap={1.5}>
          <Typography variant="mono" color="primary.main" sx={{ fontSize: 11, letterSpacing: ".12em" }}>01 / KAYNAK</Typography>
          <Typography variant="h4">{translateUi("ui.start2")}</Typography>
          {start === "video" ? (
            <>
              <VideoSlot
                baslik="Kaynak video"
                dosya={video1}
                ayarla={videoAdd}
                kaldir={() => videoSet(null)}
              />
              <Segmented
                value={getVideoMode(t)}
                onChange={(vmod) =>
                  update((x) => {
                    x.vmod = vmod;
                  })
                }
                options={VIDEO_MODES.map(([v, ad]) => ({ v, ad }))}
              />
            </>
          ) : (
            <>
              {start === "metin" && (
                <Typography variant="body2" color="text.secondary">
                  {translateUi("ui.withoutASourceKreaGeneratesTheFirstFrame")}
                </Typography>
              )}
              <ImageSlot
                title={translateUi("ui.startingFrame")}
                compact
                file={image}
                fileName={name}
                onChange={(file, ad) => {
                  set(1, file, ad);
                  update((x) => {
                    x.bas = file ? "gorsel" : "metin";
                  });
                }}
                extraAction={
                  <Button
                    size="small"
                    variant="ghost"
                    startIcon={<Film size={14} />}
                    onClick={() => videoInput.current?.click()}
                  >
                    Video ekle
                  </Button>
                }
              />
            </>
          )}
          {start === "gorsel" && image && t.model === "h3" && (
            <H3ReferenceImages cokParcali={t.parca_sayisi > 1} />
          )}
          <input
            ref={videoInput}
            type="file"
            accept="video/*,image/gif"
            hidden
            onChange={(e) => {
              const file = e.currentTarget.files?.[0];
              if (file) videoAdd(file);
              e.currentTarget.value = "";
            }}
          />
        </Stack>
      </Panel>
      <Box sx={{ gridArea: "prompt", minWidth: 0 }}>
        <VideoEditor eylemYeri={eylemYeri} />
      </Box>
      <Box
        sx={{ gridArea: "ayar", position: { lg: "sticky" }, top: { lg: 16 } }}
      >
        <VideoSettings
          ciktiOrani={
            start === "metin"
              ? t.oran || "16:9"
              : catalogText("additional.788b8035626a")
          }
        />
        <Box ref={setEylemYeri} />
      </Box>
    </Box>
  );
}
