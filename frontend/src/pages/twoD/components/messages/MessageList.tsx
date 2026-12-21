import { useTranslation } from "react-i18next";
// Sohbet akışı: mesajlar ve TwoD yazarken canlı akış
import { Box, Fab, Typography } from "@mui/material";
import { ArrowDown } from "lucide-react";
import { memo, useEffect, useLayoutEffect, useRef, useState } from "react";
import { Stack } from "../../../../components/Stack";
import { useUi } from "../../../../state/ui";
import { useMediaViewer } from "../../../media/media";
import type { Message } from "../../types";
import { chatColumn } from "../../utils/layout";
import { Markdown, placedImages } from "../../utils/markdown";
import { InlineImages, useOpenImage } from "./ImageResults";
import { LiveReply } from "./LiveReply";
import {
  actionsRevealStyle,
  AssistantActions,
  UserActions,
} from "./MessageActions";
import {
  TwoDReply,
  StepSummary,
  WebResults,
} from "./MessageParts";
import {
  isWriting,
  useTwoDStore,
} from "../../store/useTwoDStore";
import { keyByContent } from "../../../../lib/keys";

// Mesajın anahtarı: kim yazdı + ne yazdı
const messageContent = (message: Message) =>
  message.id ?? `${message.role}:${message.text}`;

// Mesajla gönderilen görseller: balonun üstünde, tıklayınca görüntüleyicide açılır
function MessageImages({ ids }: Readonly<{ ids: string[] }>) {
  const openViewer = useMediaViewer((s) => s.ac);
  const blurred = !useUi((s) => s.showMediaPreviews);

  const items = ids.map((id) => ({
    url: `/kutuphane/${id}`,
    ad: id,
    video: false,
  }));

  return (
    <Stack direction="row" gap={0.75} flexWrap="wrap" justifyContent="flex-end">
      {ids.map((id, i) => (
        <Box
          key={id}
          component="img"
          src={`/kutuphane_kucuk/${id}`}
          alt=""
          onClick={() => openViewer(items, i)}
          sx={{
            width: 72,
            height: 96,
            objectFit: "cover",
            borderRadius: "8px",
            cursor: "zoom-in",
            filter: blurred ? "blur(10px)" : undefined,
          }}
        />
      ))}
    </Stack>
  );
}

interface MessageProps {
  message: Message;
  isLast: boolean;
  // TwoD yazarken düzenle / tekrar dene kapalı
  busy: boolean;
}

const UserMessage = memo(function UserMessage({ message, isLast, busy }: Readonly<MessageProps>) {
  const { t: translateUi } = useTranslation();
  return (
    <Stack
      gap={0.5}
      alignItems="flex-end"
      sx={{ alignSelf: "flex-end", maxWidth: "85%", ...actionsRevealStyle }}
    >
      {!!message.images?.length && <MessageImages ids={message.images} />}
      {message.search && (
        <Typography variant="caption" sx={{ color: "primary.main" }}>
          🔎 {translateUi("commonActions.searchWeb")}
        </Typography>
      )}

      <Box
        className="cl-user theater-frame"
        sx={{
          px: 2,
          py: 1.25,
          overflowWrap: "anywhere",
        }}
      >
        <Typography
          sx={{ fontSize: 13.5, whiteSpace: "pre-wrap", lineHeight: 1.5 }}
        >
          {message.text}
        </Typography>
      </Box>

      <UserActions message={message} disabled={busy || !isLast} />
    </Stack>
  );
});

const AssistantMessage = memo(function AssistantMessage({ message, isLast, busy }: Readonly<MessageProps>) {
  const results = message.web_results ?? [];
  const openImage = useOpenImage(results);

  // [[image N]]: TwoD'nın cevabın içine koyduğu arama görselleri
  const renderImages = (indices: number[]) => (
    <InlineImages results={results} indices={indices} onOpen={openImage} />
  );

  return (
    <Box sx={actionsRevealStyle}>
      <TwoDReply>
        <StepSummary steps={message.steps?.filter((step) =>
          !(message.text.includes("Üretim kuyruğa eklendi") && step.startsWith("Sıraya eklendi:")))} />
        {message.text.trim() && <Box className={`cl-paper${message.text.length < 240 && !message.text.includes("\n") ? " cl-paper-short" : ""}`}>
        <Markdown
          text={message.text}
          color={message.error ? "#ee9294" : "#eee3d4"}
          renderImage={renderImages}
        />
        </Box>}
        <WebResults results={results} placed={placedImages(message.text)} />
        <AssistantActions message={message} isLast={isLast} disabled={busy} />
      </TwoDReply>
    </Box>
  );
});

