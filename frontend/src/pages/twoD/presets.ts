import { api } from "../../api/client";
import { getImageOutputSettings, useDraft } from "../../state/draft";

export function syncProductionPresets() {
  const { draft: t } = useDraft.getState();
  const image = getImageOutputSettings(t);
  const video = t.h3_varsayilan_cikti ?? t;
  return api("/api/twod/presets", {
    image_mp: image.mp,
    image_ratio: image.boyut,
    video_mp: video.mp,
    video_ratio: video.oran || "16:9",
  });
}
