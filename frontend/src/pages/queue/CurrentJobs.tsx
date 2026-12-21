import { translateUi as localizeExisting } from "../../utils/translate";
import { translateUi as localizeReview } from "../../utils/translate";
import { getLocale } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { translateUi as translateCatalog } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { GenerationStatus } from "../../components/GenerationStatus";
import {
  Box,
  Button,
  Collapse,
  IconButton,
  LinearProgress,
  Tab,
  Tabs,
  Tooltip,
  Typography,
} from "@mui/material";
import { ChevronDown, Copy, Film, Play, Square, ScrollText, FileText, Image as ImageIcon } from "lucide-react";
import { useId, useState } from "react";
import { finishJob, stopJob } from "../../api/endpoints";
import { outputUrl, jobFileUrl } from "../../api/client";
import type { JobRecord } from "../../api/types";
import { Dot, Cover, Panel } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { useUi } from "../../state/ui";
import { useSecondTicker } from "../../lib/hooks";
import {
  IMAGE_MODEL_NAMES,
  JOB_TYPE_NAMES,
  MODEL_NAMES,
  BACKGROUND_JOB_STATUS,
} from "../../lib/constants";
import { formatTimestamp } from "../../lib/time";
import { showNotification, runWithNotification, confirmAction } from "../../state/notifications";
import { getH3SamplingTimeRemaining, getRemainingSeconds, queueStatusMessage, useStudioStatus, refreshStatus } from "../../state/status";
import { KeyframeStrip } from "./KeyframeStrip";
import { PreviewStrips } from "./PreviewStrips";

function sayac(sn: number) {
  const tam = Math.max(0, Math.ceil(sn));
  const alan = [Math.floor(tam / 60) % 60, tam % 60];
  if (tam >= 3600) alan.unshift(Math.floor(tam / 3600));
  return alan.map((n) => String(n).padStart(2, "0")).join(":");
}

function SurePaneli({ tur: kind }: { tur: "zincir" | "yan" }) {
  useTranslation();
  useSecondTicker();
  const d = useStudioStatus((s) => s.d);
  const an = useStudioStatus((s) => s.an);
  const connected = useStudioStatus((s) => s.baglanti);
  const waiting = kind === "zincir" && d?.uretim_telemetri?.basladi === false;
  const sampling = kind === "zincir" && d?.uretim_telemetri?.asama === "h3_sampling";
  const remaining = waiting ? null : sampling ? getH3SamplingTimeRemaining(d?.uretim_telemetri) : getRemainingSeconds(d, an, kind);
  const photo = kind === "yan" && d?.yan.tur === "foto" ? d.yan : null;
  const fotoStatus = photo?.parca
    ? localizeReview("reviewedLabels.writingPrompt", { current: photo.parca[0], total: photo.parca[1] })
    : localizeReview("reviewedLabels.preparingModel");
  const isGecen =
    kind === "yan" ? d?.yan.gecen_sn : (d?.gecen_sn ?? d?.h3_kalan?.gecen_sn);
  const gecen = isGecen ?? (kind === "zincir" ? d?.bekci?.gecen : null);
  const gosterilenGecen =
    connected && isGecen != null ? isGecen + (Date.now() - an) / 1000 : gecen;
  return (
    <Box>
      <Typography variant="body2" color="text.secondary">
        {waiting ? translateCatalog("ui.comfyuiQueue") : sampling ? localizeReview("reviewedUi.daf4460a7756") : localizeReview("reviewedLabels.estimatedRemaining")}
      </Typography>
      <Typography
        sx={{
          typography: "mono",
          fontSize:
            remaining != null && remaining > 0 && connected ? { xs: 28, sm: 36 } : 18,
          color: kind === "yan" ? "text.primary" : "primary.main",
          ...(kind === "yan" ? { fontFamily: "inherit", fontVariantNumeric: "tabular-nums", letterSpacing: "-0.04em" } : {}),
          lineHeight: 1.3,
          fontWeight: 600,
          my: 0.5,
        }}
      >
        {!connected
          ? translateCatalog("live.connecting")
          : waiting ? translateCatalog("ui.waitingToStart")
          : sampling && remaining == null ? translateCatalog("ui.measuringStepDuration")
          : remaining == null
            ? photo ? fotoStatus : translateCatalog("ui.estimatingTime")
            : remaining > 0
              ? sayac(remaining)
              : photo ? fotoStatus : translateCatalog("ui.generationInProgress")}
      </Typography>
      {gosterilenGecen != null && (
        <Typography variant="caption" color="text.secondary">
          {isGecen != null ? translateCatalog("ui.elapsedTime") : translateCatalog("ui.comfyuiRunTime")}{" "}
          {sayac(gosterilenGecen)}
        </Typography>
      )}
    </Box>
  );
}

