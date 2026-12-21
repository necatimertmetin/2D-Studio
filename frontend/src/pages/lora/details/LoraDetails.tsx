import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  Chip,
  IconButton,
  InputAdornment,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Copy, X } from "lucide-react";
import { useEffect, useState } from "react";
import { saveLoraNotes, type LoraCharacter } from "../../../api/endpoints";
import { Cover, Label } from "../../../components/ui";
import { Stack } from "../../../components/Stack";
import { runWithNotification } from "../../../state/notifications";
import { kopyala, type RecordEntry } from "../data/loraRegistry";

// Secili LoRA'nin karti: gorsel, not/tetik duzenleme, dosya ve hazir ekler
export function Ayrinti({
  l,
  kapat: close,
  kaydedildi,
}: {
  l: RecordEntry;
  kapat: () => void;
  kaydedildi: (not: string, tetik: string, karakter?: LoraCharacter) => void;
}) {
  const { t: translateUi } = useTranslation();
  const [description, setNot] = useState(l.not);
  const [trigger, setTrigger] = useState(l.tetik);
  const [isim, setIsim] = useState(l.karakter?.ad ?? "");
  const [gorunum, setGorunum] = useState(l.karakter?.gorunum ?? "");
  const [ara, setAra] = useState("");
  useEffect(() => {
    setNot(l.not);
    setTrigger(l.tetik);
    setIsim(l.karakter?.ad ?? "");
    setGorunum(l.karakter?.gorunum ?? "");
    setAra("");
  }, [l]);
  const character =
    l.grup === "character"
      ? { ad: isim.trim(), gorunum: gorunum.trim() }
      : undefined;
  const degisti =
    description.trim() !== l.not ||
    trigger.trim() !== l.tetik ||
    (character &&
      (character.ad !== (l.karakter?.ad ?? "") ||
        character.gorunum !== (l.karakter?.gorunum ?? "")));
  const hazirlar = l.hazirlar.filter(
    (h) =>
      !ara ||
      [h.ad, h.ara, h.metin].some((x) =>
        (x || "").toLowerCase().includes(ara.toLowerCase()),
      ),
  );
  return (
    <Box sx={{ p: 3 }}>
      <Stack direction="row" alignItems="flex-start" gap={1}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography variant="h3" sx={{ wordBreak: "break-word" }}>
            {l.ad}
          </Typography>
          <Stack direction="row" gap={0.75} sx={{ mt: 1 }} flexWrap="wrap">
            <Chip size="small" label={translateUi("ui.kreaImage")} />
            {l.taban && (
              <Chip size="small" variant="outlined" label={l.taban} />
            )}
            {l.guc != null && (
              <Chip
                size="small"
                variant="outlined"
                label={catalogText("additional.t9307bb0cc864", { v0: (l.guc) })}
              />
            )}
          </Stack>
        </Box>
        <IconButton onClick={close} aria-label="Kapat">
          <X size={18} />
        </IconButton>
      </Stack>
      <Box sx={{ display: "grid", gridTemplateColumns: { xs: "1fr", sm: "minmax(200px, 30%) minmax(0, 1fr)" }, gap: 3, mt: 3, alignItems: "start" }}>
        <Box sx={{ minWidth: 0 }}>
      {l.kapak && (
        <Cover
          src={l.kapak}
          oran={3 / 4}
          sx={{ mb: 2, maxWidth: 260, mx: "auto" }}
        />
      )}
          <Typography variant="caption" component="div">{l.sayi} {catalogText("additional.fac094f1b1f0")} {l.hazirlar.length}{' '}{translateUi("ui.presetTag")}</Typography>
          <Label sx={{ mt: 2 }}>Dosyalar</Label>
          {l.dosyalar.map(d => <Typography key={d} variant="mono" sx={{ fontSize: 11, overflowWrap: "anywhere", color: "text.secondary" }}>{d}</Typography>)}
          <Typography variant="caption" component="div" sx={{ mt: 2 }}>Kapak: models/loras/{l.ad}.preview.png</Typography>
        </Box>
        <Box sx={{ minWidth: 0 }}>
      <Stack gap={2}>
        <TextField
          size="small"
          label="Not"
          placeholder={translateUi("ui.whatDoesThisDo")}
          multiline
          minRows={2}
          value={description}
          onChange={(e) => setNot(e.target.value)}
        />
        <TextField
          size="small"
          label="Tetik kelimesi"
          placeholder="Varsa"
          value={trigger}
          onChange={(e) => setTrigger(e.target.value)}
          slotProps={{
            input: {
              endAdornment: trigger ? (
                <InputAdornment position="end">
                  <IconButton
                    size="small"
                    onClick={() => kopyala(trigger)}
                    aria-label={translateUi("ui.copyTriggerWord")}
                  >
                    <Copy size={14} />
                  </IconButton>
                </InputAdornment>
              ) : undefined,
            },
          }}
          helperText={translateUi("ui.youCanAddItToAPromptIn")}
        />
        {character && (
          <>
            <Label>Karakter profili</Label>
            <TextField
              size="small"
              label={translateUi("ui.characterName")}
              value={isim}
              onChange={(e) => setIsim(e.target.value)}
              slotProps={{ htmlInput: { maxLength: 80 } }}
            />
            <TextField
              size="small"
              label={translateUi("ui.appearance")}
              multiline
              minRows={3}
              value={gorunum}
              onChange={(e) => setGorunum(e.target.value)}
              slotProps={{ htmlInput: { maxLength: 1200 } }}
              helperText={translateUi("ui.2dUsesThisProfileInConversationsAndDescriptions")}
            />
          </>
        )}
        <Stack direction="row" gap={1} justifyContent="flex-end">
          {degisti && (
            <Button
              size="small"
              variant="ghost"
              onClick={() => {
                setNot(l.not);
                setTrigger(l.tetik);
                setIsim(l.karakter?.ad ?? "");
                setGorunum(l.karakter?.gorunum ?? "");
              }}
            >
              {translateUi("ui.cancel")}
            </Button>
          )}
          <Button
            size="small"
            variant="contained"
            disabled={!degisti}
            onClick={async () => {
              if (
                await runWithNotification(
                  () => saveLoraNotes(l.ad, description.trim(), trigger.trim(), character),
                  "Kaydedildi.",
                )
              )
                kaydedildi(description.trim(), trigger.trim(), character);
            }}
          >
            Kaydet
          </Button>
        </Stack>
      </Stack>
        </Box>
      </Box>
      <Box sx={{ borderTop: 1, borderColor: "divider", mt: 3 }} />
      {l.hazirlar.length > 0 && (
        <>
          <Label sx={{ mt: 3 }}>{translateUi("ui.presetTags")}{' '}{l.hazirlar.length}</Label>
          {l.hazirlar.length > 8 && (
            <TextField
              size="small"
              fullWidth
              placeholder={translateUi("ui.searchEgSurprisedLaughingEmbarrassed")}
              value={ara}
              onChange={(e) => setAra(e.target.value)}
              sx={{ mb: 1.5 }}
            />
          )}
          <Box sx={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(min(100%, 240px), 1fr))", gap: 1, maxHeight: 420, overflow: "auto" }}>
            {hazirlar.map((h) => (
              <Box
                key={h.ad}
                sx={{ p: 1.5, borderRadius: "6px", bgcolor: "surface.s1" }}
              >
                <Stack direction="row" alignItems="center" gap={1}>
                  <Typography sx={{ flex: 1, fontWeight: 600, fontSize: 13 }}>
                    {h.emoji ? `${h.emoji} ` : ""}
                    {h.ad}
                  </Typography>
                  <Tooltip title="Metni kopyala">
                    <IconButton size="small" onClick={() => kopyala(h.metin)}>
                      <Copy size={13} />
                    </IconButton>
                  </Tooltip>
                </Stack>
                <Typography
                  sx={{
                    fontSize: 12,
                    color: "text.secondary",
                    mt: 0.5,
                    display: "-webkit-box",
                    WebkitLineClamp: 3,
                    WebkitBoxOrient: "vertical",
                    overflow: "hidden",
                  }}
                >
                  {h.metin}
                </Typography>
              </Box>
            ))}
          </Box>
        </>
      )}
      {l.birlesim > 0 && (
        <Typography variant="caption" component="div" sx={{ mt: 2 }}>
          {l.birlesim}{' '}{translateUi("ui.combinationsAvailableInCreateAlongsidePresetTags")}
        </Typography>
      )}
    </Box>
  );
}
