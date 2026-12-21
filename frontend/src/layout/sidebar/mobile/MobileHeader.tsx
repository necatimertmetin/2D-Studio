import { Box } from "@mui/material";
import { Stack } from "../../../components/Stack";
import { OutputSettings } from "../components/output/OutputSettings";

export function MobileHeader() {
  return (
          <Stack
            direction="row"
            alignItems="center"
            sx={{
              position: "relative",
              justifyContent: "flex-end",
              px: 2,
              height: 52,
              borderBottom: 1,
              borderColor: "divider",
              bgcolor: "surface.s1",
              flexShrink: 0,
            }}
          >
            <Box sx={{ position: "absolute", left: "50%", transform: "translateX(-50%)", pointerEvents: "none" }}>
              <Box component="img" src="/images/sidebar-logo.webp" alt="2D Studio"
                sx={{ display: "block", width: "min(50vw, 180px)", height: 42, objectFit: "contain", mixBlendMode: "screen" }} />
            </Box>
            <OutputSettings kompakt />
          </Stack>
  );
}
