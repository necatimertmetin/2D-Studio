import { alpha, type Theme } from "@mui/material/styles";
import type { SxProps } from "@mui/material";

export const productionStyles: SxProps<Theme> = (theme) => ({
  "& .MuiOutlinedInput-root": { borderRadius: 2, bgcolor: "surface.s1", "&.Mui-focused": { boxShadow: `inset 2px 0 ${theme.palette.primary.main}` } },
  "& .MuiInputBase-inputMultiline": { lineHeight: 1.75, fontSize: 14 },
  "& .MuiButton-root": { borderRadius: 2, fontFamily: "Tektur, sans-serif", fontWeight: 600 },
  "& .MuiButton-containedPrimary": { minHeight: 42, fontStyle: "italic", letterSpacing: ".04em", backgroundImage: `linear-gradient(105deg, ${theme.palette.primary.main} 55%, ${alpha(theme.palette.common.black, .2)} 55% 59%, transparent 59% 64%, ${alpha(theme.palette.common.black, .13)} 64%)`, clipPath: "polygon(0 0, 100% 0, 100% calc(100% - 10px), calc(100% - 10px) 100%, 0 100%)", "&:hover": { filter: "brightness(1.12)" }, "&.Mui-disabled": { backgroundImage: "none" } },
  "& .MuiChip-root": { borderRadius: 3 },
  "& .MuiChip-outlinedPrimary": { backgroundColor: alpha(theme.palette.primary.main, .08) },
  "& .MuiToggleButtonGroup-root": { borderRadius: 2 },
  "& .MuiToggleButton-root.Mui-selected": { color: "primary.main", backgroundColor: alpha(theme.palette.primary.main, .12) },
  "& .MuiTypography-h4": { fontFamily: "Tektur, sans-serif", fontSize: 20, fontWeight: 700 },
  "& .MuiTypography-label": { letterSpacing: ".09em", color: "text.secondary" },
  "& .MuiSlider-track": { borderRadius: 0 },
  "& .MuiSlider-rail": { borderRadius: 0 },
  "@media (prefers-reduced-motion: reduce)": { "& *, & *::before, & *::after": { transitionDuration: "0.01ms !important" } },
});
