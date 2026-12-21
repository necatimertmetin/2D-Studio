import { useTranslation } from "react-i18next";
import { Button, Dialog, DialogActions, DialogContent, Typography } from "@mui/material";
import { Check, CircleAlert } from "lucide-react";
import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { useNotifications } from "../../state/notifications";
import { useHangingMotion } from "./useHangingMotion";
import { unlockNoticeSound } from "./noticeSound";
import "./hangingNotification.css";

function Chains() {
  const metal = useId();
  return (
    <svg className="hanging-chains" aria-hidden="true">
      <defs>
        <linearGradient id={metal} x1="0%" y1="0%" x2="100%" y2="65%">
          <stop offset="0%" stopColor="#49301d" />
          <stop offset="24%" stopColor="#e9c47e" />
          <stop offset="42%" stopColor="#fff1c4" />
          <stop offset="58%" stopColor="#a77937" />
          <stop offset="82%" stopColor="#d1a45a" />
          <stop offset="100%" stopColor="#56391f" />
        </linearGradient>
      </defs>
      {[0, 1].map(side => (
        <g className="chain-strand" key={side}>
          {Array.from({ length: 24 }, (_, i) => (
            <g className="chain-link" key={i}>
              <ellipse rx={i % 2 ? 1.4 : 2.5} ry="4.5" fill="none" stroke="#51351f" strokeWidth="2.6" />
              <ellipse rx={i % 2 ? 1.4 : 2.5} ry="4.5" fill="none" stroke={`url(#${metal})`} strokeWidth="1.7" />
              <path d="M-1.5 -2.5 Q-2 -4 0 -4" fill="none" stroke="#f5d895" strokeWidth=".8" />
            </g>
          ))}
        </g>
      ))}
    </svg>
  );
}

function HangingNotice({ message: text, error: isError, dismissNotice, gap, position, escapeActive, hasNext, topluKapanis, topluSira: topluQueue, onSettled }: {
  message: string; error?: boolean; dismissNotice: () => void; gap: number; escapeActive: boolean; hasNext: boolean;
  topluKapanis: boolean; topluSira: boolean; onSettled: () => void; position: number;
}) {
  const { t } = useTranslation();
  const [closing, setClosing] = useState(false);
  const [paused, setPaused] = useState(false);
  const noticeRef = useRef<HTMLDivElement>(null);
  const signRef = useRef<HTMLDivElement>(null);
  useHangingMotion(noticeRef, signRef, closing || topluQueue, gap, onSettled, position);
  const closingRef = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined);
  const latestClose = useRef(dismissNotice);
  latestClose.current = dismissNotice;
  useEffect(() => {
    if (!topluQueue) return;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const id = setTimeout(() => latestClose.current(), reduced ? 0 : 430);
    return () => clearTimeout(id);
  }, [topluQueue]);
  useEffect(() => {
    if (topluKapanis) clearTimeout(timer.current);
  }, [topluKapanis]);
  const close = useCallback(() => {
    if (closingRef.current) return;
    closingRef.current = true;
    setClosing(true);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    timer.current = setTimeout(dismissNotice, reduced ? 0 : 430);
  }, [dismissNotice]);
  useEffect(() => () => clearTimeout(timer.current), []);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (escapeActive && e.key === "Escape" && !useNotifications.getState().confirmation) close();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [close, escapeActive]);

  return (
    <div ref={noticeRef} style={{ paddingTop: gap }} className={`hanging-notice ${closing ? "is-closing" : ""} ${isError ? "is-error" : ""}`}
      onMouseEnter={() => setPaused(true)} onMouseLeave={() => setPaused(false)}
      onFocus={() => setPaused(true)} onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setPaused(false);
      }}>
      <Chains />
      <div ref={signRef} className="hanging-sign">
        <span className="sign-icon" aria-hidden="true">{isError ? <CircleAlert size={22} /> : <Check size={22} />}</span>
        <div className="sign-copy" role={isError ? "alert" : "status"}>
          <strong>{t(isError ? "notificationUi.error" : "notificationUi.notice")}</strong>
          <span>{text}</span>
        </div>
        {hasNext && <><span className="sign-socket socket-left" aria-hidden="true" /><span className="sign-socket socket-right" aria-hidden="true" /></>}
        <span className="sign-progress" aria-hidden="true"
          style={{ animationDuration: isError ? "8s" : "5s", animationPlayState: paused || closing || topluKapanis ? "paused" : "running" }}
          onAnimationEnd={close} />
      </div>
    </div>
  );
}

