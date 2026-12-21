import { translateUi as localizeReview } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { Stack } from "../../components/Stack";
import { ImageSlot } from "./ImageSlot";
import { VideoFramePicker } from "./image/VideoFramePicker";
import { KreaLoras } from "./KreaLoras";
import { PromptField } from "./PromptField";
import { LlmPrompt } from "./LlmPrompt";
import { isInstructionModel } from "./imageModels";
import type { ImageGeneration } from "./useImageGeneration";

export function CreativeWorkspace({ uretim: generation }: { uretim: ImageGeneration }) {
  const { t: translateUi } = useTranslation();
  const { degis: update, gorsel: image, ad: name, gorsel2: image2, ad2: name2, koy: set, liste: list, bekle: timeout, yukle: load, gorselli: hasImage, m, k2e, metin: text, baslat: start } = generation;
  return (
    <>
      <Box
        sx={{
          p: { xs: 1.5, sm: 2 },
          border: 1,
          borderColor: "divider",
          borderRadius: 1,
          bgcolor: "surface.s1",
        }}
      >
        <Stack
          direction="row"
          alignItems="center"
          justifyContent="space-between"
          gap={1}
          sx={{ mb: 1.5, pb: 1, borderBottom: 1, borderColor: "divider" }}
        >
          <Box>
            <Typography
              sx={{
                fontSize: 19,
                fontFamily: "Georgia, serif",
                fontWeight: 600,
                lineHeight: 1.1,
              }}
            >
              Prompt ve girdi
            </Typography>
          </Box>
        </Stack>
        <PromptField
          creative
          altAraclar={
            <Stack direction="row" gap={1} alignItems="center" flexWrap="wrap">
              <LlmPrompt instructions={translateUi("llmPrompt.image")} initialRequest={text} title={translateUi("llmPrompt.imageTitle")} onApply={p => update(x => { x.duzenle = p; })} />
            </Stack>
          }
          minRows={7}
          value={text}
          onValueChange={(value) =>
            update((x) => {
              x.duzenle = value;
            })
          }
          placeholder={
            !hasImage
              ? translateUi("ui.egAWomanInARedCoatWalks")
              : isInstructionModel(m)
                ? translateUi("ui.egHaveHerStretchOnHerSideOn")
                : translateUi("ui.egTwoMenArgueInASideStreet")
          }
          onKeyDown={(e) => {
            if (e.key === "Enter" && (e.ctrlKey || e.metaKey) && !timeout) {
              e.preventDefault();
              start();
            }
          }}
        />
              <Box sx={{ mt: 2, width: "100%", minWidth: 0 }}>
            <Stack
              direction={{
                xs: "column",
                md: k2e ? "row" : "column",
                lg: "column",
                xl: k2e ? "row" : "column",
              }}
              gap={1}
            >
              <Box sx={{ flex: 1, minWidth: 0 }}>
                <ImageSlot
                  title={k2e ? translateUi("ui.scenePerson1") : translateUi("output.image")}
                  compact
                  toolbar
                  extraAction={<VideoFramePicker />}
                  file={image}
                  fileName={name}
                  onChange={(f, a) => {
                    set(1, f, a);
                    if (!f) set(2, null);
                  }}
                  description={
                    k2e
                      ? localizeReview("reviewedUi.0559f8763ac2")
                      : undefined
                  }
                />
              </Box>
              {k2e && (
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <ImageSlot
                    title={translateUi("ui.person2Optional")}
                    file={image2}
                    fileName={name2}
                    onChange={(f, a) => set(2, f, a)}
                    description={
                      localizeReview("reviewedUi.b133cb2b4bbc")
                    }
                  />
                </Box>
              )}
            </Stack>
              </Box>
      </Box>
      {m !== "zimage" && list.length > 0 && (
        <KreaLoras creative liste={list} yenile={() => load(true)} />
      )}
    </>
  );
}
