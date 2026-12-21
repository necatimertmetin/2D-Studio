import { useTranslation } from "react-i18next";
import { font } from "../../../../theme/fonts";
import { VideoOutputSettings } from "./VideoOutputSettings";
import {
  Button,
  FormControlLabel,
  Switch,
  Tab,
  Tabs,
  Dialog,
  DialogContent,
  DialogTitle,
  IconButton,
  Tooltip,
  Typography,
  Box,
} from "@mui/material";
import { Film, Image, SlidersHorizontal, X } from "lucide-react";
import { useEffect, useState } from "react";
import { syncProductionPresets } from "../../../../pages/twoD/presets";
import { Stack } from "../../../../components/Stack";
import { Label } from "../../../../components/ui";
import { ResolutionPicker } from "../../../../pages/create/ResolutionPicker";
import { AspectRatioPicker } from "../../../../pages/create/AspectRatioPicker";
import { getImageOutputSettings, useDraft } from "../../../../state/draft";
import { AutomaticLoras } from "./AutomaticLoras";

function PresetFrame({ ratio, video }: { ratio: string; video: boolean }) {
  const [rw, rh] = ratio.split(":").map(Number);
  const aspect = rw > 0 && rh > 0 ? rw / rh : 1;
  const w = 40 * Math.min(1, aspect);
  const h = 40 * Math.min(1, 1 / aspect);
  return (
    <Box component="svg" viewBox="0 0 52 48" aria-hidden="true" sx={{ width: 44, height: 40, flexShrink: 0 }}>
      <g transform={`translate(${(52 - w) / 2} ${(48 - h) / 2})`}>
        <rect width={w} height={h} fill="#300d18" stroke="#c8a674" strokeWidth="1.2" />
        <rect x="3" y="3" width={Math.max(0, w - 6)} height={Math.max(0, h - 6)} fill="#12090d" stroke="#97774c" strokeWidth=".5" />
        {[`translate(0 0)`, `translate(${w} 0) scale(-1 1)`, `translate(0 ${h}) scale(1 -1)`, `translate(${w} ${h}) scale(-1 -1)`].map((transform) => (
          <g key={transform} transform={transform} fill="none" stroke="#d7b580" strokeWidth=".8">
            <path d="M0 9V0H9 M0 5Q7 7 5 0 M2 2Q9 3 3 9" />
            <circle cx="2" cy="2" r="1" fill="#d7b580" />
          </g>
        ))}
        <g transform={`translate(${w / 2} ${h / 2}) scale(${Math.min(1, w / 22, h / 22)})`} fill="#b59a70">
          {video ? <path d="M-4 -6L6 0L-4 6Z" /> : <><path d="M-7 6L-2 -2L2 2L6 -4L7 6Z" /><circle cx="-4" cy="-5" r="2" /></>}
        </g>
      </g>
    </Box>
  );
}

