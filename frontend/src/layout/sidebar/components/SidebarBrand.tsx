import { Box } from "@mui/material";
import { Stack } from "../../../components/Stack";

export function SidebarBrand() {
  return (
    <Stack
      sx={{
        position: "relative",
        width: "100%",
        boxSizing: "border-box",
        flexShrink: 0,
        px: { md: 2, lg: 2.5 },
      }}
    >
      <Box
        component="img"
        src="/images/sidebar-logo.webp"
        alt="2D Studio"
        sx={{
          display: "block",
          width: "82%",
          maxWidth: 220,
          height: { md: 50, lg: 64 },
          objectFit: "contain",
          mx: "auto",
          mixBlendMode: "screen",
          filter: "drop-shadow(0 2px 4px rgba(0, 0, 0, 0.7))",
        }}
      />

    </Stack>
  );
}
