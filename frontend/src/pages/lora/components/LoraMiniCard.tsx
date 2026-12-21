import { getLocale } from "../../../utils/translate";
import { translateUi as catalogText } from "../../../utils/translate";
import { Box, Typography, IconButton } from "@mui/material";
import { Check, X } from "lucide-react";
import type { KreaLora } from "../../../api/endpoints";
import { getInitials } from "../data/loraRegistry";
import { useLoraCover } from "../data/useLoraCover";
export function LoraMiniCard({ l, secili: selected, guc: strength, onClick, onDelete }: {
  l: KreaLora; secili: boolean; guc?: number; onClick: () => void; onDelete?: () => void;
}) {
  const cover = useLoraCover()[l.ad]?.kapak;
  return <Box sx={{ display: "flex", alignItems: "center", minWidth: 0, border: 1,
    borderColor: selected ? "primary.main" : "divider", borderRadius: 1, bgcolor: "surface.s1" }}>
    <Box component="button" type="button" aria-pressed={selected} onClick={onClick} title={l.not || l.ad}
      sx={{ all: "unset", cursor: "pointer", display: "flex", alignItems: "center", gap: 1, p: .75, flex: 1, minWidth: 0,
        "&:focus-visible": { outline: "2px solid", outlineColor: "primary.main" } }}>
      <Box sx={{ width: 48, height: 48, flexShrink: 0, overflow: "hidden", borderRadius: .75, bgcolor: "action.hover", display: "grid", placeItems: "center" }}>
        {cover ? <Box component="img" src={cover} alt="" loading="lazy" sx={{ width: "100%", height: "100%", objectFit: "cover" }} /> : getInitials(l.ad)}
      </Box>
      <Box sx={{ flex: 1, minWidth: 0 }}><Typography noWrap sx={{ fontSize: 13, fontWeight: 600 }}>{l.ad}</Typography>
        <Typography noWrap sx={{ fontSize: 11, color: "text.secondary" }}>{l.tetik || l.grup}{strength != null ? ` · ${strength.toLocaleString(getLocale())}` : ""}</Typography></Box>
      {selected && <Check size={14} />}
    </Box>
    {onDelete && <IconButton size="small" aria-label={catalogText("additional.t4d0bc387d10d", { v0: (l.ad) })} onClick={onDelete}><X size={14} /></IconButton>}
  </Box>;
}
