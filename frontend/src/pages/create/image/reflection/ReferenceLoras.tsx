import { translateUi as catalogText } from "../../../../utils/translate";
import { useLoraCover } from "../../../lora/data/useLoraCover";
import {
  Box,
  Button,
  IconButton,
  TextField,
  Typography,
  alpha,
} from "@mui/material";
import { Layers3, Plus, X, Check } from "lucide-react";
import { useState } from "react";
import type { KreaLora } from "../../../../api/endpoints";
import { ProductionCard } from "../../components/ProductionCard";
import { LoraCatalog } from "../../../lora/catalog/LoraCatalog";
import { Stack } from "../../../../components/Stack";
import { useDraft } from "../../../../state/draft";
import { getExtraLoras } from "./model";

type Props = {
  liste: KreaLora[];
  kisiDosya?: string;
  no?: number;
  kapakUrl?: (lora: KreaLora) => string | undefined;
};

export function ReferenceLoras({ liste: list, kisiDosya: kisiFile, no, kapakUrl: coverUrl }: Props) {
  const { draft: t, updateDraft: update } = useDraft();
  const [katalog, setKatalog] = useState(false);

  const selected = getExtraLoras(t);
  const kapaklar = useLoraCover();

  const adaylar = list.filter(
    (l) =>
      l.grup !== "character" ||
      (l.dosya !== kisiFile && selected[l.dosya] != null),
  );

  const secilenler = adaylar.filter((l) => selected[l.dosya] != null);

  const tikla = (l: KreaLora) =>
    update((x) => {
      const e = { ...getExtraLoras(x) };

      if (e[l.dosya] != null) {
        delete e[l.dosya];
      } else {
        e[l.dosya] = l.varsayilan_guc ?? 0.8;
      }

      x.foto_ek = e;
    });

  const strengthWrite = (file: string, v: number) =>
    update((x) => {
      x.foto_ek = {
        ...getExtraLoras(x),
        [file]: Math.min(3, Math.max(-3, v)),
      };
    });

  const loraKart = (l: KreaLora) => {
    const cover = coverUrl?.(l) ?? kapaklar[l.ad]?.kapak;

    return (
      <Box
        key={l.dosya}
        sx={(theme) => ({
          position: "relative",
          display: "flex",
          alignItems: "center",
          gap: 1.25,
          minWidth: 0,
          minHeight: 72,
          p: 0.75,
          pr: 1,
          border: "1px solid",
          borderColor: alpha(theme.palette.primary.main, 0.65),
          borderRadius: "8px",
          bgcolor: alpha(theme.palette.primary.main, 0.055),
          overflow: "hidden",
          transition: "all 160ms ease",

          "&:hover": {
            borderColor: "primary.main",
            bgcolor: alpha(theme.palette.primary.main, 0.09),
          },

          "&::before": {
            content: '""',
            position: "absolute",
            left: 0,
            top: 12,
            bottom: 12,
            width: 2,
            bgcolor: "primary.main",
            borderRadius: 2,
          },
        })}
      >
        {/* Kapak görseli */}
        <Box
          sx={{
            width: 58,
            height: 58,
            flexShrink: 0,
            borderRadius: "5px",
            overflow: "hidden",
            bgcolor: "surface.s1",
            display: "grid",
            placeItems: "center",
            color: "text.secondary",
          }}
        >
          {cover ? (
            <Box
              component="img"
              src={cover}
              alt={l.ad}
              loading="lazy"
              sx={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
            />
          ) : (
            <Layers3 size={22} strokeWidth={1.4} />
          )}
        </Box>

        {/* LoRA bilgileri */}
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography
            noWrap
            title={l.ad}
            sx={{
              fontSize: 13,
              fontWeight: 600,
              lineHeight: 1.4,
            }}
          >
            {l.ad}
          </Typography>

          <Typography
            noWrap
            title={l.dosya}
            sx={{
              mt: 0.25,
              fontSize: 10,
              color: "text.secondary",
            }}
          >
            {l.dosya.replace(/\.safetensors$/i, "")}
          </Typography>

          <Stack direction="row" alignItems="center" gap={0.5} sx={{ mt: 0.5 }}>
            <Check size={11} />

            <Typography
              sx={{
                fontSize: 10,
                color: "primary.main",
                fontWeight: 500,
              }}
            >
              Aktif
            </Typography>
          </Stack>
        </Box>

        {/* Güç ve kaldırma */}
        <Stack alignItems="flex-end" gap={0.25} sx={{ flexShrink: 0 }}>
          <IconButton
            size="small"
            aria-label={catalogText("additional.t4d0bc387d10d", { v0: (l.ad) })}
            onClick={() => tikla(l)}
            sx={{
              p: 0.25,
              color: "text.secondary",
              "&:hover": {
                color: "error.main",
              },
            }}
          >
            <X size={13} />
          </IconButton>

          <TextField
            size="small"
            type="number"
            value={selected[l.dosya]}
            onChange={(e) => strengthWrite(l.dosya, Number(e.target.value) || 0)}
            slotProps={{
              htmlInput: {
                step: 0.1,
                min: -3,
                max: 3,
                "aria-label": `${l.ad} gücü`,
              },
            }}
            sx={{
              width: 58,

              "& .MuiInputBase-input": {
                py: 0.5,
                px: 0.75,
                fontSize: 12,
                fontWeight: 600,
                textAlign: "center",
                color: "primary.main",
                fontVariantNumeric: "tabular-nums",
              },

              "& .MuiOutlinedInput-root": {
                borderRadius: "5px",
              },

              "& input::-webkit-inner-spin-button": {
                WebkitAppearance: "none",
              },
            }}
          />
        </Stack>
      </Box>
    );
  };

  const kartGrid = (eklemeKarti = false) => (
    <Box
      sx={{
        display: "grid",
        gridTemplateColumns: "repeat(auto-fit, minmax(min(220px, 100%), 1fr))",
        gap: 1,
      }}
    >
      {secilenler.map(loraKart)}

      {eklemeKarti && (
        <Box
          component="button"
          type="button"
          onClick={() => setKatalog(true)}
          sx={{
            minHeight: 74,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            gap: 1,
            border: "1px dashed",
            borderColor: "divider",
            borderRadius: "8px",
            bgcolor: "transparent",
            color: "text.secondary",
            cursor: "pointer",
            fontFamily: "inherit",
            fontSize: 12,
            transition: "all 160ms ease",

            "&:hover": {
              color: "primary.main",
              borderColor: "primary.main",
              bgcolor: "action.hover",
            },

            "&:focus-visible": {
              outline: "2px solid",
              outlineColor: "primary.main",
              outlineOffset: 2,
            },
          }}
        >
          <Plus size={17} />
          LoRA ekle
        </Box>
      )}
    </Box>
  );

  return (
    <ProductionCard
      no={no}
      ust={catalogText("ui.view")}
      baslik="Ek LoRA'lar"
      sag={
        <Stack direction="row" alignItems="center" gap={1}>
          <Typography
            sx={{
              fontSize: 11,
              color: "text.secondary",
            }}
          >
            {secilenler.length} aktif
          </Typography>

          <Button
            size="small"
            variant="text"
            startIcon={<Plus size={14} />}
            onClick={() => setKatalog(true)}
          >
            Katalog
          </Button>
        </Stack>
      }
    >
      <LoraCatalog
        acik={katalog}
        kapat={() => setKatalog(false)}
        liste={adaylar}
        secili={(l) => selected[l.dosya] != null}
        tikla={tikla}
        secimPaneli={kartGrid()}
      />

      {kartGrid(true)}
    </ProductionCard>
  );
}
