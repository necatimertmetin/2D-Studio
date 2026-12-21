import { getLocale, translateUi } from "../utils/translate";
// durum.js sure(): "1s 4dk", "3dk 12sn", "40sn"
export function formatDuration(sn?: number | null) {
  if (sn == null) return "?";
  sn = Math.round(sn);
  const s = Math.floor(sn / 3600),
    d = Math.floor((sn % 3600) / 60),
    n = sn % 60;
  return s ? translateUi("time.hoursMinutes", { hours: s, minutes: d })
    : d ? translateUi("time.minutesSeconds", { minutes: d, seconds: n })
    : translateUi("time.seconds", { seconds: n });
}
// isler.js zaman(): klasor adi "20261205-230105" -> "5 Ara 23:01"
export function formatTimestamp(name: string) {
  const [g, s] = name.split("-");
  if (!g || !s) return name;
  const t = new Date(
    +g.slice(0, 4),
    +g.slice(4, 6) - 1,
    +g.slice(6, 8),
    +s.slice(0, 2),
    +s.slice(2, 4),
  );
  return t.toLocaleString(getLocale(), {
    day: "numeric",
    month: "short",
    hour: "2-digit",
    minute: "2-digit",
  });
}
