import { translateUi as catalogText } from "../../utils/translate";
import { useTranslation } from "react-i18next";
// "Tehlikeli bölge": PC'yi yeniden başlatma kartı
import { Box, Button, Typography } from "@mui/material";
import { Power } from "lucide-react";
import { Panel } from "../../components/ui";
import { Stack } from "../../components/Stack";
import { useEffect, useRef, useState } from "react";
import { showNotification } from "../../state/notifications";
import {
  cancelPcRestart,
  preparePcRestart,
  restartPc,
  waitForServer,
} from "./api";

// PC'yi yeniden başlatma akışı (eski: goruntuleyici.js).
// Yalnız basılı tutmayla çalışır (tıklama ve klavye çalışmaz); süreyi sunucu da doğrular.
// Sonra geri sayım başlar, bu sırada İptal edilebilir. PC açılıp sunucu dönünce sayfa yenilenir.
// PC'yi yeniden başlatma akışı (eski: goruntuleyici.js).
// Yalnız basılı tutmayla çalışır (tıklama ve klavye çalışmaz); süreyi sunucu da doğrular.
// Sonra geri sayım başlar, bu sırada İptal edilebilir. PC açılıp sunucu dönünce sayfa yenilenir.

type PcRestartPhase =
  | { kind: "idle" }
  | { kind: "holding" }
  | { kind: "countdown"; secondsLeft: number }
  | { kind: "restarting" };

// Geri sayım: her saniye bir azalır, sıfırda "yeniden başlıyor" aşamasına geçer
function useCountdown(
  phase: PcRestartPhase,
  setPhase: (phase: PcRestartPhase) => void,
) {
  const secondsLeft = phase.kind === "countdown" ? phase.secondsLeft : null;

  useEffect(() => {
    if (secondsLeft === null) return;
    if (secondsLeft <= 0) {
      setPhase({ kind: "restarting" });
      return;
    }
    const timer = setTimeout(
      () => setPhase({ kind: "countdown", secondsLeft: secondsLeft - 1 }),
      1000,
    );
    return () => clearTimeout(timer);
  }, [secondsLeft]);
}

// PC kapanınca bağlantı kopar; açılışta sunucu dönünce sayfa yenilenir (en fazla 10 dk)
function useReloadWhenBack(restarting: boolean) {
  useEffect(() => {
    if (!restarting) return;

    waitForServer({ maxSeconds: 600, waitForDrop: true }).then((back) => {
      if (back) {
        location.reload();
        return;
      }
      showNotification(
        catalogText("additional.62d4b55aecd9"),
        true,
      );
    });
  }, [restarting]);
}

async function prepare() {
  try {
    return await preparePcRestart();
  } catch (error) {
    showNotification((error as Error).message, true);
    return null;
  }
}

async function cancelOnServer() {
  try {
    await cancelPcRestart();
    showNotification(catalogText("additional.67d924642a51"));
  } catch (error) {
    showNotification((error as Error).message, true);
  }
}

function usePcRestart() {
  const [phase, setPhase] = useState<PcRestartPhase>({ kind: "idle" });
  // Yeniden başlatınca kaybolacak işler (sunucu söyler)
  const [lostWork, setLostWork] = useState<string[]>([]);

  const holding = useRef(false);
  const holdTimer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useCountdown(phase, setPhase);
  useReloadWhenBack(phase.kind === "restarting");

  const reset = () => {
    if (holdTimer.current) clearTimeout(holdTimer.current);
    holdTimer.current = null;
    holding.current = false;
    setPhase({ kind: "idle" });
  };

  const finishHold = async (token: string, force: boolean) => {
    holdTimer.current = null;
    holding.current = false;
    try {
      const result = await restartPc(token, force);
      setPhase({ kind: "countdown", secondsLeft: result.geri_sn });
    } catch (error) {
      reset();
      showNotification((error as Error).message, true);
    }
  };

  const startHold = async () => {
    if (holding.current) return;
    holding.current = true;
    setPhase({ kind: "holding" });

    const prepared = await prepare();
    if (!prepared) {
      reset();
      return;
    }
    // Jeton gelmeden bırakıldıysa bir şey yapma
    if (!holding.current) return;

    const busy = prepared.mesgul ?? [];
    setLostWork(busy);
    const holdMs = (prepared.tut_sn + 0.2) * 1000;
    holdTimer.current = setTimeout(
      () => finishHold(prepared.jeton, busy.length > 0),
      holdMs,
    );
  };

  const releaseHold = () => {
    if (holding.current || holdTimer.current) reset();
  };

  const cancel = () => {
    setPhase({ kind: "idle" });
    setLostWork([]);
    cancelOnServer();
  };

  return { phase, lostWork, startHold, releaseHold, cancel };
}

