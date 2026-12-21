import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Chip, TextField, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import { translatePrompt } from "../../../api/endpoints";
import { Stack } from "../../../components/Stack";
import { resizeImage, isOriginalPng } from "../../../lib/imageData";
import { showNotification } from "../../../state/notifications";
import { isStudioBusy, useStudioStatus } from "../../../state/status";
import { useDraft } from "../../../state/draft";
import { PromptField } from "../PromptField";
import { kaynaklar, MESGUL, getPromptText, getSegments, saveSharedPrompt } from "./shared";

export type CardKey = "sabit" | number;

// Tek prompt (sabit tarif ya da parca): kapaliyken 3 satir ozet,
// aciliyken Ingilizce metin + Turkce istekle yeniden yazdirma; sabitte workflow tarifi ve gecmis
export function PromptCard({
  k,
  acik: open,
  onAc: onOpen,
  onKapat: onClose,
  wf,
}: {
  k: CardKey;
  acik: boolean;
  onAc: () => void;
  onKapat: () => void;
  wf: string;
}) {
  const { t: translateUi } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const d = useStudioStatus((s) => s.d);
  const [tr, setTr] = useState(""),
    [writing, setWriting] = useState(false);
  useEffect(() => setTr(""), [open]);
  const qwenOpen = d?.qwen?.durum === "acik";
  const m = getPromptText(t, k);

  const write = (v: string) =>
    update((x) => {
      if (k === "sabit") {
        x.sabit = v;
        x.sabitElle = true;
        return;
      }
      const p = [...getSegments(x)];
      while (p.length <= k) p.push({ en: "", elle: false });
      p[k] = { ...p[k], en: v, elle: true };
      x.parcalar = p;
    });
  const sabitSet = (v: string) =>
    update((x) => {
      saveSharedPrompt(x, x.sabit);
      x.sabit = v;
      x.sabitElle = true;
    });

  // alan bossa istek dogrudan prompta cevrilir; doluysa mevcut prompt istege gore degisir
  const revize = async () => {
    const request = tr.trim();
    if (!request) return;
    setWriting(true);
    if (!d?.cevirici_acik) showNotification(catalogText("additional.0b52137c05ab"));
    try {
      const { ilk } = await kaynaklar(t);
      const g = {
        gorsel: await resizeImage(ilk ?? null),
        gorsel_asil: await isOriginalPng(ilk ?? null),
      };
      const { en } = await translatePrompt(
        m.trim()
          ? {
              metin: `Current prompt:\n${m}\n\nRequested change:\n${request}`,
              tur: "revize",
              ...g,
            }
          : { metin: request, tur: k === "sabit" ? "sabit" : "", ...g },
      );
      write(en);
      setTr("");
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setWriting(false);
  };

  if (!open) {
    const empty =
      k === "sabit"
        ? "Boş: workflow'daki sabit tarif kullanılır"
        : k
          ? "Boş: öncekiyle aynı devam eder"
          : "Boş: ilk parçayı yaz";
    return (
      <Box
        component="button"
        onClick={onOpen}
        sx={{
          all: "unset",
          cursor: "pointer",
          display: "block",
          width: "100%",
        }}
      >
        <Typography
          sx={{
            fontSize: 13,
            lineHeight: 1.5,
            color: m ? "text.primary" : "text.disabled",
            display: "-webkit-box",
            WebkitLineClamp: 3,
            WebkitBoxOrient: "vertical",
            overflow: "hidden",
          }}
        >
          {m || empty}
        </Typography>
      </Box>
    );
  }

  const gecmis =
    k === "sabit"
      ? ((t.sabitGecmis as string[] | undefined) || []).filter(
          (x) => x !== t.sabit,
        )
      : [];
  const closed = isStudioBusy(d) && !qwenOpen;

  return (
    <Stack gap={1.5}>
      <PromptField
        minRows={3}
        fullWidth
        size="small"
        label={translateUi("ui.englishPrompt")}
        value={m}
        onValueChange={write}
        placeholder={
          k === "sabit"
            ? translateUi("ui.usesTheWorkflowDefaultWhenLeftBlank")
            : k
              ? translateUi("ui.leaveBlankToContinueFromThePreviousSegment")
              : translateUi("ui.theFirstSegmentCannotBeEmpty")
        }
      />
      <Stack direction="row" gap={1}>
        <TextField
          size="small"
          fullWidth
          label={translateUi("ui.orDescribeTheChangeInTurkish")}
          placeholder={translateUi("ui.egHaveHerLookUpAtTheSky")}
          value={tr}
          onChange={(e) => setTr(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter") revize();
          }}
        />
        <Button
          size="small"
          variant="subtle"
          disabled={writing || !tr.trim() || closed}
          title={closed ? MESGUL : ""}
          onClick={revize}
        >
          {writing ? translateUi("ui.writing") : "Yeniden yaz"}
        </Button>
      </Stack>
      {k === "sabit" && wf && wf !== t.sabit && (
        <Box sx={{ p: 1.5, borderRadius: "6px", bgcolor: "surface.s1" }}>
          <Typography variant="label" component="div">
            Workflow'daki sabit tarif
          </Typography>
          <Typography sx={{ fontSize: 12.5, color: "text.secondary", my: 1 }}>
            {wf}
          </Typography>
          <Button size="small" variant="ghost" onClick={() => sabitSet(wf)}>
            Bunu kullan
          </Button>
        </Box>
      )}
      {gecmis.length > 0 && (
        <Box>
          <Typography variant="label" component="div" sx={{ mb: 1 }}>
            {translateUi("ui.previousSharedPrompts")}
          </Typography>
          <Stack direction="row" gap={0.75} flexWrap="wrap">
            {gecmis.map((g) => (
              <Chip
                key={g}
                size="small"
                label={g}
                title={g}
                sx={{ maxWidth: 260 }}
                onClick={() => sabitSet(g)}
              />
            ))}
          </Stack>
        </Box>
      )}
      <Button
        size="small"
        variant="ghost"
        sx={{ alignSelf: "flex-end" }}
        onClick={onClose}
      >
        Tamam
      </Button>
    </Stack>
  );
}
