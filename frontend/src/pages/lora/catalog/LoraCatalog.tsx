import { useTranslation } from "react-i18next";
import { fetchLoraCoverCache } from "../data/loraCache";
import {
  Box,
  Button,
  Drawer,
  Tab,
  Tabs,
  IconButton,
  TextField,
  Typography,
} from "@mui/material";
import { X } from "lucide-react";
import { useEffect, useState, type KeyboardEvent, type ReactNode } from "react";
import {
  type KreaLora,
  type LoraCover,
} from "../../../api/endpoints";
import { Stack } from "../../../components/Stack";
import { LoraCard } from "../components/LoraCard";
import { record } from "../data/loraRegistry";

const GRUPLAR = [
  ["character", "Karakter"],
  ["clothing", "Kıyafet"],
  ["style", "Stil"],
  ["nsfw", "NSFW"],
] as const;

export function LoraCatalog({
  acik: open,
  kapat: close,
  liste: list,
  secili: selected,
  tikla,
  yenile: refresh,
  secimPaneli: selectionPanel,
}: {
  acik: boolean;
  kapat: () => void;
  liste: KreaLora[];
  secili: (l: KreaLora) => boolean;
  tikla: (l: KreaLora) => void;
  yenile?: () => void;
  secimPaneli: ReactNode;
}) {
  const { t: translateUi } = useTranslation();
  const [kapaklar, setKapaklar] = useState<Record<string, LoraCover> | null>(
    null,
  );
  const [ara, setAra] = useState("");
  const [grup, setGrup] = useState<KreaLora["grup"]>("style");
  const gruplar = GRUPLAR.filter(([name]) => list.some((l) => l.grup === name));
  const activeGrup = gruplar.some(([name]) => name === grup)
    ? grup
    : gruplar[0]?.[0];
  useEffect(() => {
    if (open && !kapaklar)
      fetchLoraCoverCache()
        .catch(() => ({}))
        .then(setKapaklar);
  }, [open, kapaklar]);
  const q = ara.trim().toLocaleLowerCase("tr");
  const izgara = list
    .filter((l) =>
      q
        ? `${l.ad} ${l.tetik} ${l.not}`.toLocaleLowerCase("tr").includes(q)
        : l.grup === activeGrup,
    )
    .map((l) => ({ l, k: record(l, kapaklar?.[l.ad]) }))
    .sort((x, y) => y.k.sayi - x.k.sayi || x.k.ad.localeCompare(y.k.ad, "tr"));
  const n = list.filter(selected).length;

  return (
    <Drawer
      anchor="right"
      variant="persistent"
      open={open}
      slotProps={{
        paper: {
          component: "aside",
          "aria-labelledby": "lora-katalog-baslik",
          onKeyDown: (e: KeyboardEvent<HTMLElement>) => {
            if (e.key === "Escape") close();
          },
          sx: {
            width: { xs: "100%", md: "min(69vw, 1040px)" },
            overflow: "hidden",
          },
        },
      }}
    >
      <Stack
        direction="row"
        alignItems="center"
        justifyContent="space-between"
        sx={{ px: 2.5, py: 1.5, borderBottom: 1, borderColor: "divider" }}
      >
        <Typography id="lora-katalog-baslik" variant="h6">
          LoRA ekle
        </Typography>
        <IconButton aria-label="LoRA panelini kapat" onClick={close}>
          <X size={18} />
        </IconButton>
      </Stack>
      <Box
        sx={{
          display: "grid",
          flex: 1,
          minHeight: 0,
          gridTemplateColumns: {
            xs: "minmax(0, 1fr)",
            sm: "minmax(0, 1.15fr) minmax(0, 1fr)",
          },
          gridTemplateRows: {
            xs: "minmax(0, 1fr) minmax(0, 45%)",
            sm: "minmax(0, 1fr)",
          },
        }}
      >
        <Box sx={{ overflow: "auto", minWidth: 0 }}>
          <Box
            sx={{
              p: 2,
              position: "sticky",
              top: 0,
              zIndex: 1,
              bgcolor: "background.paper",
            }}
          >
            <Stack direction="row" gap={1}>
              <TextField
                size="small"
                fullWidth
                placeholder="LoRA ara"
                slotProps={{ htmlInput: { "aria-label": "LoRA ara" } }}
                value={ara}
                onChange={(e) => setAra(e.target.value)}
              />
              {refresh && (
                <Button
                  variant="ghost"
                  onClick={() => {
                    refresh();
                    fetchLoraCoverCache(true).then(setKapaklar).catch(() => {});
                  }}
                >
                  Yenile
                </Button>
              )}
            </Stack>
            <Tabs
              value={activeGrup ?? false}
              onChange={(_, value: KreaLora["grup"]) => {
                setGrup(value);
                setAra("");
              }}
              variant="scrollable"
              aria-label="LoRA kategorileri"
              sx={{ mt: 1 }}
            >
              {gruplar.map(([name, etiket]) => (
                <Tab key={name} label={etiket} value={name} />
              ))}
            </Tabs>
          </Box>
          <Box
            sx={{
              px: 2,
              pb: 2,
              display: "grid",
              gap: 1.25,
              gridTemplateColumns:
                "repeat(auto-fill, minmax(min(100%, 145px), 1fr))",
            }}
          >
            {izgara.map(({ l, k }) => (
              <LoraCard
                key={l.dosya}
                l={k}
                kucuk
                secili={selected(l)}
                onClick={() => tikla(l)}
              />
            ))}
            {!izgara.length && (
              <Typography variant="body2" color="text.secondary">
                {translateUi("ui.noLorasFound")}
              </Typography>
            )}
          </Box>
        </Box>
        <Box
          sx={{
            overflow: "auto",
            minWidth: 0,
            p: 2,
            borderLeft: { xs: 0, sm: 1 },
            borderTop: { xs: 1, sm: 0 },
            borderColor: "divider",
          }}
        >
          <Typography variant="subtitle1" sx={{ mb: 1.5 }}>
            {translateUi("ui.addedToThisJob")}{n > 0 && ` · ${n}`}
          </Typography>
          {n > 0 ? (
            selectionPanel
          ) : (
            <Typography variant="body2" color="text.secondary">
              {translateUi("ui.chooseALoraFromTheCatalog")}
            </Typography>
          )}
        </Box>
      </Box>
      <Stack
        direction="row"
        justifyContent="flex-end"
        sx={{ px: 2.5, py: 1.5, borderTop: 1, borderColor: "divider" }}
      >
        <Button variant="contained" onClick={close}>
          Tamam
        </Button>
      </Stack>
    </Drawer>
  );
}
