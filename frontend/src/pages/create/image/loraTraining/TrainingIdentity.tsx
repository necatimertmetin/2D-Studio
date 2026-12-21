import { useTranslation } from "react-i18next";
import { MenuItem, TextField, Typography } from "@mui/material";
import { Stack } from "../../../../components/Stack";
import { useDraft } from "../../../../state/draft";

// LoRA adi, tetik kelime ve tur (taslakta saklanir)
export function TrainingIdentity({ tetik: trigger }: { tetik: string }) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  return (
    <>
      <Stack direction={{ xs: "column", sm: "row" }} gap={1.5}>
        <TextField
          size="small"
          label={translateUi("ui.loraName")}
          placeholder={translateUi("ui.egMrtk1")}
          value={(t.le_ad as string) || ""}
          slotProps={{ htmlInput: { maxLength: 32, autoComplete: "off" } }}
          onChange={(e) =>
            update((x) => {
              x.le_ad = e.target.value;
            })
          }
        />
        <TextField
          size="small"
          label="Tetik kelime"
          value={trigger}
          slotProps={{ htmlInput: { maxLength: 60, autoComplete: "off" } }}
          onChange={(e) =>
            update((x) => {
              x.le_tetik = e.target.value;
            })
          }
        />
        <TextField
          select
          size="small"
          label={translateUi("ui.type")}
          value={(t.le_tur as string) || "kisi"}
          onChange={(e) =>
            update((x) => {
              x.le_tur = e.target.value;
            })
          }
          sx={{ minWidth: 220 }}
        >
          <MenuItem value="kisi">{translateUi("ui.personLearnsTheFace")}</MenuItem>
          <MenuItem value="kavram">
            {translateUi("ui.conceptOrRuleEgAFullyCoveringHeadscarf")}
          </MenuItem>
          <MenuItem value="nesne">{translateUi("ui.objectEgAProductOrCar")}</MenuItem>
        </TextField>
      </Stack>
      <Typography variant="caption">
        {translateUi("ui.theTypeOnlyChangesHowQwenWritesCaptions")}
      </Typography>
    </>
  );
}
