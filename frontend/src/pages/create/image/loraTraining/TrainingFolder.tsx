import { translateUi as catalogText } from "../../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, TextField, Typography } from "@mui/material";
import { useState } from "react";
import { api } from "../../../../api/client";
import { Label } from "../../../../components/ui";
import { Stack } from "../../../../components/Stack";
import { showNotification } from "../../../../state/notifications";
import { useDraft } from "../../../../state/draft";
import { trainingDescription, normalizeFolderPath } from "./model";

// Fotograf klasoru: yol yazma, PC'de klasor secme penceresi, fotolari getirme
export function TrainingFolder({ getir: fetch }: { getir: () => void }) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [selectPc, setSelectPc] = useState(false);

  const pcSelect = async () => {
    setSelectPc(true);
    try {
      const j = await api<{ yol?: string }>("/api/lora_egitim/klasor_sec", {
        yol: normalizeFolderPath((t.le_yol as string) || ""),
      });
      if (j.yol) {
        update((x) => {
          x.le_yol = j.yol;
        });
        fetch();
      }
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setSelectPc(false);
  };

  return (
    <>
      <Box>
        <Label>{translateUi("ui.photoFolderFullPathOnThePc")}</Label>
        <Stack direction="row" gap={1}>
          <TextField
            size="small"
            fullWidth
            placeholder={translateUi("ui.fullFolderPath")}
            value={(t.le_yol as string) || ""}
            slotProps={{ htmlInput: { autoComplete: "off" } }}
            onChange={(e) =>
              update((x) => {
                x.le_yol = e.target.value;
              })
            }
            onBlur={(e) =>
              update((x) => {
                x.le_yol = normalizeFolderPath(e.target.value);
              })
            }
            onPaste={() =>
              setTimeout(() =>
                update((x) => {
                  x.le_yol = normalizeFolderPath((x.le_yol as string) || "");
                }),
              )
            }
            onKeyDown={(e) => {
              if (e.key === "Enter") fetch();
            }}
          />
          <Button
            size="small"
            variant="ghost"
            disabled={selectPc}
            sx={{ flexShrink: 0 }}
            title={translateUi("ui.opensTheWindowsFolderPickerOnTheHost")}
            onClick={pcSelect}
          >
            {selectPc ? catalogText("additional.078ed5aadecb") : catalogText("additional.e3d8f66426fa")}
          </Button>
          <Button
            size="small"
            variant="outlined"
            sx={{ flexShrink: 0 }}
            onClick={fetch}
          >
            {translateUi("ui.loadPhotos")}
          </Button>
        </Stack>
      </Box>
      <Typography variant="caption" component="div">
        <b>{translateUi("ui.howManyPhotos")}</b>{' '}{translateUi("ui.use510PhotosForAQuickTestOr")}
        <br />
        <b>Ayarlar sabit:</b> {trainingDescription()}{translateUi("ui.trainingTakesAbout25HoursTheWatchdogStops")}
      </Typography>
    </>
  );
}
