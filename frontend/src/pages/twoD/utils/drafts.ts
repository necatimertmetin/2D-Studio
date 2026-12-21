import type { Draft, Message } from "../types";

export const draftKey = (draft: Draft) => `${draft.id}:${draft.version}`;

// Old conversations only recorded the draft id in a successful queue step.
// Walk in order so a later revision cannot inherit an earlier revision's stamp.
export function collectDrafts(messages: Message[], saved: Record<string, Draft>, archived: Record<string, Draft> = {}, deletedIds: string[] = []) {
  const current = new Map<string, Draft>();
  const queued = new Set<string>();
  const versions = new Map<string, Draft>();
  const names = new Map<string, string>();
  const descriptions = new Map<string, string>();
  for (const message of messages) {
    for (const draft of message.drafts ?? []) {
      current.set(draft.id, draft);
      versions.set(draftKey(draft), draft);
      const heading = message.drafts?.length === 1 ? /^###\s+(.+)$/m.exec(message.text)?.[1] : undefined;
      if (draft.title || heading) names.set(draftKey(draft), draft.title || heading || "");
      if (heading) {
        const summary = message.text.split(/\n\s*\n/)[1]?.trim();
        if (summary && !summary.startsWith("*")) descriptions.set(draftKey(draft), summary);
      }
      const line = message.text.split("\n").find(text =>
        new RegExp(`^\\s*(?:[-*•]\\s+|\\d+\\.\\s+)?\\**${draft.id}\\**\\s*[—–:-]\\s*`, "i").test(text));
      if (line) {
        const title = line.replace(/^\s*(?:[-*•]\s+|\d+\.\s+)?\**D\d+\**\s*[—–:-]\s*/i, "")
          .split(":")[0].replace(/[*_]/g, "").trim();
        if (title && title.length <= 60) names.set(draftKey(draft), title);
      }
    }
    for (const step of message.steps ?? []) {
      const match = /^Sıraya eklendi:\s*(D\d+)(?:\s+v(\d+))?\s*·/i.exec(step);
      if (!match) continue;
      const version = match[2] ? Number(match[2]) : current.get(match[1])?.version;
      if (version != null) queued.add(`${match[1]}:${version}`);
    }
  }
  for (const draft of Object.values(saved)) {
    current.set(draft.id, draft);
    versions.set(draftKey(draft), draft);
    if (draft.queued_version === draft.version) queued.add(draftKey(draft));
  }
  const drafts = [...current.values()].filter(draft => draft.prompt && !archived[draft.id] && !deletedIds.includes(draft.id))
    .sort((a, b) => (b.updated ?? 0) - (a.updated ?? 0) || Number(b.id.slice(1)) - Number(a.id.slice(1)));
  const revisions = [...versions.values()].filter(draft => draft.prompt && !archived[draft.id] && !deletedIds.includes(draft.id) && current.get(draft.id)?.version !== draft.version)
    .sort((a, b) => (b.updated ?? 0) - (a.updated ?? 0) || Number(b.id.slice(1)) - Number(a.id.slice(1)) || b.version - a.version);
  const withLabels = (draft: Draft): Draft => ({
    ...draft,
    title: draft.title || names.get(draftKey(draft)),
    description: draft.description || descriptions.get(draftKey(draft)),
  });
  return { drafts: drafts.map(withLabels), revisions: revisions.map(withLabels), queued, names,
    archived: Object.values(archived).map(withLabels) };
}

export const draftType = (draft: Draft) => draft.model === "h3"
  ? draft.end_image ? "H3 · FLFVA" : "H3 Video"
  : draft.regional ? "Krea2 · Regional" : draft.source ? "Krea2 · I2I" : "Krea2 Görsel";

export function draftDisplay(draft: Draft, name?: string) {
  const first = draft.prompt.trim().replace(/^──[^\n]*──\s*/, "").split(/[.!?\n]/)[0].trim();
  const words = first.split(/\s+/);
  const title = draft.title?.trim() || name?.trim() || words.slice(0, 6).join(" ") || draftType(draft);
  const description = draft.description?.trim() || first || draftType(draft);
  return { title, description };
}
