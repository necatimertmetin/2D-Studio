import { useEffect } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { openTwoD } from "../../pages/twoD/store/useTwoDStore";
import { NAV, sectionFromPath } from "../../router/navigationItems";
import { navigateToSection, registerNavigation } from "../../router/navigate";
import { useUi } from "../../state/ui";

export function useShellNavigation() {
  useEffect(() => {
    const k = (e: KeyboardEvent) => {
      if (e.altKey && /^[1-6]$/.test(e.key)) {
        const item = NAV.find((n) => n.tus === e.key);
        if (item) navigateToSection(item.id);
        e.preventDefault();
      }
      // Alt+M: TwoD panelini aç / kapat
      if (e.altKey && e.key.toLowerCase() === "m") {
        openTwoD();
        e.preventDefault();
      }
    };
    addEventListener("keydown", k);
    return () => removeEventListener("keydown", k);
  }, []);

  // URL tek kaynak: section yoldan okunur, store'a yansitilir (TwoD baglami ve eski okuyucular icin)
  const navigate = useNavigate();
  const { pathname } = useLocation();
  useEffect(() => registerNavigation(navigate), [navigate]);
  useEffect(() => {
    const b = sectionFromPath(pathname);
    if (b && b !== useUi.getState().section) useUi.getState().setUi({ section: b });
  }, [pathname]);
}
