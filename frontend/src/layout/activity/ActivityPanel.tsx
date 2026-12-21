import { useTranslation } from "react-i18next";
import { font } from "../../theme/fonts";
import { RadioDock } from "../radio/RadioDock/RadioDock";
import { useId, useState } from "react";
import { Box, Typography } from "@mui/material";
import { AudioLines, Music2, Play, Pause } from "lucide-react";
import { useAudioGallery, useAlbumCover, type AudioItem } from "../../pages/media/AudioGallery";
import { useRadio } from "../../state/radio";
import { Cover } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { BACKGROUND_JOB_STATUS } from "../../lib/constants";
import { useSecondTicker } from "../../lib/hooks";
import { getH3SamplingTimeRemaining, getRemainingSeconds, useStudioStatus } from "../../state/status";
import { useUi } from "../../state/ui";
import { toVisibleMedia, useMediaViewer } from "../../pages/media/media";
import { navigateToSection } from "../../router/navigate";
import { GpuCore } from "./GpuCore";
import { getH3WaitingStage, GenerationStatus } from "../../components/GenerationStatus";
import { ActiveTaskSummary } from "./ActiveTaskSummary";

const accentColor = "#cf6671";
const link = {
  border: 0,
  background: "none",
  color: "text.secondary",
  cursor: "pointer",
  p: 0,
  font: "inherit",
  "&:hover": { color: accentColor },
  "&:focus-visible": { outline: `1px solid ${accentColor}` },
};
function clock(sn?: number | null) {
  if (sn == null || !Number.isFinite(sn)) return "—";
  const n = Math.max(0, Math.ceil(sn));
  return [
    ...(n >= 3600 ? [Math.floor(n / 3600)] : []),
    Math.floor(n / 60) % 60,
    n % 60,
  ]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
}
function gaugeSwing(visible: boolean, delay: number, heavy = false) {
  const amplitude = heavy ? 7 : 12;
  return {
    transformOrigin: "50% 0%",
    animation: visible
      ? `core-swing-in ${heavy ? 920 : 760}ms ease-in-out ${delay}ms both`
      : `core-swing-out 420ms ease-in both`,
    "@keyframes core-swing-in": {
      "0%": { transform: `translateX(12px) rotate(${-amplitude}deg)` },
      "35%": { transform: `translateX(0) rotate(${amplitude * 0.55}deg)` },
      "62%": { transform: `rotate(${-amplitude * 0.25}deg)` },
      "82%": { transform: `rotate(${amplitude * 0.1}deg)` },
      "100%": { transform: "none" },
    },
    "@keyframes core-swing-out": {
      "0%": { transform: "none" },
      "40%": { transform: `rotate(${amplitude * 0.25}deg)` },
      "100%": { transform: `translateX(-10px) rotate(${-amplitude}deg)` },
    },
    "@media (prefers-reduced-motion: reduce)": { animation: "none" },
  };
}
function FlipDigit({ digit }: { digit: string }) {
  const [frame, setFrame] = useState({ current: digit, previous: digit });
  if (frame.current !== digit) {
    setFrame({ current: digit, previous: frame.current });
  }
  const changed = frame.current !== frame.previous;
  const half = (value: string, top: boolean, moving = false) => (
    <Box sx={{
      position: "absolute", left: 0, right: 0, height: "50%",
      top: top ? 0 : "50%", overflow: "hidden",
      background: top ? "linear-gradient(#39232a, #29151d)" : "linear-gradient(#211017, #170a10)",
      transformOrigin: top ? "bottom center" : "top center",
      backfaceVisibility: "hidden", zIndex: moving ? (top ? 4 : 3) : 1,
      ...(moving ? {
        animation: top ? "flap-close 160ms ease-in forwards" : "flap-open 180ms 160ms ease-out both",
        "@media (prefers-reduced-motion: reduce)": { display: "none" },
      } : {}),
    }}>
      <Box sx={{ position: "absolute", left: 0, right: 0, height: "20px",
        top: top ? 0 : "-10px", display: "grid", placeItems: "center",
        color: "#ead1a7", fontFamily: font.mono, fontSize: 17, lineHeight: 1,
        fontVariantNumeric: "tabular-nums" }}>{value}</Box>
    </Box>
  );
  return (
    <Box aria-hidden="true" sx={{
      position: "relative", width: "13px", height: "22px", perspective: "70px",
      border: "1px solid #9b7548", borderRadius: "2px", boxSizing: "border-box",
      background: "#170a10", boxShadow: "0 1px 2px #0008",
      "@keyframes flap-close": { from: { transform: "rotateX(0deg)" }, to: { transform: "rotateX(-90deg)", visibility: "hidden" } },
      "@keyframes flap-open": { from: { transform: "rotateX(90deg)" }, to: { transform: "rotateX(0deg)" } },
      "&::after": { content: '""', position: "absolute", left: 0, right: 0,
        top: "50%", height: "1px", bgcolor: "#100609", zIndex: 5, pointerEvents: "none" },
    }}>
      {half(frame.current, true)}
      {half(frame.current, false)}
      {changed && (
        <Box key={frame.current} sx={{ position: "absolute", inset: 0,
          "@keyframes flap-under": { from: { visibility: "visible" }, to: { visibility: "hidden" } },
        }}>
          <Box sx={{ position: "absolute", inset: 0, animation: "flap-under 160ms steps(1, end) forwards",
            "@media (prefers-reduced-motion: reduce)": { display: "none" } }}>
            {half(frame.previous, false)}
          </Box>
          {half(frame.previous, true, true)}
          {half(frame.current, false, true)}
        </Box>
      )}
    </Box>
  );
}
function FlipCountdown({ value, sampling = false }: { value: string; sampling?: boolean }) {
  const { t } = useTranslation();
  const label = sampling ? t("live.samplingTime") : t("live.remaining");
  return (
    <Box role="timer" aria-label={`${label}: ${value}`} title={label}
      sx={{ display: "flex", alignItems: "center", gap: "2px", flexShrink: 0 }}>
      {value.split("").map((digit, i) => digit === ":" ? (
        <Box key={i} aria-hidden="true" sx={{ color: "#c6a16a", fontSize: 15, lineHeight: 1 }}>:</Box>
      ) : <FlipDigit key={i} digit={digit} />)}
    </Box>
  );
}
function ProductionGauge({ progress }: { progress: number | null }) {
  const { t } = useTranslation();
  const amount = Math.min(100, Math.max(0, progress ?? 0));
  return (
    <Box component="svg" viewBox="0 0 280 48" role="img"
      aria-label={progress == null ? t("live.waitProgress") : t("live.progress", { percent: Math.round(progress) })}
      sx={{ display: "block", width: "100%", maxWidth: 190, mx: "auto" }}>
      <defs>
        <linearGradient id="production-brass" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#f1d29a" /><stop offset=".24" stopColor="#ad824a" />
          <stop offset=".48" stopColor="#513019" /><stop offset=".72" stopColor="#d7af70" /><stop offset="1" stopColor="#76502d" />
        </linearGradient>
        <linearGradient id="production-ruby" x1="0" y1="0" x2="0" y2="1">
          <stop stopColor="#b84650" /><stop offset=".22" stopColor="#8b1b30" />
          <stop offset=".55" stopColor="#760e24" /><stop offset="1" stopColor="#30040d" />
        </linearGradient>
        <clipPath id="production-glass"><rect x="38" y="20" width="204" height="8" rx="2" /></clipPath>
      </defs>
      {[0, 1].map((i) => (
        <g key={i} transform={i === 0 ? "translate(35 24)" : "translate(245 24) scale(-1 1)"} stroke="url(#production-brass)" strokeWidth=".9">
          <path d="M4 0 C-12 -2 -23 -18 -12 -19 C-3 -20 -5 -9 -11 -12 C-17 -15 -7 -17 -9 -13 M4 0 C-12 2 -23 18 -12 19 C-3 20 -5 9 -11 12 C-17 15 -7 17 -9 13" fill="none" />
          {[1, -1].map((sign) => (
            <g key={sign} transform={`scale(1 ${sign})`} fill="url(#production-brass)">
              <path d="M-2 0 Q-18 -4 -21 -12 Q-10 -11 -2 0Z M-10 -4 Q-27 -3 -29 -8 Q-18 -10 -10 -4Z M2 0 Q-4 -17 2 -18 Q8 -10 2 0Z" />
            </g>
          ))}
          <path d="M-29 0 L-24 -3 L-19 0 L-24 3Z" fill="#a8824e" />
        </g>
      ))}
      <path d="M35 18 H245 M35 30 H245" stroke="url(#production-brass)" strokeWidth="1.5" />
      <path d="M40 16 H240 M40 32 H240" stroke="#977044" strokeWidth=".6" strokeDasharray="1 2" />
      <rect x="38" y="20" width="204" height="8" rx="2" fill="#2a1016" />
      <g clipPath="url(#production-glass)">
        <Box component="rect" x="38" y="20" width={progress == null ? 42 : 204 * amount / 100} height="8" fill="url(#production-ruby)"
          sx={{ transition: "width 500ms ease", animation: progress == null ? "crystal-flow 2.4s ease-in-out infinite alternate" : "none",
            "@keyframes crystal-flow": { from: { transform: "translateX(-42px)" }, to: { transform: "translateX(204px)" } },
            "@media (prefers-reduced-motion: reduce)": { animation: "none", transition: "none" } }} />
        <path d="M40 21 H240" stroke="#d77d80" strokeWidth=".7" opacity=".35" />
      </g>
      {[35, 245].map((x) => (
        <path key={x} d={`M${x} 15 l3 4 v10 l-3 4 l-3 -4 v-10Z`} fill="url(#production-brass)" stroke="#d2ae74" strokeWidth=".6" />
      ))}
    </Box>
  );
}
function MiniGauge({ label, value, fraction, tooltip, sublabel }: {
  label: string; value: string; fraction: number | null; tooltip?: string; sublabel?: string;
}) {
  const id = useId().replace(/[^a-zA-Z0-9_-]/g, "");
  const angle = -70 + 140 * Math.min(1, Math.max(0, fraction ?? 0));
  return (
    <Box title={tooltip ?? `${label}: ${value}`} sx={{ textAlign: "center" }}>
      <svg viewBox="0 0 100 100" role="img" aria-label={`${label}: ${value}`}
        style={{ display: "block", width: "100%", height: "auto", overflow: "visible" }}>
        <defs>
          <path id={`${id}-title`} d="M14 50 A36 36 0 0 1 86 50" />
        </defs>
        {fraction != null && (
          <g transform={`rotate(${angle} 50 50)`}>
            <path d="M50 21 L54 39 L52 47 L55 52 L50 56 L45 52 L48 47 L46 39Z"
              fill="#f6d18b" stroke="#805122" strokeWidth="1.5" />
          </g>
        )}
        <circle cx="50" cy="50" r="4" fill="#8f2632" stroke="#f2ce87" strokeWidth="1.5" />
        <text textAnchor="middle" fill="#f3ce8d" fontSize="17" fontWeight="700"
          letterSpacing=".8" stroke="#260b10" strokeWidth="2" paintOrder="stroke">
          <textPath href={`#${id}-title`} startOffset="50%">{label}</textPath>
        </text>
        <text x="50" y={sublabel ? 73 : 77} textAnchor="middle" fill="#fff0c7" fontFamily={font.mono}
          fontSize={value.length > 5 ? 21 : 26} fontWeight="800" stroke="#260b10" strokeWidth="2.5" paintOrder="stroke">{value}</text>
        {sublabel && <text x="50" y="88" textAnchor="middle" fill="#f3ce8d" fontSize="12" fontWeight="700">{sublabel}</text>}
      </svg>
    </Box>
  );
}
function RecentAlbumCover({ item, active }: { item: AudioItem; active: boolean }) {
  const { t } = useTranslation();
  const { src, fallback } = useAlbumCover(item);
  if (!src) return <><Music2 size={22} /><Typography component="span" sx={{ fontSize: 10 }}>{t("create.muzik")}</Typography></>;
  return <>
    <Box component="img" src={src} alt="" onError={e => {
      if (fallback && e.currentTarget.getAttribute("src") !== fallback) e.currentTarget.src = fallback;
    }} sx={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }} />
    <Box className="recent-album-action" sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", bgcolor: "#0007", color: "#efd8ae", opacity: active ? 1 : 0, transition: "opacity 180ms" }}>
      {active ? <Pause size={24} fill="currentColor" /> : <Play size={24} fill="currentColor" />}
    </Box>
  </>;
}

