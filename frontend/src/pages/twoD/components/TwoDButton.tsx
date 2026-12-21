import { useTranslation } from "react-i18next";
// TwoD'yı açıp kapatan düğme: masaüstünde sol menüde (yazılı), telefonda üst çubukta (compact).
// Köşedeki nokta TwoD'nın durumunu gösterir (sırada, açık, yazıyor).
import { Box, Tooltip, Typography } from "@mui/material";
import { ChevronRight, MessageCircleHeart } from "lucide-react";
import { TwoDAvatar } from "./messages/MessageParts";
import { statusInfo, TONE_COLORS } from "../utils/text";
import { closeTwoDPanel, openTwoD, useTwoDStore } from "../store/useTwoDStore";

function toggle() {
  if (useTwoDStore.getState().isOpen) {
    closeTwoDPanel();
  } else {
    openTwoD();
  }
}

function StatusDot({ tone }: Readonly<{ tone: ReturnType<typeof statusInfo>["tone"] }>) {
  if (tone === "off") return null;

  return (
    <Box
      sx={{
        position: "absolute",
        top: 4,
        right: 4,
        width: 8,
        height: 8,
        borderRadius: 9,
        bgcolor: TONE_COLORS[tone],
        border: 2,
        borderColor: "surface.s1",
        animation:
          tone === "writing"
            ? "twodPulse 1.6s ease-in-out infinite"
            : undefined,
        "@keyframes twodPulse": { "50%": { opacity: 0.35 } },
      }}
    />
  );
}

export function TwoDButton({
  compact = false,
}: Readonly<{ compact?: boolean }>) {
  const { t: translateUi } = useTranslation();
  const isOpen = useTwoDStore((s) => s.isOpen);
  const status = useTwoDStore((s) => s.status);
  const { chip, tone } = statusInfo(status, translateUi);

  return (
    <Tooltip title={`${chip}  ·  Alt+M`} placement="right">
      <Box
        component="button"
        aria-label="2D"
        aria-pressed={isOpen}
        onClick={toggle}
        sx={{
          all: "unset",
          cursor: "pointer",
          position: "relative",
          display: "flex",
          alignItems: "center",
          ...(compact ? { p: 1 } : {
            boxSizing: "border-box",
            width: "100%",
            flexShrink: 0,
            mt: 1.5,
            px: 1.25,
            py: 2,
            gap: 1,
            flexDirection: "column",
            border: 1,
            borderColor: isOpen ? "primary.main" : "divider",
            borderRadius: "8px",
            backgroundImage: "linear-gradient(145deg, transparent 70%, var(--legacy-rgb-rgba-255-46-99-p10) 70%, transparent 82%)",
          }),
          color: isOpen ? "primary.main" : "text.secondary",
          bgcolor: compact ? "transparent" : isOpen ? "accentSoft" : "surface.s2",
          "&:hover": {
            color: isOpen ? "primary.main" : "text.primary",
            ...(compact ? {} : { borderColor: "primary.main", bgcolor: "accentSoft" }),
          },
          "&:focus-visible": {
            outline: 2,
            outlineColor: "primary.main",
            outlineStyle: "solid",
          },
        }}
      >
        {compact ? (
          <>
            <MessageCircleHeart size={20} />
            <StatusDot tone={tone} />
          </>
        ) : (
          <>
            <TwoDAvatar size={68} />
            <Box sx={{ textAlign: "center" }}>
              <Typography sx={{ fontSize: 24, fontStyle: "italic", fontWeight: 700, lineHeight: 1.2, color: "text.primary" }}>
                2D
              </Typography>
              <Typography variant="caption" sx={{ color: tone === "off" ? "text.secondary" : TONE_COLORS[tone] }}>
                {tone === "off" ? translateUi("ui.openChat") : chip.replace(/^2D · /, "")}
              </Typography>
            </Box>
            <Box sx={{ position: "absolute", top: 12, right: 10, display: "flex" }}>
              <ChevronRight size={16} style={{ transform: isOpen ? "rotate(180deg)" : undefined }} />
            </Box>
          </>
        )}
      </Box>
    </Tooltip>
  );
}
