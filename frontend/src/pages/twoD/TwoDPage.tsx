import { translateUi as localizeReview } from "../../utils/translate";
import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
// TwoD paneli: her bölümden açılan tek sohbet.
// Masaüstünde sağda sabit panel, telefonda tam ekran alt sayfa, ayrı pencerede tüm sayfa.
import {
  Box,
  Button,
  Drawer,
  IconButton,
  Tooltip,
  Typography,
  useMediaQuery,
} from "@mui/material";
import { useTheme } from "@mui/material/styles";
import { CircleStop, ScrollText, X } from "lucide-react";
import { useCallback, useMemo, useState, type PointerEvent } from "react";
import { Stack } from "../../components/Stack";
import { showNotification, confirmAction } from "../../state/notifications";
import { clearChat, closeTwoD, queueDraft, stopWriting } from "./api";
import { Composer } from "./components/Composer";
import { MessageList } from "./components/messages/MessageList";
import { TwoDAvatar } from "./components/messages/MessageParts";
import { SettingsMenu } from "./components/SettingsMenu";
import { TaskOverview } from "./components/TaskOverview";
import { TaskChain } from "./components/TaskChain";
import { ArchiveStack, DraftDialog, DraftRelics } from "./components/DraftRelics";
import { collectDrafts, draftKey } from "./utils/drafts";
import type { Draft } from "./types";
import { useTaskOverview } from "./store/useTaskOverview";
import "./taskChain.css";
import { ThroneStage } from "./components/ThroneStage";
import { canCloseTwoD, statusInfo, TONE_COLORS } from "./utils/text";
import { sendComposer } from "./store/send";
import {
  closeTwoDPanel,
  isWriting,
  moveDraftToArchive,
  removeArchivedDraft,
  pollTwoD,
  useTwoDStore,
} from "./store/useTwoDStore";
const portrait = "/images/2D-chat-avatar-v2.webp";
import "./creativeLink.css";
import { IS_SEPARATE_WINDOW, openSeparateWindow } from "./utils/separateWindow";

// Masaüstü panel genişliği: sol kenardan sürüklenir, tarayıcıda hatırlanır
const WIDTH_KEY = "twod-panel-width";
const MIN_WIDTH = 340;
const MAX_WIDTH = 760;

const clampWidth = (width: number) =>
  Math.min(MAX_WIDTH, Math.max(MIN_WIDTH, Math.round(width)));

function usePanelWidth() {
  const [width, setWidth] = useState(() =>
    clampWidth(Number(localStorage.getItem(WIDTH_KEY)) || 400),
  );

  const startResize = (event: PointerEvent) => {
    event.preventDefault();
    const startX = event.clientX;
    const startWidth = width;
    let latest = startWidth;

    const move = (e: globalThis.PointerEvent) => {
      latest = clampWidth(startWidth + startX - e.clientX);
      setWidth(latest);
    };
    const end = () => {
      globalThis.removeEventListener("pointermove", move);
      globalThis.removeEventListener("pointerup", end);
      document.body.style.cursor = "";
      document.body.style.userSelect = "";
      localStorage.setItem(WIDTH_KEY, String(latest));
    };

    document.body.style.cursor = "col-resize";
    document.body.style.userSelect = "none";
    globalThis.addEventListener("pointermove", move);
    globalThis.addEventListener("pointerup", end);
  };

  return { width, startResize };
}

function ResizeHandle({
  onPointerDown,
}: Readonly<{ onPointerDown: (event: PointerEvent) => void }>) {
  const { t: translateUi } = useTranslation();
  return (
    <Box
      role="separator"
      aria-orientation="vertical"
      aria-label={translateUi("ui.resizeThePanel")}
      onPointerDown={onPointerDown}
      sx={{
        position: "absolute",
        left: -3,
        top: 0,
        bottom: 0,
        width: 6,
        cursor: "col-resize",
        zIndex: 1,
        "&:hover": { bgcolor: "primary.main", opacity: 0.4 },
      }}
    />
  );
}