const kartAlan = { px: { xs: 1.5, sm: 2 }, py: 1.5 };

const ilerlemeAlan = {
  p: 2,
  borderRadius: "8px",
  bgcolor: "surface.s1",
  border: 1,
  borderColor: "divider",
};

function UretimAyarlari({
  oran: ratio,
  mp,
  piksel,
  model,
}: {
  oran?: string | null;
  mp?: number | null;
  piksel?: [number, number];
  model?: string | null;
}) {
  const oranName =
    ratio === "kaynak"
      ? "Kaynak oranı"
      : ratio;
  const cozunurluk = piksel ? (piksel[0] * piksel[1]) / 1e6 : mp;
  const bilgiler = [
    model && (IMAGE_MODEL_NAMES[model] ?? MODEL_NAMES[model] ?? model),
    oranName,
    piksel && piksel.join(" × "),
    cozunurluk &&
      cozunurluk.toLocaleString(getLocale(), { maximumFractionDigits: 2 }) + " MP",
  ].filter(Boolean);
  if (!bilgiler.length) return null;
  return (
    <Typography variant="body2" color="text.secondary" sx={{ mt: 0.5 }}>
      {bilgiler.join(" · ")}
    </Typography>
  );
}

function Ayrinti({
  baslik: title,
  children,
  ikon,
}: {
  baslik: string;
  children: React.ReactNode;
  ikon?: React.ReactNode;
}) {
  const [open, setOpen] = useState(false);
  const id = useId();
  return (
    <Box sx={{ borderTop: 1, borderColor: "divider" }}>
      <Button
        variant="ghost"
        fullWidth
        aria-expanded={open}
        aria-controls={id}
        onClick={() => setOpen(!open)}
        sx={{ justifyContent: "space-between", p: 0, pl: { xs: 1.5, sm: 2 }, minHeight: 44, borderRadius: 0, "&:hover": { bgcolor: "surface.s3" } }}
      >
        <Stack direction="row" alignItems="center" gap={1}>{ikon}{title}</Stack>
        <Box component="span" sx={{ display: "grid", placeItems: "center", alignSelf: "stretch", width: 42, minHeight: 44, borderLeft: 1, borderColor: "divider", color: open ? "primary.main" : "text.secondary", bgcolor: open ? "accentSofter" : "transparent" }}>
          <ChevronDown size={20} style={{ transform: open ? "rotate(180deg)" : undefined }} />
        </Box>
      </Button>
      <Collapse in={open} id={id}>
        <Box sx={{ p: { xs: 2, sm: 2.5 } }}>{children}</Box>
      </Collapse>
    </Box>
  );
}

function KayitIcerik({ satirlar }: { satirlar: string[] }) {
  useTranslation();
  return (
    <Box
      component="pre"
      sx={{
        m: 0,
        p: 2,
        maxHeight: 240,
        overflow: "auto",
        borderRadius: "6px",
        bgcolor: "surface.s1",
        typography: "mono",
        fontSize: 11.5,
        whiteSpace: "pre-wrap",
        color: "text.secondary",
      }}
    >
      {satirlar.length
        ? satirlar.map((s, i) => (
            <div
              key={i}
              style={
                /ÇÖKME|HATA/.test(s)
                  ? { color: "var(--legacy-hex-ec4647)" }
                  : /^(\S+ )?Planlı/.test(s)
                    ? { opacity: 0.55 }
                    : undefined
              }
            >
              {s}
            </div>
          ))
        : translateCatalog("ui.noRecordsYet")}
    </Box>
  );
}

