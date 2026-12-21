import { productionStyles } from "./components/productionStyles";
import { Box, Tab, Tabs, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import type { ComponentType } from "react";
import { useTranslation } from "react-i18next";
import { useDraft } from "../../state/draft";
import { ImageForm } from "./ImageForm";
import { getGenerationMode } from "./imageModels";
import { MultiPerson } from "./image/MultiPerson";
import { ReflectionForm } from "./image/reflection/ReflectionForm";
import { LoraTraining } from "./image/loraTraining/LoraTraining";
import { VideoForm } from "./video/VideoForm";
import { MusicForm } from "./music/MusicForm";

type ModeIconProps = { size?: number };

function ModeIcon({ size = 18, kind }: ModeIconProps & { kind: string }) {
  return (
    <svg width={size} height={size} viewBox="0 0 48 48" fill="none"
      stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      {kind === "pen" && <>
        <path d="M10 38L33 15L37 19L14 42Z M33 15L38 6L42 10L37 19"/>
        <path d="M12 5L14 12L21 14L14 16L12 23L10 16L3 14L10 12Z M32 28L34 34L40 36L34 38L32 44L30 38L24 36L30 34Z"/>
      </>}
      {kind === "mirror" && <>
        <ellipse cx="24" cy="18" rx="13" ry="16"/>
        <ellipse cx="24" cy="18" rx="9" ry="12"/>
        <path d="M21 34L20 44Q24 48 28 44L27 34 M18 17L26 9 M18 24L30 12"/>
      </>}
      {kind === "masks" && <>
        <path d="M4 8Q14 13 25 8L24 24Q18 39 8 27Z M28 16L43 12L44 29Q38 43 28 35L25 29"/>
        <path d="M8 17L13 19 M17 19L22 16 M10 25Q16 30 21 24 M29 23L33 20 M36 20L41 19 M30 32Q35 26 40 30"/>
      </>}
      {kind === "book" && <>
        <path d="M24 12Q13 5 4 10V36Q14 31 24 40Q34 31 44 36V10Q34 5 24 12Z M24 12V40 M9 17L18 20 M9 24L18 27 M30 20L39 17 M30 27L39 24"/>
        <path d="M24 1L26 5L30 7L26 9L24 13L22 9L18 7L22 5Z"/>
      </>}
      {kind === "music" && <><path d="M18 34V11L39 6V29 M18 17L39 12"/><ellipse cx="12" cy="36" rx="6" ry="4"/><ellipse cx="33" cy="31" rx="6" ry="4"/></>}
      {kind === "video" && (
        <>
          <rect x="5" y="12" width="38" height="30" rx="2" />
          <path d="M5 21H43 M5 12L41 4L43 12L5 21 M13 11L19 17 M27 8L33 14 M19 26L30 32L19 38Z" />
        </>
      )}
    </svg>
  );
}

const PenIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="pen" />;
const MirrorIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="mirror" />;
const MasksIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="masks" />;
const BookIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="book" />;

const VideoIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="video" />;
const MusicIcon = (props: ModeIconProps) => <ModeIcon {...props} kind="music" />;

const G_MODLAR: [string, ComponentType<ModeIconProps>][] = [
  ["metin", PenIcon],
  ["foto", MirrorIcon],
  ["iki", MasksIcon],
  ["egitim", BookIcon],
  ["video", VideoIcon],
  ["muzik", MusicIcon],
];

const G_NOT: Record<string, string> = {
  foto: "Fotoğraf veya video karesinden kadraj, poz, kıyafet ve mekânı tarif eden bir prompt çıkar. Bu promptla yeni bir görsel üretebilir, istersen karakter LoRA’sı seçebilirsin.",
  iki: "2-4 karakter LoRA'sını tek karede, birbirine karıştırmadan çizer (her kişi kendi şeridinde).",
  egitim:
    "Fotoğraflardan Krea2 LoRA'sı eğitir. Eğitim boyunca ComfyUI kapalı kalır, bitince LoRA models\\loras'a gelir.",
};

function GorselMod({ gm }: { gm: string }) {
  if (gm === "metin") return <ImageForm />;
  if (gm === "foto") return <ReflectionForm />;
  if (gm === "iki") return <MultiPerson />;
  if (gm === "egitim") return <LoraTraining />;
  return null;
}

export function CreatePage() {
  const { t: translate } = useTranslation();
  const { draft: t, updateDraft: update } = useDraft();

  const kind = t.tur || "video";
  const gm = getGenerationMode(t);

  return (
    <Box
      sx={[
        {
          maxWidth: 1240,
          mx: "auto",
          width: "100%",
          minWidth: 0,
        },
        ...(Array.isArray(productionStyles)
          ? productionStyles
          : [productionStyles]),
      ]}
    >
      <Tabs
        value={kind === "video" || kind === "muzik" ? kind : gm}
        onChange={(_, v) =>
          update((x) => {
            x.tur = v === "video" || v === "muzik" ? v : "gorsel";
            if (v !== "video" && v !== "muzik") x.gmod = v;
          })
        }
        variant="scrollable"
        scrollButtons="auto"
        aria-label={translate("create.mode")}
        sx={(theme) => ({
          minHeight: 68,
          mb: 3,

          borderBottom: "1px solid",
          borderColor: "divider",

          "& .MuiTabs-flexContainer": {
            gap: 0,
          },

          "& .MuiTabs-indicator": {
            height: 2,
            bgcolor: "primary.main",
            boxShadow: `0 0 6px ${alpha(theme.palette.primary.main, 0.25)}`,
          },

          "& .MuiTab-root": {
            minHeight: 68,
            minWidth: { xs: 100, md: 120 },
            flex: 1,
            px: { xs: 1, md: 2 },

            fontFamily: "Georgia, serif",
            fontSize: { xs: 12, md: 15 },
            fontStyle: "normal",
            fontWeight: 500,
            textTransform: "none",

            color: "text.secondary",

            transition: "all 180ms ease",

            "&:hover": {
              color: "primary.main",
              bgcolor: alpha(theme.palette.primary.main, 0.035),
            },

            "&.Mui-selected": {
              color: "primary.main",
              fontWeight: 800,
              background: `linear-gradient(
                to top,
                ${alpha(theme.palette.primary.main, 0.1)},
                transparent 80%
              )`,
            },
          },
        })}
      >
        {G_MODLAR.map(([k, Ikon]) => (
          <Tab
            key={k}
            value={k}
            label={translate(`create.${k}`)}
            icon={<Ikon size={30} />}
            iconPosition="top"
            sx={{ gap: 1 }}
          />
        ))}
      </Tabs>

      {kind === "muzik" ? (
        <MusicForm />
      ) : kind === "video" ? (
        <VideoForm />
      ) : (
        <>
          {gm !== "metin" && G_NOT[gm] && (
            <Typography
              variant="body2"
              sx={{
                mb: 3,
                pl: 2,
                py: 1,

                borderLeft: "2px solid",
                borderColor: "primary.main",

                color: "text.secondary",
                lineHeight: 1.7,
                maxWidth: 850,
              }}
            >
              {G_NOT[gm]}
            </Typography>
          )}

          <GorselMod gm={gm} />
        </>
      )}
    </Box>
  );
}
