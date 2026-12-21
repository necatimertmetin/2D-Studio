import { Box, type BoxProps } from "@mui/material";
import { alpha } from "@mui/material/styles";

export function Panel({ children, sx, ...props }: BoxProps) {
  return (
    <Box {...props} sx={[
      (theme) => ({
        position: "relative", minWidth: 0, boxSizing: "border-box",
        border: "1px solid", borderColor: "divider", borderRadius: "2px 14px 2px 2px",
        bgcolor: "surface.s1",
        backgroundImage: `linear-gradient(145deg, ${alpha(theme.palette.primary.main, .045)}, transparent 45%)`,
        "&::before": { content: '""', position: "absolute", top: -1, left: -1, width: 38, height: 2, bgcolor: "primary.main", pointerEvents: "none" },
        "&::after": { content: '""', position: "absolute", bottom: -1, right: -1, width: 20, height: 8, borderBottom: "1px solid", borderRight: "1px solid", borderColor: alpha(theme.palette.primary.main, .45), pointerEvents: "none" },
      }),
      ...(Array.isArray(sx) ? sx : sx ? [sx] : []),
    ]}>{children}</Box>
  );
}