export function PromptBox({
  baslik: title,
  metin: text,
}: {
  baslik: string;
  metin: string;
}) {
  useTranslation();
  const [open, setOpen] = useState(false);
  if (!text) return null;
  return (
    <Box>
      <Stack direction="row" alignItems="center" justifyContent="space-between">
        <Typography variant="label">{title}</Typography>
        <Tooltip title="Kopyala">
          <IconButton
            size="small"
            onClick={() =>
              navigator.clipboard?.writeText(text).then(
                () => showNotification(catalogText("additional.0bca556b1d6a")),
                () => showNotification(catalogText("additional.b8e72ed65781"), true),
              )
            }
            aria-label={`${title} kopyala`}
          >
            <Copy size={14} />
          </IconButton>
        </Tooltip>
      </Stack>
      <Typography
        onClick={() => setOpen(!open)}
        title={open ? "" : translateCatalog("ui.showAll")}
        sx={{
          fontSize: 13,
          lineHeight: 1.55,
          cursor: "pointer",
          color: "text.secondary",
          whiteSpace: "pre-wrap",
          ...(open
            ? {}
            : {
                display: "-webkit-box",
                WebkitLineClamp: 3,
                WebkitBoxOrient: "vertical",
                overflow: "hidden",
              }),
        }}
      >
        {text}
      </Typography>
    </Box>
  );
}

function VideoAyrinti({ o, satirlar }: { o: JobRecord; satirlar: string[] }) {
  useTranslation();
  const promptId = useId();
  const [sekme, setSekme] = useState(o.prompt || o.en ? "prompt" : "kayit");
  const [ingilizce, setIngilizce] = useState(false);
  const text = (ingilizce ? o.en : o.prompt) || o.en;
  return (
    <Panel sx={{ overflow: "hidden" }}>
      <Stack
        direction="row"
        justifyContent="space-between"
        alignItems="center"
        flexWrap="wrap"
        sx={{
          px: { xs: 1.5, sm: 2.5 },
          borderBottom: 1,
          borderColor: "divider",
        }}
      >
        <Tabs
          value={sekme}
          onChange={(_, value) => setSekme(value)}
          aria-label={translateCatalog("ui.jobDetails")}
        >
          <Tab
            value="prompt"
            label="Prompt"
            id={promptId + "-prompt"}
            aria-controls={promptId + "-panel"}
          />
          <Tab
            value="kayit"
            label={translateCatalog("ui.generationLog")}
            id={promptId + "-kayit"}
            aria-controls={promptId + "-panel"}
          />
        </Tabs>
        {sekme === "prompt" && text && (
          <Stack direction="row" gap={0.5} flexWrap="wrap" sx={{ py: 0.75 }}>
            {o.prompt && o.en && o.en !== o.prompt && (
              <>
                <Button
                  size="small"
                  variant={ingilizce ? "ghost" : "subtle"}
                  aria-pressed={!ingilizce}
                  onClick={() => setIngilizce(false)}
                >
                  {translateCatalog("ui.turkish")}
                </Button>
                <Button
                  size="small"
                  variant={ingilizce ? "subtle" : "ghost"}
                  aria-pressed={ingilizce}
                  onClick={() => setIngilizce(true)}
                >
                  {translateCatalog("ui.english")}
                </Button>
              </>
            )}
            <Button
              size="small"
              variant="outlined"
              startIcon={<Copy size={13} />}
              onClick={async () => {
                try {
                  await navigator.clipboard.writeText(text);
                  showNotification(catalogText("additional.0bca556b1d6a"));
                } catch {
                  showNotification(catalogText("additional.b8e72ed65781"), true);
                }
              }}
            >
              Kopyala
            </Button>
          </Stack>
        )}
      </Stack>
      <Box
        role="tabpanel"
        id={promptId + "-panel"}
        aria-labelledby={promptId + "-" + sekme}
        tabIndex={0}
        sx={kartAlan}
      >
        {sekme === "prompt" ? (
          <Typography
            variant="body2"
            sx={{
              whiteSpace: "pre-wrap",
              overflowWrap: "anywhere",
              maxHeight: 216,
              overflow: "auto",
              lineHeight: 1.7,
            }}
          >
            {text || translateCatalog("ui.thisJobHasNoPrompt")}
          </Typography>
        ) : (
          <KayitIcerik satirlar={satirlar} />
        )}
      </Box>
    </Panel>
  );
}

