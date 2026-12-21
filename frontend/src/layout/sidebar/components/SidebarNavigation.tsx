import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Badge, Box, Typography } from "@mui/material";
import { alpha } from "@mui/material/styles";
import { useTranslation } from "react-i18next";
import { font } from "../../../theme/fonts";
import { NAV } from "../../../router/navigationItems";
import { navigateToSection } from "../../../router/navigate";
import { useUi } from "../../../state/ui";
import { Stack } from "../../../components/Stack";

const brass = "#B59A70";
const ivory = "#EFE4D2";

function TheaterNavIcon({ id, active }: { id: string; active: boolean }) {
  return (
    <Box component="svg" viewBox="0 0 24 24" aria-hidden="true"
      sx={{ width: 24, height: 24, flexShrink: 0, display: "block" }}>
      <g stroke={active ? "#cfb48a" : brass} strokeWidth="1.15" fill="none" strokeLinejoin="round" strokeLinecap="round">
        {id === "olustur" && <>
          <path d="M7 17C6 10 11 5 21 2C19 12 14 17 7 17ZM7 17L17 6M7 17L4 18L2 22L6 20Z"/>
        </>}
        {id === "kuyruk" && <>
          <path d="M5 3H18A2 2 0 0 1 18 7H5A2 2 0 0 1 5 3ZM6 7V16M17 7V13M13 20H5A2 2 0 0 1 5 16H13M8.5 10.5H14.5M8.5 13H12"/>
          <circle cx="17" cy="17" r="3" fill={active ? "#7e3446" : "none"}/>
          <path d="M16 20L15 22M18 20L19 22"/>
        </>}
        {id === "medya" && <>
          <rect x="3" y="3" width="18" height="18" rx="1" fill={active ? "#461e2b" : "none"}/>
          <path d="M14 6A4 4 0 0 1 9 11A4.1 4.1 0 1 0 14 6ZM6 18L9 15L11 17L15 14L18 18"/>
        </>}
        {id === "lora" && <>
          <path d="M1.5 6Q6 3.5 10.5 4.5C11.7 9.8 11 14.5 7.6 15.8C4.2 16.3 2 11.4 1.5 6ZM13.5 7Q18 6.8 22.5 9C22 14.4 19.3 20.3 16.4 19.5C12.9 18.7 12.3 13.1 13.5 7Z"/>
          <path d="M4.2 8.5L5 8.2M7.5 7.8L8.3 7.6M15 10.5L15.8 10.6M18.8 11.2L19.6 11.4"/>
          <path d="M4.7 11.5Q7.3 14.8 9 10.6M14.6 15.7Q17.2 12.3 19 16.4" strokeWidth="1.55"/>
        </>}
        {id === "sistem" && <>
          <circle cx="12" cy="12" r="7.5"/>
          <path d="M12 2L14 10L22 12L14 14L12 22L10 14L2 12L10 10ZM6 6L7 7M17 7L18 6M6 18L7 17M17 17L18 18"/>
          <circle cx="12" cy="12" r="1.2" fill={active ? "#7e3446" : "none"}/>
        </>}
      </g>
    </Box>
  );
}

