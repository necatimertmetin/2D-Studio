import { useEffect, useRef } from "react";

type ArcEffectProps = {
  fps?: number;
  speed?: number;
  intensity?: number;
  branches?: number;
  color?: string;
  coreColor?: string;
  opacity?: number;
  enterDuration?: number;
  exitDuration?: number;
};

type Point = {
  x: number;
  y: number;
};

type Arc = {
  phase: number;
  length: number;
  amplitude: number;
  drift: number;
  frequency: number;
  thickness: number;
  branchPosition: number;
  branchDirection: number;
};

const random = (min: number, max: number) => min + Math.random() * (max - min);

const clamp = (value: number, min = 0, max = 1) =>
  Math.max(min, Math.min(max, value));

const smoothstep = (value: number) => {
  const t = clamp(value);
  return t * t * (3 - 2 * t);
};

export function ArcEffect({
  fps = 60,
  speed = 0.06,
  intensity = 0.85,
  branches = 4,
  color = "#C92349",
  coreColor = "#FFD5B0",
  opacity = 0.85,
  enterDuration = 2200,
  exitDuration = 1000,
}: ArcEffectProps) {
  const canvasRef = useRef<HTMLCanvasElement>(null);

  useEffect(() => {
    console.count("ARC: effect mounted");
    const canvas = canvasRef.current;
    const parent = canvas?.parentElement;

    if (!canvas || !parent) return;

    const ctx = canvas.getContext("2d");

    if (!ctx) return;

    const motion = window.matchMedia("(prefers-reduced-motion: reduce)");

    let frame = 0;
    let running = false;
    let hovering = false;

    let width = 0;
    let height = 0;

    let visibility = 0;
    let growth = 0;
    let time = 0;
    let lastFrame = 0;

    const frameInterval = 1000 / Math.max(1, fps);

    const arcs: Arc[] = Array.from(
      { length: Math.max(1, Math.round(branches)) },
      () => ({
        phase: random(0, Math.PI * 2),
        length: random(0.65, 1),
        amplitude: random(0.12, 0.25),
        drift: random(-0.25, 0.25),
        frequency: random(2, 4),
        thickness: random(0.65, 1.1),
        branchPosition: random(0.3, 0.65),
        branchDirection: Math.random() > 0.5 ? 1 : -1,
      }),
    );

    function resize() {
      const rect = parent!.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);

      const nextWidth = Math.round(rect.width * dpr);
      const nextHeight = Math.round(rect.height * dpr);

      width = rect.width;
      height = rect.height;

      if (canvas!.width !== nextWidth || canvas!.height !== nextHeight) {
        canvas!.width = nextWidth;
        canvas!.height = nextHeight;
      }

      ctx!.setTransform(dpr, 0, 0, dpr, 0, 0);
    }

    function trace(points: Point[]) {
      if (points.length < 2) return;

      ctx!.beginPath();
      ctx!.moveTo(points[0].x, points[0].y);

      for (let i = 1; i < points.length - 1; i++) {
        const current = points[i];
        const next = points[i + 1];

        ctx!.quadraticCurveTo(
          current.x,
          current.y,
          (current.x + next.x) / 2,
          (current.y + next.y) / 2,
        );
      }

      const last = points[points.length - 1];

      ctx!.lineTo(last.x, last.y);
    }

    function drawArc(points: Point[], strength: number, thickness: number) {
      if (points.length < 2 || strength <= 0) return;

      ctx!.lineCap = "round";
      ctx!.lineJoin = "round";

      trace(points);

      // Outer glow
      ctx!.globalAlpha = strength * 0.12;
      ctx!.strokeStyle = color;
      ctx!.lineWidth = thickness * 6;
      ctx!.shadowColor = color;
      ctx!.shadowBlur = 14 * intensity;
      ctx!.stroke();

      // Energy body
      ctx!.globalAlpha = strength * 0.5;
      ctx!.lineWidth = thickness * 2;
      ctx!.shadowBlur = 6 * intensity;
      ctx!.stroke();

      // Soft inner core
      ctx!.globalAlpha = strength * 0.85;
      ctx!.strokeStyle = coreColor;
      ctx!.lineWidth = thickness * 0.7;
      ctx!.shadowBlur = 0;
      ctx!.stroke();

      ctx!.globalAlpha = 1;
    }

    function createArc(arc: Arc): Point[] {
      const points: Point[] = [];
      const segments = 64;

      const length =
        width * arc.length * (0.97 + Math.sin(time + arc.phase) * 0.03);

      for (let i = 0; i <= segments; i++) {
        const t = i / segments;
        const envelope = Math.pow(t, 0.8);

        const wave1 = Math.sin(t * arc.frequency * Math.PI + time + arc.phase);

        const wave2 = Math.sin(t * 19 - time * 0.6 + arc.phase);

        const wave3 = Math.sin(t * 43 + time * 0.3 + arc.phase);

        const displacement =
          (wave1 * 0.7 + wave2 * 0.23 + wave3 * 0.07) *
          height *
          arc.amplitude *
          intensity *
          envelope;

        points.push({
          x: t * length,
          y: height / 2 + displacement + arc.drift * height * t,
        });
      }

      return points;
    }

    // Reveal the existing path without stretching it.
    function revealPath(points: Point[], progress: number): Point[] {
      const position = clamp(progress) * (points.length - 1);

      const index = Math.floor(position);
      const fraction = position - index;

      const visible = points.slice(0, index + 1);

      if (index < points.length - 1) {
        const a = points[index];
        const b = points[index + 1];

        visible.push({
          x: a.x + (b.x - a.x) * fraction,
          y: a.y + (b.y - a.y) * fraction,
        });
      }

      return visible;
    }

    function createBranch(start: Point, arc: Arc): Point[] {
      const points: Point[] = [];
      const segments = 20;

      for (let i = 0; i <= segments; i++) {
        const t = i / segments;

        const wave =
          Math.sin(t * 12 + time * 0.8 + arc.phase) * height * 0.09 * t;

        points.push({
          x: start.x + width * 0.22 * t,
          y: start.y + arc.branchDirection * height * 0.35 * t + wave,
        });
      }

      return points;
    }

    function draw() {
      console.count("ARC: frame drawn");
      if (!width || !height) return;

      ctx!.clearRect(0, 0, width, height);

      const fade = smoothstep(visibility);
      const reveal = smoothstep(growth);

      const pulse = 0.95 + Math.sin(time) * 0.05;

      const glow = ctx!.createRadialGradient(
        0,
        height / 2,
        0,
        0,
        height / 2,
        width * 0.55,
      );

      glow.addColorStop(0, color);
      glow.addColorStop(1, "transparent");

      ctx!.globalAlpha = clamp(0.1 * intensity * fade * pulse);

      ctx!.fillStyle = glow;
      ctx!.fillRect(0, 0, width, height);
      ctx!.globalAlpha = 1;

      arcs.forEach((arc) => {
        const points = createArc(arc);

        const brightness = clamp(
          (0.65 + Math.sin(time * 0.7 + arc.phase) * 0.08) * intensity * fade,
        );

        drawArc(revealPath(points, reveal), brightness, arc.thickness);

        const branchIndex = Math.floor(
          arc.branchPosition * (points.length - 1),
        );

        if (reveal <= arc.branchPosition) return;

        const branchGrowth = smoothstep(
          (reveal - arc.branchPosition) / (1 - arc.branchPosition),
        );

        const branch = createBranch(points[branchIndex], arc);

        drawArc(
          revealPath(branch, branchGrowth),
          brightness * branchGrowth * 0.35,
          0.5,
        );
      });

      ctx!.globalAlpha = 1;
      ctx!.shadowBlur = 0;
    }

    function animate(now: number) {
      if (!running) return;

      const elapsed = now - lastFrame;

      if (elapsed >= frameInterval - 0.5) {
        const delta = Math.min(elapsed, 50);

        lastFrame = now;

        // Animation speed is independent of FPS.
        time += (delta / 1000) * Math.max(0, speed);

        if (hovering) {
          visibility = clamp(visibility + delta / Math.max(1, enterDuration));

          growth = clamp(growth + delta / Math.max(1, enterDuration));
        } else {
          visibility = clamp(visibility - delta / Math.max(1, exitDuration));
        }

        draw();

        if (!hovering && visibility <= 0) {
          running = false;
          growth = 0;

          ctx!.clearRect(0, 0, width, height);

          return;
        }
      }

      frame = requestAnimationFrame(animate);
    }

    function start() {
      if (motion.matches || document.hidden) return;

      hovering = true;

      if (running) return;

      resize();

      running = true;
      lastFrame = performance.now();

      frame = requestAnimationFrame(animate);
    }

    function stop() {
      hovering = false;
    }

    function stopImmediately() {
      hovering = false;
      running = false;
      visibility = 0;
      growth = 0;

      cancelAnimationFrame(frame);

      ctx!.clearRect(0, 0, width, height);
    }

    function onVisibilityChange() {
      if (document.hidden) stopImmediately();
    }

    function onMotionChange() {
      if (motion.matches) stopImmediately();
    }

    const observer = new ResizeObserver(() => {
      if (running) resize();
    });

    observer.observe(parent);

    parent.addEventListener("pointerenter", start);
    parent.addEventListener("pointerleave", stop);
    parent.addEventListener("pointercancel", stop);

    document.addEventListener("visibilitychange", onVisibilityChange);

    motion.addEventListener("change", onMotionChange);

    return () => {
      stopImmediately();

      observer.disconnect();

      parent.removeEventListener("pointerenter", start);
      parent.removeEventListener("pointerleave", stop);
      parent.removeEventListener("pointercancel", stop);

      document.removeEventListener("visibilitychange", onVisibilityChange);

      motion.removeEventListener("change", onMotionChange);
    };
  }, [
    fps,
    speed,
    intensity,
    branches,
    color,
    coreColor,
    opacity,
    enterDuration,
    exitDuration,
  ]);

  return (
    <canvas
      ref={canvasRef}
      aria-hidden="true"
      style={{
        position: "absolute",
        inset: 0,
        width: "100%",
        height: "100%",
        pointerEvents: "none",
        zIndex: 0,
        opacity,
      }}
    />
  );
}
