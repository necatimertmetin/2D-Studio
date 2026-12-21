import { createTheme, type Theme } from "@mui/material/styles";
import { breakpoints, radius, spacingUnit } from "./layout";
import { motion } from "./motion";
import { createThemeContext } from "./themeContext";
import { createPalette } from "./palette";
import { createTypography } from "./typography";
import type { Mode, Density } from "./types";
import type { AccentChoice } from "./colors";
import { globalOverrides } from "./components/global";
import { buttonsOverrides } from "./components/buttons";
import { inputsOverrides } from "./components/inputs";
import { overlaysOverrides } from "./components/overlays";
import { navigationOverrides } from "./components/navigation";
import { feedbackOverrides } from "./components/feedback";
import { surfacesOverrides } from "./components/surfaces";

export function createStudioTheme(mode: Mode, density: Density, accentChoice: AccentChoice = "crimson"): Theme {
  const context = createThemeContext(mode, density, accentChoice);
  return createTheme({
    breakpoints: { values: breakpoints },
    spacing: spacingUnit,
    shape: { borderRadius: radius.control },
    z: { density, size: context.size, motion, radius },
    palette: createPalette(context),
    typography: createTypography(context),
    components: {
      ...globalOverrides(context),
      ...buttonsOverrides(context),
      ...inputsOverrides(context),
      ...overlaysOverrides(context),
      ...navigationOverrides(context),
      ...feedbackOverrides(context),
      ...surfacesOverrides(context),
    },
  });
}
