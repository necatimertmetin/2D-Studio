import { useEffect, useState } from "react";
import type { LoraCover } from "../../../api/endpoints";
import { fetchLoraCoverCache } from "./loraCache";
export function useLoraCover() {
  const [kapaklar, setKapaklar] = useState<Record<string, LoraCover>>({});
  useEffect(() => {
    let active = true;
    fetchLoraCoverCache().then(v => { if (active) setKapaklar(v); }).catch(() => {});
    return () => { active = false; };
  }, []);
  return kapaklar;
}
