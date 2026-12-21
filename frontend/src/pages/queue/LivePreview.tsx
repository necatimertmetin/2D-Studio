import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { useStudioStatus } from "../../state/status";

// isler.js canliGuncelle: ComfyUI'in ara karesi (/api/v1/jobs/preview?n=)
export function LivePreview({ yukseklik: height = 200 }: { yukseklik?: number }) {
  const { t: translateUi } = useTranslation();
  const n = useStudioStatus((s) => s.d?.onizleme || 0);
  if (!n) return null;
  return (
    <Box
      sx={{
        width: { xs: "100%", sm: 160 },
        flexShrink: 0,
        alignSelf: "start",
        p: 1.25,
        borderRadius: "4px",
        border: 1,
        borderColor: "divider",
        bgcolor: "surface.s1",
      }}
    >
      <Box
        component="img"
        src={`/api/v1/jobs/preview?n=${n}`}
        alt={translateUi("ui.previewOfTheImageBeingGenerated")}
        sx={{
          display: "block",
          maxHeight: height,
          width: "100%",
          objectFit: "contain",
          borderRadius: "6px",
          bgcolor: "surface.s3",
        }}
      />
      <Typography variant="caption" component="div" sx={{ mt: 0.75 }}>
        {translateUi("ui.livePreview")}
      </Typography>
    </Box>
  );
}