function PanelHeader({ workspace = false, draftCount = 0, onDrafts }: { workspace?: boolean; draftCount?: number; onDrafts?: () => void }) {
  const { t: translateUi } = useTranslation();
  const status = useTwoDStore((s) => s.status);
  const messageCount = useTwoDStore((s) => s.messages.length);
  const info = statusInfo(status, translateUi);

  const shutDownTwoD = async () => {
    try {
      const result = await closeTwoD();
      showNotification(translateUi(result.cpu_sabit === false ? "twoD.status.closingCpu" : "twoD.status.closingAndReopeningComfy"));
      void pollTwoD();
    } catch (error) {
      showNotification((error as Error).message, true);
    }
  };

  const clear = async () => {
    if (messageCount > 0) {
      const ok = await confirmAction(
        translateUi("twoD.confirmClear"),
        translateUi("twoD.delete"),
        true,
      );
      if (!ok) return;
    }
    try {
      await clearChat();
      useTwoDStore.setState({ messages: [], drafts: {} });
      pollTwoD();
    } catch (error) {
      showNotification((error as Error).message, true);
    }
  };

  return (
    <Stack
      className="cl-header"
      direction="row"
      alignItems="center"
      gap={1}
      sx={{
        px: 2,
        height: 56,
        borderBottom: 1,
        borderColor: "divider",
        flexShrink: 0,
      }}
    >
      <TwoDAvatar size={32} />

      <Box sx={{ flex: 1, minWidth: 0, ml: 0.5 }}>
        <Stack
          direction="row"
          alignItems="center"
          gap={0.75}
          title={info.technical}
        >
          <Box
            sx={{
              width: 6,
              height: 6,
              borderRadius: 9,
              flexShrink: 0,
              bgcolor: TONE_COLORS[info.tone],
            }}
          />
          <Typography variant="caption" noWrap>
            {info.friendly}
          </Typography>
        </Stack>
      </Box>

      {canCloseTwoD(status) && (
        <Tooltip title={translateUi("ui.close2dToFreeTheGpuAndRestart")}>
          <IconButton
            size="small"
            aria-label={translateUi("twoD.closeSession")}
            onClick={shutDownTwoD}
          >
            <CircleStop size={18} />
          </IconButton>
        </Tooltip>
      )}

      {draftCount > 0 && <Tooltip title={translateUi("twoD.draftCount", { count: draftCount })}>
        <IconButton size="small" aria-label={translateUi("ui.promptDrafts")} onClick={onDrafts}><ScrollText size={18} /></IconButton>
      </Tooltip>}

      <SettingsMenu
        onSeparateWindow={IS_SEPARATE_WINDOW ? undefined : openSeparateWindow}
        onClear={clear}
      />

      {!IS_SEPARATE_WINDOW && !workspace && (
        <IconButton
          size="small"
          aria-label={translateUi("twoD.closePanel")}
          onClick={closeTwoDPanel}
        >
          <X size={18} />
        </IconButton>
      )}
    </Stack>
  );
}

// TwoD GPU'dayken sırada iş varsa: işler TwoD kapanınca başlar
function QueueBanner() {
  const { t: translateUi } = useTranslation();
  const status = useTwoDStore((s) => s.status);
  const waitingJobs = status?.session === "acik" ? status.queued_jobs : 0;
  if (waitingJobs === 0) return null;

  const closeAndStart = async () => {
    try {
      await closeTwoD();
      showNotification(translateUi("twoD.status.closingAndStartingJobs"));
      pollTwoD();
    } catch (error) {
      showNotification((error as Error).message, true);
    }
  };

  return (
    <Stack
      direction="row"
      alignItems="center"
      gap={1}
      sx={{
        px: 2.5,
        py: 1,
        bgcolor: "accentSofter",
        borderBottom: 1,
        borderColor: "divider",
        flexShrink: 0,
      }}
    >
      <Typography sx={{ flex: 1, fontSize: 12.5 }}>
        {translateUi("twoD.queueAfterClosing", { count: waitingJobs })}
      </Typography>
      <Button size="small" variant="subtle" onClick={closeAndStart}>
        {translateUi("ui.closeAndStart")}
      </Button>
    </Stack>
  );
}

