import {
  Boxes,
  Images,
  Layers,
  ListOrdered,
  MessageSquare,
  Sparkles,
} from "lucide-react";
import type { ReactNode } from "react";
import type { SectionId } from "../state/ui";

// Kenar cubugundaki her section ayri bir sayfa: /<yol>.
export interface NavItem {
  id: SectionId;
  yol: string;
  ikon: ReactNode;
  tus: string;
}
export const NAV: NavItem[] = [
  { id: "2d", yol: "/2d", ikon: <MessageSquare size={20} />, tus: "M" },
  {
    id: "olustur",
    yol: "/olustur",
    ikon: <Sparkles size={20} />,
    tus: "1",
  },
  {
    id: "kuyruk",
    yol: "/kuyruk",
    ikon: <ListOrdered size={20} />,
    tus: "2",
  },
  {
    id: "medya",
    yol: "/galeri",
    ikon: <Images size={20} />,
    tus: "3",
  },
  {
    id: "lora",
    yol: "/lora",
    ikon: <Layers size={20} />,
    tus: "4",
  },
  {
    id: "sistem",
    yol: "/sistem",
    ikon: <Boxes size={20} />,
    tus: "5",
  },
];
export const DEFAULT_ROUTE = "/2d";

// URL'deki ilk parcadan section; taninmayan yol null
export const sectionFromPath = (pathname: string): SectionId | null =>
  NAV.find((n) => pathname === n.yol || pathname.startsWith(`${n.yol}/`))?.id ??
  null;
