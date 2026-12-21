// Kopyala düğmeleri için: kopyalar ve 1,5 sn "kopyalandı" durumunda kalır
import { useState } from "react";
import { copyToClipboard } from "./clipboard";

export function useCopy(text: string) {
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    await copyToClipboard(text);
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return { copied, copy };
}
