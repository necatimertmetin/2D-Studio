import { useTranslation } from "react-i18next";
import { Box, Button, Stack, Typography } from "@mui/material";
import { useEffect, useState } from "react";
import type { GalleryItem } from "../../api/types";
import { toVisibleMedia, useMediaViewer } from "./media";

type Dugum = { key: string; item?: GalleryItem; audio?: string; name?: string };
type Iliskiler = { sources: Dugum[]; outputs: Dugum[] };

export function MediaLineage({ oge: item, audio, onNavigate }: { oge?: GalleryItem; audio?: string; onNavigate?: () => void }) {
  const { t: translateUi } = useTranslation();
  const key = audio ? `cikti/${audio}` : item?.referans_id ? `ref/${item.referans_id}` : item?.is_ ? `is/${item.is_}` : `cikti/${item?.yol}`;
  const [data, setData] = useState<{ key: string; iliskiler: Iliskiler } | null>(null);

  useEffect(() => {
    const iptal = new AbortController();
    fetch(`/api/soyaagaci?key=${encodeURIComponent(key)}`, { signal: iptal.signal })
      .then((r) => r.ok ? r.json() as Promise<Iliskiler> : null)
      .then((iliskiler) => { if (iliskiler) setData({ key, iliskiler }); })
      .catch(() => {});
    return () => iptal.abort();
  }, [key]);

  if (data?.key !== key) return null;
  const { sources, outputs } = data.iliskiler;
  if (!sources.length && !outputs.length) return null;

  const open = (item: GalleryItem) => {
    onNavigate?.();
    const perde = useMediaViewer.getState();
    const target = toVisibleMedia(item);
    const i = perde.liste.findIndex((g) => g.url === target.url);
    if (i >= 0) perde.ac(perde.liste, i);
    else perde.ac([...perde.liste, target], perde.liste.length);
  };

  return (
    <Box sx={{ mb: 2, pb: 2, borderBottom: 1, borderColor: "divider" }}>
      <Typography variant="h5" sx={{ mb: 1 }}>{translateUi("ui.versionHistory")}</Typography>
      {([["Kaynaklar", sources], ["Bundan üretilenler", outputs]] as const).map(([title, dugumler]) =>
        dugumler.length > 0 && <Box key={title} sx={{ mb: 1 }}>
          <Typography variant="label" component="div" sx={{ mb: 0.75 }}>{title}</Typography>
          <Stack sx={{ gap: 1 }}>
            {dugumler.map((d) => {
              if (d.audio) return <Box key={d.key}>
                <Typography variant="body2">{d.name}</Typography>
                <audio controls preload="none" style={{ width: "100%" }}
                  src={"/studio-audio/" + d.audio.split("/").map(encodeURIComponent).join("/")} />
              </Box>;
              if (!d.item) return null;
              const g = toVisibleMedia(d.item);
              return <Button key={d.key} variant="outlined" onClick={() => open(d.item!)}
                sx={{ justifyContent: "flex-start", gap: 1, textTransform: "none", overflow: "hidden" }}>
                <Box component="img" src={g.kapak || g.url} alt="" loading="lazy"
                  sx={{ width: 64, height: 42, objectFit: "cover", borderRadius: 1 }} />
                <Typography variant="body2" noWrap>{g.ad}</Typography>
              </Button>;
            })}
          </Stack>
        </Box>,
      )}
    </Box>
  );
}
