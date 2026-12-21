import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { LanguageSelect } from "../../components/LanguageSelect";
import { Box, Button, Typography, Collapse } from "@mui/material";
import { alpha } from "@mui/material/styles";
import {
  Activity,
  Bell,
  ChevronDown,
  ChartNoAxesColumn,
  CircleAlert,
  Cpu,
  ExternalLink,
  Globe,
  Layers,
  Power,
  Shield,
  type LucideIcon,
} from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { useUi } from "../../state/ui";
import { Dot } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { showNotification, confirmAction } from "../../state/notifications";
import { useStudioStatus, refreshStatus } from "../../state/status";
import { closeTwoD } from "../twoD/api";
import { pollTwoD, useTwoDStore } from "../twoD/store/useTwoDStore";
import { getCoreSystemOverview, type CoreSystemOverview } from "./api";
import { PcRestart } from "./PcRestart";
import { RestartPanel } from "./RestartPanel";
import { SpecsContent } from "./specs/SpecsPanel";
import { Warnings } from "./Warnings";
import { WatcherLive } from "./WatcherLive";
import { WatcherLog } from "./WatcherLog";
import { WatcherTerminal } from "./WatcherTerminal";
import { HardwareTelemetry } from "./HardwareTelemetry";
import { StudioConfig } from "./StudioConfig";

type Tone = Parameters<typeof Dot>[0]["ton"];

function Service({
  icon: Icon,
  name,
  state,
  tone,
}: {
  icon: LucideIcon;
  name: string;
  state: string;
  tone: Tone;
}) {
  return (
    <Stack
      direction="row"
      gap={1.5}
      alignItems="center"
      sx={{ p: 1.25, minWidth: 0, bgcolor: "transparent" }}
    >
      <Icon size={20} aria-hidden="true" />
      <Box sx={{ minWidth: 0 }}>
        <Typography sx={{ fontWeight: 650 }}>{name}</Typography>
        <Stack direction="row" alignItems="center" gap={0.75}>
          <Dot ton={tone} />
          <Typography variant="caption" color="text.secondary">
            {state}
          </Typography>
        </Stack>
      </Box>
    </Stack>
  );
}

function Section({ icon: Icon, title, subtitle, children }: {
  icon: LucideIcon; title: string; subtitle: string; children: ReactNode;
}) {
  return (
    <Box component="section" sx={{ minWidth: 0 }}>
      <Stack direction="row" alignItems="center" gap={1.25} sx={{ mb: 1.5 }}>
        <Box sx={{ color: "primary.main", display: "flex" }}><Icon size={19} /></Box>
        <Box>
          <Typography variant="h4" sx={{fontSize:14,lineHeight:1.4,display:"block"}}>{title}</Typography>
          <Typography variant="caption" color="text.secondary">{subtitle}</Typography>
        </Box>
        <Box sx={{ flex: 1, height: "1px", bgcolor: "divider" }} />
      </Stack>
      {children}
    </Box>
  );
}

const twodStates = {
  acik: "GPU’da açık",
  aciliyor: "Açılıyor",
  kapaniyor: "Kapanıyor",
  sirada: "Sırada",
};
const watcherTones: Record<string, Tone> = {
  iyi: "iyi",
  uyari: "uyari",
  kotu: "kotu",
};

