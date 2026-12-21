import { useLayoutEffect, useRef, type RefObject } from "react";
import { playNoticeSound } from "./noticeSound";
import { ChainPhysics } from "./chainPhysics";

const EXIT_MS = 430;
const ATTACH_INSET = 23;
let arrivalDirection = 1;

// The board moves independently of the fixed ceiling anchors.
export function useHangingMotion(
  notice: RefObject<HTMLDivElement | null>,
  sign: RefObject<HTMLDivElement | null>,
  closing: boolean,
  restY: number,
  onSettled: () => void,
  _position: number,
) {
  const settledCallback = useRef(onSettled);
  settledCallback.current = onSettled;
  const soundPlayed = useRef({ links: false, tension: false });
  const motion = useRef({ y: 0, velocity: 0, angle: 0, angularVelocity: 0, tasselAngle: 0, tasselVelocity: 0 });
  const started = useRef(false);
  const previousRestY = useRef(restY);

  useLayoutEffect(() => {
    const root = notice.current;
    const board = sign.current;
    if (!root || !board) return;
    const strands = Array.from(root.querySelectorAll<SVGGElement>(".chain-strand"))
      .map(strand => Array.from(strand.querySelectorAll<SVGGElement>(".chain-link")));
    const chains = strands.map(() => new ChainPhysics());
    const previousRoot = root.closest(".notice-slot")?.previousElementSibling
      ?.querySelector<HTMLElement>(".hanging-notice");
    const previous = previousRoot?.querySelector<HTMLElement>(".hanging-sign");
    const stackRoot = root.closest<HTMLElement>(".notice-stack");
    const stack = restY === 56 ? stackRoot : null;
    let width = board.offsetWidth;
    let height = board.offsetHeight;
    const m = motion.current;
    if (previousRestY.current !== restY) {
      previousRestY.current = restY;
      // Keep the current position and velocity when a notice changes slots.
    }
    if (!started.current) {
      started.current = true;
      m.y = -height - 12;
      arrivalDirection *= -1;
      m.angle = arrivalDirection * 0.09;
      m.angularVelocity = arrivalDirection * 0.16;
      m.tasselAngle = arrivalDirection * 0.22;
      m.tasselVelocity = -arrivalDirection * 0.35;
    }

    const draw = () => {
      board.style.transform = `translateY(${m.y - restY}px) rotate(${m.angle}rad)`;
      if (stack) {
        stack.style.setProperty("--tassel-drop", `${m.y + 3}px`);
        stack.style.setProperty("--tassel-angle", `${m.tasselAngle}rad`);
      }
      // Socket offsets are relative to the board's unrotated lower edge.
      for (const side of [0, 1]) {
        const dx = (side ? 1 : -1) * (width / 2 - ATTACH_INSET);
        board.dataset[`socketX${side}`] = String(dx * (Math.cos(m.angle) - 1) - height * Math.sin(m.angle));
        board.dataset[`socketY${side}`] = String(m.y - restY + dx * Math.sin(m.angle) + height * (Math.cos(m.angle) - 1));
      }
      strands.forEach((links, side) => {
        const dx = (side ? 1 : -1) * (width / 2 - ATTACH_INSET);
        const anchorX = width / 2 + dx + Number(previous?.dataset[`socketX${side}`] ?? 0);
        const anchorY = previousRoot
          ? previousRoot.getBoundingClientRect().top + previousRoot.offsetHeight
            - root.getBoundingClientRect().top + Number(previous?.dataset[`socketY${side}`] ?? 0)
          : 0;
        const endX = width / 2 + dx * Math.cos(m.angle);
        const endY = m.y + dx * Math.sin(m.angle);
        const segments = chains[side].update(anchorX, anchorY, endX, endY, chainStep, links.length);
        links.forEach((link, i) => {
          const display = i < segments.length ? "" : "none";
          if (link.style.display !== display) link.style.display = display;
          if (i >= segments.length) return;
          const segment = segments[i];
          link.setAttribute("transform", `translate(${segment.x} ${segment.y}) rotate(${segment.angle})`);
        });
      });
    };
    let chainStep = 0;
    const resize = new ResizeObserver(() => {
      width = board.offsetWidth;
      height = board.offsetHeight;
      draw();
    });
    resize.observe(board);
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      m.y = restY;
      m.angle = 0;
      m.tasselAngle = 0;
      m.tasselVelocity = 0;
      draw();
      let active = true;
      if (!closing) queueMicrotask(() => { if (active) settledCallback.current(); });
      return () => { active = false; resize.disconnect(); };
    }

    let frame = 0;
    let last = 0;
    let elapsed = 0;
    let landed = m.y >= restY;
    let settled = false;
    const exitStart = { ...m };
    const tick = (now: number) => {
      if (last && now - last < 15.5) {
        frame = requestAnimationFrame(tick);
        return;
      }
      const dt = last ? Math.min((now - last) / 1000, 0.032) : 0;
      chainStep = dt;
      last = now;
      elapsed += dt * 1000;
      if (closing) {
        const t = Math.min(elapsed / EXIT_MS, 1);
        const eased = t * t * t;
        m.y = exitStart.y + (-height - 16 - exitStart.y) * eased;
        m.angle = exitStart.angle * (1 - t);
        m.tasselVelocity += (-26 * m.tasselAngle - 4.8 * m.tasselVelocity) * dt;
        m.tasselAngle += m.tasselVelocity * dt;
        draw();
        if (t < 1) frame = requestAnimationFrame(tick);
        return;
      }
      if (!landed) {
        m.velocity += 1450 * dt;
        m.y += m.velocity * dt;
        if (m.y > 0 && !soundPlayed.current.links) {
          playNoticeSound("links");
          soundPlayed.current.links = true;
        }
        if (m.y >= restY) {
          landed = true;
          m.angularVelocity -= Math.sign(m.angle || 1) * 0.45;
          m.tasselVelocity += Math.sign(m.angle || 1) * 1.1;
          if (!soundPlayed.current.tension) {
            playNoticeSound("tension");
            soundPlayed.current.tension = true;
          }
        }
      } else {
        // Chain tension acts like a damped spring when the board reaches its limit.
        m.velocity += (-190 * (m.y - restY) - 17 * m.velocity) * dt;
        m.y += m.velocity * dt;
      }
      m.angularVelocity += (-18 * m.angle - 2.8 * m.angularVelocity) * dt;
      m.angle += m.angularVelocity * dt;
      m.tasselVelocity += (-26 * m.tasselAngle - 4.8 * m.tasselVelocity + 7 * m.angularVelocity) * dt;
      m.tasselAngle += m.tasselVelocity * dt;
      draw();
      if (!settled && landed && elapsed > 650 &&
          Math.abs(m.y - restY) < 0.6 && Math.abs(m.angle) < 0.018 &&
          Math.abs(m.angularVelocity) < 0.15 && Math.abs(m.tasselAngle) < 0.04) {
        settled = true;
        settledCallback.current();
      }
      if (elapsed < 2500 || Math.abs(m.y - restY) > 0.05 || Math.abs(m.angle) > 0.0005 || Math.abs(m.tasselAngle) > 0.001) {
        frame = requestAnimationFrame(tick);
      } else {
        m.y = restY;
        m.angle = 0;
        m.tasselAngle = 0;
        draw();
        if (!settled) { settled = true; settledCallback.current(); }
      }
    };
    draw();
    frame = requestAnimationFrame(tick);
    return () => {
      cancelAnimationFrame(frame);
      resize.disconnect();
    };
  }, [notice, sign, closing, restY]);
}
