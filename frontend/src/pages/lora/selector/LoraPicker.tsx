import { Box } from "@mui/material";
import type { KreaLora } from "../../../api/endpoints";
import { LoraMiniCard } from "../components/LoraMiniCard";
export function LoraPicker({ liste: list, secili: selected, tikla, kaldir: remove, guc: strength }: {
  liste: KreaLora[];
  secili: (l: KreaLora) => boolean;
  tikla: (l: KreaLora) => void;
  kaldir?: (l: KreaLora) => void;
  guc?: (l: KreaLora) => number | undefined;
}) {
  return <Box sx={{ display: "grid", gap: 1, width: "100%", gridTemplateColumns: "repeat(auto-fill, minmax(min(100%, 180px), 1fr))" }}>
    {list.map(l => <LoraMiniCard key={l.dosya} l={l} secili={selected(l)} guc={strength?.(l)} onClick={() => tikla(l)} onDelete={remove ? () => remove(l) : undefined} />)}
  </Box>;
}