export function ShellNotifications() {
  const { t: translateUi } = useTranslation();
  const { notices, confirmation: approval, dismissNotice: close, finishPositioning, clearingAll, startBulkDismiss: topluStart, finishBulkDismiss, resolveConfirmation: approvalBitir } = useNotifications();
  const stackRef = useRef<HTMLDivElement>(null);
  const positions = useRef(new Map<string, number>());
  const shifts = useRef(new Map<string, { offset: number; velocity: number; frame: number; slot: HTMLElement }>());
  useLayoutEffect(() => {
    const stack = stackRef.current;
    if (!stack) { positions.current.clear(); return; }
    const next = new Map<string, number>();
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const inserted = [...stack.querySelectorAll<HTMLElement>(".notice-slot")]
      .some(slot => !positions.current.has(slot.dataset.noticeId!));
    for (const slot of stack.querySelectorAll<HTMLElement>(".notice-slot")) {
      const id = slot.dataset.noticeId!;
      const y = slot.offsetTop;
      next.set(id, y);
      const old = positions.current.get(id);
      let shift = shifts.current.get(id);
      if (reduced) {
        if (shift) cancelAnimationFrame(shift.frame);
        shifts.current.delete(id);
        slot.style.transform = "";
        continue;
      }
      if (old !== undefined && Math.abs(old - y) > 0.5) {
        if (shift) {
          shift.offset += old - y;
        } else {
          shift = { offset: old - y, velocity: 0, frame: 0, slot };
          shifts.current.set(id, shift);
          const motion = shift;
          let last = 0;
          let waitingForContact = inserted && motion.offset < 0;
          let elapsed = 0;
          let previousUpperBottom: number | undefined;
          const tick = (now: number) => {
            let dt = last ? Math.min((now - last) / 1000, 0.05) : 0;
            last = now;
            elapsed += dt;
            const upper = motion.slot.previousElementSibling?.querySelector<HTMLElement>(".hanging-sign");
            const board = motion.slot.querySelector<HTMLElement>(".hanging-sign");
            const upperBottom = upper?.getBoundingClientRect().bottom;
            const boardTop = board?.getBoundingClientRect().top;
            const upperVelocity = upperBottom !== undefined && previousUpperBottom !== undefined && dt > 0
              ? Math.max(-1200, Math.min(1200, (upperBottom - previousUpperBottom) / dt)) : 0;
            previousUpperBottom = upperBottom;
            if (waitingForContact && upper && board && elapsed < 1) {
              const overlap = upperBottom! + 18 - boardTop!;
              if (overlap <= 0) {
                motion.frame = requestAnimationFrame(tick);
                return;
              }
              motion.offset += overlap;
              motion.velocity = Math.max(0, upperVelocity);
              motion.slot.style.transform = `translateY(${motion.offset}px)`;
            }
            waitingForContact = false;
            const before = motion.offset;
            while (dt > 0) {
              const step = Math.min(dt, 1 / 120);
              motion.velocity += (-170 * motion.offset - 19 * motion.velocity) * step;
              motion.offset += motion.velocity * step;
              dt -= step;
            }
            if (upperBottom !== undefined && boardTop !== undefined && inserted) {
              const penetration = upperBottom + 18 - (boardTop + motion.offset - before);
              if (penetration > 0) {
                motion.offset += penetration;
                motion.velocity = Math.max(motion.velocity, upperVelocity);
              }
            }
            motion.slot.style.transform = `translateY(${motion.offset}px)`;
            if (Math.abs(motion.offset) < 0.08 && Math.abs(motion.velocity) < 0.8) {
              motion.slot.style.transform = "";
              shifts.current.delete(id);
            } else motion.frame = requestAnimationFrame(tick);
          };
          motion.frame = requestAnimationFrame(tick);
        }
        slot.style.transform = `translateY(${shift.offset}px)`;
      }
    }
    for (const [id, motion] of shifts.current) {
      if (!next.has(id)) { cancelAnimationFrame(motion.frame); shifts.current.delete(id); }
    }
    positions.current = next;
  }, [notices]);
  useEffect(() => () => { shifts.current.forEach(m => cancelAnimationFrame(m.frame)); }, []);
  useEffect(() => {
    if (clearingAll && !notices.length) finishBulkDismiss();
  }, [clearingAll, notices.length, finishBulkDismiss]);
  useEffect(() => {
    window.addEventListener("pointerdown", unlockNoticeSound);
    window.addEventListener("keydown", unlockNoticeSound);
    return () => {
      window.removeEventListener("pointerdown", unlockNoticeSound);
      window.removeEventListener("keydown", unlockNoticeSound);
    };
  }, []);
  return (
    <>
      <div className="hanging-notice-layer">
        {notices.length > 0 && <div className="notice-stack" ref={stackRef}>
        {[...notices].reverse().map((b, index) => (
          <div className="notice-slot" key={b.n} data-notice-id={b.n} data-gap={index === 0 ? 56 : 18}>
            <HangingNotice message={b.message} error={b.error} dismissNotice={() => close(b.n)}
              gap={index === 0 ? 56 : 18} position={index} escapeActive={index === notices.length - 1 && !clearingAll}
              hasNext={index < notices.length - 1} topluKapanis={clearingAll}
              topluSira={clearingAll && index === notices.length - 1}
              onSettled={() => finishPositioning(b.n)} />
          </div>
        ))}
        <button type="button" className="notice-tassel" aria-label={translateUi("ui.dismissAllNotifications")}
          title={translateUi("ui.dismissAllNotifications")} onClick={topluStart} disabled={clearingAll}>
          <span className="notice-tassel-cord" aria-hidden="true" />
          <img src="/images/nav-tassel.svg?v=3" alt="" width="24" height="54" />
        </button>
        </div>}
      </div>
      <Dialog open={!!approval} onClose={() => approvalBitir(false)} maxWidth="xs" fullWidth>
        <DialogContent>
          <Typography sx={{ fontSize: 14, lineHeight: 1.55 }}>{approval?.message}</Typography>
        </DialogContent>
        <DialogActions sx={{ px: 3, pb: 2.5 }}>
          <Button variant="ghost" onClick={() => approvalBitir(false)}>{translateUi("ui.cancel")}</Button>
          <Button variant="contained" color={approval?.destructive ? "error" : "primary"} autoFocus
            onClick={() => approvalBitir(true)}>{approval?.confirmLabel}</Button>
        </DialogActions>
      </Dialog>
    </>
  );
}
