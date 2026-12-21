import { translateUi as localizeReview } from "../../../utils/translate";
import { getLocale } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { Stack } from "../../../components/Stack";
import { keyByContent } from "../../../lib/keys";
import type { ProductionMeasurement } from "../types";
import { niceRange } from "./specs";

const WIDTH = 640;
const HEIGHT = 300;
const LEFT = 54;
const RIGHT = 622;
const TOP = 24;
const BOTTOM = 248;

const format = (value: number) =>
  value.toLocaleString(getLocale(), { maximumFractionDigits: 3 });

function ticks({ lo, hi, step }: ReturnType<typeof niceRange>) {
  return Array.from(
    { length: Math.round((hi - lo) / step) + 1 },
    (_, i) => lo + i * step,
  );
}

export function ProductionChart({
  rows,
}: Readonly<{ rows: ProductionMeasurement[] }>) {
  const { t: translateUi } = useTranslation();
  if (!rows.length)
    return <Typography variant="body2">{translateUi("ui.noMeasurementsYet")}</Typography>;

  const kind = rows[0].tur;
  const xLabel =
    kind === "gorsel"
      ? "Çözünürlük (MP)"
      : kind === "video"
        ? "Video süresi (sn)"
        : "Üretim sırası (eskiden yeniye)";
  const points = [...rows].reverse().flatMap((row, index) => {
    const x =
      kind === "gorsel" ? row.mp : kind === "video" ? row.sn : index + 1;
    return x != null && Number.isFinite(x) && Number.isFinite(row.toplam_sn)
      ? [{ x, row }]
      : [];
  });
  if (!points.length)
    return (
      <Typography variant="body2">{translateUi("ui.notEnoughMeasurementsToShowTheChart")}</Typography>
    );

  const xRange = niceRange(points.map((p) => p.x));
  const times = points.map((p) => p.row.toplam_sn);
  const yRange = niceRange([0, ...times]);
  const average = times.reduce((sum, time) => sum + time, 0) / times.length;
  const xAt = (x: number) =>
    LEFT + ((x - xRange.lo) / (xRange.hi - xRange.lo)) * (RIGHT - LEFT);
  const yAt = (y: number) =>
    BOTTOM - ((y - yRange.lo) / (yRange.hi - yRange.lo)) * (BOTTOM - TOP);

  return (
    <Stack gap={1}>
      <Typography variant="body2">
        {points.length} {catalogText("additional.7c529f36b7b4")} {format(average)} sn
      </Typography>
      <Box
        component="svg"
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={catalogText("additional.tc326b9c89c03", { v0: (xLabel) })}
        sx={{
          display: "block",
          width: "100%",
          color: "text.secondary",
          fontSize: 12,
          "& text": { fill: "currentColor" },
          "& circle": { fill: "primary.main" },
          "& circle:hover": { opacity: 1, r: 6 },
        }}
      >
        <text x={LEFT} y={14}>
          {translateUi("ui.generationTimeS")}
        </text>
        {ticks(yRange).map((tick) => (
          <g key={tick}>
            <line
              x1={LEFT}
              x2={RIGHT}
              y1={yAt(tick)}
              y2={yAt(tick)}
              stroke="currentColor"
              opacity={0.2}
            />
            <text x={LEFT - 8} y={yAt(tick) + 4} textAnchor="end">
              {format(tick)}
            </text>
          </g>
        ))}
        {ticks(xRange).map((tick) => (
          <g key={tick}>
            <line
              x1={xAt(tick)}
              x2={xAt(tick)}
              y1={TOP}
              y2={BOTTOM}
              stroke="currentColor"
              opacity={0.12}
            />
            <text x={xAt(tick)} y={BOTTOM + 18} textAnchor="middle">
              {format(tick)}
            </text>
          </g>
        ))}
        <line
          x1={LEFT}
          x2={RIGHT}
          y1={yAt(average)}
          y2={yAt(average)}
          stroke="currentColor"
          strokeDasharray="5 4"
        />
        {keyByContent(points, ({ row }) => `${row.is}-${row.zaman}`).map(
          ({ key, item: { x, row } }) => (
            <circle
              key={key}
              cx={xAt(x)}
              cy={yAt(row.toplam_sn)}
              r={4}
              opacity={0.55}
            >
              <title>{catalogText("additional.t03f3e1650e8d", { v0: (row.zaman), v1: (format(row.toplam_sn)), v2: (kind === "gorsel" ? ` · ${format(x)} MP` : kind === "video" ? ` · ${format(x)} sn video` : ""), v3: (row.is) })}</title>
            </circle>
          ),
        )}
        <text x={(LEFT + RIGHT) / 2} y={HEIGHT - 9} textAnchor="middle">
          {xLabel}
        </text>
      </Box>
      <Typography variant="caption" color="text.secondary">
        {translateUi("ui.eachPointIsOneGenerationTheDashedLine")}
        {kind === "video" &&
          localizeReview("reviewedUi.b12a4f651890")}
      </Typography>
    </Stack>
  );
}
