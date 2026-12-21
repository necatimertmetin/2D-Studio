import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
// Specs: H3 üretim ölçümleri. Sayfa görünürken yüklenir.
import {
  Box, Button, Dialog, DialogTitle, DialogContent, DialogActions, Checkbox,
  FormControlLabel,
  MenuItem,
  TextField,
  Typography,
} from "@mui/material";
import { useEffect, useState } from "react";
import { Stack } from "../../../components/Stack";
import { showNotification } from "../../../state/notifications";
import { useStudioStatus } from "../../../state/status";
import { getProductionMeasurements, getSpecs } from "../api";
import type { SpecRow } from "../types";
import { ProductionChart } from "./ProductionChart";
import { SpecsChart } from "./SpecsChart";
import { SpecsList, SpecsSummary } from "./SpecsTables";

export function SpecsContent() {
  const { t: translateUi } = useTranslation();
  const [rows, setRows] = useState<SpecRow[] | null>(null);
  const [production, setProduction] = useState<Awaited<
    ReturnType<typeof getProductionMeasurements>
  > | null>(null);
  const [period, setPeriod] = useState("all");
  const [model, setModel] = useState("h3");
  const [history, setHistory] = useState(false);
  // Toplu çalıştırmalar: süre iş başına ortalama, tek işe göre kısa çıkar; varsayılan gizli
  const [showBatch, setShowBatch] = useState(false);

  useEffect(() => {
    let active = true;
    let pending = false;
    let dirty = false;
    let reportedError = false;

    async function refresh() {
      if (!active || document.hidden) return;
      if (pending) { dirty = true; return; }
      pending = true;
      try {
        const [next, production] = await Promise.all([
          getSpecs(),
          getProductionMeasurements(),
        ]);
        if (active) {
          setRows(next);
          setProduction(production);
        }
        reportedError = false;
      } catch (error) {
        if (active && !reportedError) showNotification((error as Error).message, true);
        reportedError = true;
      } finally {
        pending = false;
        if (dirty && active) { dirty = false; void refresh(); }
      }
    }

    const visible = () => { if (!document.hidden) void refresh(); };
    const fallback = window.setInterval(() => {
      if (!useStudioStatus.getState().baglanti) void refresh();
    }, 15_000);
    window.addEventListener("studio-specs-changed", refresh);
    document.addEventListener("visibilitychange", visible);
    void refresh();
    return () => {
      active = false;
      clearInterval(fallback);
      window.removeEventListener("studio-specs-changed", refresh);
      document.removeEventListener("visibilitychange", visible);
    };
  }, []);

  if (!rows) {
    return <Typography variant="body2">{translateUi("loading")}</Typography>;
  }

  const inPeriod = (r: {zaman:string}) => period === "all" || Date.parse(r.zaman) >= Date.now()-Number(period)*86400000;
  const shown = (showBatch ? rows : rows.filter((row) => !row.toplu)).filter(inPeriod);
  const measurements = (production?.rows ?? []).filter(inPeriod);
  const selected = measurements.filter(r=>r.model===model);
  const timed = model === "h3" ? shown.filter(r=>r.sonuc==="tamam"&&!r.kismi&&r.toplam_sn!=null).map(r=>r.toplam_sn!) : selected.map(r=>r.toplam_sn);
  const done = model === "h3" ? shown.filter(r=>r.sonuc==="tamam").length : selected.length;
  const avg = timed.length ? Math.round(timed.reduce((a,b)=>a+b,0)/timed.length) : null;
  const stages = ["1","2","3"].map((id,i)=>{const samples=shown.filter(r=>r.sonuc==="tamam"&&!r.kismi&&r.asama?.[id]!=null).map(r=>r.asama![id]);return {label:["Metin kodlama","Örnekleme","VAE Decode"][i],value:samples.length?samples.reduce((a,b)=>a+b,0)/samples.length:0,color:["var(--legacy-hex-645663)","var(--legacy-hex-ff2e63)","var(--legacy-hex-a56b89)"][i]};});
  const models = new Map(Object.entries(production?.models ?? {}));
  measurements.forEach((row) => models.set(row.model, row.tur));

  return (
    <Stack gap={2} sx={{ pt: 0 }}>
      <Box sx={{display:"flex",gap:1,flexWrap:"wrap"}}><TextField
        select
        size="small"
        label="Model"
        value={model}
        onChange={(e) => setModel(e.target.value)}
        sx={{ alignSelf: "start", minWidth: 200 }}
      >
        <MenuItem value="h3">MiniMax H3</MenuItem>
        {[...models]
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([id, kind]) => (
            <MenuItem key={id} value={id}>
              {modelNames[id] ?? id} · {kindNames[kind]}
            </MenuItem>
          ))}
      </TextField><TextField select size="small" label={translateUi("ui.period")} value={period} onChange={e=>setPeriod(e.target.value)}>{[["1","24 saat"],["7","7 gün"],["30","30 gün"],["all","Tümü"]].map(([v,l])=><MenuItem key={v} value={v}>{l}</MenuItem>)}</TextField></Box>
      <Box sx={{display:"grid",gridTemplateColumns:"repeat(3,minmax(0,1fr))",gap:2}}>{[["TAMAMLANAN",done],["BAŞARI ORANI",model==="h3"&&shown.length?`%${(done/shown.length*100).toFixed(1)}`:"—"],["ORT. SÜRE",avg==null?"—":`${Math.floor(avg/60)} dk ${avg%60} sn`]].map(([l,v])=><Box key={l} sx={{bgcolor:"var(--legacy-hex-0e0e10)",p:1.5,minWidth:0}}><Typography variant="label" sx={{display:"block",fontSize:11,mb:1}}>{l}</Typography><Typography variant="h3" sx={{display:"block",fontSize:22,lineHeight:1.3}}>{v}</Typography></Box>)}</Box>
      {model==="h3"&&stages.some(s=>s.value>0)&&<Box><Typography variant="label" sx={{display:"block",fontSize:11,mb:1}}>{translateUi("ui.generationStages")}</Typography><Box sx={{display:"flex",gap:.5,height:10,my:1}}>{stages.map(s=><Box key={s.label} sx={{flex:s.value,bgcolor:s.color}}/>)}</Box><Box sx={{display:"flex",gap:2,flexWrap:"wrap"}}>{stages.map(s=><Typography key={s.label} variant="caption">{s.label}: {Math.round(s.value)} sn</Typography>)}</Box></Box>}
      {model === "h3" ? (
        <>
          <FormControlLabel
            control={
              <Checkbox
                size="small"
                checked={showBatch}
                onChange={(e) => setShowBatch(e.target.checked)}
              />
            }
            label={
              <Typography variant="body2" color="text.secondary">
                {translateUi("ui.includeBatchesAveragePerJobWhichMayBe")}
              </Typography>
            }
          />
          <Typography variant="caption" color="text.secondary">
            {rows.length} {catalogText("additional.b8a87719d7cd")} {shown.length} filtre dahilinde
            {rows.length > 0 && ` · Son kaydedilen: ${rows[rows.length - 1].zaman}`}
          </Typography>
          <Box sx={{ display: "grid", gap: 2, gridTemplateColumns: "minmax(0,1fr)", "@container system (min-width: 850px)": {gridTemplateColumns:"minmax(0,1.4fr) minmax(0,1fr)"}, alignItems: "start" }}>
            <SpecsChart rows={shown} />
            <SpecsSummary rows={shown} />
          </Box>
          <Button variant="outlined" size="small" sx={{ alignSelf: "flex-start" }} onClick={() => setHistory(true)}>{translateUi("ui.generationHistory2")}{shown.length})</Button>
          <Dialog open={history} onClose={() => setHistory(false)} fullWidth maxWidth="md" scroll="paper">
            <DialogTitle>{translateUi("ui.generationHistory")}</DialogTitle>
            <DialogContent dividers>{history && <SpecsList rows={shown} />}</DialogContent>
            <DialogActions><Button onClick={() => setHistory(false)}>Kapat</Button></DialogActions>
          </Dialog>
        </>
      ) : (
        <ProductionChart
          rows={measurements.filter((row) => row.model === model)}
        />
      )}
    </Stack>
  );
}

const modelNames: Record<string, string> = {
  krea: "Krea 2",
  k2e: "Krea 2 Edit",
  wan: "Wan",
  mmaudio: "MMAudio",
};
const kindNames = { gorsel: "Görsel", video: "Video", ses: "Ses" };
