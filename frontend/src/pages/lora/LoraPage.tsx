import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
import { fetchLoraList, fetchLoraCoverCache } from "./data/loraCache";
import {
  Box,
  Button,
  Dialog,
  MenuItem,
  Slider,
  InputAdornment,
  TextField,
  Typography,
} from "@mui/material";
import { Download, FolderOpen, RefreshCw, Search } from "lucide-react";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchCivitaiPreviews,
  openLoraFolder,
} from "../../api/endpoints";
import { Empty } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { showNotification, runWithNotification } from "../../state/notifications";
import { isLocalHost } from "../media/media";
import { Ayrinti } from "./details/LoraDetails";
import { LoraCard } from "./components/LoraCard";
import {
  CARD_WIDTHS,
  LORA_SORT_COMPARATORS,
  record,
  type Size,
  type RecordEntry,
  type LoraSortOrder,
} from "./data/loraRegistry";

// Krea LoRA'lari, A1111 "extra networks" gibi kart izgarasi (2026-12-10). Wan (/api/loralar) bu sayfadan kalkti.
const GORUNUM = "zincir.lora.gorunum";
const gorunumOku = (): { sira: LoraSortOrder; boyut: Size; genislik?: number } => {
  try {
    return { sira: "cok", boyut: "o", ...JSON.parse(localStorage[GORUNUM]) };
  } catch {
    return { sira: "cok", boyut: "o" };
  }
};

