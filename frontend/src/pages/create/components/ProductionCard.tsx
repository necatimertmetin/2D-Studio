import { Box, Typography, type BoxProps } from "@mui/material";
import type { ReactNode } from "react";
import { Stack } from "../../../components/Stack";
import { Panel } from "./ProductionPanel";

export function ProductionCard({ no, ust, baslik: title, sag, children, sx }: {
  no?: number; ust: string; baslik?: ReactNode; sag?: ReactNode; children: ReactNode; sx?: BoxProps["sx"];
}) {
  return <Panel sx={[{ p: { xs: 2, sm: 3 } }, ...(Array.isArray(sx) ? sx : sx ? [sx] : [])]}>
    <Stack direction="row" alignItems="flex-start" justifyContent="space-between" gap={2} sx={{ mb: 3 }}>
      <Stack direction="row" alignItems="center" gap={1.5} sx={{ minWidth: 0 }}>
        {no != null && <Typography aria-hidden sx={{ fontFamily: "Tektur, sans-serif", fontSize: 32, fontWeight: 800, fontStyle: "italic", lineHeight: 1, color: "primary.main", opacity: .8 }}>{String(no).padStart(2,"0")}</Typography>}
        <Box sx={{ minWidth: 0 }}>
          <Typography variant="mono" sx={{ fontSize: 10, letterSpacing: ".12em", textTransform: "uppercase", color: "text.secondary" }}>{ust}</Typography>
          {title && <Typography component="h3" sx={{ fontFamily: "Tektur, sans-serif", fontSize: 20, fontWeight: 700, lineHeight: 1.25, mt: .25 }}>{title}</Typography>}
        </Box>
      </Stack>
      {sag && <Box sx={{ flexShrink: 0, maxWidth: "50%" }}>{sag}</Box>}
    </Stack>
    {children}
  </Panel>;
}
export function TwoColumnLayout({ sol, sag }: { sol: ReactNode; sag: ReactNode }) {
  return <Box sx={{ display: "grid", gap: { xs: 2, lg: 3 }, gridTemplateColumns: { xs: "minmax(0, 1fr)", lg: "minmax(0, 1fr) minmax(280px, 32%)" }, alignItems: "start" }}>
    <Stack gap={2.5} sx={{ minWidth: 0 }}>{sol}</Stack>
    <Stack gap={2.5} sx={{ minWidth: 0, position: { lg: "sticky" }, top: { lg: 16 } }}>{sag}</Stack>
  </Box>;
}
