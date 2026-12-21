import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
// Grafik: çözünürlük başına üretim süresi alanı (ölçümlerin ortadaki yarısı) ve ortalama çizgisi.
// Eksenler görünen verinin aralığına yakınlaşır; çözünürlükler çiplerle gizlenir (0.4 MP varsayılan gizli: yalnız test).
// Kesikli çizgi duvar, noktalı çizgi ulaşılan en uzun; düğmeyle eksenler yer değiştirir.
import {
  Box,
  Chip,
  IconButton,
  Paper,
  Tooltip,
  Typography,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { ArrowLeftRight } from "lucide-react";
import { useState } from "react";
import { Stack } from "../../../components/Stack";
import { keyByContent } from "../../../lib/keys";
import type { SpecRow } from "../types";
import {
  type Band,
  type MeasuredAttempt,
  bands,
  measuredAttempts,
  productionMinutes,
  RESULT_NAMES,
  limitLabel,
  limitLevels,
  mpColor,
  niceRange,
  resolutions,
} from "./specs";

const WIDTH = 680;
const HEIGHT = 340;
const LEFT = 44;
const BOTTOM = 36;
const TOP = 12;
const RIGHT = 12;

// Tek süre seviyesi olan alan çizgiye dönmesin: dikeyde ± bu kadar sn, yatayda en az bu kadar dk
const BAND_PAD_SN = 0.35;
const BAND_MIN_MIN = 0.15;
const LIMIT_DASH = { wall: "6 4", reached: "2 4" } as const;

const SWAP_KEY = "zincir_specs_eksen";
const HIDDEN_KEY = "zincir_specs_gizli";
const DEFAULT_HIDDEN = [0.4]; // 0.4 MP yalnız test; kalite düşük

function storedHidden(): number[] {
  try {
    const value = JSON.parse(localStorage.getItem(HIDDEN_KEY) ?? "null");
    return Array.isArray(value) ? value : DEFAULT_HIDDEN;
  } catch {
    return DEFAULT_HIDDEN;
  }
}

interface ChartAxis {
  lo: number;
  hi: number;
  step: number;
  label: string;
}

// swapped: yatay video süresi (sn), dikey üretim süresi (dk)
function makeScales(rows: SpecRow[], points: MeasuredAttempt[], swapped: boolean) {
  const levels = resolutions(rows).flatMap((mp) => bands(rows, mp));
  const minutes: ChartAxis = {
    ...niceRange([
      ...levels.flatMap((b) => [b.low, b.high, b.mean]),
      ...points.map(productionMinutes),
    ]),
    label: "Üretim süresi (dk)",
  };
  const seconds: ChartAxis = {
    ...niceRange([
      ...levels.flatMap((b) => [b.sn - BAND_PAD_SN, b.sn + BAND_PAD_SN]),
      ...limitLevels(rows).map((group) => group[0].sn),
      ...points.map((row) => row.sn),
    ]),
    label: "Video süresi (sn)",
  };
  const horizontal = swapped ? seconds : minutes;
  const vertical = swapped ? minutes : seconds;
  const hx = (v: number) =>
    LEFT +
    ((v - horizontal.lo) / (horizontal.hi - horizontal.lo)) *
      (WIDTH - LEFT - RIGHT);
  const vy = (v: number) =>
    HEIGHT -
    BOTTOM -
    ((v - vertical.lo) / (vertical.hi - vertical.lo)) * (HEIGHT - BOTTOM - TOP);

  return {
    swapped,
    minutes,
    horizontal,
    vertical,
    hx,
    vy,
    // (üretim dk, video sn) -> ekran noktası
    at: (min: number, sn: number): [number, number] =>
      swapped ? [hx(sn), vy(min)] : [hx(min), vy(sn)],
  };
}

type Scales = ReturnType<typeof makeScales>;

const ticks = ({ lo, hi, step }: ChartAxis) =>
  Array.from(
    { length: Math.round((hi - lo) / step) + 1 },
    (_, n) => +(lo + n * step).toFixed(4),
  );

function Axes({ scales }: Readonly<{ scales: Scales }>) {
  const { horizontal, vertical, hx, vy } = scales;
  return (
    <g>
      {ticks(vertical).map((v) => (
        <g key={`y${v}`}>
          <line
            x1={LEFT}
            x2={WIDTH - RIGHT}
            y1={vy(v)}
            y2={vy(v)}
            stroke="currentColor"
            strokeOpacity={0.12}
          />
          <text x={LEFT - 6} y={vy(v) + 4} textAnchor="end">
            {v}
          </text>
        </g>
      ))}
      {ticks(horizontal).map((v) => (
        <g key={`x${v}`}>
          <line
            x1={hx(v)}
            x2={hx(v)}
            y1={TOP}
            y2={HEIGHT - BOTTOM}
            stroke="currentColor"
            strokeOpacity={0.06}
          />
          <text x={hx(v)} y={HEIGHT - BOTTOM + 16} textAnchor="middle">
            {v}
          </text>
        </g>
      ))}
      <text x={(WIDTH + LEFT) / 2} y={HEIGHT - 4} textAnchor="middle">
        {horizontal.label}
      </text>
      <text
        transform={`translate(12 ${(HEIGHT - BOTTOM) / 2}) rotate(-90)`}
        textAnchor="middle"
      >
        {vertical.label}
      </text>
    </g>
  );
}

// labels: etiket katmanı (alanların üstünde okunsun), değilse çizgiler
function Walls({
  rows,
  scales,
  labels = false,
}: Readonly<{ rows: SpecRow[]; scales: Scales; labels?: boolean }>) {
  return (
    <g>
      {limitLevels(rows).map((group) => {
        const [x1, y1] = scales.at(scales.minutes.lo, group[0].sn);
        const [x2, y2] = scales.at(scales.minutes.hi, group[0].sn);
        // dikey çizgide etiket çizgi boyunca, üstten aşağı
        const label = scales.swapped
          ? { transform: `translate(${x1 - 5} ${TOP}) rotate(-90)` }
          : { x: x2 - 4, y: y1 - 5 };
        return (
          <g key={group[0].sn}>
            {!labels &&
              group.map(({ mp, kind }, n) => (
                <line
                  key={mp}
                  x1={x1}
                  x2={x2}
                  y1={y1}
                  y2={y2}
                  stroke={mpColor(mp)}
                  strokeWidth={2}
                  strokeDasharray={LIMIT_DASH[kind]}
                  strokeDashoffset={n * 5}
                />
              ))}
            {labels && (
              <text
                {...label}
                className="limit-label"
                textAnchor="end"
                style={{ fill: mpColor(group[group.length - 1].mp) }}
              >
                {limitLabel(group)}
              </text>
            )}
          </g>
        );
      })}
    </g>
  );
}

function bandOutline(levels: Band[], scales: Scales) {
  const left = (b: Band) => Math.min(b.low, b.mean - BAND_MIN_MIN / 2);
  const right = (b: Band) => Math.max(b.high, b.mean + BAND_MIN_MIN / 2);
  const first = levels[0];
  const last = levels[levels.length - 1];
  const points: [number, number][] = [
    [left(first), first.sn - BAND_PAD_SN],
    ...levels.map((b): [number, number] => [left(b), b.sn]),
    [left(last), last.sn + BAND_PAD_SN],
    [right(last), last.sn + BAND_PAD_SN],
    ...[...levels].reverse().map((b): [number, number] => [right(b), b.sn]),
    [right(first), first.sn - BAND_PAD_SN],
  ];
  return points.map(([m, sn]) => scales.at(m, sn).join(",")).join(" ");
}

interface Hover {
  mp: number;
  band: Band;
}

function Series({
  rows,
  mp,
  scales,
  onHover,
}: Readonly<{
  rows: SpecRow[];
  mp: number;
  scales: Scales;
  onHover: (hover: Hover | null) => void;
}>) {
  const levels = bands(rows, mp);
  const color = mpColor(mp);
  if (!levels.length) return null;

  return (
    <g>
      <polygon
        points={bandOutline(levels, scales)}
        fill={color}
        fillOpacity={0.16}
        stroke={color}
        strokeOpacity={0.45}
        strokeLinejoin="round"
      />
      {levels.length > 1 && (
        <polyline
          fill="none"
          stroke={color}
          strokeWidth={2}
          strokeLinejoin="round"
          points={levels
            .map((b) => scales.at(b.mean, b.sn).join(","))
            .join(" ")}
        />
      )}
      {levels.map((band) => {
        const [cx, cy] = scales.at(band.mean, band.sn);
        return (
          <g key={band.sn} fill={color}>
            <circle cx={cx} cy={cy} r={3.5} />
            <text className="mean-label" x={cx} y={cy - 7} textAnchor="middle">
              {band.mean.toFixed(1)}
            </text>
            {/* geniş, görünmez hedef: üstüne gelince ayrıntı */}
            <circle
              cx={cx}
              cy={cy}
              r={11}
              fill="transparent"
              style={{ cursor: "pointer" }}
              onMouseEnter={() => onHover({ mp, band })}
              onMouseLeave={() => onHover(null)}
            />
          </g>
        );
      })}
    </g>
  );
}

const RECENT_COUNT = 5;

function attemptPosition(row: MeasuredAttempt) {
  return `${row.sn}|${row.toplam_sn}`;
}

function AttemptMark({ row }: Readonly<{ row: MeasuredAttempt }>) {
  if (row.sonuc !== "tamam") {
    return (
      <path d="M -3 -3 L 3 3 M 3 -3 L -3 3" fill="none" strokeWidth={1.5} />
    );
  }
  return (
    <circle
      r={2.8}
      fill={row.kismi ? "none" : "currentColor"}
      fillOpacity={0.65}
      strokeWidth={row.kismi ? 1.5 : 0}
    />
  );
}

function RawPoints({ points, scales }: Readonly<{ points: MeasuredAttempt[]; scales: Scales }>) {
  const recent = new Set(points.slice(-RECENT_COUNT));
  const positions = new Map<string, MeasuredAttempt[]>();
  for (const row of points) {
    const key = attemptPosition(row);
    const group = positions.get(key) ?? [];
    group.push(row);
    positions.set(key, group);
  }
  return (
    <g>
      {keyByContent(points, (row) => [row.zaman, row.is, row.parca, row.mp, row.sn, row.toplam_sn].join("|")).map(({ key, item: row }) => {
        const [cx, cy] = scales.at(productionMinutes(row), row.sn);
        const same = positions.get(attemptPosition(row)) ?? [row];
        const detail = [
          `${row.zaman} · ${row.mp} MP · ${row.sn} sn ${row.sonuc === "tamam" ? "video" : "hedef"}`,
          `${row.toplam_sn} sn geçen süre · ${RESULT_NAMES[row.sonuc]}${row.kismi ? " · kısmi" : ""}${row.toplu ? " · toplu ortalama" : ""}`,
          row.is ? `${row.is} · parça ${row.parca ?? "—"}` : "",
          same.length > 1 ? `Aynı konumda ${same.length} ölçüm: ${same.slice(-5).map((r) => `${r.zaman} (${r.mp} MP)`).join(", ")}` : "",
        ].filter(Boolean).join("\n");
        return (
          <g key={key} transform={`translate(${cx} ${cy})`} style={{ color: mpColor(row.mp) }} stroke="currentColor">
            <title>{detail}</title>
            {recent.has(row) && <circle r={5.5} fill="none" strokeWidth={1.1} />}
            <AttemptMark row={row} />
            <circle r={4} fill="transparent" stroke="none" style={{ cursor: "help" }} />
          </g>
        );
      })}
    </g>
  );
}

function HoverCard({
  hover,
  scales,
}: Readonly<{ hover: Hover; scales: Scales }>) {
  const { mp, band } = hover;
  const [cx, cy] = scales.at(band.mean, band.sn);
  return (
    <Paper
      elevation={6}
      sx={{
        position: "absolute",
        left: `${(cx / WIDTH) * 100}%`,
        top: `${(cy / HEIGHT) * 100}%`,
        transform: "translate(-50%, calc(-100% - 14px))",
        px: 1.25,
        py: 0.75,
        pointerEvents: "none",
        whiteSpace: "nowrap",
        borderLeft: `3px solid ${mpColor(mp)}`,
      }}
    >
      <Typography variant="caption" sx={{ fontWeight: 700, display: "block" }}>
        {mp} MP · {band.sn} sn video
      </Typography>
      <Typography variant="caption" sx={{ display: "block" }}>
        Ortalama {band.mean.toFixed(1)} dk
      </Typography>
      <Typography
        variant="caption"
        color="text.secondary"
        sx={{ display: "block" }}
      >
        {band.min.toFixed(1)}–{band.max.toFixed(1)} dk · {band.count} {catalogText("additional.318ec71789d0")}
      </Typography>
    </Paper>
  );
}

function Toolbar({
  all,
  hidden,
  onToggle,
  onSwap,
}: Readonly<{
  all: number[];
  hidden: number[];
  onToggle: (mp: number) => void;
  onSwap: () => void;
}>) {
  const { t: translateUi } = useTranslation();
  return (
    <Stack direction="row" gap={0.75} flexWrap="wrap" alignItems="center">
      {all.map((mp) => {
        const on = !hidden.includes(mp);
        return (
          <Chip
            key={mp}
            size="small"
            label={`${mp} MP`}
            variant={on ? "filled" : "outlined"}
            onClick={() => onToggle(mp)}
            icon={
              <Box
                sx={{
                  width: 8,
                  height: 8,
                  borderRadius: 9,
                  border: `2px solid ${mpColor(mp)}`,
                  bgcolor: on ? mpColor(mp) : "transparent",
                }}
              />
            }
            sx={{
              opacity: on ? 1 : 0.5,
              "& .MuiChip-icon": { ml: 1 },
            }}
          />
        );
      })}
      <Typography variant="caption" color="text.secondary" sx={{ ml: 0.5 }}>
        {translateUi("ui.showHide")}
      </Typography>
      <Tooltip title={translateUi("ui.swapAxes")}>
        <IconButton size="small" onClick={onSwap} sx={{ ml: "auto" }}>
          <ArrowLeftRight size={16} />
        </IconButton>
      </Tooltip>
    </Stack>
  );
}

function Key() {
  const line = (style: string) => (
    <Box
      sx={{ width: 18, borderTop: `2px ${style}`, color: "text.secondary" }}
    />
  );
  const item = (mark: React.ReactNode, text: string) => (
    <Stack direction="row" alignItems="center" gap={0.75}>
      {mark}
      <Typography variant="caption" color="text.secondary">
        {text}
      </Typography>
    </Stack>
  );
  return (
    <Stack direction="row" gap={2} flexWrap="wrap">
      {item(
        <Box
          sx={{
            width: 14,
            height: 10,
            bgcolor: "text.secondary",
            opacity: 0.3,
            borderRadius: 0.5,
          }}
        />,
        "ölçümlerin ortadaki yarısı",
      )}
      {item(line("solid"), "ortalama (sayılar dk)")}
      {item(<Box sx={{ width: 6, height: 6, borderRadius: "50%", bgcolor: "text.secondary" }} />, "tek ölçüm")}
      {item(<Box sx={{ width: 8, height: 8, borderRadius: "50%", border: "1px solid currentColor", color: "text.secondary" }} />, "kısmi ölçüm")}
      {item(<Typography variant="caption">×</Typography>, "başarısız deneme")}
      {item(<Box sx={{ width: 12, height: 12, borderRadius: "50%", border: "1px solid currentColor", color: "text.secondary", display: "grid", placeItems: "center" }}><Box sx={{ width: 4, height: 4, borderRadius: "50%", bgcolor: "currentColor" }} /></Box>, "son 5 ölçüm")}
      {item(line("dashed"), "duvar: daha uzunu çöktü")}
      {item(line("dotted"), "ulaşılan en uzun (altında çökme var)")}
    </Stack>
  );
}

export function SpecsChart({ rows }: Readonly<{ rows: SpecRow[] }>) {
  const { t: translateUi } = useTranslation();
  const theme = useTheme();
  const [swapped, setSwapped] = useState(
    () => localStorage.getItem(SWAP_KEY) === "1",
  );
  const [hidden, setHidden] = useState(storedHidden);
  const [hover, setHover] = useState<Hover | null>(null);

  const all = resolutions(rows);
  const visible = rows.filter((row) => !hidden.includes(row.mp));
  const points = measuredAttempts(visible);
  const scales = makeScales(visible, points, swapped);
  const latest = visible[visible.length - 1];

  const swap = () => {
    localStorage.setItem(SWAP_KEY, swapped ? "0" : "1");
    setSwapped(!swapped);
  };
  const toggle = (mp: number) => {
    const next = hidden.includes(mp)
      ? hidden.filter((m) => m !== mp)
      : [...hidden, mp];
    localStorage.setItem(HIDDEN_KEY, JSON.stringify(next));
    setHidden(next);
    setHover(null);
  };

  return (
    <Stack gap={1}>
      <Toolbar all={all} hidden={hidden} onToggle={toggle} onSwap={swap} />
      {latest && (
        <Typography variant="caption" color="text.secondary">
          {points.length} {catalogText("additional.9fb5eceea58b")} {visible.length} {catalogText("additional.a8c29339f971")} {latest.zaman}
          {points.length < visible.length && ` · ${visible.length - points.length} kayıtta geçerli süre yok`}
        </Typography>
      )}
      {visible.length ? (
        <Box sx={{ position: "relative" }}>
          <Box
            component="svg"
            viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
            role="img"
            aria-label={translateUi("ui.videoLengthAndGenerationTimeByResolution")}
            sx={{
              display: "block",
              width: "100%",
              height: "auto",
              color: "text.secondary",
              fontSize: 11,
              "& text": { fill: "currentColor" },
              "& g[fill] text": { fill: "inherit" },
              "& .mean-label, & .limit-label": {
                paintOrder: "stroke",
                stroke: theme.palette.background.paper,
                strokeWidth: 3,
              },
              "& .mean-label": { fontSize: 10, fontWeight: 600 },
            }}
          >
            <Axes scales={scales} />
            <Walls rows={visible} scales={scales} />
            {resolutions(visible).map((mp) => (
              <Series
                key={mp}
                rows={visible}
                mp={mp}
                scales={scales}
                onHover={setHover}
              />
            ))}
            <RawPoints points={points} scales={scales} />
            <Walls rows={visible} scales={scales} labels />
          </Box>
          {hover && <HoverCard hover={hover} scales={scales} />}
        </Box>
      ) : (
        <Typography variant="body2" color="text.secondary" sx={{ py: 4 }}>
          {translateUi("ui.selectAResolutionToShow")}
        </Typography>
      )}
      <Key />
    </Stack>
  );
}
