import { translateUi as catalogText } from "../../../utils/translate";
import { useTranslation } from "react-i18next";
// Specs tabloları: çözünürlük başına özet ve tek tek üretimler (en yeni üstte)
import {
  Box, Button, Typography, TextField, MenuItem,
} from "@mui/material";
import { useState } from "react";
import { keyByContent } from "../../../lib/keys";
import type { SpecRow } from "../types";
import {
  productionMinutes,
  resolutions,
  RESULT_NAMES,
  summaryRow,
} from "./specs";

export function SpecsSummary({ rows }: Readonly<{ rows: SpecRow[] }>) {
  const { t: translateUi } = useTranslation();
  const items = resolutions(rows).map(mp => ({mp,...summaryRow(rows,mp)}));
  const max = Math.max(1,...items.map(r=>Number(r.minutesPerSecond)||0));
  return <Box sx={{display:"grid",gap:1.5}}><Typography variant="label">{translateUi("ui.performanceByResolution")}</Typography>{items.map(r=><Box key={r.mp} sx={{borderBottom:1,borderColor:"divider",pb:1}}><Box sx={{display:"flex",justifyContent:"space-between",gap:1}}><Typography variant="body2">{r.mp} MP</Typography><Typography variant="mono">{r.minutesPerSecond} dk / video sn</Typography></Box><Box sx={{height:7,bgcolor:"divider",my:1}}><Box sx={{height:7,bgcolor:"primary.main",width:`${(Number(r.minutesPerSecond)||0)/max*100}%`}}/></Box><Typography variant="caption">{r.done}/{r.total} tamam · {r.failed} {catalogText("additional.3c3fd1a8673b")} {r.longest} · Duvar {r.wall}</Typography></Box>)}</Box>;
}

function stageTimes(row: SpecRow) {
  return ["1", "2", "3"].map((stage) => row.asama?.[stage] ?? "—").join(" / ");
}

function note(row: SpecRow) {
  const source = row.kaynak === "test" ? "test · " : "";
  return source + (row.not || row.is || "");
}

export function SpecsList({ rows }: Readonly<{ rows: SpecRow[] }>) {
  const { t: translateUi } = useTranslation();
  const [filter, setFilter] = useState("all");
  const [page, setPage] = useState(0);
  const [expanded, setExpanded] = useState<string | null>(null);
  const filtered = rows.filter(row => filter === "all" || (filter === "ok" ? row.sonuc === "tamam" : row.sonuc !== "tamam"));
  const newestFirst = keyByContent([...filtered].reverse(), row => [row.zaman, row.is, row.parca, row.mp].join("|"));
  const pages = Math.max(1, Math.ceil(newestFirst.length / 15));
  const current = Math.min(page, pages - 1);
  return <Box sx={{ minWidth: 0 }}>
    <Box sx={{ display: "flex", alignItems: "center", gap: 1, mb: 1 }}>
      <TextField select size="small" value={filter} onChange={e => { setFilter(e.target.value); setPage(0); setExpanded(null); }}>
        <MenuItem value="all">{translateUi("gallery.all")}</MenuItem><MenuItem value="ok">{translateUi("ui.succeeded")}</MenuItem><MenuItem value="fail">{translateUi("ui.failed")}</MenuItem>
      </TextField>
      <Typography variant="caption">{filtered.length} {catalogText("additional.3b5908944835")}</Typography>
    </Box>
    {newestFirst.slice(current * 15, current * 15 + 15).map(({item: row, key}) => <Box key={key} sx={{ borderBottom: 1, borderColor: "divider" }}>
      <Box component="button" type="button" aria-expanded={expanded === key} onClick={() => setExpanded(expanded === key ? null : key)} sx={{ width: "100%", display: "grid", gridTemplateColumns: { xs: "1fr 1fr", sm: "1.2fr 1fr .7fr .8fr" }, alignItems: "center", gap: 1, textAlign: "left", p: 1, bgcolor: "transparent", color: "text.primary", border: 0, cursor: "pointer", "&:hover": { bgcolor: "action.hover" } }}>
        <Typography variant="caption">{row.zaman}</Typography>
        <Typography variant="body2">{row.mp} MP · {row.sn} sn{row.devam && " (devam)"}</Typography>
        <Typography variant="mono">{row.toplam_sn ? `${productionMinutes(row).toFixed(1)} dk` : "—"}{row.kismi && " *"}</Typography>
        <Typography variant="caption" color={row.sonuc === "tamam" ? "success.main" : "error.main"}>{RESULT_NAMES[row.sonuc] ?? row.sonuc} {expanded === key ? "▴" : "▾"}</Typography>
      </Box>
      {expanded === key && <Box sx={{ p: 1.5, bgcolor: "action.hover", overflowWrap: "anywhere" }}>
        <Typography variant="caption" component="div">{row.genislik ? `${row.genislik} × ${row.yukseklik} · ` : ""}{translateUi("ui.textEncodingSamplingDecoding")}{' '}{stageTimes(row)} sn</Typography>
        <Typography variant="body2" sx={{ mt: 1, whiteSpace: "pre-wrap" }}>{note(row) || "Not yok."}</Typography>
      </Box>}
    </Box>)}
    {!filtered.length && <Typography variant="body2" sx={{ p: 2 }}>{translateUi("ui.noRecords")}</Typography>}
    <Box sx={{ display: "flex", justifyContent: "flex-end", alignItems: "center", gap: 1, mt: 1 }}>
      <Button size="small" disabled={current === 0} onClick={() => {setPage(current - 1); setExpanded(null);}}>{translateUi("ui.previous")}</Button>
      <Typography variant="caption">{current + 1} / {pages}</Typography>
      <Button size="small" disabled={current + 1 >= pages} onClick={() => {setPage(current + 1); setExpanded(null);}}>Sonraki</Button>
    </Box>
  </Box>;
}
