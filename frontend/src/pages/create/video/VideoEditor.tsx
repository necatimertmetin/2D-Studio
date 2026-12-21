import { translateUi as catalogText } from "../../../utils/translate";
import { translateUi as translateCatalog } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Button, Typography } from "@mui/material";
import { Play, Scissors } from "lucide-react";
import { useState } from "react";
import { createPortal } from "react-dom";
import { splitStoryWithQwen } from "../../../api/endpoints";
import { Panel } from "../components/ProductionPanel";
import { Stack } from "../../../components/Stack";
import { resizeImage, isOriginalPng } from "../../../lib/imageData";
import { showNotification, confirmAction } from "../../../state/notifications";
import { isStudioBusy, useStudioStatus } from "../../../state/status";
import { useDraft } from "../../../state/draft";
import {
  kaynaklar,
  MESGUL,
  getVideoProductionPrompts,
  getVideoPrompts,
  combineVideoPrompts,
  submitVideoPipeline,
} from "./shared";
import { PromptField } from "../PromptField";
import { LlmPrompt } from "../LlmPrompt";
import { PasteParts } from "./PasteParts";
import { VideoSegments } from "./VideoSegments";

export function VideoEditor({ eylemYeri }: { eylemYeri: HTMLDivElement | null }) {
  useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const d = useStudioStatus((s) => s.d);
  const [bol, setBol] = useState(false),
    [timeout, setWait] = useState(false);
  const qwenOpen = d?.qwen?.durum === "acik",
    closed = !qwenOpen && (isStudioBusy(d) || !!d?.qwen?.durum);
  const tek = t.parca_sayisi === 1;
  const tekData = getVideoPrompts(t);
  const tekPrompt = [tekData.genel.trim(), tekData.parcalar[0]?.trim()].filter(Boolean).join("\n\n");
  const prompt = tek ? tekPrompt : tekData.genel;
  const promptWrite = (value: string) => update((x) => {
    combineVideoPrompts(x);
    if (tek) {
      const notlar = [...((x.notlar as string[] | undefined) || [])];
      notlar[0] = "";
      x.notlar = notlar;
    }
    x.hikaye = value;
  });
  const n = tekData.parcalar;
  const start = async () => {
    setWait(true);
    try {
      if (tek) {
        await submitVideoPipeline("", [{ tr: "", en: tekPrompt }]);
      } else {
        await submitVideoPipeline("", getVideoProductionPrompts(t));
      }
    } finally {
      setWait(false);
    }
  };

  const sahnelereBol = async () => {
    const bolmeNotlari = n;
    if (!prompt.trim() && !bolmeNotlari.some(Boolean))
      return showNotification(catalogText("additional.4f2d9852873a"), true);
    if (
      n.some(Boolean) &&
      !(await confirmAction(catalogText("additional.4f6b52ae5d4b"), translateCatalog("ui.replace")))
    )
      return;
    setBol(true);
    if (!qwenOpen) showNotification(catalogText("additional.cee0b677f4c0"));
    try {
      const { ilk } = await kaynaklar(t);
      const r = await splitStoryWithQwen({
        hikaye: prompt,
        notlar: bolmeNotlari,
        parca_sayisi: t.parca_sayisi,
        parca_sn: t.parca_sn,
        gorsel: await resizeImage(ilk ?? null),
        gorsel_asil: await isOriginalPng(ilk ?? null),
      });
      update((x) => {
        combineVideoPrompts(x);
        x.hikaye = r.sabit;
        x.notlar = r.parcalar;
        x.parca_sayisi = r.parcalar.length;
      });
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setBol(false);
  };

  return (
    <Panel sx={{ p: { xs: 2, sm: 3 } }}>
      <Typography variant="mono" color="primary.main" sx={{ fontSize: 11, letterSpacing: ".12em", mb: 1 }}>02 / PROMPT</Typography>
      <Typography variant="h4" sx={{ mb: 1.5 }}>
        {tek ? "Video promptu" : "Genel prompt"}
      </Typography>
      <LlmPrompt instructions={`${translateCatalog("llmPrompt.video")}\n\n${translateCatalog("llmPrompt.segmentDuration", { seconds: t.parca_sn })}`} initialRequest={prompt}
        title={translateCatalog("llmPrompt.videoTitle")} onApply={promptWrite} />
      <PromptField
        slotProps={{ htmlInput: { "aria-label": "Video promptu" } }}
        multiline
        minRows={4}
        fullWidth
        value={prompt}
        onValueChange={promptWrite}
        placeholder={translateCatalog("ui.egAWomanLooksOutTheWindowThen")}
      />
      {!tek && <>
      <Typography variant="label" component="div" sx={{ mt: 2 }}>{translateCatalog("ui.segmentPrompts")}</Typography>
        <Stack gap={1} sx={{ mt: 1.5 }}>
          {n.map((_, i) => (
            <Stack key={i} direction="row" gap={1.5} alignItems="flex-start">
              <Box sx={{ width: 74, pt: 1, flexShrink: 0 }}>
                <Typography sx={{ fontWeight: 600, fontSize: 12.5 }}>
                  {i + 1}{catalogText("additional.fc23833c6d03")}
                </Typography>
                <Typography
                  variant="mono"
                  color="text.disabled"
                  sx={{ fontSize: 10.5 }}
                >
                  {+(i * t.parca_sn).toFixed(1)}–
                  {+((i + 1) * t.parca_sn).toFixed(1)} sn
                </Typography>
              </Box>
              <PromptField
                size="small"
                multiline
                fullWidth
                value={n[i] || ""}
                placeholder={
                  i
                    ? translateCatalog("ui.blankContinueThePreviousSegment")
                    : translateCatalog("ui.egTurnsToTheCameraAndWaves")
                }
                onValueChange={(value) =>
                  update((x) => {
                    combineVideoPrompts(x);
                    const l = [...((x.notlar as string[]) || [])];
                    l[i] = value;
                    x.notlar = l;
                  })
                }
              />
            </Stack>
          ))}
        </Stack>
      <Stack
        direction="row"
        gap={1}
        flexWrap="wrap"
        sx={{ mt: 2.5 }}
        alignItems="center"
      >
        <Button
          variant="text"
          startIcon={<Scissors size={15} />}
          disabled={bol || closed}
          onClick={sahnelereBol}
          title={
            closed
              ? MESGUL
              : translateCatalog("ui.qwenSplitsTheScriptAndSegmentNotesInto")
          }
        >
          {bol ? translateCatalog("ui.splitting") : translateCatalog("ui.splitIntoScenes")}
        </Button>
      </Stack>
      </>}
      {!!t.duzenlenen && <VideoSegments hazir={false} sadeceDuzenleme />}
      {eylemYeri &&
        createPortal(
          <Stack gap={1} sx={{ mt: 1.5 }}>
            <Button
              title={translateCatalog("ui.usesYourTextAsWritten")}
              variant="contained"
              size="large"
              startIcon={<Play size={16} />}
              disabled={timeout || bol}
              onClick={start}
            >
              {timeout
                ? t.duzenlenen
                  ? translateCatalog("ui.updating")
                  : translateCatalog("ui.starting")
                : t.duzenlenen
                  ? translateCatalog("ui.updateJob")
                  : translateCatalog("ui.start3")}
            </Button>
          </Stack>,
          eylemYeri,
        )}
      {!tek && <PasteParts />}
    </Panel>
  );
}
