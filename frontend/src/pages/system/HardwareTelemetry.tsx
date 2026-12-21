import { getLocale } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { Box, Typography } from "@mui/material";
import { Cpu, MemoryStick } from "lucide-react";
import type { HostGpu } from "../../api/types";
import { Stack } from "../../components/Stack";
import { useStudioStatus } from "../../state/status";

const card = {
  p: 2, minWidth: 0, bgcolor: "var(--legacy-hex-141416)",
  border: "1px solid var(--legacy-hex-29272c)",
};
const labelStyle = { display: "block", fontSize: 11, mb: 0.75 };

function format(value: number | null | undefined, unit: string) {
  return value == null || !Number.isFinite(value) ? "—" : `${value.toLocaleString(getLocale())} ${unit}`;
}

function Meter({ percent }: { percent?: number }) {
  if (percent == null) return null;
  return <Box sx={{ height: 4, bgcolor: "divider", mt: 1 }}>
    <Box sx={{ height: 4, width: `${Math.max(0, Math.min(100, percent))}%`, bgcolor: "primary.main" }} />
  </Box>;
}

function GpuCard({ gpu, index, count }: { gpu: HostGpu; index: number; count: number }) {
  const { t } = useTranslation();
  const total = gpu.vram_total_gb;
  const used = gpu.vram_used_gb;
  const memory = total ? `${format(used, "GB")} / ${format(total, "GB")}` : format(used, "GB");
  const metrics = [
    { label: t("reviewedLabels.gpuUsage"), value: format(gpu.gpu_pct, "%"), percent: gpu.gpu_pct },
    { label: "VRAM", value: memory, percent: used != null && total ? used / total * 100 : undefined },
    { label: t("reviewedLabels.temperature"), value: format(gpu.temperature_c ?? gpu.temperatures?.GPU, "°C") },
  ];
  const sensors = [
    [t("reviewedLabels.sharedMemory"), gpu.vram_shared_gb, "GB"],
    [t("reviewedLabels.hotspotTemperature"), gpu.temperatures?.GPU_HOTSPOT, "°C"],
    [t("reviewedLabels.vramTemperature"), gpu.temperatures?.VRAM, "°C"],
    [t("reviewedLabels.fanRpm"), gpu.fan_rpm, "RPM"],
    [t("reviewedLabels.fanSpeed"), gpu.fan_pct, "%"],
    [t("reviewedLabels.power"), gpu.power_w, "W"],
    [t("reviewedLabels.coreClock"), gpu.core_clock_mhz, "MHz"],
    [t("reviewedLabels.memoryClock"), gpu.memory_clock_mhz, "MHz"],
  ] as const;
  const readings = sensors.filter(([, value]) => value != null && Number.isFinite(value));

  return <Box sx={card}>
    <Typography variant="label" sx={labelStyle}>{count > 1 ? `${t("system.graphics")} · GPU ${index + 1}` : t("system.graphics")}</Typography>
    <Typography variant="h3" sx={{ overflowWrap: "anywhere" }}>{gpu.name || t("ui.graphicsAdapter")}</Typography>
    {gpu.vendor && !gpu.name?.toLowerCase().includes(gpu.vendor.toLowerCase()) &&
      <Typography variant="caption" color="text.secondary">{gpu.vendor}</Typography>}
    <Box sx={{ display: "grid", gridTemplateColumns: "repeat(3,minmax(0,1fr))", gap: 1, mt: 1.5 }}>
      {metrics.map(({ label, value, percent }) => <Box key={label} sx={{ bgcolor: "var(--legacy-hex-0e0e10)", p: 1.25, minWidth: 0 }}>
        <Typography variant="label" sx={labelStyle}>{label}</Typography>
        <Typography variant="mono" sx={{ display: "block", fontSize: { xs: 14, sm: 18 }, overflowWrap: "anywhere" }}>{value}</Typography>
        <Meter percent={percent} />
      </Box>)}
    </Box>
    {readings.length > 0 && <Box sx={{
      display: "grid", gridTemplateColumns: { xs: "repeat(2,minmax(0,1fr))", sm: "repeat(3,minmax(0,1fr))" },
      gap: 1.5, borderTop: 1, borderColor: "divider", pt: 1.5, mt: 1.5,
    }}>
      {readings.map(([label, value, unit]) => <Box key={label}>
        <Typography variant="label" sx={labelStyle}>{label}</Typography>
        <Typography variant="mono" sx={{ fontSize: 14 }}>{format(value, unit)}</Typography>
      </Box>)}
    </Box>}
  </Box>;
}

