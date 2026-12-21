import { translateUi as localizeReview } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { translateUi as translateCatalog } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
// Parcalari toplu yapistir (eski toplu-parca.js): onceden yazilmis parca promptlari tek seferde Video formuna gelir.
// Bicimler: JSON liste (["...", ...] ya da [{"p": "..."}, {"en": "..."}]), bos satirla ayrilmis paragraflar ya da satir basina bir parca.
// Bastaki "1.", "3)", "P4:", "Parça 5 -" gibi numaralar atilir.
import { Box, Button, Collapse, TextField, Typography } from "@mui/material";
import { ClipboardPaste } from "lucide-react";
import { useState } from "react";
import { Stack } from "../../../components/Stack";
import { showNotification, confirmAction } from "../../../state/notifications";
import { useDraft } from "../../../state/draft";
import { SETTINGS, getVideoPrompts, combineVideoPrompts } from "./shared";
import { LlmPrompt } from "../LlmPrompt";

const NUMBER_PREFIX =
  /^\s*(?:(?:p|parça|parca|part|clip)\s*)?\d+\s*[.):\-–]\s*/i;

export function splitParts(text: string): string[] {
  const s = text.trim();
  if (!s) return [];
  if (s.startsWith("[")) {
    try {
      return (JSON.parse(s) as unknown[])
        .map((x) =>
          typeof x === "string"
            ? x
            : String(
                (x as Record<string, unknown>)?.p ??
                  (x as Record<string, unknown>)?.en ??
                  (x as Record<string, unknown>)?.prompt ??
                  "",
              ),
        )
        .map((x) => x.trim())
        .filter(Boolean);
    } catch {
      // duz metin gibi devam
    }
  }
  const blocks = /\n\s*\n/.test(s) ? s.split(/\n\s*\n/) : s.split("\n");
  return blocks
    .map((b) =>
      b
        .replace(/\s*\n\s*/g, " ")
        .replace(NUMBER_PREFIX, "")
        .trim(),
    )
    .filter(Boolean);
}

export function PasteParts() {
  useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  const max = SETTINGS.parca_sayisi.max;
  const parts = splitParts(text);
  const n = parts.length;

  const apply = async () => {
    if (!n) return showNotification(catalogText("additional.b9ea7de6b833"), true);
    if (
      getVideoPrompts(t).parcalar.some(Boolean) &&
      !(await confirmAction(
        catalogText("additional.4f6b52ae5d4b"),
        translateCatalog("ui.replace"),
      ))
    )
      return;
    const count = Math.min(n, max);
    if (n > max)
      showNotification(catalogText("additional.te94f0e54b148", { v0: (n), v1: (max) }), true);
    update((x) => {
      combineVideoPrompts(x);
      x.parca_sayisi = count;
      x.notlar = parts.slice(0, count);
    });
    setOpen(false);
    setText("");
    showNotification(catalogText("additional.te4d46df83338", { v0: (count) }));
  };

  return (
    <Box sx={{ mt: 1.5 }}>
      <Button
        size="small"
        variant="ghost"
        startIcon={<ClipboardPaste size={14} />}
        onClick={() => setOpen(!open)}
        title={translateCatalog("ui.applyExistingPromptsToAllSegmentsAtOnce")}
      >
        {translateCatalog("ui.pasteSegments")}
      </Button>
      <Collapse in={open}>
        <Stack gap={1} sx={{ mt: 1 }}>
          <LlmPrompt title={translateCatalog("llmPrompt.segmentsTitle")} initialRequest={getVideoPrompts(t).genel} onApply={setText}
            instructions={`${translateCatalog("llmPrompt.video")}\n\n${translateCatalog("llmPrompt.segments", { count: t.parca_sayisi, seconds: t.parca_sn })}`} />
          <TextField
            multiline
            minRows={6}
            fullWidth
            autoFocus
            value={text}
            onChange={(e) => setText(e.target.value)}
            placeholder={
              translateCatalog("ui.putEachSegmentOnItsOwnLineSeparate")
            }
          />
          <Typography variant="caption">
            {n
              ? `${n} parça · ${+(n * t.parca_sn).toFixed(1)} sn (${t.parca_sn} sn'lik parçalar)${n > max ? ` · en fazla ${max} parça, fazlası atılır` : ""}`
              : localizeReview("reviewedUi.b70f1465571f")}
          </Typography>
          <Stack direction="row" gap={1}>
            <Button size="small" variant="ghost" onClick={() => setOpen(false)}>
              {translateCatalog("ui.cancel")}
            </Button>
            <Button
              size="small"
              variant="contained"
              disabled={!n}
              onClick={apply}
            >
              {translateCatalog("ui.applyToSegments")}
            </Button>
          </Stack>
        </Stack>
      </Collapse>
    </Box>
  );
}
