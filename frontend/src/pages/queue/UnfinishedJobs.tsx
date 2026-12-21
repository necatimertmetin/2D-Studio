import { translateUi as localizeReview } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  Checkbox,
  Collapse,
  FormControlLabel,
  MenuItem,
  TextField,
  Typography,
} from "@mui/material";
import { ChevronDown } from "lucide-react";
import { useState } from "react";
import { jobFileUrl } from "../../api/client";
import { moveToTrash } from "../media/media";
import { finishJob, fetchJobDetails, resumeJob, regenerateFromSegment } from "../../api/endpoints";
import type { JobRecord } from "../../api/types";
import { Dot, Cover, Label, Panel } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { MODEL_NAMES } from "../../lib/constants";
import { formatTimestamp } from "../../lib/time";
import { showNotification, runWithNotification, confirmAction } from "../../state/notifications";
import { queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";
import { KeyframeStrip, isKeyframePending } from "./KeyframeStrip";
import { PromptBox } from "./CurrentJobs";
import { PreviewStrips } from "./PreviewStrips";

// Liste basligi: H3 promptunun kalip kisimlari ("For the target video... [Shot 1]", "Live-action, cinematic,", ses/muzik bolumleri) atlanir
function baslik(o: JobRecord) {
  // prompt kisa elle verilmis ad olabilir ("muadil 3"); ham H3 metniyse (kesik gelebilir) tam metin ilk/en'den alinir
  const elle = o.prompt && !/target video|\[Shot/i.test(o.prompt);
  let s = ((elle ? o.prompt : o.ilk || o.en || o.prompt) || "").trim();
  // "(from [Shot 1])" referans cumlesinde de gecer: son "[Shot 1]"den sonrasi tarif
  s = s.split(/\[Shot 1\]\s*/).pop() || s;
  s = s
    .split(/\n\s*(overall_soundscape|non_diegetic_music):/)[0]
    .replace(/<\/?d>|\[[A-Za-z]+\]\s*/g, "")
    .replace(
      /^((live-action|anime|cinematic|[^,.]{0,30}\bshot)\s*[,.]\s*)+/i,
      "",
    )
    .replace(/\s+/g, " ")
    .trim();
  return s.slice(0, 90) || o.ad;
}
// Wan / LTX acik 2026-12-07'de silindi: bu modellerin yarim isleri devam edemez
const devamOlur = (o: JobRecord) => o.model === "h3";

// parca-yeniden.js: secilen parca ve sonrakiler yeniden cekilir
function ParcadanYeniden({ o }: { o: JobRecord }) {
  const { t: translateUi } = useTranslation();
  const d = useStudioStatus((s) => s.d);
  const enLast = Math.min(o.adet, Math.max(...o.biten) + 1);
  const [open, setOpen] = useState(false);
  const [segments, setParts] = useState<{ en: string }[] | null>(null);
  const [no, setNo] = useState(enLast);
  const [en, setEn] = useState("");
  const [seed, setSeed] = useState(false);
  const [timeout, setWait] = useState(false);
  const ac = async () => {
    setOpen(!open);
    if (segments) return;
    let p: { en: string }[] = [];
    try {
      p = (await fetchJobDetails(o.ad)).parcalar || [];
    } catch (e) {
      showNotification((e as Error).message, true);
    }
    setParts(p);
    setEn(p[no - 1]?.en || "");
  };
  return (
    <Box>
      <Button
        size="small"
        variant="ghost"
        onClick={ac}
        endIcon={
          <ChevronDown
            size={14}
            style={{ transform: open ? "rotate(180deg)" : undefined }}
          />
        }
      >
        {translateUi("ui.regenerateFromSegment")}
      </Button>
      <Collapse in={open}>
        <Stack
          gap={2}
          sx={{ mt: 1.5, p: 2.5, borderRadius: "8px", bgcolor: "surface.s1" }}
        >
          <Typography variant="body2">
            {translateUi("ui.theSelectedSegmentAndLaterSegmentsAreRegenerated")}{" "}
            <Box component="span" sx={{ typography: "mono" }}>
              onceki/
            </Box>{" "}
            {translateUi("ui.insideTheJobFolder")}
          </Typography>
          <TextField
            select
            size="small"
            label={translateUi("ui.segment")}
            value={no}
            sx={{ maxWidth: 180 }}
            onChange={(e) => {
              const n = +e.target.value;
              setNo(n);
              setEn(segments?.[n - 1]?.en || "");
            }}
          >
            {Array.from({ length: enLast }, (_, k) => (
              <MenuItem key={k} value={k + 1}>
                {k + 1}{catalogText("additional.fc23833c6d03")}
              </MenuItem>
            ))}
          </TextField>
          <TextField
            multiline
            minRows={3}
            size="small"
            label={translateUi("ui.promptForThisSegmentEditable")}
            value={en}
            placeholder={segments ? translateUi("ui.englishPrompt") : translateUi("loading")}
            onChange={(e) => setEn(e.target.value)}
          />
          <FormControlLabel
            control={
              <Checkbox
                size="small"
                checked={seed}
                onChange={(e) => setSeed(e.target.checked)}
              />
            }
            label={translateUi("ui.reuseSeedIfOnlyThePromptChanged")}
          />
          <Button
            variant="contained"
            size="small"
            disabled={timeout}
            sx={{ alignSelf: "flex-start" }}
            onClick={async () => {
              const previous = segments?.[no - 1]?.en || "",
                next = en.trim();
              if (
                !(await confirmAction(
                  `${no}. parça ve sonrakiler (${o.adet - no + 1} parça) silinip yeniden çekilecek.`,
                  catalogText("additional.31c1139db4be"),
                ))
              )
                return;
              setWait(true);
              if (
                await runWithNotification(() =>
                  regenerateFromSegment(
                    o.ad,
                    no,
                    next && next !== previous ? next : "",
                    seed,
                  ),
                )
              ) {
                showNotification(queueStatusMessage(d, `${no}. parçadan yeniden çekiliyor.`));
                refreshStatus();
              } else setWait(false);
            }}
          >
            {translateUi("ui.regenerateFromThisSegment")}
          </Button>
        </Stack>
      </Collapse>
    </Box>
  );
}

function YarimKart({ o }: { o: JobRecord }) {
  const { t: translateUi } = useTranslation();
  const d = useStudioStatus((s) => s.d);
  const [open, setOpen] = useState(false);
  const waiting = isKeyframePending(o, d?.klasor ?? null, !!d?.calisiyor);
  const last = o.biten.length ? Math.max(...o.biten) : 0;
  const next = Array.from({ length: o.adet }, (_, i) => i + 1).find(
    (i) => !o.biten.includes(i),
  );
  return (
    <Box
      sx={{
        borderBottom: 1,
        borderColor: "divider",
        "&:last-child": { borderBottom: 0 },
      }}
    >
      <Stack
        direction="row"
        alignItems="center"
        gap={2.5}
        sx={{ p: 2, cursor: "pointer", "&:hover": { bgcolor: "surface.s3" } }}
        onClick={() => setOpen(!open)}
      >
        <Cover
          src={jobFileUrl(
            o.ad,
            last ? `p${String(last).padStart(2, "0")}.png` : "baslangic.png",
          )}
          oran={3 / 4}
          sx={{ width: 40 }}
        />
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography noWrap sx={{ fontWeight: 500, fontSize: 13.5 }}>
            {baslik(o)}
          </Typography>
          <Stack direction="row" alignItems="center" gap={1.5} sx={{ mt: 0.5 }}>
            <Dot ton={waiting ? "uyari" : "bos"} />
            <Typography variant="mono" color="text.secondary">
              {waiting
                ? localizeReview("reviewedUi.bd16a34a827a")
                : `${o.biten.length}/${o.adet} parça`}{" "}
              · {MODEL_NAMES[o.model] ?? o.model} · {formatTimestamp(o.ad)}
            </Typography>
          </Stack>
        </Box>
        <ChevronDown
          size={15}
          style={{
            opacity: 0.5,
            transform: open ? "rotate(180deg)" : undefined,
          }}
        />
      </Stack>
      <Collapse in={open} unmountOnExit>
        <Stack gap={3} sx={{ px: 2, pb: 3 }}>
          <Typography variant="body2">
            {MODEL_NAMES[o.model] ?? o.model} · {o.adet} {catalogText("additional.a2999e94201d")} {o.toplam_sn} sn ·{" "}
            {o.model === "h3" && o.mp != null && `${o.mp} MP · `}
            {o.taban_fps} fps
          </Typography>
          <PreviewStrips
            adet={o.adet}
            biten={(i) => o.biten.includes(i)}
            simdi={0}
          />
          {devamOlur(o) && (
            <Typography variant="body2" color="text.secondary">
              {next
                ? `Devam edilecek parça: ${next} / ${o.adet}`
                : localizeReview("reviewedUi.2711991b6b19")}
            </Typography>
          )}
          {!devamOlur(o) && (
            <Typography variant="body2" color="text.secondary">
              {translateUi("ui.theVideoWorkflowForThisModelWasRemoved")}
            </Typography>
          )}
          <Stack direction="row" gap={1.5} flexWrap="wrap">
            {devamOlur(o) && (
              <Button
                variant="contained"
                size="small"
                onClick={async () => {
                  if (await runWithNotification(() => resumeJob(o.ad))) {
                    showNotification(queueStatusMessage(d, "Devam ediliyor."));
                    refreshStatus();
                  }
                }}
              >
                {translateUi("ui.resume")}
              </Button>
            )}
            {devamOlur(o) && o.biten.length > 0 && o.biten.length < o.adet && (
              <Button
                variant="outlined"
                size="small"
                onClick={async () => {
                  if (
                    !(await confirmAction(
                      `Biten ${o.biten.length} parça birleştirilip ara kareler eklenir; zincir ${o.biten.length} parçalık bitmiş sayılır.`,
                      "Bitir",
                    ))
                  )
                    return;
                  if (await runWithNotification(() => finishJob(o.ad))) {
                    showNotification(queueStatusMessage(d, "Biten parçalarla bitiriliyor."));
                    refreshStatus();
                  }
                }}
              >
                Burada bitir ({o.biten.length} {catalogText("additional.b9ec0c018d90")}
              </Button>
            )}
            <Button
              variant="ghost"
              size="small"
              onClick={() => moveToTrash([{ is_: o.ad }])}
            >
              {translateUi("ui.moveToTrash")}
            </Button>
          </Stack>
          <KeyframeStrip o={o} calisiyor={false} />
          {devamOlur(o) && o.biten.length > 0 && <ParcadanYeniden o={o} />}
          <PromptBox baslik="Prompt" metin={o.prompt} />
        </Stack>
      </Collapse>
    </Box>
  );
}

export function UnfinishedJobs() {
  const { t: translateUi } = useTranslation();
  const jobs = useStudioStatus((s) => s.isler);
  const d = useStudioStatus((s) => s.d);
  // varsayilan katli: liste uzayinca (62 is) sayfayi doldurmasin
  const [open, setOpen] = useState(false);
  const [timeout, setWait] = useState(false);
  const list = jobs.filter(
    (o) => !o.video && !(d?.calisiyor && o.ad === d.klasor),
  );
  if (!list.length) return null;
  // hic parcasi bitmemis ya da artik devam edemeyen isler; anahtar kare onayi bekleyen haric
  const empty = list.filter(
    (o) =>
      (o.biten.length === 0 || !devamOlur(o)) &&
      !isKeyframePending(o, d?.klasor ?? null, !!d?.calisiyor),
  );
  return (
    <Box>
      <Label
        action={
          <Stack direction="row" gap={1}>
            {open && empty.length > 0 && (
              <Button
                size="small"
                variant="ghost"
                disabled={timeout}
                onClick={async () => {
                  if (
                    !(await confirmAction(
                      `Hiç parçası bitmemiş ya da devam edemeyen ${empty.length} iş çöpe atılacak (Ctrl+Z ya da Çöp'ten geri alınır).`,
                      catalogText("additional.bcbc4df8e712"),
                    ))
                  )
                    return;
                  setWait(true);
                  await moveToTrash(empty.map((o) => ({ is_: o.ad })));
                  setWait(false);
                }}
              >
                {translateUi("ui.trashEmptyJobs")}{empty.length})
              </Button>
            )}
            <Button
              size="small"
              variant="ghost"
              onClick={() => setOpen(!open)}
              endIcon={
                <ChevronDown
                  size={14}
                  style={{ transform: open ? "rotate(180deg)" : undefined }}
                />
              }
            >
              {open ? "Gizle" : translateUi("ui.show")}
            </Button>
          </Stack>
        }
      >
        {translateUi("ui.unfinishedJobs")}{' '}{list.length}
      </Label>
      <Collapse in={open} unmountOnExit>
        <Panel sx={{ overflow: "hidden" }}>
          {list.map((o) => (
            <YarimKart key={o.ad} o={o} />
          ))}
        </Panel>
      </Collapse>
    </Box>
  );
}
