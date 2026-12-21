import { Box, Tooltip, Typography } from "@mui/material";
import { Stack } from "../../components/Stack";
import { ASPECT_RATIOS } from "../../lib/constants";

// Sekilli oran secici (olustur.js oranHtml); kaynak: basta "Aynı"
export function AspectRatioPicker({
  deger: value,
  kaynak: source,
  sec: choose,
  sar,
  izgara,
}: {
  deger: string;
  kaynak?: boolean;
  sec: (k: string) => void;
  izgara?: boolean;
  sar?: boolean; // dar sutunda alt satira gecer (kaydirma yerine)
}) {
  const dugme = (
    k: string,
    name: string,
    w: number,
    h: number,
    ipucu: string,
  ) => {
    const o = 22 / Math.max(w, h),
      s = k === value;
    return (
      <Tooltip key={k} title={ipucu}>
        <Box
          component="button"
          onClick={() => choose(k)}
          aria-pressed={s}
          aria-label={ipucu}
          sx={{
            all: "unset",
            cursor: "pointer",
            flexShrink: 0,
            width: izgara ? "100%" : 52,
            minWidth: 0,
            boxSizing: "border-box",
            py: 1,
            borderRadius: "6px",
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            gap: 0.75,
            bgcolor: s ? "surface.s4" : "surface.s1",
            border: 1,
            borderColor: s ? "primary.main" : "divider",
            color: s ? "text.primary" : "text.secondary",
            "&:focus-visible": {
              outline: 2,
              outlineStyle: "solid",
              outlineColor: "primary.main",
            },
          }}
        >
          <Box sx={{ height: 22, display: "grid", placeItems: "center" }}>
            <Box
              sx={{
                width: Math.round(w * o),
                height: Math.round(h * o),
                border: 1.5,
                borderStyle: k === "kaynak" ? "dashed" : "solid",
                borderColor: "currentColor",
                borderRadius: "2px",
              }}
            />
          </Box>
          <Typography sx={{ fontSize: 10.5, fontWeight: 600 }}>{name}</Typography>
        </Box>
      </Tooltip>
    );
  };
  const buttons = <>
    {source && dugme("kaynak", "Aynı", 20, 20, "Görselle aynı oran")}
    {ASPECT_RATIOS.map(([ratio, w, h]) => dugme(ratio, ratio, w, h, `${ratio} · ${w}×${h}`))}
  </>;
  if (izgara) return (
    <Box sx={{ containerType: "inline-size" }}>
      <Box sx={{
        display: "grid", gap: 0.75, gridTemplateColumns: "repeat(5, minmax(0, 1fr))",
        "@container (min-width: 540px)": { gridTemplateColumns: "repeat(10, minmax(0, 1fr))" },
      }}>
        {buttons}
      </Box>
    </Box>
  );
  return (
    <Stack direction="row" gap={0.75} flexWrap={sar ? "wrap" : undefined}
      sx={{ overflowX: sar ? undefined : "auto", pb: 0.5 }}>
      {buttons}
    </Stack>
  );
}

