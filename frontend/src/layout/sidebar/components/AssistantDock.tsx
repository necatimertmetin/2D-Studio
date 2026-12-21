import { useTranslation } from "react-i18next";
import { Box, ButtonBase, Tooltip } from "@mui/material";
import { StaffTelemetry } from "../../../components/effects/StaffTelemetry";
import { openTwoD } from "../../../pages/twoD/store/useTwoDStore";
import { useStudioStatus } from "../../../state/status";

const clamp = (value = 0) =>
  Number.isFinite(value) ? Math.max(0, Math.min(100, value)) : 0;

export function AssistantDock() {
  const { t } = useTranslation();
  const gpuPct = useStudioStatus((s) => s.d?.hardware?.gpu_pct ?? s.d?.bekci?.gpu);
  const ramPct = useStudioStatus((s) => s.d?.hardware?.ram_pct ?? s.d?.bekci?.ram?.pct);
  const connected = useStudioStatus((s) => s.baglanti);

  const gpu = connected ? clamp(gpuPct) : 0;
  const ram = connected ? clamp(ramPct) : 0;

  return (
    <Tooltip
      title={`2D sohbeti · Alt+M | GPU: ${gpu}% · RAM: ${ram}%`}
      placement="right"
    >
      <ButtonBase
        onClick={() => openTwoD()}
        aria-label={t("twoD.openChat")}
        disableRipple
        sx={{
          position: "relative",
          isolation: "isolate",
          display: "block",
          width: "min(100%, 75cqh)",
          aspectRatio: "3 / 4",
          flexShrink: 0,
          cursor: "pointer",
          userSelect: "none",
          opacity: connected ? 1 : 0.45,
          filter: connected ? "none" : "grayscale(1)",

          transition: "filter 250ms ease, opacity 250ms ease",

          "&:hover": {
            filter: connected
              ? "brightness(1.08)"
              : "grayscale(1) brightness(1.08)",
          },

          "&:focus-visible, &.Mui-focusVisible": {
            outline: "1px solid",
            outlineColor: "primary.main",
            outlineOffset: -2,
          },

          "@media (prefers-reduced-motion: reduce)": {
            transition: "none",
          },
        }}
      >
        {/* 2D */}
        <Box
          component="img"
          src="/images/2d-dock.webp"
          alt=""
          draggable={false}
          sx={{
            position: "relative",
            display: "block",
            width: "100%",
            height: "auto",
            pointerEvents: "none",
          }}
        />
        <StaffTelemetry variant="dock" gpu={gpu} ram={ram} />
      </ButtonBase>
    </Tooltip>
  );
}
