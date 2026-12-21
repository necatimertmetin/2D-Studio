import { translateUi as localizeReview } from "../../utils/translate";
// Medyadan Olustur > Video > Gorselden'e kopru (eski medya.js #mk-video, tarifler.js #perde-zincir):
// gorsel baslangic karesi olur; zincir videosundan geliyorsa yeni is onun devami sayilir (devamIs).
import { showNotification } from "../../state/notifications";
import { useDraft } from "../../state/draft";
import { useInputs } from "./inputs";
import { navigateToSection } from "../../router/navigate";

export async function startVideoFrom(
  url: string,
  label: string,
  opts: { continueJob?: string; fromVideo?: boolean } = {},
) {
  const r = await fetch(url);
  if (!r.ok) throw new Error("Görsel alınamadı.");
  const b = await r.blob();
  useInputs
    .getState()
    .koy(
      1,
      new File([b], "baslangic.png", { type: b.type || "image/png" }),
      label,
    );
  if (opts.continueJob) useInputs.setState({ devamIs: opts.continueJob });
  useDraft.getState().updateDraft((x) => {
    x.tur = "video";
    x.bas = "gorsel";
    // devam her seferinde yeni seed (ayni seed'le ust uste isler: 2026-11-17)
    if (opts.fromVideo) x.seed = null;
  });
  navigateToSection("olustur");
  showNotification(
    opts.fromVideo
      ? localizeReview("reviewedUi.66df1a434ea5")
      : localizeReview("reviewedUi.ecc3bf42e5ba"),
  );
}