function PanelContent({ workspace = false }: { workspace?: boolean }) {
  const { t } = useTranslation();
  const theme = useTheme();
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  const writing = useTwoDStore((s) => isWriting(s.status));
  const overview = useTaskOverview();
  const showTaskChain = workspace && !!overview.task;
  const messages = useTwoDStore(s => s.messages);
  const saved = useTwoDStore(s => s.drafts);
  const archived = useTwoDStore(s => s.archivedDrafts);
  const deletedIds = useTwoDStore(s => s.deletedDraftIds);
  const draftData = useMemo(() => collectDrafts(messages, saved, archived, deletedIds), [messages, saved, archived, deletedIds]);
  const [selection, setSelection] = useState<Draft | null>(null);
  const [listing, setListing] = useState(false);
  const [archiveOpen, setArchiveOpen] = useState(false);
  const showDraftRail = workspace && !showTaskChain && draftData.drafts.length > 0;
  const openDraft = useCallback((draft: Draft) => {
    setSelection(draft);
    setListing(false);
  }, []);
  const showAll = () => {
    setSelection(null);
    setListing(true);
  };
  const openDrafts = showAll;
  const closeDrafts = () => {
    setSelection(null);
    setListing(false);
  };
  const moveArchive = async (draft: Draft, toArchive: boolean) => {
    try {
      await moveDraftToArchive(draft, toArchive);
      setSelection(null);
      showNotification(toArchive ? localizeReview("reviewedUi.ce3c0c1a762b") : localizeReview("reviewedUi.7d510b57e10c"));
    } catch (error) {
      showNotification((error as Error).message, true);
    }
  };
  const deleteArchive = async (draft: Draft) => {
    if (!await confirmAction(`${draft.id} kalıcı olarak silinsin mi? Üretilmiş medya korunur.`, "Sil", true)) return;
    try {
      await removeArchivedDraft(draft);
      setSelection(null);
      showNotification(catalogText("additional.0817c8339385"));
    } catch (error) {
      showNotification((error as Error).message, true);
    }
  };
  const regenerateArchive = async (draft: Draft) => {
    if (!await confirmAction(catalogText("additional.abbfe26ab97c"), catalogText("additional.2773d7d2d0a4"), false)) return;
    try {
      await moveDraftToArchive(draft, false);
      setSelection(null);
      await queueDraft(draft.id, draft.version);
      showNotification(catalogText("additional.0bc9134e47ec"));
    } catch (error) {
      showNotification((error as Error).message, true);
    } finally {
      await pollTwoD();
    }
  };
  const markQueued = (draft: Draft) => {
    useTwoDStore.setState(state => {
      const current = state.drafts[draft.id];
      if (!current || current.version !== draft.version || current.prompt !== draft.prompt) return state;
      return { drafts: { ...state.drafts, [draft.id]: { ...current, queued_version: draft.version } } };
    });
  };
  const draftProps = { ...draftData, onOpen: openDraft };

  const stop = () => {
    stopWriting().catch((error) => showNotification(error.message, true));
  };

  return (
    <Box
      className={workspace ? `creative-link cl-workspace${showTaskChain ? " cl-has-task-chain" : showDraftRail ? " cl-has-draft-rail" : ""}` : "creative-link"}
      sx={{
        display: "flex",
        flexDirection: "column",
        height: "100%",
      }}
    >
      {!workspace && <PanelHeader draftCount={draftData.drafts.length} onDrafts={openDrafts} />}
      <Box className="cl-layout">
        {workspace && <PanelHeader workspace draftCount={draftData.drafts.length} onDrafts={openDrafts} />}
        <Box className="cl-cover" aria-hidden="true">
          <img className="cl-art" src={workspace ? "/images/2d-dock.webp" : portrait} alt="" />
          {workspace && isDesktop && <ThroneStage />}
          <div className="cl-brand"><div className="cl-logo">2D<b>.</b></div><div className="cl-sub">{t("twoD.creativeLink")}</div></div>
        </Box>
        {workspace && (Object.keys(archived).length > 0 || draftData.drafts.length > 0) &&
          <ArchiveStack drafts={Object.values(archived)} onOpen={() => setArchiveOpen(true)} onDropDraft={key => {
            const draft = draftData.drafts.find(item => draftKey(item) === key);
            if (draft) void moveArchive(draft, true);
          }} />}
        {showTaskChain && <TaskChain overview={overview} />}
        {showDraftRail && <DraftRelics {...draftProps} />}
        <Box className="cl-conversation">
      <QueueBanner />
      <MessageList />
      <div className="cl-task-fallback"><TaskOverview overview={overview} /></div>
      <Composer
        onSend={sendComposer}
        onStop={stop}
        writing={writing}
        enterSends={isDesktop || IS_SEPARATE_WINDOW}
      />
        </Box>
      </Box>
      <DraftDialog {...draftProps} drafts={draftData.archived} revisions={[]} selected={null}
        listing={archiveOpen} onAll={() => {}} onClose={() => setArchiveOpen(false)}
        onQueued={() => {}} onOpen={draft => { setArchiveOpen(false); openDraft(draft); }} archiveMode onMoveArchive={moveArchive} />
      <DraftDialog {...draftProps} selected={selection} listing={listing} onAll={() => { if (selection && archived[selection.id]) { closeDrafts(); setArchiveOpen(true); } else { showAll(); } }} onClose={closeDrafts} onQueued={markQueued} onMoveArchive={moveArchive} onDeleteArchive={deleteArchive} onRegenerateArchive={regenerateArchive} archivedSelection={!!selection && !!archived[selection.id]} />
    </Box>
  );
}

export function TwoDPage() {
  return <PanelContent workspace />;
}

export function TwoDPanel() {
  const theme = useTheme();
  const isDesktop = useMediaQuery(theme.breakpoints.up("md"));
  const isOpen = useTwoDStore((s) => s.isOpen);
  const { width, startResize } = usePanelWidth();

  // Ayrı pencere: yalnız panel, tüm sayfa
  if (IS_SEPARATE_WINDOW) {
    return (
      <Box sx={{ height: "100dvh" }}>
        <PanelContent />
      </Box>
    );
  }

  // Masaüstü: sayfanın sağında yer kaplayan panel (içeriği örtmez)
  if (isDesktop) {
    if (!isOpen) return null;
    return (
      <Box
        component="aside"
        aria-label="2D"
        sx={{
          width,
          position: "relative",
          flexShrink: 0,
          borderLeft: 1,
          borderColor: "divider",
          height: "100%",
        }}
      >
        <ResizeHandle onPointerDown={startResize} />
        <PanelContent />
      </Box>
    );
  }

  // Telefon: alttan açılan tam ekran sayfa
  return (
    <Drawer
      anchor="bottom"
      open={isOpen}
      onClose={closeTwoDPanel}
      slotProps={{
        paper: { sx: { height: "94dvh", borderRadius: "14px 14px 0 0" } },
      }}
    >
      <PanelContent />
    </Drawer>
  );
}

// App.tsx ayrı pencerede yalnız paneli göstermek için kullanır
export { IS_SEPARATE_WINDOW };