export function HardwareTelemetry() {
  const { t } = useTranslation();
  const watcher = useStudioStatus(s => s.baglanti ? s.d?.bekci : null);
  const hardware = useStudioStatus(s => s.baglanti ? s.d?.hardware : undefined);
  const gpus = hardware?.gpus ?? (hardware?.gpu_name || hardware?.gpu_pct != null || hardware?.vram_total_gb != null
    ? [{ ...hardware, id: "legacy", name: hardware.gpu_name }] : []);
  const topology = [
    hardware?.cpu_cores != null && t("reviewedLabels.physicalCores", { count: hardware.cpu_cores }),
    hardware?.cpu_threads != null && t("reviewedLabels.logicalProcessors", { count: hardware.cpu_threads }),
  ].filter(Boolean).join(" · ");

  return <Box sx={{
    display: "grid", gridTemplateColumns: "minmax(0,1fr)", gap: 1.5, alignItems: "start",
    "@container system (min-width: 800px)": { gridTemplateColumns: "minmax(0,1.8fr) minmax(0,1fr)" },
  }}>
    <Stack gap={1.5}>
      {gpus.map((gpu, index) => <GpuCard key={gpu.id} gpu={gpu} index={index} count={gpus.length} />)}
      {!gpus.length && <Box sx={card}>
        <Typography variant="label" sx={labelStyle}>{t("system.graphics")}</Typography>
        <Typography variant="body2" color="text.secondary">
          {hardware?.gpus ? t("ui.noGraphicsAdapterDetected") : t("reviewedLabels.waitingForGpu")}
        </Typography>
      </Box>}
    </Stack>
    <Box sx={{
      display: "grid", gridTemplateColumns: { xs: "minmax(0,1fr)", sm: "repeat(2,minmax(0,1fr))" }, gap: 1.5,
      "@container system (min-width: 800px)": { gridTemplateColumns: "minmax(0,1fr)" },
    }}>
      <Box sx={card}>
        <Stack direction="row" alignItems="center" gap={1}>
          <Cpu size={20} aria-hidden="true" />
          <Typography sx={{ fontWeight: 650, overflowWrap: "anywhere" }}>{hardware?.cpu_name || t("ui.cpu")}</Typography>
        </Stack>
        <Typography variant="label" sx={{ ...labelStyle, mt: 1 }}>{t("ui.cpuUsage")}</Typography>
        <Typography variant="mono" sx={{ fontSize: 24, display: "block" }}>{format(hardware?.cpu_pct, "%")}</Typography>
        {topology && <Typography variant="caption" component="div">{topology}</Typography>}
        <Typography variant="caption">{t("ui.temperature")}{' '}{format(hardware?.temperatures?.CPU, "°C")}</Typography>
      </Box>
      <Box sx={card}>
        <Stack direction="row" alignItems="center" gap={1}>
          <MemoryStick size={20} aria-hidden="true" />
          <Typography sx={{ fontWeight: 650 }}>{t("ui.systemMemory")}</Typography>
        </Stack>
        <Typography variant="label" sx={{ ...labelStyle, mt: 1 }}>{t("ui.memoryUsage")}</Typography>
        <Typography variant="mono" sx={{ fontSize: 24, display: "block" }}>{format(hardware?.ram_pct, "%")}</Typography>
        <Meter percent={hardware?.ram_pct} />
        <Typography variant="caption" component="div" sx={{ mt: 1 }}>
          {t("ui.available")}{' '}{format(hardware?.ram_free_gb, "GB")} / {format(hardware?.ram_total_gb, "GB")}
        </Typography>
        {watcher && <Typography variant="caption">Commit · {watcher.commit.kullanilan} / {watcher.commit.toplam} GB</Typography>}
      </Box>
    </Box>
  </Box>;
}
