import { useTranslation } from "react-i18next";
import {
  Box,
  Button,
  MenuItem,
  IconButton,
  TextField,
  Tooltip,
  Typography,
} from "@mui/material";
import { Play, Minus, Plus, Dice5 } from "lucide-react";
import { Stack } from "../../components/Stack";
import { applyChips } from "../../lib/chip";
import { ImageBatch } from "./image/ImageBatch";
import { GenerationEstimate } from "./GenerationEstimate";
import { isInstructionModel, STRENGTHS } from "./imageModels";
import type { ImageGeneration } from "./useImageGeneration";

export function GenerationCore({ uretim: generation }: { uretim: ImageGeneration }) {
  const { t: translateUi } = useTranslation();
  const {
    t,
    degis: update,
    bekle: timeout,
    gorselli: hasImage,
    m,
    tum: all,
    adet: count,
    mpGoster: mpShow,
    boyut: size,
    mp,
    gonder: send,
    baslat: start,
  } = generation;
  return (
    <Stack gap={2} sx={{ minWidth: 0, px: { xs: 0, sm: 1 } }}>
      <Stack direction="row" alignItems="center" gap={1}>
        <Box sx={{ flex: 1, minWidth: 0 }}>
          <Typography
            sx={{
              fontSize: 19,
              fontFamily: "Georgia, serif",
              fontWeight: 600,
              lineHeight: 1.1,
            }}
          >
            {translateUi("ui.generationSettings")}
          </Typography>
        </Box>
        <ImageBatch kompakt />
      </Stack>
      <Box>
        <Typography variant="label" component="div" sx={{ mb: 0.5 }}>
          MODEL
        </Typography>
        <TextField
          select
          fullWidth
          size="small"
          value={m}
          onChange={(e) =>
            update((x) => {
              x.duzenle_model = e.target.value;
            })
          }
          slotProps={{ select: { inputProps: { "aria-label": "Model" } } }}
        >
          {all.map(([k, a, ipucu]) => (
            <MenuItem key={k} value={k} title={ipucu}>
              {a}
            </MenuItem>
          ))}
        </TextField>
      </Box>
      {hasImage && !isInstructionModel(m) && (
        <TextField
          select
          size="small"
          label={translateUi("ui.editStrength")}
          value={t.duzenle_guc || "0.6"}
          onChange={(e) =>
            update((x) => {
              x.duzenle_guc = e.target.value;
            })
          }
        >
          {STRENGTHS.map(([k, a, ipucu]) => (
            <MenuItem key={k} value={k} title={ipucu}>
              {a}
            </MenuItem>
          ))}
        </TextField>
      )}
      <Box sx={{ p: 1.5, bgcolor: "surface.s1", borderRadius: 1 }}>
        <Box
          sx={{
            display: "grid",
            gridTemplateColumns: "minmax(0, 1fr) minmax(0, 1.4fr)",
            gap: 1.5,
            alignItems: "center",
          }}
        >
          <Box>
            <Typography variant="label">{translateUi("ui.output")}</Typography>
            <Stack
              direction="row"
              alignItems="center"
              justifyContent="space-between"
              gap={0}
            >
              <IconButton
                size="small"
                aria-label="Adedi azalt"
                disabled={count <= 1}
                onClick={() =>
                  update((x) => {
                    x.duzenle_adet = Math.max(1, count - 1);
                  })
                }
                sx={{ p: 0.25 }}
              >
                <Minus size={24} />
              </IconButton>
              <Typography
                sx={{
                  fontSize: "clamp(19px, 2vw, 30px)",
                  fontWeight: 600,
                  fontFamily: "Georgia, serif",
                  lineHeight: 1.3,
                }}
              >
                {String(count).padStart(2, "0")}
              </Typography>
              <IconButton
                size="small"
                color="primary"
                aria-label={translateUi("ui.increaseCount")}
                disabled={count >= 4}
                onClick={() =>
                  update((x) => {
                    x.duzenle_adet = Math.min(4, count + 1);
                  })
                }
                sx={{ p: 0.25 }}
              >
                <Plus size={24} />
              </IconButton>
            </Stack>
          </Box>
          <Box
            sx={{
              minWidth: 0,
              borderLeft: 1,
              borderColor: "divider",
              pl: 1.5,
            }}
          >
            <Stack direction="row" alignItems="center" gap={0.5}>
              <TextField
                size="small"
                placeholder="Seed"
                value={t.duzenle_seed || ""}
                onChange={(e) =>
                  update((x) => {
                    x.duzenle_seed = e.target.value;
                  })
                }
                slotProps={{
                  htmlInput: { inputMode: "numeric", "aria-label": "Seed" },
                }}
                sx={{ flex: 1, minWidth: 0 }}
              />
              <Tooltip title={translateUi("ui.randomSeedForEachGeneration")}>
                <IconButton
                  aria-label={translateUi("ui.resetSeed")}
                  size="small"
                  onClick={() =>
                    update((x) => {
                      x.duzenle_seed = "";
                    })
                  }
                >
                  <Dice5 size={18} />
                </IconButton>
              </Tooltip>
            </Stack>
          </Box>
        </Box>
      </Box>
      {mpShow && (t.duzenle_adim || t.duzenle_shift) && (
        <Stack direction="row" gap={1}>
          <TextField
            label={translateUi("ui.step")}
            size="small"
            value={t.duzenle_adim || ""}
            onChange={(e) =>
              update((x) => {
                x.duzenle_adim = e.target.value;
              })
            }
          />
          <TextField
            label="Shift"
            size="small"
            value={t.duzenle_shift || ""}
            onChange={(e) =>
              update((x) => {
                x.duzenle_shift = e.target.value;
              })
            }
          />
        </Stack>
      )}
      <Box sx={{ borderTop: 1, borderColor: "divider", pt: 1.5 }}>
        <GenerationEstimate
          prompt={m === "krea" && !hasImage ? applyChips(t, generation.liste, generation.metin.trim()) : undefined}
          ayar={{
            tur: "gorsel",
            model: m,
            gorselli: hasImage ? "1" : "0",
            boyut: size,
            adet: String(count),
            ...(mpShow && t.duzenle_adim ? { adim: t.duzenle_adim } : {}),
            ...(mpShow && mp !== 6 ? { mp: String(mp) } : {}),
          }}
        />
      </Box>
      <Box>
        <Button
          fullWidth
          variant="contained"
          disabled={timeout}
          onClick={start}
          startIcon={<Play size={20} />}
          title={translateUi("ui.useThePromptAsWrittenCtrlenter")}
          sx={{
            minHeight: 46,
            borderRadius: 1,
            fontSize: 16,
            fontWeight: 700,
            fontStyle: "normal",
            border: 1,
            borderColor: "primary.main",
            letterSpacing: 0.8,
            clipPath: "none",
            background: (theme) =>
              `linear-gradient(110deg, ${theme.palette.primary.dark}, ${theme.palette.primary.main})`,
            "&.Mui-disabled": { background: "action.disabledBackground" },
            "&:focus-visible": {
              outline: "2px solid currentColor",
              outlineOffset: -5,
            },
          }}
        >
          {translateUi("ui.start")}
        </Button>
      </Box>
      {!hasImage && m === "krea" && (
        <Button
          variant="ghost"
          size="small"
          disabled={timeout}
          onClick={() => send("", m, "")}
          title={translateUi("ui.skipThePromptFieldTagsAndAutomaticKrea")}
          sx={{ alignSelf: "center", opacity: 0.7 }}
        >
          {translateUi("ui.emptyPrompt")}
        </Button>
      )}
    </Stack>
  );
}