export function OutputSettings({ kompakt: compact = false }: { kompakt?: boolean }) {
  const { t: translate, i18n } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();
  const [open, setOpen] = useState(false);
  const [kind, setTur] = useState<"gorsel" | "h3">("gorsel");
  const image = getImageOutputSettings(t);
  const h3 = t.h3_varsayilan_cikti ?? t;
  const h3Oran = h3.oran || "16:9";
  useEffect(() => {
    void syncProductionPresets().catch(() => {});
  }, [image.mp, image.boyut, h3.mp, h3Oran]);


  return (
    <>
      {compact ? (
        <Tooltip title={translate("output.settings")}>
          <IconButton aria-label={translate("output.settings")} onClick={() => setOpen(true)}>
            <SlidersHorizontal size={18} />
          </IconButton>
        </Tooltip>
      ) : (
        <Stack
          sx={{
            width: 180,
            maxWidth: "100%",
            boxSizing: "border-box",
            px: { md: 0.5, lg: 1 },
            mt: 0.5,
            gap: 0.5,
            flexShrink: 0,
            alignItems: "center",
          }}
        >
          <Stack
            direction="row"
            alignItems="center"
            gap={0.5}
          >
            <Typography
              noWrap
              sx={{
                fontFamily: font.milonga,
                fontSize: 13,
                fontWeight: 400,
                letterSpacing: "0.03em",
                color: "#B59A70",
              }}
            >
              {translate("output.preset")}
            </Typography>
          </Stack>

          <Stack direction="row" gap={0.5} sx={{ width: "100%", minWidth: 0 }}>
            {([
              { id: "gorsel", label: translate("output.image"), oran: image.boyut, mp: image.mp },
              { id: "h3", label: translate("create.video"), oran: h3Oran, mp: h3.mp },
            ] as const).map((preset) => (
              <Button
                key={preset.id}
                variant="ghost"
                aria-label={`${preset.label} · ${preset.oran} · ${preset.mp} MP`}
                onClick={() => { setTur(preset.id); setOpen(true); }}
                sx={{
                  flex: "1 1 0", minWidth: 0, minHeight: 0, px: 0, py: 0, borderRadius: 0, flexDirection: "column",
                  border: 0, bgcolor: "transparent", justifyContent: "center",
                  textTransform: "none", gap: 0.25,
                  "&:hover, &:active": { bgcolor: "transparent" },
                  "&:hover .preset-value": { color: "#B59A70" },
                }}
              >
                <Tooltip title={preset.oran} placement="right">
                  <Box><PresetFrame ratio={preset.oran} video={preset.id === "h3"} /></Box>
                </Tooltip>
                <Typography className="preset-value" sx={{ fontFamily: font.mono, fontVariantNumeric: "lining-nums tabular-nums", fontSize: 17, fontWeight: 400, lineHeight: 1.2, whiteSpace: "nowrap", textAlign: "center" }}>
                  {preset.mp.toLocaleString(i18n.resolvedLanguage)} <Box component="span" sx={{ color: "#B59A70", fontSize: 12 }}>MP</Box>
                </Typography>
              </Button>
            ))}
          </Stack>
        </Stack>
      )}
      <Dialog
        open={open}
        onClose={() => setOpen(false)}
        fullWidth
        maxWidth="sm"
        aria-labelledby="cikti-ayarlari"
        slotProps={{ paper: { sx: { bgcolor: "surface.s1", backgroundImage: "none", border: 1, borderColor: "divider" } } }}
      >
        <DialogTitle
          component="div"
          id="cikti-ayarlari"
          sx={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
          }}
        >
          <Box>
            <Typography variant="caption" color="text.secondary" sx={{ letterSpacing: ".14em" }}>{translate("output.preset")}</Typography>
            <Typography sx={{ fontSize: 22, fontWeight: 700, lineHeight: 1.2 }}>{translate("output.settings")}</Typography>
          </Box>
          <IconButton aria-label={translate("shell.close")} onClick={() => setOpen(false)}>
            <X size={18} />
          </IconButton>
        </DialogTitle>
        <DialogContent sx={{ pt: 1 }}>
          <Stack gap={2.5}>
            <Tabs value={kind} onChange={(_, value: "gorsel" | "h3") => setTur(value)}
              aria-label={translate("output.kind")} variant="fullWidth"
              sx={{ borderBottom: 1, borderColor: "divider", "& .MuiTab-root": { minHeight: 48, fontWeight: 700 },
                "& .MuiTabs-indicator": { height: 3 } }}>
              <Tab value="gorsel" icon={<Image size={18} />} iconPosition="start"
                label={`${translate("output.image")} · ${image.mp.toLocaleString(i18n.resolvedLanguage)} MP`}
                id="preset-tab-gorsel" aria-controls="preset-panel-gorsel" />
              <Tab value="h3" icon={<Film size={18} />} iconPosition="start"
                label={`${translate("create.video")} · ${h3.mp.toLocaleString(i18n.resolvedLanguage)} MP`}
                id="preset-tab-h3" aria-controls="preset-panel-h3" />
            </Tabs>
            <Box role="tabpanel" id={`preset-panel-${kind}`} aria-labelledby={`preset-tab-${kind}`}>
            {kind === "h3" ? (
              <VideoOutputSettings oran={h3Oran} mp={h3.mp} />
            ) : (
              <Stack gap={1.5}>
                <Label>{translate("output.ratio")}</Label>
                <AspectRatioPicker
                  izgara
                  sar
                  deger={image.boyut}
                  sec={(v) =>
                    update((x) => {
                      x.duzenle_boyut = v;
                    })
                  }
                />
                <ResolutionPicker />
                <FormControlLabel
                  control={<Switch checked={!t.k2e_boyut || t.k2e_boyut === "kaynak"}
                    onChange={(_, checked) => update((v) => { v.k2e_boyut = checked ? "kaynak" : "ortak"; })} />}
                  label={translate("output.keepRatio")}
                />
                {open && <AutomaticLoras />}
              </Stack>
            )}
            </Box>
          </Stack>
        </DialogContent>
      </Dialog>
    </>
  );
}