function CurtainCord({ index, selected }: { index: number; selected: boolean }) {
  const anchor = useRef<HTMLDivElement>(null);
  const [rise, setRise] = useState(0);
  useLayoutEffect(() => {
    const nav = anchor.current?.parentElement;
    const scroll = nav?.parentElement?.parentElement;
    if (!nav || !scroll) return;
    const measure = () => setRise(Math.max(0, nav.getBoundingClientRect().top - scroll.getBoundingClientRect().top + scroll.scrollTop));
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(nav);
    observer.observe(scroll);
    if (scroll.firstElementChild) observer.observe(scroll.firstElementChild);
    return () => observer.disconnect();
  }, []);
  const rope = useRef<SVGPathElement>(null);
  const highlight = useRef<SVGPathElement>(null);
  const tassel = useRef<SVGGElement>(null);
  const motion = useRef({ y: Math.max(0, index) * 52, vy: 0, x: 0, vx: 0, target: -1 });
  useEffect(() => {
    const m = motion.current;
    const target = Math.max(0, index) * 52 + (selected ? 3 : 0);
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (m.target !== target) {
      m.vx += Math.sign(target - m.y) * Math.min(42, 12 + Math.abs(target - m.y) * .18);
      m.target = target;
    }
    let frame = 0;
    let last = 0;
    const draw = () => {
      const endX = 18 + m.x;
      const endY = Math.max(0, m.y);
      const d = `M18 0 Q${18 + m.x * .22} ${(endY + rise) * .55} ${endX} ${endY + rise}`;
      rope.current?.setAttribute("d", d);
      highlight.current?.setAttribute("d", d);
      tassel.current?.setAttribute("transform", `translate(${endX} ${endY + rise}) rotate(${-m.x * 1.1 - m.vx * .08})`);
    };
    const tick = (now: number) => {
      const dt = last ? Math.min((now - last) / 1000, .025) : 1 / 60;
      last = now;
      m.vy += ((target - m.y) * 155 - m.vy * 19) * dt;
      m.y += m.vy * dt;
      const stiffness = 55 + 900 / (Math.max(0, m.y) + 25);
      m.vx += (-m.x * stiffness - m.vx * 5.5) * dt;
      m.x += m.vx * dt;
      draw();
      if (Math.abs(target - m.y) + Math.abs(m.vy) + Math.abs(m.x) + Math.abs(m.vx) > .12) {
        frame = requestAnimationFrame(tick);
      } else {
        m.y = target; m.vy = 0; m.x = 0; m.vx = 0; draw();
      }
    };
    if (reduced) {
      m.y = target; m.vy = 0; m.x = 0; m.vx = 0; draw();
    } else {
      frame = requestAnimationFrame(tick);
    }
    return () => cancelAnimationFrame(frame);
  }, [index, selected, rise]);
  return (
    <Box ref={anchor} aria-hidden="true" sx={{
      position: "absolute", left: { xs: -17, lg: -15 }, top: -rise, width: 36, height: `calc(100% + ${rise}px)`,
      pointerEvents: "none", zIndex: 2, opacity: index < 0 ? 0 : selected ? 1 : .9,
      transition: "opacity 180ms ease",
    }}>
      <Box component="svg" width="36" height="100%" sx={{ overflow: "visible" }}>
        <path ref={rope} fill="none" stroke="#78512e" strokeWidth="2.6" strokeLinecap="round" />
        <path ref={highlight} fill="none" stroke="#e0b77b" strokeWidth="1.5" strokeDasharray="2 2" strokeLinecap="round" />
        <g ref={tassel}>
          <image href="/images/nav-tassel.svg?v=3" x="-12" y="-3" width="24" height="54" preserveAspectRatio="none" />
        </g>
      </Box>
    </Box>
  );
}

export function SidebarNavigation({ sirada: queued }: { sirada: number }) {
  const { t } = useTranslation();
  const section = useUi((s) => s.section);
  const [hovered, setHovered] = useState<string | null>(null);
  const items = NAV.filter((n) => n.id !== "2d");
  const markerIndex = items.findIndex((n) => n.id === (hovered ?? section));
  const selected = hovered === null || hovered === section;

  return (
    <Stack
      sx={{
        width: "100%",
        flexShrink: 0,
        gap: 1,
        position: "relative",
      }}
    >
      <CurtainCord index={markerIndex} selected={selected} />
      {items.map((n) => {
        const active = section === n.id;

        return (
          <Box
              key={n.id}
              aria-keyshortcuts={`Alt+${n.tus}`}
              component="button"
              onClick={() => navigateToSection(n.id)}
              onMouseEnter={() => setHovered(n.id)}
              onMouseLeave={() => setHovered(null)}
              onFocus={() => setHovered(n.id)}
              onBlur={() => setHovered(null)}
              aria-current={active ? "page" : undefined}
              sx={{
                all: "unset",
                position: "relative",
                isolation: "isolate",
                boxSizing: "border-box",
                cursor: "pointer",
                overflow: "visible",

                width: "100%",
                minHeight: 44,
                flexShrink: 0,

                display: "flex",
                alignItems: "center",
                gap: { md: 1, lg: 1.5 },
                pl: { md: 4, lg: 8 },
                pr: { md: 1.5, lg: 4 },

                color: active ? ivory : "text.secondary",

                transition: "color 180ms ease",

                "&:hover, &:focus-visible": {
                  color: ivory,
                },

                "&:focus-visible": {
                  outline: `1px solid ${alpha(brass, 0.65)}`,
                  outlineOffset: -1,
                },
              }}
            >

              {/* Navigation content */}
              <Stack
                className="nav-content"
                direction="row"
                alignItems="center"
                gap={{ md: 1, lg: 1.5 }}
                sx={{
                  minWidth: 0,
                  position: "relative",
                  zIndex: 1,
                }}
              >
                <Badge
                  color="primary"
                  badgeContent={n.id === "kuyruk" ? queued : 0}
                  sx={{ flexShrink: 0 }}
                >
                  <TheaterNavIcon id={n.id} active={active} />
                </Badge>

                <Typography
                  noWrap
                  sx={{
                    fontFamily: font.milonga,
                    fontSize: { md: 16, lg: 20 },
                    fontWeight: 400,
                    fontStyle: "normal",
                    textTransform: "none",
                    lineHeight: 1,
                  }}
                >
                  {t(`nav.${n.id}`)}
                </Typography>


              </Stack>
            </Box>
        );
      })}
    </Stack>
  );
}
