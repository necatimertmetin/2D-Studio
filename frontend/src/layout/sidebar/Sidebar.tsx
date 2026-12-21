import { useTranslation } from "react-i18next";
import { Box, ButtonBase, Typography } from "@mui/material";
import { useLocation } from "react-router-dom";

import { AssistantDock } from "./components/AssistantDock";
import { SidebarBrand } from "./components/SidebarBrand";
import { SidebarNavigation } from "./components/SidebarNavigation";
import { OutputSettings } from "./components/output/OutputSettings";
import { ExtensionDownloadLink } from "../ExtensionDownload";

import { Stack } from "../../components/Stack";
import { useUi } from "../../state/ui";
import { font } from "../../theme/fonts";

const velvet = {
  ivory: "#EFE4D2",
  muted: "#CDBDB5",
  brass: "#B59A70",
  wine: "#430C1D",
  shadow: "#080406",
} as const;

function LiveCoreToggle() {
  const { t } = useTranslation();
  const activityVisible = useUi((s) => s.activityVisible);
  const setUi = useUi((s) => s.setUi);
  return (
    <ButtonBase
      onClick={() => setUi({ activityVisible: !activityVisible })}
      role="switch"
      aria-checked={activityVisible}
      aria-label={t("live.panel")}
      disableRipple
      sx={{
        alignSelf: "flex-start", gap: 1.25, px: 1, py: 0.5,
        justifyContent: "flex-start", color: velvet.ivory,
        "&:hover .core-seal": { transform: "scale(1.08)" },
        "&:active .core-seal": { transform: "scale(.94)" },
        "& .core-orbit": { transformOrigin: "22px 22px", opacity: activityVisible ? .7 : 0, transition: "opacity 600ms", animation: activityVisible ? "seal-orbit 16s linear infinite" : "none" },
        "& .core-gem": { transformOrigin: "22px 22px", transform: activityVisible ? "rotate(180deg)" : "rotate(0deg)", transition: "transform 650ms cubic-bezier(.2,.75,.25,1), fill 450ms" },
        "& .core-spark": { animation: activityVisible ? "seal-breathe 3s ease-in-out infinite" : "none", transition: "opacity 450ms" },
        "@keyframes seal-orbit": { to: { transform: "rotate(360deg)" } },
        "@keyframes seal-breathe": { "0%, 100%": { opacity: 1 }, "50%": { opacity: .45 } },
        "@media (prefers-reduced-motion: reduce)": { "& .core-seal, & .core-orbit, & .core-gem, & .core-spark": { animation: "none", transition: "none" } },
        "&.Mui-focusVisible": { outline: `1px solid ${velvet.brass}` },
      }}
    >
      <Box className="core-seal" component="svg" viewBox="-7 -7 58 58"
        aria-hidden="true"
        sx={{ width: 42, height: 42, flexShrink: 0, transition: "transform 180ms ease",
          filter: activityVisible ? `drop-shadow(0 0 5px ${velvet.brass}80)` : "none" }}>
        {[0, 90, 180, 270].map(angle => (
          <g key={angle} transform={`rotate(${angle} 22 22)`} stroke={velvet.brass} strokeWidth=".8" fill={velvet.wine}>
            <path d="M22 -5 Q17 0 22 5 Q27 0 22 -5 Z M22 1 Q12 -5 15 3 Q17 6 22 5 M22 1 Q32 -5 29 3 Q27 6 22 5" />
          </g>
        ))}
        <circle cx="22" cy="22" r="20" fill={activityVisible ? velvet.wine : velvet.shadow} stroke={velvet.brass} />
        <circle cx="22" cy="22" r="18" fill="none" stroke={velvet.brass} strokeWidth=".6" strokeDasharray="1 2" />
        <circle cx="22" cy="22" r="15" fill="none" stroke={velvet.brass} strokeWidth=".6" opacity=".7" />
        <circle className="core-orbit" cx="22" cy="22" r="24" fill="none" stroke={velvet.brass} strokeWidth=".65" strokeDasharray="2 5" />
        <path className="core-gem" d="M22 11 L30 22 L22 33 L14 22 Z" fill={activityVisible ? velvet.brass : "none"} stroke={velvet.brass} />
        <circle className="core-spark" cx="22" cy="22" r="3" fill={activityVisible ? velvet.ivory : velvet.muted} opacity={activityVisible ? 1 : .3} />
      </Box>
      <Stack alignItems="flex-start" gap={0.25}>
        <Typography sx={{ fontFamily: font.milonga, fontSize: 20, fontWeight: 400, lineHeight: 1, whiteSpace: "nowrap" }}>{t("live.title")}</Typography>
        <Typography sx={{ fontFamily: font.royal, fontSize: 9, letterSpacing: ".15em", color: velvet.brass, opacity: activityVisible ? 1 : .6 }}>
          {activityVisible ? t("live.awake") : t("live.dormant")}
        </Typography>
      </Stack>
    </ButtonBase>
  );
}

export function Sidebar({ sirada: queued }: { sirada: number }) {
  const { t } = useTranslation();
  const chatOpen = useLocation().pathname === "/2d";

  return (
    <Stack
      component="nav"
      aria-label={t("shell.sections")}
      sx={{
        position: "relative",
        isolation: "isolate",
        zIndex: chatOpen ? 2 : "auto",

        width: { md: 220, lg: 300, xl: 320 },
        height: "100%",
        minHeight: 0,
        flexShrink: 0,
        overflow: "hidden",

        background: "transparent",
      }}
    >
      <Stack
        alignItems="center"
        sx={{
          width: "100%",
          minHeight: 0,
          flex: "0 1 auto",
          boxSizing: "border-box",

          pt: 1,
          pb: 1,
          pl: { md: 2, lg: 2.5 },
          pr: { md: 3, lg: 4 },

          gap: 1.5,

          overflowY: "auto",
          overflowX: "hidden",
          scrollbarWidth: "none",

          color: velvet.ivory,

          textShadow: `0 2px 4px ${velvet.shadow}`,

          "& svg": {
            filter: `drop-shadow(0 1px 2px ${velvet.shadow})`,
          },
        }}
      >
        {/* BRAND */}
        <Box
          sx={{
            width: "100%",
          }}
        >
          <SidebarBrand />
        </Box>

        <Box sx={{ width: "100%" }}>
          <SidebarNavigation sirada={queued} />
        </Box>

        <Box sx={{ width: { md: "100%", lg: "85%" }, alignSelf: "flex-start" }}>
          <OutputSettings />
        </Box>

        <Stack direction="row" alignItems="center" gap={0} sx={{ alignSelf: "flex-start", maxWidth: "100%" }}>
          <LiveCoreToggle />
          <Box sx={{ flexShrink: 0 }}><ExtensionDownloadLink iconOnly /></Box>
        </Stack>
      </Stack>

      {/* ASSISTANT STAGE */}
      {!chatOpen && (
        <Box
          sx={{
            flex: "1 1 0",
            minHeight: 0,
            width: "100%",

            display: "flex",
            alignItems: "flex-end",
            justifyContent: "center",

            containerType: "size",
          }}
        >
          <AssistantDock />
        </Box>
      )}
    </Stack>
  );
}
