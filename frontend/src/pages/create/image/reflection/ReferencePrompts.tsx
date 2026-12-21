import { useTranslation } from "react-i18next";
import { Box, Button, IconButton, TextField, Typography } from "@mui/material";
import { X } from "lucide-react";
import { Label } from "../../../../components/ui";
import { Stack } from "../../../../components/Stack";
import { useDraft } from "../../../../state/draft";
import type { Result } from "./model";

// Yazilan prompt(lar): birlestir modunda tek kutu, ayri modda foto basina satir; Uret / Forma koy
export function ReferencePrompts({
  birlestir,
  sonuclar,
  acik: open,
  loraAdi: loraName,
  uretiyor,
  listeKaydet: listSave,
  uret: generation,
  formaKoy: formaSet,
}: {
  birlestir: boolean;
  sonuclar: Result[];
  acik: boolean;
  loraAdi: string;
  uretiyor: boolean;
  listeKaydet: (l: Result[]) => void;
  uret: () => void;
  formaKoy: () => void;
}) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const en = (t.foto_en as string) || "";
  if (birlestir ? !en.trim() : !sonuclar.length) return null;
  const n = sonuclar.filter((s) => s.en?.trim()).length;

  return (
    <Box>
      <Label>{translateUi("ui.promptEditable")}</Label>
      {birlestir ? (
        <TextField
          multiline
          minRows={5}
          fullWidth
          value={en}
          onChange={(e) =>
            update((x) => {
              x.foto_en = e.target.value;
            })
          }
        />
      ) : (
        <Stack gap={1}>
          {sonuclar.map((s, i) => (
            <Stack key={i} direction="row" gap={1} alignItems="flex-start">
              {s.url ? (
                <Box
                  component="img"
                  src={s.url}
                  alt=""
                  sx={{
                    width: 56,
                    height: 74,
                    objectFit: "cover",
                    borderRadius: 0.5,
                    flexShrink: 0,
                    filter: open ? "none" : "blur(10px)",
                  }}
                />
              ) : (
                <Typography variant="mono" sx={{ width: 24, flexShrink: 0 }}>
                  {i + 1}
                </Typography>
              )}
              {s.hata ? (
                <Typography variant="body2" color="error" sx={{ flex: 1 }}>
                  {s.hata}
                </Typography>
              ) : (
                <TextField
                  multiline
                  minRows={3}
                  fullWidth
                  size="small"
                  value={s.en}
                  onChange={(e) =>
                    listSave(
                      sonuclar.map((x, j) =>
                        j === i ? { ...x, en: e.target.value } : x,
                      ),
                    )
                  }
                />
              )}
              <IconButton
                size="small"
                aria-label={translateUi("ui.removeFromList")}
                onClick={() => listSave(sonuclar.filter((_, j) => j !== i))}
              >
                <X size={14} />
              </IconButton>
            </Stack>
          ))}
        </Stack>
      )}
      <Stack direction="row" gap={1} sx={{ mt: 1.5 }}>
        <Button
          variant="contained"
          disabled={uretiyor}
          onClick={generation}
          title={translateUi("ui.usesTheUncensoredKrea2ModelTheSelectedCharacter")}
        >
          {birlestir || n <= 1
            ? `Üret (Krea${loraName ? ` + ${loraName}` : ""})`
            : `Hepsini üret (${n} iş)`}
        </Button>
        {birlestir && (
          <Button
            variant="ghost"
            onClick={formaSet}
            title={translateUi("ui.copiesThePromptToTheImageFormSo")}
          >
            Forma koy
          </Button>
        )}
      </Stack>
    </Box>
  );
}
