import { CssBaseline, useMediaQuery } from "@mui/material";
import { ThemeProvider } from "@mui/material/styles";
import { useEffect, useMemo } from "react";
import { BrowserRouter } from "react-router-dom";
import { Viewer } from "./pages/media/Viewer";
import { IS_SEPARATE_WINDOW, TwoDPanel } from "./pages/twoD/TwoDPage";
import { StudioRouter } from "./router/StudioRouter";
import { useUi } from "./state/ui";
import { createStudioTheme } from "./theme/createStudioTheme";
import { breakpoints } from "./theme/layout";
import { useTranslation } from "react-i18next";

export default function App() {
  useTranslation();
  const { themeMode, densityPreference, accentChoice } = useUi();
  const masaustu = useMediaQuery(`(min-width:${breakpoints.md}px)`);
  const d =
    densityPreference === "auto" ? (masaustu ? "compact" : "comfortable") : densityPreference;
  const theme = useMemo(() => createStudioTheme(themeMode, d, accentChoice), [themeMode, d, accentChoice]);
  useEffect(() => {
    document.querySelector('meta[name="theme-color"]')?.setAttribute("content", theme.palette.background.default);
  }, [theme]);
  return (
    <ThemeProvider theme={theme}>
      <CssBaseline />
      {IS_SEPARATE_WINDOW ? (
        // Ayrı pencerede de görseller tıklanınca büyük açılsın
        <>
          <TwoDPanel />
          <Viewer />
        </>
      ) : (
        <BrowserRouter basename={import.meta.env.BASE_URL}>
          <StudioRouter />
        </BrowserRouter>
      )}
    </ThemeProvider>
  );
}
