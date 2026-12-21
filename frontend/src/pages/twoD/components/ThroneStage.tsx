import { memo } from "react";
import { useTranslation } from "react-i18next";
import { translateUi as catalogText } from "../../../utils/translate";
import { useStudioStatus } from "../../../state/status";
import { useTwoDStore } from "../store/useTwoDStore";
import type { TwoDStatus } from "../types";

function phaseFor(status: TwoDStatus | null, connected: boolean) {
  if (!connected || !status) return { mode: "offline", label: catalogText("additional.l85fadb706f77") };
  if (status.state === "working") {
    if (status.waiting || status.stage === "waiting_model")
      return { mode: "waiting", label: catalogText("additional.l118621b57ec5") };
    switch (status.stage) {
      case "thinking": return { mode: "thinking", label: catalogText("additional.l28e0b7998391") };
      case "answering": return { mode: "answering", label: catalogText("additional.ld20c1d112ee7") };
      case "tools": return { mode: "tools", label: catalogText("additional.l8ea2860d2c10") };
      case "preparing": return { mode: "waiting", label: catalogText("additional.l59f53b0c69c9") };
      default: return { mode: "thinking", label: catalogText("additional.lde8160faf058") };
    }
  }
  switch (status.session) {
    case "acik": return { mode: "idle", label: catalogText("additional.l1c188cf3ee20") };
    case "aciliyor": return { mode: "waiting", label: catalogText("additional.l118621b57ec5") };
    case "sirada": return { mode: "waiting", label: catalogText("additional.lbaf68c8e00c9") };
    case "kapaniyor": return { mode: "sleeping", label: catalogText("additional.lbb38f8d249f1") };
    default: return { mode: "sleeping", label: catalogText("additional.l6a9537eafce7") };
  }
}

export const ThroneStage = memo(function ThroneStage() {
  useTranslation();
  const status = useTwoDStore((s) => s.status);
  const connected = useStudioStatus((s) => Boolean(s.baglanti));
  const { mode, label } = phaseFor(status, connected);
  return (
    <div className="cl-throne" data-mode={mode}>
      <div className="cl-throne-frame">
        <img className="cl-throne-image" src="/images/2d-throne.webp" alt="" draggable={false} />
        <div className="cl-throne-embers">
          {Array.from({ length: 7 }, (_, i) => <i key={i} />)}
        </div>
      </div>
      <div className="cl-throne-status">
        <span className="cl-throne-signal">{mode === "sleeping" ? "☾" : ""}</span>
        <span>{label}</span>
        <span className="cl-throne-dots"><i /><i /><i /></span>
      </div>
    </div>
  );
});
