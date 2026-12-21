import type { SectionId } from "../state/ui";
import { NAV } from "./navigationItems";

// React disindan (store, api yardimcilari) section degistirmek icin. Router'in navigate'i
// AppShell acilinca kaydedilir; router modulunu import etmez (sayfalarla dongu olmasin).
type Git = (yol: string) => void;
let gitFn: Git | null = null;

export function registerNavigation(f: Git) {
  gitFn = f;
}

export function navigateToSection(b: SectionId) {
  const path = NAV.find((n) => n.id === b)!.yol;
  gitFn?.(path);
}
