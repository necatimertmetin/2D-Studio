import i18n from "i18next";
import { translateServerMessage } from "../utils/translate";
import { v1Paths } from "./generated/v1Paths";

/** Same-origin legacy URL -> published English v1 compatibility URL.
 * Preserves search parameters; unmapped paths remain unchanged. */
export function versionedApiPath(url: string): string {
  const queryAt = url.indexOf("?");
  const pathname = queryAt === -1 ? url : url.slice(0, queryAt);
  const suffix = queryAt === -1 ? "" : url.slice(queryAt);
  const direct = v1Paths[pathname];
  if (direct) return direct + suffix;

  // Preserve URI parameters of explicitly registered dynamic API routes.
  for (const [legacyTemplate, targetTemplate] of Object.entries(v1Paths)) {
    if (!legacyTemplate.includes("{")) continue;
    const source = legacyTemplate.split("/");
    const actual = pathname.split("/");
    if (source.length !== actual.length) continue;
    const values: Record<string, string> = {};
    let matches = true;
    for (let i = 0; i < source.length; i++) {
      const segment = source[i];
      if (segment.startsWith("{") && segment.endsWith("}")) {
        if (!actual[i]) { matches = false; break; }
        values[segment.slice(1, -1)] = actual[i];
      } else if (segment !== actual[i]) {
        matches = false;
        break;
      }
    }
    if (matches) {
      return targetTemplate.split("/").map((segment) =>
        segment.startsWith("{") && segment.endsWith("}")
          ? values[segment.slice(1, -1)] ?? segment
          : segment
      ).join("/") + suffix;
    }
  }
  return pathname + suffix;
}

export async function api<T = unknown>(
  path: string,
  body?: unknown,
): Promise<T> {
  const settings: RequestInit =
    body instanceof FormData || body instanceof Blob
      ? { method: "POST", body }
      : body
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(body),
          }
        : {};
  if (!body) settings.signal = AbortSignal.timeout?.(30000);
  let r: Response;
  try {
    r = await fetch(versionedApiPath(path), settings);
  } catch (e) {
    throw new Error(
      (e as Error).name === "TimeoutError"
        ? i18n.t("api.timeout")
        : i18n.t("api.unreachable"),
    );
  }
  const j = await r.json().catch(() => ({}));
  if (!r.ok) {
    // Legacy aiohttp uses { hata }; Core 2.0 uses { error: { code, message } }.
    // Keep both formats during the incremental API migration.
    const payload = j as {
      hata?: unknown;
      error?: { message?: unknown };
    };
    const legacyMessage = typeof payload.hata === "string" ? payload.hata : "";
    const coreMessage =
      typeof payload.error?.message === "string" ? payload.error.message : "";
    throw new Error(translateServerMessage(legacyMessage || coreMessage || i18n.t("api.error", { status: r.status })));
  }
  return j as T;
}

export const jobFileUrl = (name: string, d: string) => `/dosya/${name}/${d}`;
export const outputUrl = (path: string) =>
  "/cikti/" + path.split("/").map(encodeURIComponent).join("/");
// The legacy interface remains available at its original URL.
export const LEGACY_INTERFACE_PATH = "/eski/";
