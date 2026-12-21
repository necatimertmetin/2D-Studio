import { useEffect, useState } from "react";
// saniyede bir yeniden cizim (geri sayimlar icin)
export function useSecondTicker() {
  const [, set] = useState(0);
  useEffect(() => {
    const t = setInterval(() => set((n) => n + 1), 1000);
    return () => clearInterval(t);
  }, []);
}
