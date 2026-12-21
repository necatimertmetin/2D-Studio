import { translateUi as catalogText } from "../../../utils/translate";
import { showNotification } from "../../../state/notifications";
import { closeTwoDPanel, useTwoDStore } from "../store/useTwoDStore";

export const IS_SEPARATE_WINDOW =
  new URLSearchParams(location.search).get("twod") === "ayri";

const channel =
  typeof BroadcastChannel === "function"
    ? new BroadcastChannel("zincir-studio-twod")
    : null;

type AttachmentMessage = { type: "hello" } | { type: "selection"; ids: string[] };

if (channel) {
  channel.onmessage = (event: MessageEvent<AttachmentMessage>) => {
    const message = event.data;
    if (message?.type === "selection") {
      useTwoDStore.setState({ attachments: message.ids });
    } else if (message?.type === "hello" && !IS_SEPARATE_WINDOW) {
      channel.postMessage({
        type: "selection",
        ids: useTwoDStore.getState().attachments,
      });
    }
  };

  if (IS_SEPARATE_WINDOW) channel.postMessage({ type: "hello" });
}

window.addEventListener("twod-attachments", (event) => {
  channel?.postMessage({
    type: "selection",
    ids: (event as CustomEvent<string[]>).detail,
  });
});

export function openSeparateWindow() {
  const url = `${location.pathname}?twod=ayri`;
  const popup = window.open(
    url,
    "zincir-studio-twod",
    "popup,width=480,height=860",
  );

  if (!popup) {
    showNotification(catalogText("additional.88321a77579d"), true);
    return;
  }
  closeTwoDPanel();
}
