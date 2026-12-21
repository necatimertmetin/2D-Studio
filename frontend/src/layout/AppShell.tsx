import { Box, useMediaQuery } from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { Suspense, useState } from "react";
import { Outlet, useLocation } from "react-router-dom";
import { Viewer } from "../pages/media/Viewer";
import { JOB_TYPE_NAMES } from "../lib/constants";
import { useStudioStatus } from "../state/status";
import { useUi } from "../state/ui";
import { RadioEngine } from "./radio/RadioEngine";
import { ExtensionDownload } from "./ExtensionDownload";
import { ActivityPanel } from "./activity/ActivityPanel";
import { Sidebar } from "./sidebar/Sidebar";
import { MobileHeader } from "./sidebar/mobile/MobileHeader";
import { MobileSidebar } from "./sidebar/mobile/MobileSidebar";
import { MobileActivityBar } from "./activity/MobileActivityBar";
import { ShellNotifications } from "./notifications/ShellNotifications";
import { useShellNavigation } from "./hooks/useShellNavigation";

export function AppShell() {
  const t = useTheme();
  const masaustu = useMediaQuery(t.breakpoints.up("md"));
  const genis = useMediaQuery(t.breakpoints.up("lg"));
  const reducedMotion = useMediaQuery("(prefers-reduced-motion: reduce)");
  const section = useUi((s) => s.section);
  const activityVisible = useUi((s) => s.activityVisible);
  const queued = useStudioStatus((s) => s.d?.sira.length ?? 0);
  const running = useStudioStatus((s) => {
    if (masaustu) return null;
    const d = s.d;
    return d?.calisiyor && d.is_
      ? `Video · ${d.is_.biten.length}/${d.is_.adet} parça`
      : d?.yan?.calisiyor
        ? (JOB_TYPE_NAMES[d.yan.tur ?? ""] ?? d.yan.tur)
        : null;
  });
  const [daha, setDaha] = useState(false);
  useShellNavigation();
  const workspace = useLocation().pathname === "/2d";
  const etkinlikShow = genis && activityVisible;

  return (
    <Box
      sx={{
        display: "flex",
        height: "100dvh",
        overflow: "hidden",
        bgcolor: "#160c11",
        position: "relative",
        isolation: "isolate",
        backgroundImage: "linear-gradient(#000000c9, #000000c9), url('/images/theater-curtain-wide.webp')",
        backgroundSize: "100% 100%",
        backgroundPosition: "center",
        backgroundRepeat: "no-repeat",
        "--curtain-width": { xs: "min(28vw, 160px)", md: "220px", lg: "300px", xl: "320px" },
        "&::before": {
          content: '""',
          position: "absolute",
          top: 0,
          bottom: 0,
          width: "var(--curtain-width)",
          zIndex: -1,
          pointerEvents: "none",
          backgroundImage: "url('/images/sidebar-curtain.webp')",
          backgroundSize: "100% 100%",
          backgroundRepeat: "no-repeat",
          left: 0,
          backgroundPosition: "left top",
        },
        "--cl-stage-background": t.palette.background.default,
      }}
    >
      {masaustu && <Sidebar sirada={queued} />}
      <Box
        sx={{
          flex: 1,
          minWidth: 0,
          display: "flex",
          flexDirection: "column",
          position: "relative",
        }}
      >
        <ShellNotifications />
        {!masaustu && <MobileHeader />}
        {!masaustu && running && section !== "kuyruk" && (
          <MobileActivityBar calisan={running} sirada={queued} />
        )}
        <Box
          component="main"
          key={section}
          sx={{
            animation: workspace
              ? "none"
              : "studio-arrival 320ms cubic-bezier(.2,.75,.25,1) backwards",
            "@keyframes studio-arrival": {
              from: { opacity: 0, transform: "translateY(5px)" },
              to: { opacity: 1, transform: "none" },
            },
            "@media (prefers-reduced-motion: reduce)": { animation: "none" },
            flex: 1,
            minHeight: 0,
            overflow: workspace ? (masaustu ? "visible" : "hidden") : "auto",
            p: workspace ? 0 : { xs: 3, md: 5 },
          }}
        >
          <Suspense fallback={null}>
            <Outlet />
          </Suspense>
        </Box>
        {!masaustu && (
          <MobileSidebar sirada={queued} daha={daha} setDaha={setDaha} />
        )}
      </Box>
      <RadioEngine />
      <ExtensionDownload />
      <Box
        inert={!etkinlikShow}
        aria-hidden={!etkinlikShow}
        sx={{
          position: "relative",
          width: etkinlikShow ? 300 : 0,
          height: "100dvh",
          flexShrink: 0,
          overflow: "hidden",
          visibility: etkinlikShow ? "visible" : "hidden",
          transition: reducedMotion ? "none" : `width ${etkinlikShow ? 760 : 420}ms cubic-bezier(.22,.7,.25,1), visibility 0s linear ${etkinlikShow ? 0 : 420}ms`,
        }}
      >
        {genis && (
          <Box sx={{
            position: "absolute",
            top: 0,
            right: 0,
            width: 300,
            height: "100%",
            display: "flex",
            flexDirection: "column",
            transform: etkinlikShow ? "translateX(0)" : "translateX(100%)",
            transition: reducedMotion ? "none" : `transform ${etkinlikShow ? 760 : 420}ms cubic-bezier(.22,.7,.25,1)`,
          }}>
            <ActivityPanel visible={etkinlikShow} />
          </Box>
        )}
      </Box>
      <Viewer />
    </Box>
  );
}