// "Tehlikeli bölge": PC'yi yeniden başlatma kartı

const HOLD_SECONDS = 3;

function HoldButton({
  holding,
  onStart,
  onRelease,
}: Readonly<{ holding: boolean; onStart: () => void; onRelease: () => void }>) {
  const { t: translateUi } = useTranslation();
  return (
    <Button
      variant="subtle"
      color="error"
      startIcon={<Power size={16} />}
      tabIndex={-1}
      aria-label={catalogText("additional.tbaea10c2d20f", { v0: (HOLD_SECONDS) })}
      onClick={(e) => e.preventDefault()}
      onContextMenu={(e) => e.preventDefault()}
      onPointerDown={(e) => {
        if (e.button > 0) return;
        e.currentTarget.setPointerCapture(e.pointerId);
        onStart();
      }}
      onPointerUp={onRelease}
      onPointerCancel={onRelease}
      onPointerLeave={onRelease}
      sx={{
        position: "relative",
        overflow: "hidden",
        alignSelf: "flex-start",
        touchAction: "none",
        userSelect: "none",
      }}
    >
      {/* Basılı tutarken soldan sağa dolan şerit */}
      <Box
        component="span"
        sx={{
          position: "absolute",
          inset: 0,
          bgcolor: "error.main",
          opacity: 0.25,
          transformOrigin: "left",
          transform: holding ? "scaleX(1)" : "scaleX(0)",
          transition: holding ? `transform ${HOLD_SECONDS}s linear` : "none",
        }}
      />
      <Box component="span" sx={{ position: "relative" }}>
        {holding
          ? translateUi("ui.pressAndHold")
          : `PC'yi yeniden başlat (${HOLD_SECONDS} sn basılı tut)`}
      </Box>
    </Button>
  );
}

function Countdown({
  phase,
  onCancel,
}: Readonly<{ phase: PcRestartPhase; onCancel: () => void }>) {
  const { t: translateUi } = useTranslation();
  if (phase.kind === "restarting") {
    return (
      <Typography sx={{ fontWeight: 600 }}>
        {translateUi("ui.restartingThePcThePageWillReloadWhen")}
      </Typography>
    );
  }
  if (phase.kind !== "countdown") return null;

  return (
    <Stack direction="row" alignItems="center" gap={2}>
      <Typography sx={{ flex: 1 }}>
        <b>{phase.secondsLeft}</b> {catalogText("additional.65aecbba1917")}
      </Typography>
      <Button variant="contained" onClick={onCancel}>
        {translateUi("ui.cancel3")}
      </Button>
    </Stack>
  );
}

export function PcRestart() {
  const { t: translateUi } = useTranslation();
  const { phase, lostWork, startHold, releaseHold, cancel } = usePcRestart();
  const showButton = phase.kind === "idle" || phase.kind === "holding";

  return (
    <Panel sx={{ px: 2, py: 1.5 }}>
      <details>
        <summary>{translateUi("ui.restartTheComputer")}</summary>
        <Stack gap={1.5}>
          <Typography variant="body2" color="text.secondary">
            {translateUi("ui.thePcRestartsAndZincirWebOpensAfter")}
          </Typography>

          {lostWork.length > 0 && (
            <Typography variant="body2" color="error.main">
              {lostWork.join(". ")}. Devam edersen bunlar kaybolur.
            </Typography>
          )}

          {showButton ? (
            <HoldButton
              holding={phase.kind === "holding"}
              onStart={startHold}
              onRelease={releaseHold}
            />
          ) : (
            <Countdown phase={phase} onCancel={cancel} />
          )}
        </Stack>
      </details>
    </Panel>
  );
}
