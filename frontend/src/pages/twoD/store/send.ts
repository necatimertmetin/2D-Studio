import { translateUi as catalogText } from "../../../utils/translate";
// Mesaj gönderme: yazma kutusu da, "Tekrar dene" düğmesi de bunu kullanır.
import { showNotification } from "../../../state/notifications";
import { sendMessage } from "../api";
import {
  isWriting,
  pollTwoD,
  setAttachments,
  useTwoDStore,
} from "./useTwoDStore";

// fromComposer: kutu gönderilince boşalır, gönderilemezse metin ve ekler geri konur
async function submitMessage(
  text: string,
  images: string[],
  search: boolean,
  fromComposer: boolean,
  clip?: File,
) {
  const message = text.trim() || (clip ? (/\.mp4$/i.test(clip.name) ? "Bu videoda neler olduğunu sırayla anlat." : "Bu sesi analiz et.") : "");
  if (!message || (!fromComposer && isWriting(useTwoDStore.getState().status))) return false;

  useTwoDStore.setState({
    pendingMessage: { role: "user", text: message, images, search },
  });
  if (fromComposer) {
    useTwoDStore.setState({ composerText: "", searchOnline: false });
    setAttachments([]);
  }

  try {
    await sendMessage({ text: message, images, search, interrupt: fromComposer }, clip);
  } catch (error) {
    useTwoDStore.setState({ pendingMessage: null });
    if (fromComposer) {
      useTwoDStore.setState({ composerText: message, searchOnline: search });
      setAttachments(images);
    }
    showNotification((error as Error).message, true);
    return false;
  }
  pollTwoD();
  return true;
}

// Kutudaki metni ve ekleri gönderir
export function sendComposer(clip?: File) {
  const { composerText, attachments, searchOnline } = useTwoDStore.getState();
  return submitMessage(composerText, attachments, searchOnline, true, clip);
}

// Son kullanıcı mesajını aynen yeniden gönderir
export function retryLast() {
  const last = useTwoDStore
    .getState()
    .messages.filter((m) => m.role === "user")
    .at(-1);
  if (last?.video || last?.audio) {
    showNotification(catalogText("additional.707b0f9b1b01"), true);
    return;
  }
  if (last) {
    return submitMessage(last.text, last.images ?? [], !!last.search, false);
  }
}