function h3ParcaAsamasi(log: string[], segment?: number) {
  const satirlar = log.map((s) => s.slice(10));
  if (satirlar.some((s) => s.startsWith("RIFE:"))) return "increasingFps";
  if (
    !segment ||
    satirlar.some((s) =>
      /^\[\d+\/\d+\] (kalan parcalar uretilmeyecek|calisan parca durduruldu)/.test(
        s,
      ),
    )
  )
    return "assemblingVideo";
  satirlar.reverse();
  const start = satirlar.findIndex((s) => /^\[\d+\/\d+\] H3 /.test(s));
  if (start < 0 || !satirlar[start].startsWith(`[${segment}/`)) return "preparing";
  const last = satirlar
    .slice(0, start)
    .find((s) => /^(H3 asama [123]\/3:|bitti,|asama 3:)/.test(s));
  if (last?.startsWith("H3 asama 1/")) return "preparingReferences";
  if (last?.startsWith("H3 asama 2/")) return "preparingSampling";
  if (last?.startsWith("H3 asama 3/")) return "decodingMedia";
  if (last?.startsWith("bitti,") || last?.startsWith("asama 3:"))
    return "savingFrames";
  return "preparing";
}

export function RunningPipeline({ o }: { o: JobRecord }) {
  useTranslation();
  const d = useStudioStatus((s) => s.d);
  const gizli = useUi((s) => !s.showMediaPreviews);
  const [selection, setSelection] = useState<number | null>(null);
  const segments = Array.from({ length: o.adet }, (_, i) => i + 1);
  const next = segments.find((i) => !o.biten.includes(i));
  const selected =
    selection === 0 || (selection != null && o.biten.includes(selection)) ? selection : null;
  const key = d?.anahtar;
  const h3Asama =
    o.model === "h3" ? h3ParcaAsamasi(d?.log ?? [], next) : null;
  const step = !h3Asama || h3Asama === "preparingSampling" ? d?.bekci?.adim : null;
  const preview = d?.onizleme;
  const ilkFrame = jobFileUrl(o.ad, "baslangic.png");
  const title =
    (o.ilk || o.prompt || o.ad).trim().split(/\r?\n/, 1)[0] || o.ad;
  const asama = key
    ? localizeReview("reviewedLabels.keyframeProgress", { current: key[0], total: key[1] })
    : next
      ? localizeReview("reviewedLabels.generatingSegment", { current: next })
      : localizeReview("reviewedLabels.segmentsComplete");
  const asamaYazisi =
    key || !h3Asama
      ? asama
      : next && h3Asama !== "assemblingVideo"
        ? localizeReview("reviewedLabels.segmentStage", { current: next, total: o.adet, stage: localizeReview("reviewedLabels." + h3Asama) })
        : localizeReview("reviewedLabels." + h3Asama);
  const framePath = (i: number, uzanti: "png" | "mp4") =>
    jobFileUrl(o.ad, `p${String(i).padStart(2, "0")}.${uzanti}`);
  const videoSelected = selected != null && selected > 0;
  const canli = selected == null && !!preview;
  const medyaStili = {
    width: "100%",
    height: "100%",
    display: "block",
    objectFit: "contain" as const,
    filter: gizli ? "blur(18px) saturate(.6)" : undefined,
  };
  return (
    <Stack gap={2}>
      <Panel sx={kartAlan}>
        <Stack gap={0.75} sx={{ mb: 2.5 }}>
          <Stack direction="row" alignItems="center" gap={1}>
            <Dot ton="is" nabiz />
            <Typography
              variant="body2"
              color="primary.main"
              sx={{ fontWeight: 600 }}
            >
              {translateCatalog("ui.generatingVideo")}
            </Typography>
          </Stack>
          <Typography
            component="h2"
            variant="h3"
            noWrap
            title={title}
            sx={{ fontSize: { xs: 20, sm: 27 } }}
          >
            {title}
          </Typography>
          <UretimAyarlari oran={o.oran} mp={o.mp} model={o.model} />
        </Stack>
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: {
              xs: "minmax(0, 1fr)",
              md: "minmax(0, 1.85fr) minmax(230px, 1fr)",
            },
            gap: 2,
          }}
        >
          <Box sx={{ gridRow: { xs: 2, md: 1 }, minWidth: 0 }}>
            <Box
              sx={{
                position: "relative",
                aspectRatio: "16/9",
                overflow: "hidden",
                borderRadius: "8px",
                border: 1,
                borderColor: "divider",
                bgcolor: "surface.s1",
              }}
            >
              {videoSelected && !gizli ? (
                <Box
                  component="video"
                  key={selected}
                  controls
                  playsInline
                  preload="metadata"
                  src={framePath(selected, "mp4")}
                  poster={framePath(selected, "png")}
                  aria-label={catalogText("additional.t7a118a890788", { v0: (selected) })}
                  sx={medyaStili}
                />
              ) : (
                <Box
                  component="img"
                  src={
                    videoSelected
                      ? framePath(selected, "png")
                      : canli
                        ? `/api/v1/jobs/preview?n=${preview}`
                        : ilkFrame
                  }
                  alt={
                    videoSelected
                      ? `Parça ${selected} son karesi`
                      : canli
                        ? translateCatalog("ui.previewFrameFromTheCurrentVideo")
                        : translateCatalog("ui.startingFrame")
                  }
                  sx={medyaStili}
                />
              )}
              <Stack
                direction="row"
                justifyContent="space-between"
                alignItems="start"
                gap={1}
                sx={{
                  position: "absolute",
                  inset: "10px 10px auto",
                  pointerEvents: "none",
                }}
              >
                <Typography
                  variant="caption"
                  sx={{
                    bgcolor: "surface.s1",
                    color: "text.primary",
                    px: 1.25,
                    py: 0.75,
                    borderRadius: "6px",
                  }}
                >
                  {videoSelected
                    ? catalogText("additional.t7a118a890788", { v0: (selected) })
                    : canli
                      ? translateCatalog("ui.livePreview")
                      : translateCatalog("ui.startingFrame")}
                </Typography>
                {selected != null && (
                  <Button
                    size="small"
                    variant="outlined"
                    onClick={() => setSelection(null)}
                    sx={{ bgcolor: "surface.s1", pointerEvents: "auto" }}
                  >
                    {translateCatalog("ui.backToLivePreview")}
                  </Button>
                )}
              </Stack>
            </Box>
            <Stack
              direction="row"
              gap={1}
              sx={{ mt: 1.25, overflowX: "auto", pb: 0.5 }}
              aria-label={translateCatalog("ui.videoSegments")}
            >
              {[0, ...segments].map((i) => {
                const bitti = o.biten.includes(i);
                const active = i !== 0 && i === next && !key;
                const secildi =
                  selected === i || (selected == null && (canli ? active : i === 0));
                const name = i === 0 ? translateCatalog("ui.start2") : catalogText("additional.t7a118a890788", { v0: (i) });
                const src =
                  i === 0
                    ? ilkFrame
                    : bitti
                      ? framePath(i, "png")
                      : active && preview
                        ? `/api/v1/jobs/preview?n=${preview}`
                        : null;
                return (
                  <Box
                    component="button"
                    type="button"
                    key={i}
                    disabled={i > 0 && !bitti && !active}
                    aria-pressed={secildi}
                    onClick={() => setSelection(active ? null : i)}
                    sx={{
                      position: "relative",
                      flex: "1 0 108px",
                      maxWidth: 190,
                      minWidth: 0,
                      p: 0,
                      border: 1,
                      borderColor: secildi ? "primary.main" : "divider",
                      borderRadius: "7px",
                      overflow: "hidden",
                      bgcolor: "surface.s1",
                      color: "text.primary",
                      cursor: "pointer",
                      textAlign: "left",
                      "&:disabled": {
                        cursor: "default",
                        color: "text.secondary",
                      },
                      "&:focus-visible": {
                        outline: "2px solid currentColor",
                        outlineOffset: -3,
                      },
                    }}
                  >
                    <Box
                      sx={{
                        aspectRatio: "16/8",
                        display: "grid",
                        placeItems: "center",
                        overflow: "hidden",
                      }}
                    >
                      {src ? (
                        <Box
                          component="img"
                          src={src}
                          alt=""
                          sx={{ ...medyaStili, objectFit: "cover" }}
                        />
                      ) : (
                        <Film size={18} aria-hidden />
                      )}
                    </Box>
                    <Stack
                      direction="row"
                      gap={0.75}
                      alignItems="center"
                      sx={{ px: 1, py: 0.5 }}
                    >
                      {bitti && <Play size={11} aria-hidden />}
                      <Typography variant="caption" color="inherit">
                        {name}
                        {active && localizeReview("reviewedUi.312f3d66a1a6")}
                      </Typography>
                    </Stack>
                  </Box>
                );
              })}
            </Stack>
          </Box>
          <Stack
            sx={{
              ...ilerlemeAlan,
              gridRow: 1,
              gridColumn: { xs: 1, md: 2 },
              p: { xs: 2, sm: 2.5 },
            }}
            gap={2}
          >
            <SurePaneli tur="zincir" />
            <Box>
              {key ? (
                <LinearProgress
                  aria-label={translateCatalog("ui.keyframeGeneration")}
                  sx={{ height: 6, borderRadius: 3 }}
                />
              ) : (
                <PreviewStrips
                  adet={o.adet}
                  biten={(i) => o.biten.includes(i)}
                  simdi={next}
                />
              )}
              <Box sx={{ mt: 1.75 }}>
                {d?.uretim_telemetri ? <GenerationStatus data={d.uretim_telemetri} bar /> :
                  <Typography sx={{ fontWeight: 600, fontSize: 15 }}>{asamaYazisi}</Typography>}
              </Box>
              <Typography variant="body2" sx={{ mt: 0.5 }}>
                {o.biten.length} / {o.adet} {catalogText("additional.f1b7c8727808")}
                {!d?.uretim_telemetri && step && ` · Adım ${step.v}/${step.max}`}
              </Typography>
            </Box>
            <Typography
              variant="caption"
              sx={{ borderTop: 1, borderColor: "divider", pt: 1.5 }}
            >
              {MODEL_NAMES[o.model] ?? o.model} · {o.toplam_sn} sn · {o.taban_fps}{" "}
              fps
              {o.model === "h3" && o.mp != null && ` · ${o.mp} MP`}
              {" · "}
              {formatTimestamp(o.ad)}
            </Typography>
            <Stack direction="row" flexWrap="wrap" gap={1} sx={{ mt: "auto" }}>
              {o.biten.length > 0 && o.biten.length < o.adet && (
                <Button
                  variant="outlined"
                  size="small"
                  onClick={async () => {
                    if (
                      !(await confirmAction(
                        `Çalışan parça iptal edilir. Biten ${o.biten.length} parça birleştirilip ara kareler eklenir; zincir ${o.biten.length} parçalık bitmiş sayılır.`,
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
                variant="subtle"
                color="error"
                size="small"
                startIcon={<Square size={13} />}
                onClick={async () => {
                  if (
                    !(await confirmAction(
                      catalogText("additional.eb7c45cf5c1a"),
                      "Durdur",
                      true,
                    ))
                  )
                    return;
                  await runWithNotification(() => stopJob(), "Durduruluyor…");
                }}
              >
                Durdur
              </Button>
            </Stack>
          </Stack>
        </Box>
        <Box sx={{ "&:not(:empty)": { mt: 2 } }}>
          <KeyframeStrip o={o} calisiyor />
        </Box>
      </Panel>
      <VideoAyrinti
        o={o}
        satirlar={(d?.log || []).map((s) =>
          s.replace(/(\[\d+\/\d+\] \d+ kare): .*/, "$1"),
        )}
      />
    </Stack>
  );
}

// Zincir disi is (gorsel, ses, buyut...): isler.js yanCiz
export function BackgroundJob() {
  useTranslation();
  const d = useStudioStatus((s) => s.d);
  const [closed, setKapali] = useState(() => {
    try {
      return localStorage.getItem("zincir_yan_kapali") || "";
    } catch {
      return "";
    }
  });
  const y = d?.yan;
  const settings = y?.is_ayar;
  const identity = y?.sonuc || y?.hata || "";
  if (!y || !(y.calisiyor || (y.tur && y.hata && identity !== closed)))
    return null;
  const close = () => {
    setKapali(identity);
    try {
      localStorage.setItem("zincir_yan_kapali", identity);
    } catch {
      /* */
    }
  };
  const telemetry = d?.uretim_telemetri;
  const node = telemetry?.sinif ?? "";
  const phase = /Save/i.test(node) ? 3 : /Decode/i.test(node) ? 2 : /Sampler/i.test(node) ? 1 : node ? 0 : -1;
  const imageJob = /gorsel|duzenle|foto|image|krea/i.test(`${y.tur ?? ""} ${settings?.model ?? ""}`);
  const title = imageJob ? "Görsel üretimi" : (JOB_TYPE_NAMES[y.tur ?? ""] || y.tur || "Üretim");
  const previewRatio = settings?.piksel ? settings.piksel[0] / Math.max(1, settings.piksel[1]) : 4 / 3;
  return (
    <Panel sx={{ overflow: "hidden", borderTop: 1, borderTopColor: "divider", bgcolor: "background.paper" }}>
      <Box sx={{ ...kartAlan, display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: y.calisiyor ? "minmax(120px, 190px) minmax(0, 1fr) minmax(140px, 175px)" : "minmax(0, 1fr)" }, gap: 2, alignItems: "stretch" }}>
        {y.calisiyor && (
          <Box sx={{ alignSelf: "center", minWidth: 0 }}>
            <Box sx={{ aspectRatio: Math.max(0.75, Math.min(2.4, previewRatio)), maxHeight: 150, display: "grid", placeItems: "center", overflow: "hidden", bgcolor: "surface.s1", borderRadius: "4px" }}>
              {d?.onizleme ? (
                <Box component="img" src={`/api/v1/jobs/preview?n=${d.onizleme}`} alt={translateCatalog("ui.livePreview")} sx={{ width: "100%", height: "100%", maxHeight: 150, objectFit: "contain" }} />
              ) : (
                <Box sx={{ color: "text.disabled" }}>{imageJob ? <ImageIcon size={28} /> : <Film size={28} />}</Box>
              )}
            </Box>
          </Box>
        )}
        <Stack gap={1} sx={{ minWidth: 0, justifyContent: "center" }}>
          <Stack direction="row" alignItems="center" gap={1}>
            <Dot ton={y.calisiyor ? "is" : "kotu"} nabiz={y.calisiyor} />
            <Typography variant="caption" sx={{ fontWeight: 600, color: y.calisiyor ? "text.secondary" : "error.main" }}>
              {y.calisiyor ? translateCatalog("ui.generating") : localizeExisting("notificationUi.error")}
            </Typography>
          </Stack>
          <Typography variant="h3" noWrap title={settings?.baslik} sx={{ fontSize: { xs: 18, sm: 22 }, fontWeight: 600 }}>{title}</Typography>
          <UretimAyarlari oran={settings?.oran} piksel={settings?.piksel} model={settings?.model} />
          {!!telemetry?.loralar?.length && (
            <Stack direction="row" gap={0.75} flexWrap="wrap" alignItems="center">
              <Typography variant="caption" color="text.secondary">LoRA</Typography>
              {telemetry.loralar.map(({ dosya: file, guc: strength, bolgesel }, i) => (
                <Typography key={`${file}-${i}`} variant="caption" title={file}
                  sx={{ px: 0.75, py: 0.25, border: 1, borderColor: "divider", borderRadius: 1, overflowWrap: "anywhere" }}>
                  {file.split(/[\\/]/).at(-1)?.replace(/\.safetensors$/i, "")}
                  {strength != null && ` × ${strength.toLocaleString(getLocale())}`}
                  {bolgesel && localizeReview("reviewedUi.34396f3e59a5")}
                </Typography>
              ))}
            </Stack>
          )}
          {telemetry?.ornekleyiciler?.map((s, i, tumu) => (
            <Typography key={i} variant="caption" color="text.secondary" sx={{ overflowWrap: "anywhere" }}>
              {[
                tumu.length > 1 && `Örnekleyici ${i + 1}`,
                s.steps != null && `${s.steps} adım`,
                s.sampler_name,
                s.scheduler,
                s.cfg != null && `CFG ${s.cfg}`,
                s.denoise != null && s.denoise !== 1 && `Denoise ${s.denoise}`,
                s.seed != null && `Seed ${s.seed}`,
              ].filter(Boolean).join(" · ")}
            </Typography>
          ))}
          {y.calisiyor && imageJob && phase >= 0 && (
            <Box sx={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 1.25, mt: 0.5 }}>
              {["Hazırlık", "Sampling", "Decode", "Kayıt"].map((label, i) => (
                <Typography key={label} variant="caption" sx={{ color: i === phase ? "text.primary" : "text.secondary", fontWeight: i === phase ? 700 : 400, opacity: i > phase ? 0.55 : 1 }}>
                  {i > 0 && " / "}{label}
                </Typography>
              ))}
            </Box>
          )}
          {y.calisiyor && (telemetry ? <GenerationStatus data={telemetry} bar compact /> : y.parca ? (
            <PreviewStrips adet={y.parca[1]} biten={(i) => i < y.parca![0]} simdi={y.parca[0]} />
          ) : (
            <Box>
              <Typography variant="caption" color="text.secondary">{BACKGROUND_JOB_STATUS[y.tur ?? ""] || translateCatalog("ui.inProgress")}</Typography>
              <LinearProgress aria-label={translateCatalog("ui.inProgress")} sx={{ height: 4, mt: 1, borderRadius: 2 }} />
            </Box>
          ))}
          {y.hata && <Typography color="error.main" variant="body2">{y.hata}</Typography>}
          {!y.calisiyor && <Button size="small" variant="outlined" onClick={close}>Kapat</Button>}
        </Stack>
        {y.calisiyor && (
          <Stack alignItems="center" justifyContent="center" gap={1.5} sx={{ textAlign: "center", borderTop: { xs: 1, md: 0 }, borderColor: "divider", pt: { xs: 1, md: 0 }, pl: { xs: 0, md: 2 } }}>
            <SurePaneli tur="yan" />
            {!["sbs", "foto", "video_elif"].includes(y.tur ?? "") && (
              <Button variant="subtle" color="error" size="small" startIcon={<Square size={13} />} onClick={async () => {
                if (!(await confirmAction(catalogText("additional.be982b0776a8"), "Durdur", true))) return;
                await runWithNotification(() => stopJob(), "Durduruluyor…");
                refreshStatus();
              }}>Durdur</Button>
            )}
          </Stack>
        )}
      </Box>
      {(settings?.prompt || y.calisiyor) && (
        <Ayrinti baslik={catalogText("live.details")} ikon={<FileText size={15} />}>
          <Box sx={{ display: "grid", gridTemplateColumns: { xs: "minmax(0, 1fr)", md: settings?.prompt && y.calisiyor ? "minmax(0, 1fr) minmax(0, 1fr)" : "minmax(0, 1fr)" }, gap: 2 }}>
            {settings?.prompt && (
              <Box sx={{ minWidth: 0 }}>
                <UretimAyarlari oran={settings.oran} piksel={settings.piksel} model={settings.model} />
                <PromptBox key={y.sira_id} baslik="Prompt" metin={settings.prompt} />
              </Box>
            )}
            {y.calisiyor && (
              <Box sx={{ minWidth: 0, borderLeft: { xs: 0, md: settings?.prompt ? 1 : 0 }, borderColor: "divider", pl: { xs: 0, md: settings?.prompt ? 2 : 0 } }}>
                <Stack direction="row" alignItems="center" gap={1} sx={{ mb: 1 }}>
                  <ScrollText size={15} />
                  <Typography variant="label">{translateCatalog("ui.generationLog")}</Typography>
                </Stack>
                <KayitIcerik satirlar={(d?.log || []).map((s) => s.replace(/((?:Bolgesel gorsel ciziliyor|Gorsel ciziliyor|Gorsel duzenleniyor|Anahtar kare) \([^)]*\)): .*/i, "$1")).filter((s) => !settings?.prompt || !s.includes(settings.prompt))} />
              </Box>
            )}
          </Box>
        </Ayrinti>
      )}
      {y.seri?.length > 0 && (y.seri.length > 1 || y.calisiyor) && (
        <Box sx={{ ...kartAlan, pt: 0 }}>
          <Typography variant="label" component="div" sx={{ mb: 1.5 }}>
            {catalogText("additional.dc5467502bbb")}{y.seri.length})
          </Typography>
          <Stack direction="row" gap={1.5} flexWrap="wrap">
            {y.seri.map((s) => (
              <Cover
                key={s}
                src={"/kapak" + outputUrl(s)}
                oran={3 / 4}
                sx={{ width: 72 }}
                onClick={() => window.open(outputUrl(s))}
              />
            ))}
          </Stack>
        </Box>
      )}

    </Panel>
  );
}