export function ActivityPanel({ visible = true }: { visible?: boolean }) {
  const { t, i18n } = useTranslation();
  useSecondTicker();
  const d = useStudioStatus((s) => s.d),
    an = useStudioStatus((s) => s.an),
    connected = useStudioStatus((s) => s.baglanti);
  const audio = useAudioGallery();
  const current = useRadio((s) => s.queue[s.index]?.path);
  const playing = useRadio((s) => s.playing);
  const galeri = useStudioStatus((s) => s.galeri),
    gizli = !useUi((s) => s.showMediaPreviews),
    open = useMediaViewer((s) => s.ac);
  const queue = d?.sira ?? [],
    chain = !!(d?.calisiyor && d.is_),
    job = chain ? d?.is_ : null,
    yan = !chain && d?.yan?.calisiyor ? d.yan : null;
  const active = !!(chain || yan || d?.comfy_mesgul || d?.lora_egitim);
  const settings = yan?.is_ayar;
  const model = job?.model || settings?.model,
    ratio = job?.oran || settings?.oran;
  const mp =
    job?.mp ?? (settings?.piksel ? (settings.piksel[0] * settings.piksel[1]) / 1e6 : null);
  const sampling = chain && connected && d?.uretim_telemetri?.asama === "h3_sampling";
  const remaining = sampling ? getH3SamplingTimeRemaining(d?.uretim_telemetri) :
    connected && (chain || yan)
      ? getRemainingSeconds(d, an, chain ? "zincir" : "yan")
      : null;
  const telemetry = connected ? d?.uretim_telemetri : null;
  const step = telemetry ? telemetry.adim : d?.bekci?.adim,
    progress =
      step && step.max > 0
        ? Math.min(100, Math.max(0, (100 * step.v) / step.max))
        : null;
  const hardware = connected ? d?.hardware : undefined;
  const temperatures = hardware?.temperatures;
  const vramUsed = hardware?.vram_used_gb;
  const ramUsed = hardware?.ram_total_gb != null && hardware.ram_free_gb != null
    ? Math.max(0, hardware.ram_total_gb - hardware.ram_free_gb)
    : hardware?.ram_total_gb != null && hardware.ram_pct != null
      ? hardware.ram_total_gb * hardware.ram_pct / 100 : null;
  const tempLabel = (value?: number) =>
    value == null ? "—" : `${Math.round(value)}°C`;
  // Indicative reference points for display priority. Actual limits vary by device.
  const thermalCandidates = [
    { key: "GPU_HOTSPOT" as const, label: "HOTSPOT", reference: 105 },
    { key: "VRAM" as const, label: "VRAM", reference: 95 },
    { key: "GPU" as const, label: "GPU", reference: 85 },
    { key: "CPU" as const, label: "CPU", reference: 95 },
  ].flatMap(sensor => {
    const value = temperatures?.[sensor.key];
    return value != null && Number.isFinite(value) && value > 0 && value < 150 ? [{ ...sensor, value }] : [];
  });
  const thermalFocus = thermalCandidates.reduce<(typeof thermalCandidates)[number] | undefined>(
    (best, sensor) => !best || sensor.reference - sensor.value < best.reference - best.value ? sensor : best,
    undefined,
  );
  const gpuLoad = hardware?.gpu_pct;
  const last = [
    ...galeri
      .filter((g) => g.yol || g.is_)
      .slice(0, 9)
      .map(toVisibleMedia)
      .map((g) => ({
        kind: "visual" as const,
        visual: g,
        time: g.oge?.zaman ?? 0,
      })),
    ...audio.items
      .slice(0, 9)
      .map((a) => ({ kind: "audio" as const, audio: a, time: a.time })),
  ]
    .sort((a, b) => b.time - a.time)
    .slice(0, 3);
  return (
    <Box
      component="aside"
      className="theater-activity"
      aria-label={t("live.panel")}
      sx={{
        width: "100%",
        minWidth: 0,
        maxWidth: "100%",
        alignSelf: "stretch",
        boxSizing: "border-box",
        flex: "1 1 0",
        height: "100%",
        minHeight: 0,
        border: 0,
        bgcolor: "transparent",
        position: "relative",
        isolation: "isolate",
        "&::before": {
          content: '""',
          position: "absolute",
          inset: 0,
          zIndex: -1,
          pointerEvents: "none",
          background: "url('/images/live-core-velvet.webp') center top / cover no-repeat",
          filter: "brightness(0.48)",
          maskImage: "linear-gradient(to right, #000 0%, #000 calc(100% - 120px), transparent calc(100% - 20px), transparent 100%)",
        },
        borderRadius: 0,
        overflowY: "hidden",
        overflowX: "hidden",
        display: "flex",
        flexDirection: "column",
        "& > *": { flexShrink: 0, minWidth: 0, maxWidth: "100%", boxSizing: "border-box" },
        "& .MuiLinearProgress-root": { height: 2, border: "0 !important", backgroundColor: "#634532" },
        "& .MuiLinearProgress-bar": { backgroundColor: "#c4a06b" },
      }}
    >
      <Box sx={{ flex: "1 1 0 !important", minHeight: 0, overflowY: "auto", overflowX: "hidden" }}>
      <Box className="theater-core-heading" sx={{ p: 2, background: "transparent !important" }}>
        <Typography
          sx={{
            fontSize: 23,
            fontFamily: font.milonga,
            color: "#efd8ae",
            fontWeight: 400,
            letterSpacing: 1,
            lineHeight: 1.2,
            textAlign: "center",
          }}
        >
          <Box component="span" sx={{ color: "#ad8051", mx: 0.75 }}>
            ✧
          </Box>
          {t("live.title")}
          <Box component="span" sx={{ color: "#ad8051", mx: 0.75 }}>
            ✧
          </Box>
        </Typography>
        <Typography
          sx={{
            fontSize: 10,
            letterSpacing: 1.7,
            color: "#c7ae92",
            textAlign: "center",
            mb: 0.75,
          }}
        >
          {t("live.gpuLoad")}
        </Typography>
        <Box sx={gaugeSwing(visible, 0, true)}>
          <GpuCore load={gpuLoad}>
          <Box sx={{ position: "absolute", inset: 0, pointerEvents: "none",
            "& > *": { position: "absolute", width: "26%",
              transform: "translate(-50%, -50%)", pointerEvents: "auto" },
            "& > :nth-of-type(1)": { left: "28.6%", top: "44.5%" },
            "& > :nth-of-type(2)": { left: "71.4%", top: "44.5%" },
            "& > :nth-of-type(3)": { left: "50%", top: "69.8%" },
          }}>
          <MiniGauge label="VRAM" value={vramUsed != null ? `${vramUsed.toFixed(1)} GB` : "—"}
            fraction={vramUsed != null && hardware?.vram_total_gb && hardware.vram_total_gb > 0 ? vramUsed / hardware.vram_total_gb : null}
            tooltip={vramUsed != null ? t("live.dedicatedMemory", { gb: vramUsed.toLocaleString(i18n.resolvedLanguage) }) + (hardware?.vram_shared_gb != null ? t("live.sharedMemory", { gb: hardware.vram_shared_gb.toLocaleString(i18n.resolvedLanguage) }) : "") : undefined} />
          <MiniGauge label="RAM" value={ramUsed != null ? `${ramUsed.toFixed(1)} GB` : "—"}
            fraction={hardware?.ram_pct == null ? null : hardware.ram_pct / 100}
            tooltip={hardware?.ram_free_gb != null ? t("live.freeRam", { gb: hardware.ram_free_gb.toLocaleString(i18n.resolvedLanguage, { maximumFractionDigits: 1 }) }) : undefined} />
          <MiniGauge label={t("live.temperature")} value={tempLabel(thermalFocus?.value)} sublabel={thermalFocus?.label}
            fraction={thermalFocus ? thermalFocus.value / thermalFocus.reference : null}
            tooltip={`${t("live.thermalPriority")}\nGPU: ${tempLabel(temperatures?.GPU)} · Hotspot: ${tempLabel(temperatures?.GPU_HOTSPOT)} · VRAM: ${tempLabel(temperatures?.VRAM)} · CPU: ${tempLabel(temperatures?.CPU)}`} />
          </Box>
          </GpuCore>
        </Box>
      </Box>
      <ActiveTaskSummary />
      {active && (
        <Box sx={{ mx: "12px", mt: "10px", mb: "6px", pr: "6px", py: 0.5, minWidth: 0 }}>
          <Stack direction="row" alignItems="center" gap="9px">
            {!!d?.onizleme && (chain || yan) && (
              <Cover
                src={`/api/v1/jobs/preview?n=${d.onizleme}`}
                gizli={gizli}
                oran={3 / 4}
                sx={{ width: 52, flexShrink: 0, borderRadius: 0, border: "1px solid #b18b56", outline: "1px solid #775332", outlineOffset: "2px", transform: "rotate(-1.5deg)", boxShadow: "0 2px 5px #0008" }}
              />
            )}
            <Box sx={{ flex: 1, minWidth: 0 }}>
              <Stack direction="row" alignItems="center" justifyContent="space-between" gap={1}>
              <Typography
                component="button"
                onClick={() => navigateToSection("kuyruk")}
                title={d?.active_draft_label?.draft_description}
                sx={{ ...link, display: "block", maxWidth: "100%", overflow: "hidden",
                  textOverflow: "ellipsis", whiteSpace: "nowrap", textAlign: "left",
                  fontFamily: font.milonga, fontSize: 12, fontWeight: 400, letterSpacing: "1px", color: "#efe4d2" }}
              >
                {d?.active_draft_label?.draft_title || model?.toUpperCase() || settings?.baslik || t("live.details")}
              </Typography>
                <FlipCountdown sampling={sampling} value={remaining != null && remaining > 0 ? clock(remaining) : "—"} />
              </Stack>
              <Typography sx={{ fontSize: 10, letterSpacing: ".4px", color: "#c5aa89", overflowWrap: "anywhere" }}>
                {[
                  chain ? t("create.video") : yan ? t(`jobs.${yan.tur}`, { defaultValue: yan.tur ?? "" }) : d?.lora_egitim ? t("create.egitim") : "COMFYUI",
                  model && d?.active_draft_label?.draft_title?.toLowerCase() !== model.toLowerCase() && d?.active_draft_label?.draft_title ? model : null, mp != null ? `${Number(mp.toFixed(2))} MP` : null, ratio === "kaynak" ? null : ratio,
                ].filter(Boolean).join(" · ")}
              </Typography>
              <ProductionGauge progress={progress} />
              <Stack alignItems="center" sx={{ textAlign: "center" }}>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  {telemetry ? <GenerationStatus data={telemetry} compact titleOnly /> : (
                    <Typography sx={{ fontSize: 11, color: "#c5aa89" }}>
                      {!connected ? t("live.connecting") :
                    (model === "h3" ? getH3WaitingStage(d?.log ?? []) : null) ||
                    d?.bekci?.asamalar?.find((a) => a.simdi)?.ad ||
                    (yan ? BACKGROUND_JOB_STATUS[yan.tur ?? ""] : null) ||
                    t("live.waitComfy")}
                    </Typography>
                  )}
                </Box>

              </Stack>
            </Box>
          </Stack>
        </Box>
      )}
      {!!queue.length && (
        <Box sx={{ px: "12px", py: 1 }}>
        <Stack direction="row" alignItems="center" gap="5px" sx={{ mb: 1 }}>
          {[false, true].map((right) => (
            <Box key={String(right)} component="svg" viewBox="0 0 80 18" aria-hidden="true"
              sx={{ flex: 1, minWidth: 0, height: 18, order: right ? 2 : 0, transform: right ? "scaleX(-1)" : "none" }}>
              <path d="M2 9H75 M16 11H61" stroke="#987347" strokeWidth=".7" />
              <path d="M75 9C63 9 61 1 53 3C47 5 54 10 57 6 M75 9C63 9 61 17 53 15C47 13 54 8 57 12" fill="none" stroke="#c6a16a" strokeWidth="1.1" />
              <path d="M75 9L70 5L65 9L70 13Z M3 9L7 6L11 9L7 12Z" fill="#b18b56" />
            </Box>
          ))}
          <Typography sx={{ order: 1, fontFamily: '"Milonga", Georgia, serif', fontSize: 12, fontWeight: 400,
            letterSpacing: "1.3px", color: "#e4c99e", whiteSpace: "nowrap" }}>
            {t("live.upNext")}
          </Typography>
        </Stack>
          <Stack gap={1.5}>
            {queue.slice(0, 3).map((x, index) => (
              <Stack key={x.id} direction="row" alignItems="center" gap={1.5}>
                <Cover src={x.kapak} gizli={gizli}
                  sx={{ width: 46, borderRadius: 0, border: "1px solid #b18b56",
                    outline: "1px solid #795535", outlineOffset: "2px", transform: "rotate(-3deg)",
                    boxShadow: "2px 3px 5px #0009" }}>
                  {!x.kapak && <Box sx={{ position: "absolute", inset: 0, display: "grid", placeItems: "center", color: "#b18b56" }}>◇</Box>}
                </Cover>
                <Box sx={{ flex: 1, minWidth: 0 }}>
                  <Typography noWrap title={x.baslik} sx={{ fontFamily: font.milonga, fontSize: 15, fontWeight: 400, color: "#efe4d2" }}>
                    {x.draft_title || x.ayar?.model?.toUpperCase() || t(`jobs.${x.tur}`, { defaultValue: x.tur })}
                  </Typography>
                  <Typography sx={{ fontSize: 10, letterSpacing: ".4px", color: "#c5aa89", overflowWrap: "anywhere" }}>
                    {[t(`jobs.${x.tur}`, { defaultValue: x.tur }), x.ayar?.mp != null ? `${x.ayar.mp} MP` : null,
                      (x.oran || x.ayar?.boyut) === "kaynak" ? null : x.oran || x.ayar?.boyut].filter(Boolean).join(" · ").toUpperCase()}
                  </Typography>
                  {x.draft_description && <Typography noWrap sx={{ fontSize: 10, color: "#c5aa89" }}>{x.draft_description}</Typography>}
                  <Typography sx={{ fontFamily: font.mono, fontSize: 11, color: "#c5aa89", fontVariantNumeric: "tabular-nums" }}>
                    {t("live.eta", { time: clock(x.tahmin?.sn) })}
                  </Typography>
                </Box>
                <Box component="svg" viewBox="0 0 30 30" aria-label={t("live.queuePosition", { position: index + 1 })} sx={{ width: 28, height: 28, flexShrink: 0 }}>
                  <path d="M15 1L29 15L15 29L1 15Z" fill="#32121b" stroke="#b18b56" />
                  <path d="M15 5L25 15L15 25L5 15Z" fill="none" stroke="#795535" strokeWidth=".7" />
                  <text x="15" y="19" textAnchor="middle" fill="#e1c18e" fontFamily={font.mono} fontSize="12">{index + 1}</text>
                </Box>
              </Stack>
            ))}
          </Stack>
          <Stack alignItems="center" sx={{ mt: 1.5 }}>
            {queue.length > 3 && <Typography sx={{ fontSize: 11, color: "#c5aa89" }}>{t("live.moreJobs", { count: queue.length - 3 })}</Typography>}
            <Box component="button" onClick={() => navigateToSection("kuyruk")}
              sx={{ ...link, fontFamily: font.milonga, color: "#c8a674", fontSize: 12 }}>
              {t("live.goToQueue")}
            </Box>
          </Stack>
        </Box>
      )}

      <Box sx={{ px: "12px", py: 1 }}>
        <Stack direction="row" alignItems="center" gap="5px" sx={{ mb: 1 }}>
          {[false, true].map((right) => (
            <Box key={String(right)} component="svg" viewBox="0 0 80 18" aria-hidden="true"
              sx={{ flex: 1, minWidth: 0, height: 18, order: right ? 2 : 0, transform: right ? "scaleX(-1)" : "none" }}>
              <path d="M2 9H75 M16 11H61" stroke="#987347" strokeWidth=".7" />
              <path d="M75 9C63 9 61 1 53 3C47 5 54 10 57 6 M75 9C63 9 61 17 53 15C47 13 54 8 57 12" fill="none" stroke="#c6a16a" strokeWidth="1.1" />
              <path d="M75 9L70 5L65 9L70 13Z M3 9L7 6L11 9L7 12Z" fill="#b18b56" />
            </Box>
          ))}
          <Typography sx={{ order: 1, fontFamily: '"Milonga", Georgia, serif', fontSize: 12, fontWeight: 400,
            letterSpacing: "1.3px", color: "#e4c99e", whiteSpace: "nowrap" }}>
            {t("live.recent")}
          </Typography>
        </Stack>
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: "repeat(3,minmax(0,1fr))",
            gap: "6px", py: "4px",
            "& > *": { position: "relative", transition: "transform 180ms ease", boxShadow: "1px 3px 5px #0009" },
            "& > *::after": {
              content: '""', position: "absolute", inset: 0, pointerEvents: "none", zIndex: 2,
              backgroundImage: "url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cg%20transform%3D%22translate(12%2012)%20rotate(0)%20translate(-12%20-12)%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%2324100b%22%20stroke-width%3D%223%22%2F%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%23d5ae72%22%20stroke-width%3D%221.5%22%2F%3E%3Cpath%20d%3D%22M3%2017C12%2015%2014%208%209%208C5%208%207%2013%2010%2011%20M17%203C15%2012%208%2014%208%209%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%221.2%22%2F%3E%3Cpath%20d%3D%22M2%202L8%203L3%208Z%20M3%2019Q9%2014%205%2012Z%20M19%203Q14%209%2012%205Z%22%20fill%3D%22%23b58b51%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%22.6%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E\"), url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cg%20transform%3D%22translate(12%2012)%20rotate(90)%20translate(-12%20-12)%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%2324100b%22%20stroke-width%3D%223%22%2F%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%23d5ae72%22%20stroke-width%3D%221.5%22%2F%3E%3Cpath%20d%3D%22M3%2017C12%2015%2014%208%209%208C5%208%207%2013%2010%2011%20M17%203C15%2012%208%2014%208%209%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%221.2%22%2F%3E%3Cpath%20d%3D%22M2%202L8%203L3%208Z%20M3%2019Q9%2014%205%2012Z%20M19%203Q14%209%2012%205Z%22%20fill%3D%22%23b58b51%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%22.6%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E\"), url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cg%20transform%3D%22translate(12%2012)%20rotate(180)%20translate(-12%20-12)%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%2324100b%22%20stroke-width%3D%223%22%2F%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%23d5ae72%22%20stroke-width%3D%221.5%22%2F%3E%3Cpath%20d%3D%22M3%2017C12%2015%2014%208%209%208C5%208%207%2013%2010%2011%20M17%203C15%2012%208%2014%208%209%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%221.2%22%2F%3E%3Cpath%20d%3D%22M2%202L8%203L3%208Z%20M3%2019Q9%2014%205%2012Z%20M19%203Q14%209%2012%205Z%22%20fill%3D%22%23b58b51%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%22.6%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E\"), url(\"data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2024%2024%22%3E%3Cg%20transform%3D%22translate(12%2012)%20rotate(270)%20translate(-12%20-12)%22%20fill%3D%22none%22%20stroke-linecap%3D%22round%22%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%2324100b%22%20stroke-width%3D%223%22%2F%3E%3Cpath%20d%3D%22M2%2021V2H21%20M5%2015V5H15%22%20stroke%3D%22%23d5ae72%22%20stroke-width%3D%221.5%22%2F%3E%3Cpath%20d%3D%22M3%2017C12%2015%2014%208%209%208C5%208%207%2013%2010%2011%20M17%203C15%2012%208%2014%208%209%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%221.2%22%2F%3E%3Cpath%20d%3D%22M2%202L8%203L3%208Z%20M3%2019Q9%2014%205%2012Z%20M19%203Q14%209%2012%205Z%22%20fill%3D%22%23b58b51%22%20stroke%3D%22%23e0bd85%22%20stroke-width%3D%22.6%22%2F%3E%3C%2Fg%3E%3C%2Fsvg%3E\")",
              backgroundPosition: "top left, top right, bottom right, bottom left",
              backgroundSize: "24px 24px", backgroundRepeat: "no-repeat",
            },
            "& > *:hover, & > *:focus-visible": { transform: "rotate(0deg) translateY(-2px)", zIndex: 1 },
            "@media (prefers-reduced-motion: reduce)": { "& > *": { transition: "none" } },
          }}
        >
          {last.map((item) =>
            item.kind === "visual" ? (
              <Cover
                key={item.visual.url}
                src={item.visual.kapak}
                gizli={gizli}
                oran={1}
                sx={{
                  borderRadius: 0,
                  border: 0,
                  bgcolor: "transparent",
                }}
                onClick={() => {
                  const visuals = last.flatMap((x) =>
                    x.kind === "visual" ? [x.visual] : [],
                  );
                  open(
                    visuals,
                    visuals.findIndex((g) => g.url === item.visual.url),
                  );
                }}
              />
            ) : (
              <Box
                key={item.audio.path}
                component="button"
                title={item.audio.name}
                aria-label={t("live.listen", { name: item.audio.name })}
                aria-pressed={playing && current === item.audio.path}
                onClick={() => {
                  if (current === item.audio.path)
                    useRadio.getState().toggle();
                  else
                    useRadio.getState().select(
                      item.audio,
                      audio.items.filter((x) => x.kind === item.audio.kind),
                    );
                }}
                sx={{
                  aspectRatio: "1 / 1",
                  minWidth: 0,
                  border: 0,
                  borderRadius: 0,
                  outline: playing && current === item.audio.path ? `1px solid ${accentColor}` : "none",
                  bgcolor: "transparent",
                  color: "#d1ab76",
                  cursor: "pointer",
                  display: "flex",
                  flexDirection: "column",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: 0.5,
                  overflow: "hidden",
                  "&:hover .recent-album-action, &:focus-visible .recent-album-action": { opacity: 1 },
                }}
              >
                {item.audio.kind === "muzik" ? (
                  <RecentAlbumCover item={item.audio} active={playing && current === item.audio.path} />
                ) : (
                  <><AudioLines size={22} /><Typography component="span" sx={{ fontSize: 10, color: "text.secondary" }}>{t("live.audio")}</Typography></>
                )}
              </Box>
            ),
          )}
        </Box>
      </Box>
      </Box>
      <RadioDock />
    </Box>
  );
}
