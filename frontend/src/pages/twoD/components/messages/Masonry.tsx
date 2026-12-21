// Pinterest tarzı yerleşim: görseller kırpılmaz, kendi oranlarında durur.
// Her öğe o an en kısa sütuna konur; böylece okuma sırası yaklaşık soldan sağa kalır
// (CSS columns sütun sütun yukarıdan aşağı dizip numaraları karıştırıyordu).
import { Box } from "@mui/material";
import { useLayoutEffect, useRef, useState, type ReactNode } from "react";

// Oran yüklenene kadar 4:3 varsayılır; yüklenemeyen görsel 0 yükseklik sayılır
const DEFAULT_RATIO = 4 / 3;

function useWidth() {
  const ref = useRef<HTMLDivElement>(null);
  const [width, setWidth] = useState(0);

  useLayoutEffect(() => {
    const box = ref.current;
    if (!box) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(entry.contentRect.width),
    );
    observer.observe(box);
    return () => observer.disconnect();
  }, []);

  return { ref, width };
}

// Her sütuna düşen öğelerin sırası (öğe dizisindeki indeksleri)
function distribute(
  count: number,
  columns: number,
  heightOf: (index: number) => number,
) {
  const heights = new Array<number>(columns).fill(0);
  // Sütun kimliği konumudur: dağılım değişse de sütun kutuları yeniden kurulmaz
  const placed = Array.from({ length: columns }, (_, n) => ({
    id: `column-${n}`,
    indices: [] as number[],
  }));
  for (let i = 0; i < count; i++) {
    const shortest = heights.indexOf(Math.min(...heights));
    placed[shortest].indices.push(i);
    heights[shortest] += heightOf(i);
  }
  return placed;
}

export interface MasonryItem {
  key: string;
  // (görselin oranını bildir: genişlik / yükseklik, yüklenemezse 0) => kart
  render: (reportRatio: (ratio: number) => void) => ReactNode;
}

export function Masonry({
  items,
  minColumnWidth,
  gap = 8,
}: Readonly<{ items: MasonryItem[]; minColumnWidth: number; gap?: number }>) {
  const { ref, width } = useWidth();
  const [ratios, setRatios] = useState<Record<string, number>>({});

  const columns = Math.max(
    1,
    Math.min(items.length, Math.floor((width + gap) / (minColumnWidth + gap))),
  );
  const heightOf = (i: number) => {
    const ratio = ratios[items[i].key] ?? DEFAULT_RATIO;
    return ratio > 0 ? 1 / ratio : 0;
  };
  const reportRatio = (key: string) => (ratio: number) =>
    setRatios((old) => (old[key] === ratio ? old : { ...old, [key]: ratio }));

  return (
    <Box ref={ref} sx={{ display: "flex", gap: `${gap}px` }}>
      {distribute(items.length, columns, heightOf).map((column) => (
        <Box
          key={column.id}
          sx={{
            flex: 1,
            minWidth: 0,
            display: "flex",
            flexDirection: "column",
            gap: `${gap}px`,
          }}
        >
          {column.indices.map((i) => (
            <Box key={items[i].key}>
              {items[i].render(reportRatio(items[i].key))}
            </Box>
          ))}
        </Box>
      ))}
    </Box>
  );
}