export function SystemPage() {
  const { t } = useTranslation();
  const accentChoice = useUi((s) => s.accentChoice);
  const setUi = useUi((s) => s.setUi);
  const d = useStudioStatus((s) => s.d);
  const connected = useStudioStatus((s) => s.baglanti);
  const twod = useTwoDStore((s) => s.status);
  const [closing, setClosing] = useState(false);
  const [coreOverview, setCoreOverview] = useState<CoreSystemOverview | null>(null);
  useEffect(() => {
    let mounted = true;
    // Core 2.0 is opt-in; a 404 must not affect the legacy System page.
    void getCoreSystemOverview()
      .then((overview) => {
        if (mounted) setCoreOverview(overview);
      })
      .catch(() => {});
    return () => { mounted = false; };
  }, []);
  const [events, setEvents] = useState(false);
  const [logs, setLogs] = useState(false);
  const [terminal, setTerminal] = useState(true);
  const [power, setPower] = useState(false);
  const watcher = connected ? d?.bekci : null;
  const session = connected ? twod?.session : null;
  const waiting =
    connected && session === "acik" ? (twod?.queued_jobs ?? 0) : 0;
  const stage = watcher?.asamalar.find((step) => step.simdi)?.ad;
  const active = connected && d && (d.calisiyor || d.yan?.calisiyor);
  const comfyState =
    !connected || d?.comfy_erisilebilir == null
      ? t("system.noStatus")
      : !d.comfy_erisilebilir
        ? t("system.unavailable")
        : d.comfy_mesgul
          ? t("system.busy")
          : t("system.ready");

  async function releaseGpu() {
    if (
      twod?.state === "working" &&
      !(await confirmAction(
        catalogText("additional.ea59f9ec7987"),
        catalogText("additional.cf78d14fc3f5"),
      ))
    )
      return;
    setClosing(true);
    try {
      await closeTwoD();
      showNotification(catalogText("additional.1fbb9a409c7e"));
      void pollTwoD();
      void refreshStatus();
    } catch (error) {
      showNotification((error as Error).message, true);
    } finally {
      setClosing(false);
    }
  }

  return (
    <Stack gap={2} sx={{ width: "100%", minWidth: 0, gap:"18px", containerType:"inline-size", containerName:"system", px:{xs:2,md:3}, pb:3, "& .MuiTypography-root":{lineHeight:1.5}, "& .MuiTypography-caption":{fontSize:12}, "& .MuiTypography-label":{display:"block",fontSize:11}, "& .MuiTypography-mono":{display:"block"} }}>
      <Stack
        direction="row"
        gap={1.5}
        alignItems="center"
        sx={{ flexWrap: "wrap" }}
      >
        <Box sx={{ position: "relative", pl: 2.5, pt: 1, flex: 1 }}><Box component="svg" viewBox="0 0 76 58" aria-hidden="true" sx={{ position: "absolute", top: -5, left: -5, width: 64, height: 49, color: "text.secondary", opacity: 0.48, pointerEvents: "none" }}>
            <g fill="none" stroke="currentColor" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 52V7H70 M12 35V12H48" />
              <path d="M7 49C21 40 4 32 17 22C28 14 31 30 21 29C15 28 17 22 22 23" />
              <path d="M69 7C57 20 49 2 37 15C29 24 44 29 45 20C45 15 39 16 39 20" />
              <path d="M12 12C29 12 30 29 19 39 M12 12C12 29 29 30 39 19" />
              <path d="M7 36C2 30 3 23 7 20 M36 7C30 2 23 3 20 7" />
              <path d="M7 52L4 56M70 7L74 4" />
            </g>
          </Box><Typography component="h1" variant="h2" sx={{ position: "relative" }}>{t("nav.sistem")}</Typography>
          <Typography variant="caption" color="text.secondary" sx={{ letterSpacing: 2 }}>{t("system.title")}</Typography>
        </Box>
        <LanguageSelect />
        <Button
          variant="outlined"
          size="small"
          onClick={() => setUi({ accentChoice: accentChoice === "orange" ? "crimson" : "orange" })}
          aria-label={t("system.changeAccent")}
        >
          {t("system.accent", { color: t(accentChoice === "orange" ? "system.orange" : "system.crimson") })}
        </Button>
        <Box
          component="a"
          href="/api/v1/docs"
          target="_blank"
          rel="noopener noreferrer"
          aria-label={t("system.openDocs")}
          sx={(theme) => ({
            all: "unset",
            boxSizing: "border-box",
            position: "relative",
            isolation: "isolate",
            minHeight: 46,
            minWidth: { xs: 130, sm: 160 },
            px: 2,
            gap: 1,
            display: "inline-flex",
            alignItems: "center",
            justifyContent: "center",
            cursor: "pointer",
            bgcolor: "divider",
            color: "text.primary",
            clipPath: "polygon(12px 0, 100% 0, 100% calc(100% - 12px), calc(100% - 12px) 100%, 0 100%, 0 12px)",
            transition: "all 180ms ease",
            "&::before": {
              content: '""',
              position: "absolute",
              inset: "1px",
              clipPath: "inherit",
              zIndex: -1,
              bgcolor: "surface.s1",
            },
            "&:hover": {
              bgcolor: "primary.main",
              color: "primary.main",
            },
            "&:focus-visible": {
              bgcolor: "primary.main",
              color: "primary.main",
              outline: `2px solid ${alpha(theme.palette.primary.main, 0.85)}`,
              outlineOffset: 3,
            },
            "&:active": { transform: "scale(0.97)" },
          })}
        >
          <ExternalLink size={18} aria-hidden="true" />
          <Typography sx={{
            fontFamily: "Tektur, sans-serif",
            fontWeight: 700,
            fontSize: 14,
            fontStyle: "italic",
            textTransform: "uppercase",
          }}>
            {t("system.docs")}
          </Typography>
        </Box>
      </Stack>

      <Section icon={Bell} title={t("system.notificationTest")} subtitle={t("system.notificationDescription")}>
        <Stack direction="row" gap={1} sx={{ flexWrap: "wrap" }}>
          <Button variant="outlined" size="small" onClick={() => showNotification(t("system.testMessage"))}>
            {t("system.sendNotification")}
          </Button>
        </Stack>
      </Section>
      <Box sx={{position:"sticky",top:0,zIndex:20,bgcolor:"background.default",py:.5,alignSelf:"stretch",flexShrink:0}}><RestartPanel /></Box>
      <Box
        sx={{
          display: "grid",
          gridTemplateColumns: "repeat(2,minmax(0,1fr))", "@container system (min-width: 720px)": {gridTemplateColumns:"repeat(4,minmax(0,1fr))"},
          gap: 0,
          bgcolor: "var(--legacy-hex-141416)", border: "1px solid var(--legacy-hex-29272c)",
          overflow: "hidden",
        }}
      >
        <Service
          icon={Globe}
          name="2D Studio"
          state={
            !connected ? t("system.offline") : d ? t("system.online") : t("system.connecting")
          }
          tone={!connected ? "kotu" : d ? "iyi" : "bos"}
        />
        <Service
          icon={Layers}
          name="ComfyUI"
          state={comfyState}
          tone={
            !connected || !d?.comfy_erisilebilir
              ? "bos"
              : d.comfy_mesgul
                ? "is"
                : "iyi"
          }
        />
        <Service
          icon={Cpu}
          name="2D"
          state={
            !connected || !twod
              ? t("system.noStatus")
              : session
                ? twodStates[session]
                : t("system.closed")
          }
          tone={session ? "uyari" : "bos"}
        />
        <Service
          icon={Shield}
          name={t("system.watcher")}
          state={
            !connected
              ? t("system.noStatus")
              : watcher?.durum?.metin || (watcher ? t("system.watching") : t("system.noData"))
          }
          tone={
            watcher ? (watcherTones[watcher.durum?.ton ?? ""] ?? "iyi") : "bos"
          }
        />
      </Box>

      {coreOverview && (
        <Typography variant="caption" color="text.secondary" sx={{ px: 1 }}>
          Core 2.0 · {coreOverview.running ? t("ui.generationInProgress") : t("ui.idle")} ·
          {" "}Kuyruk: {coreOverview.queued_jobs} ·
          {" "}ComfyUI: {coreOverview.comfy_available === null
            ? "Bilinmiyor" : coreOverview.comfy_available ? t("ui.available2") : t("system.unavailable")}
        </Typography>
      )}

      {waiting > 0 && (
        <Box
          sx={{ p: 2, bgcolor: "action.hover", borderColor: "warning.main" }}
        >
          <Stack
            direction={{ xs: "column", sm: "row" }}
            gap={1.5}
            alignItems={{ xs: "stretch", sm: "center" }}
          >
            <Stack
              direction="row"
              alignItems="center"
              gap={1.5}
              sx={{ flex: 1 }}
            >
              <Box sx={{ color: "warning.main", display: "flex" }}>
                <CircleAlert size={21} />
              </Box>
              <Box>
                <Typography sx={{ fontWeight: 650 }}>
                  {t("ui.2dIsUsingTheGpu")}
                </Typography>
                <Typography variant="body2" color="text.secondary">
                  Kuyrukta {waiting} {catalogText("additional.3686e786f7e1")}
                </Typography>
              </Box>
            </Stack>
            <Button
              variant="outlined"
              color="warning"
              loading={closing}
              onClick={releaseGpu}
            >
              {t("ui.close2dAndStartQueuedJobs")}
            </Button>
          </Stack>
        </Box>
      )}

      {active && (
        <Box sx={{ px: 1.5, py: .5 }}>
          <Stack direction="row" gap={1.5} alignItems="center">
            <Dot ton="is" nabiz />
            <Typography variant="body2">
              {(d.calisiyor ? d.is_?.ad : d.yan?.is_ayar?.baslik) ||
                t("ui.generationInProgress")}
              {stage && ` · ${stage}`}
            </Typography>
          </Stack>
        </Box>
      )}

      <Section icon={Cpu} title={t("system.configuration")} subtitle={t("system.configurationDescription")}>
        <StudioConfig />
      </Section>
      <Section icon={Activity} title={t("system.telemetry")} subtitle={t("system.telemetryDescription")}>
        <Stack gap={1}><HardwareTelemetry /><Box sx={{bgcolor:"var(--legacy-hex-141416)",border:"1px solid var(--legacy-hex-29272c)",p:1}}><WatcherLive /></Box></Stack>
      </Section>
      <Section icon={ChartNoAxesColumn} title={t("system.performance")} subtitle={t("system.performanceDescription")}>
        <Box sx={{minWidth:0,bgcolor:"var(--legacy-hex-141416)",border:"1px solid var(--legacy-hex-29272c)",p:2}}><SpecsContent /></Box>
      </Section>
      <Section icon={Shield} title={t("system.diagnostics")} subtitle={t("system.diagnosticsDescription")}>
        <Stack gap={0} sx={{bgcolor:"var(--legacy-hex-141416)",border:"1px solid var(--legacy-hex-29272c)",p:1}} >
          <Box sx={{p:2}}><Stack direction="row" alignItems="center" gap={1}><Shield size={20}/><Typography sx={{fontWeight:650}}>{t("ui.watchdogMemoryProtection")}</Typography><Box sx={{flex:1}}/><Dot ton={watcher?"iyi":"bos"}/></Stack>
          <Typography variant="body2" color="text.secondary" sx={{mt:1}}>{watcher?.durum?.metin ?? t("system.noData")}</Typography>
          {watcher && <Typography variant="caption">{catalogText("additional.b3df61fc9483")} {watcher.ram.limit} {catalogText("additional.993532855b16")}{watcher.commit.limit}</Typography>}</Box>
          <Button variant="text" onClick={()=>setEvents(!events)} endIcon={<ChevronDown size={18}/>} sx={{justifyContent:"space-between",borderBottom:1,borderColor:"divider",borderRadius:0,py:1.5}} aria-expanded={events}>{t("system.events")}</Button>
          <Collapse in={events}><Warnings /></Collapse>
          <Button variant="text" onClick={()=>setTerminal(!terminal)} endIcon={<ChevronDown size={18}/>} sx={{justifyContent:"space-between",p:1.5}} aria-expanded={terminal}>{t("system.terminal")}</Button>
          <Collapse in={terminal} mountOnEnter unmountOnExit><WatcherTerminal /></Collapse>
          <Button variant="text" onClick={()=>setLogs(!logs)} endIcon={<ChevronDown size={18}/>} sx={{justifyContent:"space-between",p:1.5}} aria-expanded={logs}>{t("system.logs")}</Button>
          <Collapse in={logs} mountOnEnter unmountOnExit><WatcherLog /></Collapse>
          <Button variant="text" onClick={()=>setPower(!power)} startIcon={<Power size={18}/>} endIcon={<ChevronDown size={18}/>} sx={{justifyContent:"space-between",p:1.5}} aria-expanded={power}>{t("system.power")}</Button>
          <Collapse in={power} mountOnEnter unmountOnExit><PcRestart /></Collapse>
        </Stack>
      </Section>
      <Typography variant="caption" color="text.secondary" sx={{borderTop:1,borderColor:"divider",pt:1}}>{t("system.footer")}</Typography>
    </Stack>
  );
}