export function LoraPage() {
  const { t } = useTranslation();

  const [list, setList] = useState<RecordEntry[] | null>(null);
  const [ara, setAra] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const [gorunum, setGorunum] = useState(gorunumOku);
  const [civitai, setCivitai] = useState(false);
  useEffect(() => {
    localStorage[GORUNUM] = JSON.stringify(gorunum);
  }, [gorunum]);

  const load = useCallback(async (haber = false) => {
    let l: RecordEntry[] = [];
    try {
      // kapaklar galeriyi tarar; gelmezse kartlar gorselsiz acilir
      const [loras, kapaklar] = await Promise.all([
        fetchLoraList(haber),
        fetchLoraCoverCache(haber).catch(() => ({}) as Record<string, never>),
      ]);
      l = loras.map((x) => record(x, kapaklar[x.ad]));
    } catch {
      showNotification(catalogText("additional.3eda4a1e7824"), true);
    }
    setList(l);
    if (haber) showNotification(catalogText("additional.tfacc06d97fe3", { v0: (l.length) }));
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const civitaiCek = async () => {
    setCivitai(true);
    showNotification(
      catalogText("additional.530be14bfb7f"),
    );
    try {
      const r = await fetchCivitaiPreviews();
      showNotification(
        `Civitai: ${r.bulundu.length} görsel indi, ${r.bulunamadi.length} LoRA orada yok` +
          (r.hata.length ? `, ${r.hata.length} hata (${r.hata[0]})` : "."),
        r.hata.length > 0,
      );
      if (r.bulundu.length) await load(true);
    } catch (e) {
      showNotification((e as Error).message, true);
    } finally {
      setCivitai(false);
    }
  };

  const q = ara.trim().toLowerCase();
  const toVisibleMedia = useMemo(
    () =>
      (list ?? [])
        .filter(
          (x) =>
            (!q ||
            [x.ad, x.not, x.tetik].some((y) =>
              (y || "").toLowerCase().includes(q),
            )),
        )
        .sort(LORA_SORT_COMPARATORS[gorunum.sira]),
    [list, q, gorunum.sira],
  );
  const choose = list?.find((x) => x.ad === selected);
  const ayrinti = choose && (
    <Ayrinti
      l={choose}
      kapat={() => setSelected(null)}
      kaydedildi={(description, trigger, character) => {
        void fetchLoraList(true).catch(() => {});
        setList((ls) =>
          ls!.map((x) => (x === choose ? { ...x, not: description, tetik: trigger, karakter: character } : x)),
        );
      }}
    />
  );

  return (
    <Stack
      gap={2}
      sx={{ width: "100%", minWidth: 0, maxWidth: 1800, mx: "auto", containerType: "inline-size" }}
    >
      <Box sx={{ minWidth: 0 }}>
        <Stack direction="row" alignItems="center" justifyContent="space-between" sx={{ mb: 2 }}>
          <Box sx={{ position: "relative", pl: 2.5, pt: 1 }}><Box component="svg" viewBox="0 0 76 58" aria-hidden="true" sx={{ position: "absolute", top: -5, left: -5, width: 64, height: 49, color: "text.secondary", opacity: 0.48, pointerEvents: "none" }}>
            <g fill="none" stroke="currentColor" strokeWidth="1.15" strokeLinecap="round" strokeLinejoin="round">
              <path d="M7 52V7H70 M12 35V12H48" />
              <path d="M7 49C21 40 4 32 17 22C28 14 31 30 21 29C15 28 17 22 22 23" />
              <path d="M69 7C57 20 49 2 37 15C29 24 44 29 45 20C45 15 39 16 39 20" />
              <path d="M12 12C29 12 30 29 19 39 M12 12C12 29 29 30 39 19" />
              <path d="M7 36C2 30 3 23 7 20 M36 7C30 2 23 3 20 7" />
              <path d="M7 52L4 56M70 7L74 4" />
            </g>
          </Box><Typography variant="h2" sx={{ fontSize: 24, position: "relative" }}>LoRA</Typography><Typography variant="caption" sx={{ letterSpacing: 1.5 }}>{t("lora.arsenal", { count: list?.length ?? 0 })}</Typography></Box>
        </Stack>
        <Stack
          direction="row"
          alignItems="center"
          gap={1}
          flexWrap="wrap"
          sx={{ mb: 2 }}
        >
          <TextField
            size="small"
            placeholder="Ad, not ya da tetik ara"
            value={ara}
            onChange={(e) => setAra(e.target.value)}
            sx={{ flex: 1, minWidth: 200, maxWidth: 420 }}
            slotProps={{
              input: {
                startAdornment: (
                  <InputAdornment position="start">
                    <Search size={15} />
                  </InputAdornment>
                ),
              },
            }}
          />
          <TextField select size="small" value={gorunum.sira} onChange={(e) => setGorunum(g => ({ ...g, sira: e.target.value as LoraSortOrder }))} sx={{ minWidth: 155 }} aria-label={t("lora.sort")}>
            <MenuItem value="cok">{t("lora.mostUsed")}</MenuItem>
            <MenuItem value="son">{t("lora.recentlyUsed")}</MenuItem>
            <MenuItem value="ad">A–Z</MenuItem>
          </TextField>
          <Box sx={{ width: 100, px: 1 }}>
            <Slider size="small" min={150} max={280} step={10} value={Math.max(150, gorunum.genislik ?? CARD_WIDTHS[gorunum.boyut] ?? 190)} onChange={(_, v) => setGorunum(g => ({ ...g, genislik: v as number }))} aria-label={t("lora.cardWidth")} valueLabelDisplay="auto" />
          </Box>
          <Box sx={{ flex: 1 }} />
          <Button
            size="small"
            variant="ghost"
            startIcon={<Download size={14} />}
            disabled={civitai}
            title={t("ui.looksUpLorasWithoutImagesOnCivitaiBy")}
            onClick={civitaiCek}
          >
            {civitai ? t("ui.searchingCivitai") : t("ui.imageFromCivitai")}
          </Button>
          <Button
            size="small"
            variant="ghost"
            startIcon={<RefreshCw size={14} />}
            onClick={() => load(true)}
          >
            Yenile
          </Button>
          {isLocalHost && (
            <Button
              size="small"
              variant="ghost"
              startIcon={<FolderOpen size={14} />}
              onClick={() => runWithNotification(openLoraFolder)}
            >
              {t("ui.openFolder")}
            </Button>
          )}
        </Stack>
        {!list ? (
          <Typography variant="body2">{t("loading")}</Typography>
        ) : !toVisibleMedia.length ? (
          <Empty
            baslik={catalogText("additional.21381ccce007")}
            metin={catalogText("additional.7f9e2fb42ce9")}
          />
        ) : (
          <Box
            sx={{
              display: "grid",
              gap: "8px",
              gridTemplateColumns: `repeat(auto-fill, minmax(min(100%, ${Math.max(150, gorunum.genislik ?? CARD_WIDTHS[gorunum.boyut] ?? 190)}px), 1fr))`,
            }}
          >
            {toVisibleMedia.map((x) => (
              <LoraCard
                key={x.ad}
                l={x}
                secili={selected === x.ad}
                kucuk={false}
                katalog
                onClick={() => setSelected(x.ad)}
              />
            ))}
          </Box>
        )}
        <Typography variant="caption" component="div" sx={{ mt: 2 }}>
          {t("ui.theCardUsesNamepreviewpngFromModelslorasOrThe")}
        </Typography>
      </Box>
      <Dialog open={!!choose} onClose={() => setSelected(null)} fullWidth maxWidth="lg" aria-label={t("lora.details")} slotProps={{ paper: { sx: { borderRadius: "2px", bgcolor: "background.paper", backgroundImage: "none", maxHeight: "90dvh", width: "min(1040px, calc(100% - 32px))", m: 2 } } }}>
        {ayrinti}
      </Dialog>
    </Stack>
  );
}
