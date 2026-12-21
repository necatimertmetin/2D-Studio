import { create } from "zustand";

export type RadioTrack = { path: string; name: string; kind: "muzik" | "ses" };
export const flatEq = { bass: 0, treble: 0, lowHz: 120, highHz: 6000 };
export type RadioEq = typeof flatEq;

type Radio = {
  queue: RadioTrack[]; index: number; playing: boolean; position: number; duration: number;
  repeat: "off" | "all" | "one"; shuffle: boolean; shuffleOrder: number[];
  cycleRepeat: () => void; toggleShuffle: () => void; ended: () => void;
  volume: number; eq: RadioEq; seekVersion: number; startVersion: number; error: boolean;
  select: (track: RadioTrack, queue: RadioTrack[]) => void;
  prepare: (queue: RadioTrack[]) => void;
  toggle: () => void; next: () => void; previous: () => void;
  remove: (path: string) => void;
  seek: (value: number) => void; setVolume: (value: number) => void; setEq: (eq: RadioEq) => void;
};
function shuffledOrder(length: number, current: number) {
  const rest = Array.from({ length }, (_, i) => i).filter(i => i !== current);
  for (let i = rest.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [rest[i], rest[j]] = [rest[j], rest[i]];
  }
  return length ? [current, ...rest] : [];
}

export const useRadio = create<Radio>((set, get) => ({
  queue: [], index: 0, playing: false, position: 0, duration: 0, volume: .7,
  repeat: "all", shuffle: false, shuffleOrder: [],
  cycleRepeat: () => set(s => ({ repeat: s.repeat === "all" ? "one" : s.repeat === "one" ? "off" : "all" })),
  toggleShuffle: () => set(s => ({ shuffle: !s.shuffle, shuffleOrder: !s.shuffle ? shuffledOrder(s.queue.length, s.index) : [] })),
  ended: () => {
    const s = get();
    if (s.repeat === "one") {
      set({ position: 0, startVersion: s.startVersion + 1 });
      return;
    }
    const last = s.shuffle ? s.shuffleOrder[s.shuffleOrder.length - 1] === s.index : s.index === s.queue.length - 1;
    if (s.repeat === "off" && last) set({ playing: false });
    else s.next();
  },
  eq: flatEq, seekVersion: 0, startVersion: 0, error: false,
  select: (track, queue) => {
    const index = queue.findIndex(x => x.path === track.path);
    set(s => ({ queue: index < 0 ? [track] : queue, index: Math.max(0, index),
      shuffleOrder: s.shuffle ? shuffledOrder(index < 0 ? 1 : queue.length, Math.max(0, index)) : [], playing: true,
      position: 0, duration: 0, startVersion: s.startVersion + 1, error: false }));
  },
  prepare: queue => { if (!get().queue.length && queue.length) set(s => ({ queue, index: 0, shuffleOrder: s.shuffle ? shuffledOrder(queue.length, 0) : [] })); },
  toggle: () => { if (get().queue.length) set(s => ({ playing: !s.playing, error: false })); },
  next: () => { if (get().queue.length) set(s => ({ index: s.shuffle && s.shuffleOrder.length ? s.shuffleOrder[(s.shuffleOrder.indexOf(s.index) + 1) % s.shuffleOrder.length] : (s.index + 1) % s.queue.length, position: 0,
    duration: 0, playing: true, startVersion: s.startVersion + 1, error: false })); },
  previous: () => { if (get().queue.length) set(s => ({ index: s.position > 3 ? s.index : s.shuffle && s.shuffleOrder.length ? s.shuffleOrder[(s.shuffleOrder.indexOf(s.index) - 1 + s.shuffleOrder.length) % s.shuffleOrder.length] : (s.index - 1 + s.queue.length) % s.queue.length,
    position: 0, duration: 0, playing: true, startVersion: s.startVersion + 1, error: false })); },
  remove: path => set(s => {
    const current = s.queue[s.index]?.path;
    const queue = s.queue.filter(x => x.path !== path);
    const index = Math.max(0, queue.findIndex(x => x.path === current));
    return { queue, index, shuffleOrder: s.shuffle ? shuffledOrder(queue.length, index) : [], playing: current === path ? false : s.playing,
      position: current === path ? 0 : s.position, duration: current === path ? 0 : s.duration,
      startVersion: s.startVersion + 1 };
  }),
  seek: position => set(s => ({ position, seekVersion: s.seekVersion + 1 })),
  setVolume: volume => set({ volume }), setEq: eq => set({ eq }),
}));

export function audioUrl(path: string) {
  return "/studio-audio/" + path.split("/").map(encodeURIComponent).join("/");
}