function EmptyChat() {
  const { t: translateUi } = useTranslation();
  return (
    <Stack gap={1} sx={{ py: 4, px: 1, maxWidth: 440, mx: "auto" }}>
      <Typography sx={{ fontSize: 10, letterSpacing: 2, color: "var(--legacy-hex-a49a91)" }}>{translateUi("ui.newChat")}</Typography>
      <TwoDReply><Box className="cl-paper"><Typography sx={{ fontSize: 15, lineHeight: 1.6 }}>{translateUi("ui.heyWhatAreWeUpToToday")}</Typography></Box></TwoDReply>
    </Stack>
  );
}

// Kullanıcı dipteyse yeni içerikte dibe kayar; yukarı kaydırdıysa dokunmaz
// ve "en alta in" düğmesi çıkar. Kendi mesajını gönderince her zaman dibe iner.
function useStickyScroll(pendingMessage: Message | null) {
  const scrollBox = useRef<HTMLDivElement>(null);
  const stickToBottom = useRef(true);
  const [showJump, setShowJump] = useState(false);

  const scrollToBottom = (smooth = false) => {
    scrollBox.current?.scrollTo({
      top: scrollBox.current.scrollHeight,
      behavior: smooth ? "smooth" : "auto",
    });
  };

  useLayoutEffect(() => {
    if (stickToBottom.current) scrollToBottom();
  });

  useEffect(() => {
    stickToBottom.current = true;
    scrollToBottom();
  }, [pendingMessage]);

  const handleScroll = () => {
    const box = scrollBox.current;
    if (!box) return;
    const distance = box.scrollHeight - box.scrollTop - box.clientHeight;
    stickToBottom.current = distance < 80;
    setShowJump(distance > 200);
  };

  const jumpToBottom = () => {
    stickToBottom.current = true;
    setShowJump(false);
    scrollToBottom(true);
  };

  return { scrollBox, handleScroll, showJump, jumpToBottom };
}

function JumpButton({
  highlight,
  onClick,
}: Readonly<{ highlight: boolean; onClick: () => void }>) {
  return (
    <Fab
      size="small"
      aria-label="En alta in"
      onClick={onClick}
      sx={{
        position: "absolute",
        bottom: 12,
        left: "50%",
        transform: "translateX(-50%)",
        bgcolor: "surface.s4",
        color: highlight ? "primary.main" : "text.primary",
        boxShadow: 3,
        "&:hover": { bgcolor: "surface.s3" },
      }}
    >
      <ArrowDown size={18} />
    </Fab>
  );
}

export function MessageList() {
  const messages = useTwoDStore((s) => s.messages);
  const pendingMessage = useTwoDStore((s) => s.pendingMessage);
  const liveStatus = useTwoDStore((s) => isWriting(s.status) ? s.status : null);

  const { scrollBox, handleScroll, showJump, jumpToBottom } =
    useStickyScroll(pendingMessage);

  const allMessages = pendingMessage ? [...messages, pendingMessage] : messages;
  const busy = !!liveStatus || !!pendingMessage;

  const isEmpty = allMessages.length === 0 && !liveStatus;
  const lastIndex = allMessages.length - 1;

  return (
    <Box sx={{ flex: 1, minHeight: 0, position: "relative" }}>
      <Box
        ref={scrollBox}
        onScroll={handleScroll}
        sx={{ height: "100%", overflow: "auto", p: 1.75 }}
      >
        {isEmpty ? (
          <EmptyChat />
        ) : (
          <Stack gap={2.5} sx={chatColumn}>
            {keyByContent(allMessages, messageContent).map(
              ({ item: message, key }, index) => {
                if (message.role === "assistant" && message.drafts?.length && !message.text.trim() &&
                    !message.steps?.length && !message.web_results?.length && !message.error && !message.stopped) return null;
                const props = { message, isLast: index === lastIndex, busy };
                return message.role === "user" ? (
                  <UserMessage key={key} {...props} />
                ) : (
                  <AssistantMessage key={key} {...props} />
                );
              },
            )}
            {liveStatus && <LiveReply status={liveStatus} />}
          </Stack>
        )}
      </Box>

      {showJump && (
        <JumpButton highlight={!!liveStatus} onClick={jumpToBottom} />
      )}
    </Box>
  );
}

