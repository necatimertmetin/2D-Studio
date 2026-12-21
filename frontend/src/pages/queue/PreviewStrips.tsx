import { Box } from "@mui/material";
import { Stack } from "../../components/Stack";

// parca seritleri: biten dolu, calisan yanip soner
export function PreviewStrips({
  adet: count,
  biten,
  simdi,
}: {
  adet: number;
  biten: (i: number) => boolean;
  simdi?: number;
}) {
  return (
    <Stack direction="row" gap={0.75}>
      {Array.from({ length: count }, (_, k) => k + 1).map((i) => (
        <Box
          key={i}
          sx={{
            flex: 1,
            height: 6,
            borderRadius: 3,
            bgcolor: biten(i)
              ? "primary.main"
              : i === simdi
                ? "accentSoft"
                : "surface.s4",
            outline: i === simdi ? 1 : 0,
            outlineColor: "primary.main",
            animation:
              i === simdi ? "zNabiz 1.6s ease-in-out infinite" : undefined,
            "@keyframes zNabiz": { "50%": { opacity: 0.45 } },
          }}
        />
      ))}
    </Stack>
  );
}
